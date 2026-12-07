/* First-party static WebAssembly backend for Sovren's full native lowering.
 * No guest instruction decoding occurs during generated program execution.
 * Allocator/writer callbacks belong to the calling Sovren compiler.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned char B;
typedef U (*Alloc)(U);
typedef I (*Write)(U,U,U);
typedef struct {Alloc alloc;Write write;U names,offsets,params;U error_pc,error_op;U header;U variant,bias;} State;
typedef struct {B *data;U n,cap;State *s;int execution;} Buf;
typedef struct {int type,size,reg,shift,base,index,scale;I disp;U imm;} Arg;
enum {BAD,MOV,MOVSX,LEA,PUSH,POP,RET,CALL,JMP,JCC,SETCC,CMOV,
 ADD,OR,ADC,SBB,AND,SUB,XOR,CMP,TEST,INC,DEC,NEG,NOT,SHL,SHR,SAR,ROL,ROR,
 CQO,CDQE,DIV,IDIV,IMUL,MUL,XCHG,SYSCALL,CPUID,NOP,TRAP,
 BT,BTS,BTR,BTC,XADD,CMPXCHG,REPMOV,REPSTOS,STD,CLD,
 VMOV,VXOR,VAND,VOR,VANDN,VCMPEQ,VCMPGT,VMASK,VUNPACK,VSHUFFLE,
 FADD,FSUB,FMUL,FDIV,FSQRT,FCVTI,FCVTINT,FCMP,
 BSWAP,BSF,BSR,POPCNT,BSLZ,BSTZ,PUSHF,POPF,LEAVE,FCVTWIDTH};
typedef struct {U pc,next;int op,size,cond,extra,locked,segment;Arg d,a,b;} Ins;
typedef struct {State *s;B *image;U length,base,end,entry;Ins *ins;D *insid;B *heads;U *todo;U ntodo,tcap,nins;U *blocks;D *blockid;U nblocks;Buf body;} Compiler;

static void zero(void *p,U n){B *d=p;for(U i=0;i<n;i++)d[i]=0;}
static void copy(void *d,const void *s,U n){B *a=d;const B *b=s;for(U i=0;i<n;i++)a[i]=b[i];}
static U rd(const B *p,int n){U v=0;for(int i=0;i<n;i++)v|=(U)p[i]<<(i*8);return v;}
static I sext(U v,int n){return (I)(v<<(64-n*8))>>(64-n*8);}
static void grow(Buf *b,U more){if(b->n+more<=b->cap)return;U cap=b->cap?b->cap:256;while(cap<b->n+more)cap*=2;B *p=(B*)b->s->alloc(cap);copy(p,b->data,b->n);b->data=p;b->cap=cap;}
static void byte(Buf *b,U v){grow(b,1);b->data[b->n++]=(B)v;}
static void bytes(Buf *b,const void *p,U n){grow(b,n);copy(b->data+b->n,p,n);b->n+=n;}
static void leb(Buf *b,U v){do{B c=v&127;v>>=7;byte(b,c|(v?128:0));}while(v);}
static void sleb(Buf *b,I v){for(;;){B c=v&127;I next=v>>7;int more=!(next==0&&!(c&64))&&!(next==-1&&(c&64));byte(b,c|(more?128:0));if(!more)return;v=next;}}
static U length(const B *s){U n=0;while(s[n])n++;return n;}
static void string(Buf *b,const char *p){U n=length((const B*)p);leb(b,n);bytes(b,p,n);}
static Arg regarg(int reg,int size,int rex){Arg a={0};a.type=1;a.reg=reg;a.size=size;if(size==1&&!rex&&reg>=4&&reg<8){a.reg=reg-4;a.shift=8;}return a;}
static Arg xmm(int reg,int size){Arg a={0};a.type=4;a.reg=reg;a.size=size;return a;}
static Arg immarg(U value,int size){Arg a={0};a.type=3;a.imm=value;a.size=size;return a;}
static Arg modrm(const B *p,U *at,int rex,int size,int vector,int *field){
 B m=p[(*at)++];int mod=m>>6,rm=m&7;*field=((m>>3)&7)|((rex&4)?8:0);
 if(mod==3)return vector?xmm(rm|((rex&1)?8:0),size):regarg(rm|((rex&1)?8:0),size,rex);
 Arg a={0};a.type=2;a.size=size;a.base=-1;a.index=-1;a.scale=1;
 if(rm==4){B sib=p[(*at)++];int idx=(sib>>3)&7,base=sib&7;a.scale=1<<(sib>>6);if(idx!=4||(rex&2))a.index=idx|((rex&2)?8:0);if(base==5&&mod==0){a.disp=sext(rd(p+*at,4),4);*at+=4;}else a.base=base|((rex&1)?8:0);}
 else if(rm==5&&mod==0){a.base=16;a.disp=sext(rd(p+*at,4),4);*at+=4;}
 else a.base=rm|((rex&1)?8:0);
 if(mod==1){a.disp+=sext(p[(*at)++],1);}if(mod==2){a.disp+=sext(rd(p+*at,4),4);*at+=4;}return a;
}
static int code(Compiler *c,U pc){return pc>=c->base&&pc<c->end;}
static const B *raw(Compiler *c,U pc){U ph=rd(c->image+32,8),sz=rd(c->image+54,2),n=rd(c->image+56,2);for(U i=0;i<n;i++){B *h=c->image+ph+i*sz;if(rd(h,4)!=1)continue;U va=rd(h+16,8),f=rd(h+32,8);if(pc>=va&&pc<va+f)return c->image+rd(h+8,8)+(pc-va);}return 0;}
static Ins decode(Compiler *c,U pc){
 Ins in={0};in.pc=pc;const B *p=raw(c,pc);if(!p)return in;U at=0;int rex=0,prefix=0,p66=0,segment=0;
 while(at<14){B b=p[at];if(b>=0x40&&b<=0x4f){rex=(b&15)|16;at++;continue;}if(b==0x66){p66=1;at++;continue;}if(b==0xf2||b==0xf3){prefix=b;at++;continue;}if(b==0x64||b==0x65){segment=b;at++;continue;}if(b==0xf0)in.locked=1;if(b==0xf0||b==0x67||b==0x2e||b==0x3e){at++;continue;}break;}
 in.segment=segment;
 B op=p[at++];int size=(rex&8)?8:p66?2:4;int field=0;in.size=size;
 if(op==0x90){in.op=NOP;}
 else if(op>=0x91&&op<=0x97){in.op=XCHG;in.d=regarg(0,size,rex);in.a=regarg((op&7)|((rex&1)?8:0),size,rex);}
 else if(op>=0x50&&op<=0x57){in.op=PUSH;in.a=regarg((op&7)|((rex&1)?8:0),8,rex);}
 else if(op>=0x58&&op<=0x5f){in.op=POP;in.d=regarg((op&7)|((rex&1)?8:0),8,rex);}
 else if(op==0x68||op==0x6a){int n=op==0x6a?1:4;in.op=PUSH;in.a=immarg(sext(rd(p+at,n),n),8);at+=n;}
 else if(op>=0xb0&&op<=0xbf){int n=op<0xb8?1:size;in.op=MOV;in.d=regarg((op&7)|((rex&1)?8:0),n,rex);in.a=immarg(rd(p+at,n),n);at+=n;}
 else if(op==0xc3||op==0xc2){in.op=RET;if(op==0xc2){in.extra=rd(p+at,2);at+=2;}}
 else if(op==0xc9){in.op=LEAVE;}
 else if(op==0x9c){in.op=PUSHF;}
 else if(op==0x9d){in.op=POPF;}
 else if(op==0xfc||op==0xfd){in.op=op==0xfc?CLD:STD;}
 else if(op==0x98){in.op=CDQE;}
 else if(op==0x99){in.op=CQO;}
 else if(op==0xe8||op==0xe9||op==0xeb||(op>=0x70&&op<=0x7f)||(op>=0xe0&&op<=0xe3)){int n=(op==0xe8||op==0xe9)?4:1;I d=sext(rd(p+at,n),n);at+=n;in.op=op==0xe8?CALL:op==0xe9||op==0xeb?JMP:JCC;in.cond=op==0xe3?16:op>=0xe0&&op<=0xe2?17+(0xe2-op):op&15;in.a=immarg(pc+at+d,8);}
 else if(op==0xf4||op==0xcc){in.op=TRAP;}
 else if(op==0xa4||op==0xa5||op==0xaa||op==0xab){in.op=(op==0xa4||op==0xa5)?REPMOV:REPSTOS;in.size=(op==0xa4||op==0xaa)?1:(rex&8)?8:4;in.extra=prefix!=0;}
 else if(op==0x8d){in.op=LEA;in.a=modrm(p,&at,rex,size,0,&field);in.d=regarg(field,size,rex);}
 else if(op==0x88||op==0x89||op==0x8a||op==0x8b||op==0x86||op==0x87){int n=(op==0x88||op==0x8a||op==0x86)?1:size;Arg m=modrm(p,&at,rex,n,0,&field),r=regarg(field,n,rex);in.op=op==0x86||op==0x87?XCHG:MOV;in.d=(op==0x8a||op==0x8b)?r:m;in.a=(op==0x8a||op==0x8b)?m:r;}
 else if(op==0xc6||op==0xc7){int n=op==0xc6?1:size;in.d=modrm(p,&at,rex,n,0,&field);in.a=immarg(op==0xc6?rd(p+at,1):sext(rd(p+at,n==8?4:n),n==8?4:n),n);at+=n==8?4:n;in.op=field==0?MOV:BAD;}
 else if(op==0x63){in.op=MOVSX;in.a=modrm(p,&at,rex,4,0,&field);in.d=regarg(field,8,rex);}
 else if(op<=0x3d&&(op&7)<=5){int kinds[8]={ADD,OR,ADC,SBB,AND,SUB,XOR,CMP};in.op=kinds[op>>3];int n=(op&1)?size:1;if((op&7)<4){Arg m=modrm(p,&at,rex,n,0,&field),r=regarg(field,n,rex);in.d=(op&2)?r:m;in.a=(op&2)?m:r;}else{in.d=regarg(0,n,rex);int z=n==8?4:n;in.a=immarg(n==8?sext(rd(p+at,z),z):rd(p+at,z),n);at+=z;}}
 else if(op==0x80||op==0x81||op==0x83){int kinds[8]={ADD,OR,ADC,SBB,AND,SUB,XOR,CMP};int n=op==0x80?1:size;in.d=modrm(p,&at,rex,n,0,&field);in.op=kinds[field&7];int z=op==0x83?1:n==8?4:n;in.a=immarg(sext(rd(p+at,z),z),n);at+=z;}
 else if(op==0x84||op==0x85){int n=op==0x84?1:size;in.op=TEST;in.d=modrm(p,&at,rex,n,0,&field);in.a=regarg(field,n,rex);}
 else if(op==0xa8||op==0xa9){int n=op==0xa8?1:size;in.op=TEST;in.d=regarg(0,n,rex);int z=n==8?4:n;in.a=immarg(rd(p+at,z),n);at+=z;}
 else if(op==0x69||op==0x6b){in.op=IMUL;in.a=modrm(p,&at,rex,size,0,&field);in.d=regarg(field,size,rex);int n=op==0x6b?1:size==8?4:size;in.b=immarg(sext(rd(p+at,n),n),size);at+=n;in.extra=3;}
 else if(op==0xf6||op==0xf7){int kinds[8]={TEST,BAD,NOT,NEG,MUL,IMUL,DIV,IDIV};int n=op==0xf6?1:size;in.d=modrm(p,&at,rex,n,0,&field);in.op=kinds[field&7];if((field&7)==0){int z=n==8?4:n;in.a=immarg(rd(p+at,z),n);at+=z;}in.size=n;}
 else if(op==0xff||op==0xfe||op==0x8f){int n=op==0xfe?1:size;Arg m=modrm(p,&at,rex,n,0,&field);int k=field&7;in.op=op==0x8f?POP:k==0?INC:k==1?DEC:k==2?CALL:k==4?JMP:k==6?PUSH:BAD;if(in.op==CALL||in.op==JMP||in.op==PUSH){m.size=8;in.a=m;}else{if(op==0x8f)m.size=8;in.d=m;}}
 else if(op==0xc0||op==0xc1||op==0xd0||op==0xd1||op==0xd2||op==0xd3){int n=(op&1)?size:1;int kinds[8]={ROL,ROR,BAD,BAD,SHL,SHR,SHL,SAR};in.d=modrm(p,&at,rex,n,0,&field);in.op=kinds[field&7];in.a=(op==0xd2||op==0xd3)?regarg(1,1,rex):immarg((op==0xc0||op==0xc1)?p[at++]:1,1);}
 else if(op==0x0f){
  B second=p[at++];
  if(second==0x05)in.op=SYSCALL;
  else if(second==0xa2)in.op=CPUID;
  else if(second==0x0b)in.op=TRAP;
  else if(second==0x1e||second==0x1f){in.a=modrm(p,&at,rex,size,0,&field);in.op=NOP;}
  else if(second==0xae){in.a=modrm(p,&at,rex,size,0,&field);in.op=NOP;}
  else if(second>=0x80&&second<=0x8f){in.op=JCC;in.cond=second&15;I d=sext(rd(p+at,4),4);at+=4;in.a=immarg(pc+at+d,8);}
  else if(second>=0x90&&second<=0x9f){in.op=SETCC;in.cond=second&15;in.d=modrm(p,&at,rex,1,0,&field);}
  else if(second>=0x40&&second<=0x4f){in.op=CMOV;in.cond=second&15;in.a=modrm(p,&at,rex,size,0,&field);in.d=regarg(field,size,rex);}
  else if(second==0xb6||second==0xb7||second==0xbe||second==0xbf){in.op=second<0xbe?MOV:MOVSX;in.a=modrm(p,&at,rex,(second&1)?2:1,0,&field);in.d=regarg(field,size,rex);}
  else if(second==0xaf){in.op=IMUL;in.a=modrm(p,&at,rex,size,0,&field);in.d=regarg(field,size,rex);in.extra=2;}
  else if(second==0xbc||second==0xbd||second==0xb8){in.op=second==0xbc?(prefix==0xf3?BSTZ:BSF):second==0xbd?(prefix==0xf3?BSLZ:BSR):POPCNT;in.a=modrm(p,&at,rex,size,0,&field);in.d=regarg(field,size,rex);}
  else if(second>=0xc8&&second<=0xcf){in.op=BSWAP;in.d=regarg((second&7)|((rex&1)?8:0),size,rex);}
  else if(second==0xa3||second==0xab||second==0xb3||second==0xbb||second==0xba){in.d=modrm(p,&at,rex,size,0,&field);in.op=second==0xa3?BT:second==0xab?BTS:second==0xb3?BTR:second==0xbb?BTC:(field&7)==4?BT:(field&7)==5?BTS:(field&7)==6?BTR:BTC;in.a=second==0xba?immarg(p[at++],1):regarg(field,size,rex);}
  else if(second==0xc0||second==0xc1||second==0xb0||second==0xb1){int n=(second&1)?size:1;in.op=second<0xc0?CMPXCHG:XADD;in.d=modrm(p,&at,rex,n,0,&field);in.a=regarg(field,n,rex);}
  else {
   int n=(prefix==0xf2)?8:16;Arg m=modrm(p,&at,rex,n,1,&field),r=xmm(field,n);in.d=r;in.a=m;
   if(second==0x10||second==0x11||second==0x28||second==0x29||second==0x6f||second==0x7f){in.op=VMOV;in.extra=n==16?16:8;if(second==0x11||second==0x29||second==0x7f){in.d=m;in.a=r;}}
   else if(second==0x6e||second==0x7e||second==0xd6){in.op=VMOV;in.extra=(rex&8)||prefix==0xf3||second==0xd6?8:4;
    Arg g=m;g.size=in.extra;if(g.type==4)g=regarg(g.reg,in.extra,rex);if(second==0x6e){in.d=xmm(field,16);in.a=g;}
    else if(second==0x7e&&prefix==0xf3){in.d=xmm(field,16);in.a=m;in.extra=8;}
    else{in.d=g;in.a=xmm(field,16);}
   }
   else if(second==0xef||second==0x57)in.op=VXOR;
   else if(second==0xdb||second==0x54)in.op=VAND;
   else if(second==0xeb||second==0x56)in.op=VOR;
   else if(second==0xdf||second==0x55)in.op=VANDN;
   else if(second==0x74||second==0x75||second==0x76){in.op=VCMPEQ;in.size=1<<(second-0x74);}
   else if(second==0x64||second==0x65||second==0x66){in.op=VCMPGT;in.size=1<<(second-0x64);}
   else if(second==0xd7){in.op=VMASK;in.d=regarg(field,4,rex);}
   else if(second==0x60||second==0x61||second==0x62||second==0x6c){in.op=VUNPACK;in.size=second==0x6c?8:1<<(second-0x60);}
   else if(second==0x70){in.op=VSHUFFLE;in.extra=prefix==0xf2?2:prefix==0xf3?3:4;in.cond=p[at++];}
   else if(second==0x58||second==0x5c||second==0x59||second==0x5e||second==0x51){in.op=second==0x58?FADD:second==0x5c?FSUB:second==0x59?FMUL:second==0x5e?FDIV:FSQRT;in.extra=prefix==0xf2?8:prefix==0xf3?4:16;if(in.extra==4)in.a.size=4;}
   else if(second==0x5a&&(prefix==0xf2||prefix==0xf3)){in.op=FCVTWIDTH;in.extra=prefix==0xf2?4:8;in.a.size=prefix==0xf2?8:4;}
   else if(second==0x2a){in.op=FCVTI;Arg g=m;g.size=(rex&8)?8:4;if(g.type==4)g=regarg(g.reg,g.size,rex);in.a=g;}
   else if(second==0x2c||second==0x2d){in.op=FCVTINT;in.d=regarg(field,(rex&8)?8:4,rex);}
   else if(second==0x2e||second==0x2f){in.op=FCMP;}
  }
 }
 in.next=pc+at;
 if(at>15||!in.op){in.op=BAD;in.extra=op;}
 return in;
}

static void queue(Compiler *c,U pc){if(!code(c,pc)||c->heads[pc-c->base])return;c->heads[pc-c->base]=1;if(c->ntodo==c->tcap){U cap=c->tcap?c->tcap*2:128;U *p=(U*)c->s->alloc(cap*8);copy(p,c->todo,c->ntodo*8);c->todo=p;c->tcap=cap;}c->todo[c->ntodo++]=pc;}
static void discover(Compiler *c){
 queue(c,c->entry);U *offs=(U*)c->s->offsets;if(offs)for(U i=0;i<offs[1];i++)queue(c,c->base+c->s->header+offs[i+2]);
 for(U t=0;t<c->ntodo;t++){U pc=c->todo[t];while(code(c,pc)&&!c->insid[pc-c->base]){
  Ins in=decode(c,pc);U id=++c->nins;c->ins[id]=in;c->insid[pc-c->base]=(D)id;
  /* Catch continuations are executable addresses planted by the frontend's
   * LEA RCX; PUSH RCX; MOV RCX,RSP exception-frame sequence. Native helper
   * blobs also contain inline constant data, so unrelated LEAs are not CFG
   * seeds. Function pointers retain their checked prologue seed below. */
  const B *after=raw(c,in.next);int catchref=in.op==LEA&&in.d.reg==1&&after&&in.next+4<=c->end&&rd(after,4)==0xe1894851;
  /* The dense enum dispatcher plants signed relative table entries followed
   * by ENDBR targets. Decode only that bounded, frontend-owned table; do not
   * infer CFG roots from arbitrary literals embedded in executable loads. */
  if(in.op==LEA&&in.d.reg==2&&in.a.type==2&&in.a.base==16&&after&&in.next+14<=c->end&&
     rd(after,8)==0x4a63480482548d48ULL&&rd(after+8,6)==0xe2ffca0148fcULL&&in.pc>=c->base+12){
   const B *bound=raw(c,in.pc-12);
   if(bound&&rd(bound,2)==0x3d48&&rd(bound+6,2)==0x870f){
    U count=rd(bound+2,4)+1,at=in.next+in.a.disp;
    if(count<=1048576&&at>=c->base&&at<=c->end&&count<=(c->end-at)/4){
     for(U row=0;row<count;row++){const B *entry=raw(c,at+row*4);if(!entry)break;
      U target=at+row*4+4+sext(rd(entry,4),4);const B *head=raw(c,target);
      if(head&&target+4<=c->end&&rd(head,4)==0xfa1e0ff3)queue(c,target);
     }
    }
   }
  }
  Arg refs[3]={in.d,in.a,in.b};for(int ri=0;ri<3;ri++){Arg a=refs[ri];U target=a.type==3?a.imm:a.type==2&&a.base==16?in.next+a.disp:0;if(code(c,target)&&target+4<=c->end){const B *p=raw(c,target);if(p&&((catchref&&a.type==2&&a.base==16)||rd(p,4)==0xfa1e0ff3||rd(p,4)==0xe5894855))queue(c,target);}}
  if((in.op==CALL||in.op==JMP||in.op==JCC)&&in.a.type==3)queue(c,in.a.imm);
  if(in.op==CALL||in.op==JCC||in.op==SYSCALL)queue(c,in.next);
  if(in.op==CALL||in.op==JMP||in.op==JCC||in.op==RET||in.op==SYSCALL||in.op==TRAP||in.op==BAD)break;
  pc=in.next;
 }}
 c->blocks=(U*)c->s->alloc(c->ntodo*8);c->blockid=(D*)c->s->alloc((c->end-c->base)*4);zero(c->blockid,(c->end-c->base)*4);
 for(U i=0;i<c->end-c->base;i++)if(c->heads[i]&&c->insid[i]){c->blocks[c->nblocks]=c->base+i;c->blockid[i]=(D)++c->nblocks;}
}

/* Stack-based Wasm instruction writing. Locals: ctx0, a1, b2, result3,
 * scratch4, address5. General values retain Sovren's 64-bit word semantics. */
static void op(Buf *b,int code){byte(b,code);}
static void lget(Buf *b,int n){op(b,0x20);leb(b,n);}
static void lset(Buf *b,int n){op(b,0x21);leb(b,n);}
static void icon(Buf *b,I v){op(b,0x41);sleb(b,v);}
static void qcon(Buf *b,U v){op(b,0x42);sleb(b,(I)v);}
static void call(Buf *b,int n){op(b,0x10);leb(b,n+b->s->bias);}
static void callraw(Buf *b,int n){op(b,0x10);leb(b,n);}
static void rawmem(Buf *b,int code,int align,U offset){op(b,code);leb(b,align);leb(b,offset);}
static void atommem(Buf *b,int code,int align,U offset){op(b,0xfe);leb(b,code);leb(b,align);leb(b,offset);}
static void mem(Buf *b,int code,int align,U offset){
 int ac=code==0x28?0x10:code==0x29?0x11:code==0x31?0x14:code==0x33?0x15:code==0x35?0x16:code==0x36?0x17:code==0x37?0x18:code==0x3c?0x1b:code==0x3d?0x1c:code==0x3e?0x1d:-1;
 if(b->s->variant!=3||!b->execution||ac<0){rawmem(b,code,align,offset);return;}
 int store=code>=0x36,word32=code==0x28||code==0x36;
 if(store){if(word32)op(b,0xad);lset(b,4);}lset(b,5);
 lget(b,5);icon(b,(1<<align)-1);op(b,0x71);op(b,0x45);op(b,0x04);byte(b,store?0x40:word32?0x7f:0x7e);
 lget(b,5);if(store){lget(b,4);if(word32)op(b,0xa7);}atommem(b,ac,align,offset);
 op(b,0x05);lget(b,5);if(store){lget(b,4);if(word32)op(b,0xa7);}rawmem(b,code,align,offset);op(b,0x0b);
}
static void ctx(Buf *b,U offset){lget(b,0);if(b->s->variant==4){op(b,0xad);if(offset){qcon(b,offset);op(b,0x7c);}}else if(offset){icon(b,offset);op(b,0x6a);}}
static void getr(Buf *b,int r){ctx(b,r*8);mem(b,0x29,3,0);}
static void putr(Buf *b,int r){lset(b,4);ctx(b,r*8);lget(b,4);mem(b,0x37,3,0);}
static U widthmask(int n){return n>=8?~0ULL:(1ULL<<(n*8))-1;}
static void trunc(Buf *b,int n){if(n<8){qcon(b,widthmask(n));op(b,0x83);}}
static void signextend(Buf *b,int n){if(n<8){qcon(b,64-n*8);op(b,0x86);qcon(b,64-n*8);op(b,0x87);}}
static void effective(Buf *b,Arg a,Ins *in){
 /* Virtual TLS bases belong to each execution context, ahead of XMM slots.
    Segment-relative offsets are absolute rather than RIP relative. */
 if(in->segment==0x65||in->segment==0x64){ctx(b,in->segment==0x65?160:168);mem(b,0x29,3,0);if(a.base>=0&&a.base!=16){getr(b,a.base);op(b,0x7c);}}
 else if(a.base==16)qcon(b,in->next);else if(a.base>=0)getr(b,a.base);else qcon(b,0);
 if(a.index>=0){getr(b,a.index);qcon(b,a.scale);op(b,0x7e);op(b,0x7c);}if(a.disp){qcon(b,a.disp);op(b,0x7c);}
}
/* Only guest addresses pass through this helper. The virtual register file,
 * dispatch table and protection map are inaccessible to guest memory ops. */
static void memoryaddress(Buf *b,int size,int permission){
 qcon(b,size);icon(b,permission);call(b,7);if(b->s->variant!=4)op(b,0xa7);
}
static void checkedaddress(Buf *b,Arg a,Ins *in,int half,int permission){
 effective(b,a,in);if(half){qcon(b,half*8);op(b,0x7c);}
 memoryaddress(b,a.size<8?a.size:8,permission);
}
static void get(Buf *b,Arg a,Ins *in,int half){
 if(a.type==3){qcon(b,a.imm);trunc(b,a.size);return;}
 if(a.type==4){ctx(b,256+a.reg*16+half*8);mem(b,0x29,3,0);return;}
 if(a.type==1){getr(b,a.reg);if(a.shift){qcon(b,a.shift);op(b,0x88);}trunc(b,a.size);return;}
 checkedaddress(b,a,in,half,1);int n=a.size;mem(b,n==1?0x31:n==2?0x33:n==4?0x35:0x29,n==1?0:n==2?1:n==4?2:3,0);
}
static void put(Buf *b,Arg a,Ins *in,int half){
 lset(b,4);
 if(a.type==4){ctx(b,256+a.reg*16+half*8);lget(b,4);mem(b,0x37,3,0);return;}
 if(a.type==1){ctx(b,a.reg*8);if(a.size<4){getr(b,a.reg);qcon(b,~(widthmask(a.size)<<a.shift));op(b,0x83);}lget(b,4);trunc(b,a.size);if(a.shift){qcon(b,a.shift);op(b,0x86);}if(a.size<4)op(b,0x84);mem(b,0x37,3,0);return;}
 checkedaddress(b,a,in,half,2);lget(b,4);mem(b,a.size==1?0x3c:a.size==2?0x3d:a.size==4?0x3e:0x37,a.size==1?0:a.size==2?1:a.size==4?2:3,0);
}
static void bitflag(Buf *b,int bit){ctx(b,128);mem(b,0x28,2,0);icon(b,bit);op(b,0x71);icon(b,0);op(b,0x47);}
static void condition(Buf *b,int n){
 switch(n){case 0:bitflag(b,2048);break;case 1:bitflag(b,2048);op(b,0x45);break;case 2:bitflag(b,1);break;case 3:bitflag(b,1);op(b,0x45);break;
 case 4:bitflag(b,64);break;case 5:bitflag(b,64);op(b,0x45);break;case 6:bitflag(b,1);bitflag(b,64);op(b,0x72);break;case 7:bitflag(b,1);bitflag(b,64);op(b,0x72);op(b,0x45);break;
 case 8:bitflag(b,128);break;case 9:bitflag(b,128);op(b,0x45);break;case 10:bitflag(b,4);break;case 11:bitflag(b,4);op(b,0x45);break;
 case 12:case 13:case 14:case 15:bitflag(b,128);bitflag(b,2048);op(b,0x73);if(n==14||n==15){bitflag(b,64);op(b,0x72);}if(n==13||n==15)op(b,0x45);break;
 case 16:getr(b,1);op(b,0x50);break;
 case 17:case 18:case 19:getr(b,1);op(b,0x50);op(b,0x45);if(n!=17){bitflag(b,64);if(n==19)op(b,0x45);op(b,0x71);}break;}
}
static void flags(Buf *b,int size,int kind,int keep){lget(b,0);lget(b,1);lget(b,2);lget(b,3);icon(b,size*8);icon(b,kind);icon(b,keep);call(b,2);}
static void push(Buf *b){lset(b,3);getr(b,4);qcon(b,8);op(b,0x7d);putr(b,4);getr(b,4);memoryaddress(b,8,2);lget(b,3);mem(b,0x37,3,0);}
static void popvalue(Buf *b){getr(b,4);memoryaddress(b,8,1);mem(b,0x29,3,0);lset(b,1);getr(b,4);qcon(b,8);op(b,0x7c);putr(b,4);lget(b,1);}
static void next(Buf *b,U pc){icon(b,pc);op(b,0x0f);}
static void dynnext(Buf *b){op(b,0xa7);op(b,0x0f);}
static void saveflags(Buf *b){lset(b,5);ctx(b,128);lget(b,5);mem(b,0x36,2,0);}
static void getflags(Buf *b){ctx(b,128);mem(b,0x28,2,0);}
static void carry(Buf *b){getflags(b);icon(b,1);op(b,0x71);op(b,0xad);}
static void getlane(Buf *b,Arg a,Ins *in,int size,int lane){get(b,a,in,lane*size/8);if(lane*size%8){qcon(b,(lane*size%8)*8);op(b,0x88);}trunc(b,size);}
static void vectoraddr(Buf *b,Arg a,Ins *in,int permission){if(a.type==4)ctx(b,256+a.reg*16);else{effective(b,a,in);memoryaddress(b,16,permission);}}
static void vectorload(Buf *b,Arg a,Ins *in){vectoraddr(b,a,in,1);op(b,0xfd);leb(b,0);leb(b,4);leb(b,0);}
static void vectorstore(Buf *b){op(b,0xfd);leb(b,11);leb(b,4);leb(b,0);}
static int simd(Ins *in,Buf *b){
 int k=in->op;if(k==VMOV&&in->extra==16){vectoraddr(b,in->d,in,2);vectorload(b,in->a,in);vectorstore(b);return 1;}
 if(k==VXOR||k==VAND||k==VOR||k==VANDN||k==VCMPEQ||k==VCMPGT){
  vectoraddr(b,in->d,in,2);vectorload(b,k==VANDN?in->a:in->d,in);vectorload(b,k==VANDN?in->d:in->a,in);
  int id=k==VXOR?81:k==VAND?78:k==VOR?80:k==VANDN?79:(k==VCMPEQ?35:39)+(in->size==2?10:in->size==4?20:0);
  op(b,0xfd);leb(b,id);vectorstore(b);return 1;
 }
 if(k==VMASK){vectorload(b,in->a,in);op(b,0xfd);leb(b,100);op(b,0xad);put(b,in->d,in,0);return 1;}
 if(k==VUNPACK||k==VSHUFFLE&&in->extra==2){
  vectoraddr(b,in->d,in,2);vectorload(b,k==VUNPACK?in->d:in->a,in);vectorload(b,in->a,in);op(b,0xfd);leb(b,13);
  for(int i=0;i<16;i++){int idx;if(k==VUNPACK){int lane=i/in->size;idx=(lane%2?16:0)+lane/2*in->size+i%in->size;}else idx=i>=8?i:((in->cond>>((i/2)*2))&3)*2+i%2;byte(b,idx);}vectorstore(b);return 1;
 }
 return 0;
}
static int atomiclower(Ins *in,Buf *b){
 int k=in->op,z=in->d.size;if(in->d.type!=2)return 0;
 int align=z==8?3:z==4?2:z==2?1:0,delta=z==8?1:z==4?6:z==2?5:4;
 if(k==XCHG){checkedaddress(b,in->d,in,0,3);get(b,in->a,in,0);atommem(b,0x41+delta,align,0);put(b,in->a,in,0);return 1;}
 if(k==CMPXCHG){
  getr(b,0);trunc(b,z);lset(b,1);checkedaddress(b,in->d,in,0,3);lget(b,1);get(b,in->a,in,0);atommem(b,0x48+delta,align,0);lset(b,2);
  lget(b,1);lget(b,2);op(b,0x7d);trunc(b,z);lset(b,3);flags(b,z,2,0);
  lget(b,1);lget(b,2);op(b,0x52);op(b,0x04);byte(b,0x40);lget(b,2);putr(b,0);op(b,0x0b);return 1;
 }
 if(k==XADD||in->locked&&(k==ADD||k==SUB||k==AND||k==OR||k==XOR)){
  get(b,in->a,in,0);lset(b,2);checkedaddress(b,in->d,in,0,3);lget(b,2);int base=k==SUB?0x25:k==AND?0x2c:k==OR?0x33:k==XOR?0x3a:0x1e;
  atommem(b,base+delta,align,0);lset(b,1);lget(b,1);lget(b,2);op(b,k==SUB?0x7d:k==AND?0x83:k==OR?0x84:k==XOR?0x85:0x7c);trunc(b,z);lset(b,3);flags(b,z,k==SUB?2:k==AND||k==OR||k==XOR?0:1,0);
  if(k==XADD){lget(b,1);put(b,in->a,in,0);}return 1;
 }
 return 0;
}
static void lower(Compiler *c,Ins *in,Buf *b){
 int k=in->op,z=in->d.size;U n=in->next;
 if(b->s->variant==2&&simd(in,b))return;
 if(b->s->variant==3&&atomiclower(in,b))return;
 switch(k){
 case NOP:break;
 case CLD:case STD:ctx(b,132);icon(b,k==STD);mem(b,0x36,2,0);break;
 case MOV:case MOVSX:get(b,in->a,in,0);if(k==MOVSX)signextend(b,in->a.size);put(b,in->d,in,0);break;
 case LEA:effective(b,in->a,in);put(b,in->d,in,0);break;
 case PUSH:get(b,in->a,in,0);push(b);break;
 case POP:popvalue(b);put(b,in->d,in,0);break;
 case PUSHF:getflags(b);op(b,0xad);push(b);break;
 case POPF:popvalue(b);op(b,0xa7);saveflags(b);break;
 case LEAVE:getr(b,5);putr(b,4);popvalue(b);putr(b,5);break;
 case RET:popvalue(b);lset(b,1);if(in->extra){getr(b,4);qcon(b,in->extra);op(b,0x7c);putr(b,4);}lget(b,1);dynnext(b);break;
 case CALL:get(b,in->a,in,0);lset(b,1);qcon(b,n);push(b);lget(b,1);dynnext(b);break;
 case JMP:get(b,in->a,in,0);dynnext(b);break;
 case JCC:if(in->cond>=17){getr(b,1);qcon(b,1);op(b,0x7d);putr(b,1);}condition(b,in->cond);op(b,0x04);byte(b,0x40);next(b,in->a.imm);op(b,0x0b);next(b,n);break;
 case SETCC:condition(b,in->cond);op(b,0xad);put(b,in->d,in,0);break;
 case CMOV:condition(b,in->cond);op(b,0x04);byte(b,0x40);get(b,in->a,in,0);put(b,in->d,in,0);op(b,0x0b);break;
 case ADD:case SUB:case CMP:case OR:case AND:case XOR:case TEST:case ADC:case SBB:case INC:case DEC:case NEG:{
  int plus=k==ADD||k==ADC||k==INC,minus=k==SUB||k==SBB||k==CMP||k==DEC||k==NEG;
  if(k==NEG)qcon(b,0);else get(b,in->d,in,0);lset(b,1);
  if(k==INC||k==DEC)qcon(b,1);else get(b,k==NEG?in->d:in->a,in,0);
  if(k==ADC||k==SBB){carry(b);op(b,0x7c);}lset(b,2);
  lget(b,1);lget(b,2);op(b,plus?0x7c:minus?0x7d:k==OR?0x84:k==XOR?0x85:0x83);trunc(b,z);lset(b,3);
  flags(b,z,plus?1:minus?2:0,k==INC||k==DEC);
  if(k!=CMP&&k!=TEST){lget(b,3);put(b,in->d,in,0);}break;
 }
 case NOT:get(b,in->d,in,0);qcon(b,~0ULL);op(b,0x85);put(b,in->d,in,0);break;
 case SHL:case SHR:case SAR:{
  get(b,in->d,in,0);lset(b,1);get(b,in->a,in,0);qcon(b,z==8?63:31);op(b,0x83);lset(b,2);
  lget(b,2);op(b,0x50);op(b,0x45);op(b,0x04);byte(b,0x40);
  lget(b,1);if(k==SAR)signextend(b,z);lget(b,2);op(b,k==SHL?0x86:k==SHR?0x88:0x87);trunc(b,z);lset(b,3);
  lget(b,0);lget(b,1);lget(b,3);lget(b,2);icon(b,z*8);icon(b,k==SHL);call(b,3);lget(b,3);put(b,in->d,in,0);op(b,0x0b);break;
 }
 case ROL:case ROR:get(b,in->d,in,0);get(b,in->a,in,0);op(b,k==ROL?0x89:0x8a);put(b,in->d,in,0);break;
 case CQO:getr(b,0);if(in->size==8){qcon(b,63);op(b,0x87);}else{trunc(b,4);signextend(b,4);qcon(b,31);op(b,0x87);trunc(b,4);}putr(b,2);break;
 case CDQE:getr(b,0);if(in->size==8){trunc(b,4);signextend(b,4);}else{trunc(b,2);signextend(b,2);trunc(b,4);}putr(b,0);break;
 case DIV:case IDIV:{
  if(k==DIV&&z==8){lget(b,0);get(b,in->d,in,0);call(b,5);break;}
  getr(b,0);trunc(b,z);if(k==IDIV)signextend(b,z);lset(b,1);
  get(b,in->d,in,0);if(k==IDIV)signextend(b,z);lset(b,2);
  lget(b,1);lget(b,2);op(b,k==IDIV?0x7f:0x80);trunc(b,z);putr(b,0);
  lget(b,1);lget(b,2);op(b,k==IDIV?0x81:0x82);trunc(b,z);putr(b,2);break;
 }
 case IMUL:case MUL:{
  if(k==MUL||!in->extra){lget(b,0);get(b,in->d,in,0);icon(b,k==IMUL);call(b,6);break;}
  get(b,in->extra==2?in->d:in->a,in,0);signextend(b,z);lset(b,1);
  get(b,in->extra==2?in->a:in->b,in,0);signextend(b,z);lset(b,2);
  lget(b,1);lget(b,2);op(b,0x7e);trunc(b,z);lset(b,3);
  lget(b,0);lget(b,1);lget(b,2);lget(b,3);signextend(b,z);call(b,4);lget(b,3);put(b,in->d,in,0);break;
 }
 case XCHG:get(b,in->d,in,0);lset(b,1);get(b,in->a,in,0);lset(b,2);lget(b,2);put(b,in->d,in,0);lget(b,1);put(b,in->a,in,0);break;
 case BT:case BTS:case BTR:case BTC:{
  get(b,in->d,in,0);lset(b,1);qcon(b,1);get(b,in->a,in,0);qcon(b,z*8-1);op(b,0x83);op(b,0x86);lset(b,2);
  getflags(b);icon(b,-2);op(b,0x71);lget(b,1);lget(b,2);op(b,0x83);qcon(b,0);op(b,0x52);op(b,0x72);saveflags(b);
  if(k!=BT){lget(b,1);lget(b,2);if(k==BTR){qcon(b,~0ULL);op(b,0x85);}op(b,k==BTS?0x84:k==BTC?0x85:0x83);put(b,in->d,in,0);}break;
 }
 case XADD:get(b,in->d,in,0);lset(b,1);get(b,in->a,in,0);lset(b,2);lget(b,1);lget(b,2);op(b,0x7c);trunc(b,z);lset(b,3);lget(b,3);put(b,in->d,in,0);lget(b,1);put(b,in->a,in,0);flags(b,z,1,0);break;
 case CMPXCHG:getr(b,0);trunc(b,z);lset(b,1);get(b,in->d,in,0);lset(b,2);lget(b,1);lget(b,2);op(b,0x7d);trunc(b,z);lset(b,3);flags(b,z,2,0);
  lget(b,1);lget(b,2);op(b,0x51);op(b,0x04);byte(b,0x40);get(b,in->a,in,0);put(b,in->d,in,0);op(b,0x05);lget(b,2);putr(b,0);op(b,0x0b);break;
 case REPMOV:case REPSTOS:{
  int sz=in->size;op(b,0x02);byte(b,0x40);op(b,0x03);byte(b,0x40);
  if(in->extra){getr(b,1);op(b,0x50);op(b,0x0d);leb(b,1);}
  getr(b,7);memoryaddress(b,sz,2);
  if(k==REPSTOS)getr(b,0);else{getr(b,6);memoryaddress(b,sz,1);mem(b,sz==1?0x31:sz==4?0x35:0x29,sz==1?0:sz==4?2:3,0);}
  mem(b,sz==1?0x3c:sz==4?0x3e:0x37,sz==1?0:sz==4?2:3,0);
  qcon(b,-sz);qcon(b,sz);ctx(b,132);mem(b,0x28,2,0);op(b,0x1b);lset(b,1);
  getr(b,7);lget(b,1);op(b,0x7c);putr(b,7);if(k==REPMOV){getr(b,6);lget(b,1);op(b,0x7c);putr(b,6);}
  if(in->extra){getr(b,1);qcon(b,1);op(b,0x7d);putr(b,1);op(b,0x0c);leb(b,0);}op(b,0x0b);op(b,0x0b);break;
 }
 case SYSCALL:ctx(b,136);icon(b,n);mem(b,0x36,2,0);lget(b,0);getr(b,0);getr(b,7);getr(b,6);getr(b,2);getr(b,10);getr(b,8);getr(b,9);call(b,0);putr(b,0);qcon(b,n);putr(b,1);getflags(b);op(b,0xad);putr(b,11);next(b,n);break;
 case CPUID:qcon(b,(1ULL<<25)|(1ULL<<26));qcon(b,0);getr(b,0);qcon(b,1);op(b,0x51);op(b,0x1b);putr(b,2);qcon(b,0);putr(b,0);qcon(b,0);putr(b,1);qcon(b,0);putr(b,3);break;
 case TRAP:op(b,0);break;
 case VMOV:get(b,in->a,in,0);lset(b,1);if(in->extra==16){get(b,in->a,in,1);lset(b,2);}lget(b,1);put(b,in->d,in,0);if(in->extra==16){lget(b,2);put(b,in->d,in,1);}else if(in->d.type==4&&(in->extra==4||in->extra==8)&&in->extra!=0){qcon(b,0);put(b,in->d,in,1);}break;
 case VXOR:case VAND:case VOR:case VANDN:
  for(int h=0;h<2;h++){get(b,in->d,in,h);if(k==VANDN){qcon(b,~0ULL);op(b,0x85);}get(b,in->a,in,h);op(b,k==VXOR?0x85:k==VOR?0x84:0x83);put(b,in->d,in,h);}break;
 case VCMPEQ:case VCMPGT:{
  int sz=in->size;
  for(int h=0;h<2;h++){qcon(b,0);lset(b,3);for(int j=0;j<8/sz;j++){lget(b,3);getlane(b,in->d,in,sz,h*8/sz+j);if(k==VCMPGT)signextend(b,sz);getlane(b,in->a,in,sz,h*8/sz+j);if(k==VCMPGT)signextend(b,sz);op(b,k==VCMPEQ?0x51:0x55);op(b,0xad);qcon(b,widthmask(sz));op(b,0x7e);qcon(b,j*sz*8);op(b,0x86);op(b,0x84);lset(b,3);}lget(b,3);put(b,in->d,in,h);}break;
 }
 case VMASK:qcon(b,0);lset(b,3);for(int j=0;j<16;j++){lget(b,3);get(b,in->a,in,j/8);qcon(b,(j%8)*8+7);op(b,0x88);qcon(b,1);op(b,0x83);qcon(b,j);op(b,0x86);op(b,0x84);lset(b,3);}lget(b,3);put(b,in->d,in,0);break;
 case VUNPACK:{
  int sz=in->size;get(b,in->d,in,0);lset(b,1);get(b,in->a,in,0);lset(b,2);
  for(int h=0;h<2;h++){qcon(b,0);for(int j=0;j<8/sz;j++){int lane=h*8/sz+j;lget(b,lane%2?2:1);qcon(b,lane/2*sz*8);op(b,0x88);trunc(b,sz);qcon(b,j*sz*8);op(b,0x86);op(b,0x84);}put(b,in->d,in,h);}break;
 }
 case VSHUFFLE:{
  get(b,in->a,in,0);lset(b,1);get(b,in->a,in,1);lset(b,2);
  if(in->extra==2||in->extra==3){
   int half=in->extra==3;qcon(b,0);
   for(int j=0;j<4;j++){lget(b,half?2:1);qcon(b,((in->cond>>(j*2))&3)*16);op(b,0x88);qcon(b,65535);op(b,0x83);qcon(b,j*16);op(b,0x86);op(b,0x84);}
   put(b,in->d,in,half);lget(b,half?1:2);put(b,in->d,in,1-half);
  }else if(in->extra==4){
   for(int half=0;half<2;half++){qcon(b,0);for(int j=0;j<2;j++){int lane=(in->cond>>((half*2+j)*2))&3;lget(b,lane<2?1:2);qcon(b,(lane&1)*32);op(b,0x88);qcon(b,0xffffffffULL);op(b,0x83);qcon(b,j*32);op(b,0x86);op(b,0x84);}put(b,in->d,in,half);}
  }else{c->s->error_pc=in->pc;c->s->error_op=k;op(b,0);}
  break;
 }
 case FCVTWIDTH:
  get(b,in->a,in,0);
  if(in->extra==4){op(b,0xbf);op(b,0xb6);op(b,0xbc);op(b,0xad);}
  else{op(b,0xa7);op(b,0xbe);op(b,0xbb);op(b,0xbd);}
  put(b,in->d,in,0);break;
 case FADD:case FSUB:case FMUL:case FDIV:case FSQRT:
  if(in->extra!=8&&in->extra!=4){c->s->error_pc=in->pc;c->s->error_op=k;op(b,0);break;}
  if(in->extra==4){
   if(k!=FSQRT){get(b,in->d,in,0);op(b,0xa7);op(b,0xbe);}
   get(b,in->a,in,0);op(b,0xa7);op(b,0xbe);op(b,k==FADD?0x92:k==FSUB?0x93:k==FMUL?0x94:k==FDIV?0x95:0x91);
   op(b,0xbc);op(b,0xad);put(b,in->d,in,0);break;
  }
  if(k!=FSQRT){get(b,in->d,in,0);op(b,0xbf);}get(b,in->a,in,0);op(b,0xbf);op(b,k==FADD?0xa0:k==FSUB?0xa1:k==FMUL?0xa2:k==FDIV?0xa3:0x9f);op(b,0xbd);put(b,in->d,in,0);break;
 case FCVTI:get(b,in->a,in,0);signextend(b,in->a.size);op(b,0xb9);op(b,0xbd);put(b,in->d,in,0);break;
 case FCVTINT:{
  get(b,in->a,in,0);lset(b,1);qcon(b,1ULL<<(z*8-1));lget(b,1);op(b,0xbf);op(b,0xfc);leb(b,6);
  lget(b,1);op(b,0xbf);lget(b,1);op(b,0xbf);op(b,0x61);op(b,0x45);
  lget(b,1);op(b,0xbf);op(b,0x44);U bound=z==8?0x43e0000000000000ULL:0x41e0000000000000ULL;for(int j=0;j<8;j++)byte(b,bound>>(j*8));op(b,0x66);op(b,0x72);
  lget(b,1);op(b,0xbf);op(b,0x44);bound|=1ULL<<63;for(int j=0;j<8;j++)byte(b,bound>>(j*8));op(b,0x63);op(b,0x72);op(b,0x1b);put(b,in->d,in,0);break;
 }
 case FCMP:{
  get(b,in->d,in,0);lset(b,1);get(b,in->a,in,0);lset(b,2);
  lget(b,1);op(b,0xbf);lget(b,1);op(b,0xbf);op(b,0x61);op(b,0x45);lget(b,2);op(b,0xbf);lget(b,2);op(b,0xbf);op(b,0x61);op(b,0x45);op(b,0x72);lset(b,5);
  lget(b,5);lget(b,1);op(b,0xbf);lget(b,2);op(b,0xbf);op(b,0x63);op(b,0x72);lget(b,5);icon(b,2);op(b,0x74);op(b,0x72);
  lget(b,5);lget(b,1);op(b,0xbf);lget(b,2);op(b,0xbf);op(b,0x61);op(b,0x72);icon(b,6);op(b,0x74);op(b,0x72);saveflags(b);break;
 }
 case BSWAP:get(b,in->d,in,0);lset(b,1);qcon(b,0);for(int j=0;j<z;j++){lget(b,1);qcon(b,j*8);op(b,0x88);qcon(b,255);op(b,0x83);qcon(b,(z-1-j)*8);op(b,0x86);op(b,0x84);}put(b,in->d,in,0);break;
 case BSF:case BSR:case POPCNT:case BSLZ:case BSTZ:
  get(b,in->a,in,0);op(b,k==BSF||k==BSTZ?0x7a:k==POPCNT?0x7b:0x79);lset(b,1);
  if(k==BSR){qcon(b,63);lget(b,1);op(b,0x7d);}else {lget(b,1);if(k==BSLZ&&z<8){qcon(b,64-z*8);op(b,0x7d);}}put(b,in->d,in,0);break;
 default:c->s->error_pc=in->pc;c->s->error_op=k;op(b,0);break;
 }
}

/* The deterministic development build embeds only binary Wasm helper bodies,
 * types and our own native backend. No external compiler runs in a driver. */
#include "wasm_helpers.h"
static Buf buffer(State *s){Buf b={0};b.s=s;return b;}
static void section(Buf *module,int id,Buf *part){byte(module,id);leb(module,part->n);bytes(module,part->data,part->n);}
static void function(Buf *code,Buf *body){leb(code,body->n);bytes(code,body->data,body->n);}
static void data(Buf *d,U at,const void *p,U n){leb(d,0);if(d->s->variant==4)qcon(d,at);else icon(d,at);op(d,0x0b);leb(d,n);bytes(d,p,n);}
static void export(Buf *b,const char *name,int kind,U index){string(b,name);byte(b,kind);leb(b,index);}
static void constantfn(Buf *codes,U value){Buf b=buffer(codes->s);leb(&b,0);icon(&b,value);op(&b,0x0b);function(codes,&b);}
#include "wasm_text.h"
#include "wasm_component.h"
U sov_wasm_backend(State *s,U image,U length,U path){
 s->error_pc=s->error_op=0;
 Compiler c={0};c.s=s;c.image=(B*)image;c.length=length;
 if(length<64||rd(c.image,4)!=0x464c457f||c.image[4]!=2||rd(c.image+18,2)!=62){s->error_op=1;return 0;}
 U ph=rd(c.image+32,8),ps=rd(c.image+54,2),np=rd(c.image+56,2),loads=0;
 if(ps<56||ph>length||np>(length-ph)/ps){s->error_op=2;return 0;}
 // A flat PIE can place literals below page one. Native code adds a high
 // load bias, while linear-memory pointers would otherwise look like null
 // guard-page addresses to the maintained runtime. Rebase the virtual view
 // of such PIEs by one page; RIP displacements and relative calls stay exact.
 int low=0;for(U i=0;i<np;i++){B *h=c.image+ph+i*ps;if(rd(h,4)==1&&rd(h+16,8)<4096)low=1;}
 if(low&&rd(c.image+16,2)==3){
  B *view=(B*)s->alloc(length);copy(view,c.image,length);c.image=view;
  U entry=rd(view+24,8)+4096;for(int j=0;j<8;j++)view[24+j]=(B)(entry>>(j*8));
  for(U i=0;i<np;i++){B *h=view+ph+i*ps;if(rd(h,4)==1){U va=rd(h+16,8)+4096;for(int j=0;j<8;j++)h[16+j]=(B)(va>>(j*8));}}
 }
 c.base=~0ULL;c.entry=rd(c.image+24,8);
 for(U i=0;i<np;i++){B *h=c.image+ph+i*ps;if(rd(h,4)!=1)continue;U va=rd(h+16,8),off=rd(h+8,8),sz=rd(h+32,8),ms=rd(h+40,8);
  if(off>length||sz>length-off||ms<sz||va>0x1800000||ms>0x1800000-va||(rd(h+4,4)&3)==3){s->error_op=3;return 0;}loads++;
  if(rd(h+4,4)&1){if(va<c.base)c.base=va;if(va+sz>c.end)c.end=va+sz;}
 }
 if(!loads||c.base==~0ULL||c.end<=c.base||c.end-c.base>0x700000){s->error_op=4;return 0;}
 U span=c.end-c.base;
 c.ins=(Ins*)s->alloc((span+1)*sizeof(Ins));c.insid=(D*)s->alloc(span*4);c.heads=(B*)s->alloc(span);zero(c.insid,span*4);zero(c.heads,span);
 discover(&c);
 for(U i=1;i<=c.nins;i++)if(c.ins[i].op==BAD){s->error_pc=c.ins[i].pc;s->error_op=c.ins[i].extra;return 0;}
 int wasi=s->variant==1||s->variant==9;U helpers=wasi?WASM_WASI_HELPERS:7,first=wasi?WASM_WASI_IMPORTS+helpers:8;
 s->bias=wasi?WASM_WASI_IMPORTS:0;
 Buf m=buffer(s),t=buffer(s),imports=buffer(s),f=buffer(s),table=buffer(s),memory=buffer(s),exports=buffer(s),elements=buffer(s),codes=buffer(s),datas=buffer(s),globals=buffer(s);
 const B magic[8]={0,97,115,109,1,0,0,0};bytes(&m,magic,8);
 if(wasi){bytes(&t,wasm_wasi_types,sizeof(wasm_wasi_types));bytes(&imports,wasm_wasi_imports,sizeof(wasm_wasi_imports));}
 else{bytes(&t,wasm_types,sizeof(wasm_types));leb(&imports,s->variant==3?2:1);string(&imports,"sovren");string(&imports,"syscall");byte(&imports,0);leb(&imports,WASM_SYSCALL_TYPE);if(s->variant==3){string(&imports,"sovren");string(&imports,"memory");byte(&imports,2);byte(&imports,3);leb(&imports,1600);leb(&imports,65536);}}
 section(&m,1,&t);section(&m,2,&imports);
 leb(&f,helpers+c.nblocks+5+wasi*3);
 if(wasi)bytes(&f,wasm_wasi_helper_types,sizeof(wasm_wasi_helper_types));else bytes(&f,wasm_helper_types,sizeof(wasm_helper_types));
 for(U i=0;i<c.nblocks;i++)leb(&f,WASM_BLOCK_TYPE);leb(&f,WASM_RESUME_TYPE);for(int i=0;i<3;i++)leb(&f,WASM_CONSTANT_TYPE);if(wasi)leb(&f,WASM_START_TYPE);leb(&f,WASM_STEP_TYPE);if(wasi){leb(&f,WASM_START_TYPE);leb(&f,WASM_CONSTANT_TYPE);}section(&m,3,&f);
 leb(&table,1);byte(&table,0x70);byte(&table,0);leb(&table,c.nblocks+1);section(&m,4,&table);
 /* 16 GiB is a real memory64 limit accepted by the retained Node/Chrome
  * engines, rather than a 64 GiB declaration rejected before execution. */
 if(s->variant!=3){leb(&memory,1);byte(&memory,s->variant==4?5:1);leb(&memory,1600);leb(&memory,s->variant==4?262144:65536);section(&m,5,&memory);}
 if(wasi){bytes(&globals,wasm_wasi_globals,sizeof(wasm_wasi_globals));section(&m,6,&globals);}
 leb(&exports,6+wasi*2);export(&exports,"memory",2,0);export(&exports,"__resume",0,first+c.nblocks);export(&exports,"entry",0,first+c.nblocks+1);export(&exports,"context",0,first+c.nblocks+2);export(&exports,"stack",0,first+c.nblocks+3);if(wasi){export(&exports,"_start",0,first+c.nblocks+4);export(&exports,"__sovren_run",0,first+c.nblocks+7);}export(&exports,"__step",0,first+c.nblocks+4+wasi);section(&m,7,&exports);
 leb(&elements,1);leb(&elements,0);icon(&elements,0);op(&elements,0x0b);leb(&elements,c.nblocks+1);leb(&elements,wasi?WASM_WASI_IMPORTS+1:1);for(U i=0;i<c.nblocks;i++)leb(&elements,first+i);section(&m,9,&elements);
 leb(&codes,helpers+c.nblocks+5+wasi*3);if(wasi)bytes(&codes,wasm_wasi_helper_bodies,sizeof(wasm_wasi_helper_bodies));else if(s->variant==4)bytes(&codes,wasm_memory64_helper_bodies,sizeof(wasm_memory64_helper_bodies));else bytes(&codes,wasm_helper_bodies,sizeof(wasm_helper_bodies));
 for(U i=0;i<c.nblocks;i++){
  Buf b=buffer(s);b.execution=1;leb(&b,2);leb(&b,4);byte(&b,0x7e);leb(&b,1);byte(&b,0x7f);U pc=c.blocks[i];
  while(code(&c,pc)&&c.insid[pc-c.base]){Ins *in=c.ins+c.insid[pc-c.base];lower(&c,in,&b);pc=in->next;
   if(in->op==CALL||in->op==JMP||in->op==JCC||in->op==RET||in->op==SYSCALL||in->op==TRAP||in->op==BAD)break;
   if(code(&c,pc)&&c.heads[pc-c.base])break;
  }
  icon(&b,pc);op(&b,0x0b);function(&codes,&b);
 }
 if(s->error_op)return 0;
 Buf r=buffer(s);leb(&r,1);leb(&r,1);byte(&r,0x7f);op(&r,0x02);byte(&r,0x40);op(&r,0x03);byte(&r,0x40);
 lget(&r,1);op(&r,0x45);op(&r,0x0d);leb(&r,1);
 lget(&r,1);icon(&r,c.base);op(&r,0x49);lget(&r,1);icon(&r,c.end);op(&r,0x4f);op(&r,0x72);op(&r,0x04);byte(&r,0x40);op(&r,0);op(&r,0x0b);
 icon(&r,0x2000000);lget(&r,1);icon(&r,c.base);op(&r,0x6b);icon(&r,2);op(&r,0x74);op(&r,0x6a);if(s->variant==4)op(&r,0xad);mem(&r,0x28,2,0);lset(&r,2);
 lget(&r,0);lget(&r,2);op(&r,0x11);leb(&r,WASM_BLOCK_TYPE);leb(&r,0);lset(&r,1);op(&r,0x0c);leb(&r,0);op(&r,0x0b);op(&r,0x0b);lget(&r,0);if(s->variant==4)op(&r,0xad);mem(&r,0x29,3,0);op(&r,0x0b);function(&codes,&r);
 constantfn(&codes,c.entry);constantfn(&codes,0x4000000);constantfn(&codes,0x6000000);
 Buf componentstart=buffer(s);
 if(wasi){
  Buf start=buffer(s);leb(&start,1);leb(&start,2);byte(&start,0x7f);
  icon(&start,0x4000200);icon(&start,0x4000204);callraw(&start,WASM_WASI_ARGS_SIZES);op(&start,0x04);byte(&start,0x40);icon(&start,1);callraw(&start,WASM_WASI_EXIT);op(&start,0);op(&start,0x0b);
  icon(&start,0x6010000);icon(&start,0x6020000);callraw(&start,WASM_WASI_ARGS_GET);op(&start,0x04);byte(&start,0x40);icon(&start,1);callraw(&start,WASM_WASI_EXIT);op(&start,0);op(&start,0x0b);
  icon(&start,0x4000200);mem(&start,0x28,2,0);lset(&start,0);
  icon(&start,0x6000000);lget(&start,0);op(&start,0xad);mem(&start,0x37,3,0);
  icon(&start,0);lset(&start,1);op(&start,0x02);byte(&start,0x40);op(&start,0x03);byte(&start,0x40);
  lget(&start,1);lget(&start,0);op(&start,0x4f);op(&start,0x0d);leb(&start,1);
  icon(&start,0x6000008);lget(&start,1);icon(&start,3);op(&start,0x74);op(&start,0x6a);
  icon(&start,0x6010000);lget(&start,1);icon(&start,2);op(&start,0x74);op(&start,0x6a);mem(&start,0x28,2,0);op(&start,0xad);mem(&start,0x37,3,0);
  lget(&start,1);icon(&start,1);op(&start,0x6a);lset(&start,1);op(&start,0x0c);leb(&start,0);op(&start,0x0b);op(&start,0x0b);
  icon(&start,0x6000008);lget(&start,0);icon(&start,3);op(&start,0x74);op(&start,0x6a);qcon(&start,0);mem(&start,0x37,3,0);
  // Native frames seed their canary from AT_RANDOM. Supply real WASI entropy
  // in the initial auxiliary vector rather than leaving the seed path to trap.
  icon(&start,0x6000300);icon(&start,16);callraw(&start,WASM_WASI_RANDOM);
  op(&start,0x04);byte(&start,0x40);op(&start,0);op(&start,0x0b);
  icon(&start,0x6000010);lget(&start,0);icon(&start,3);op(&start,0x74);op(&start,0x6a);qcon(&start,0);mem(&start,0x37,3,0);
  icon(&start,0x6000018);lget(&start,0);icon(&start,3);op(&start,0x74);op(&start,0x6a);lset(&start,1);
  lget(&start,1);qcon(&start,25);mem(&start,0x37,3,0);
  lget(&start,1);qcon(&start,0x6000300);mem(&start,0x37,3,8);
  lget(&start,1);qcon(&start,0);mem(&start,0x37,3,16);
  lget(&start,1);qcon(&start,0);mem(&start,0x37,3,24);
  icon(&start,0x4000020);qcon(&start,0x6000000);mem(&start,0x37,3,0);
  icon(&start,0x4000088);icon(&start,c.entry);mem(&start,0x36,2,0);icon(&start,0x4000090);icon(&start,1);mem(&start,0x36,2,0);
  callraw(&start,first+c.nblocks+6);
  bytes(&componentstart,start.data,start.n);
  icon(&start,0x4000094);mem(&start,0x28,2,0);callraw(&start,WASM_WASI_EXIT);op(&start,0x0b);function(&codes,&start);
 }
 Buf step=buffer(s);leb(&step,1);leb(&step,1);byte(&step,0x7f);
 op(&step,0x02);byte(&step,0x40);op(&step,0x03);byte(&step,0x40);
 lget(&step,1);op(&step,0x45);lget(&step,2);op(&step,0x45);op(&step,0x72);op(&step,0x0d);leb(&step,1);
 lget(&step,0);if(s->variant==4)op(&step,0xad);mem(&step,0x28,2,140);op(&step,0x0d);leb(&step,1);
 lget(&step,1);icon(&step,c.base);op(&step,0x49);lget(&step,1);icon(&step,c.end);op(&step,0x4f);op(&step,0x72);op(&step,0x04);byte(&step,0x40);op(&step,0);op(&step,0x0b);
 icon(&step,0x2000000);lget(&step,1);icon(&step,c.base);op(&step,0x6b);icon(&step,2);op(&step,0x74);op(&step,0x6a);if(s->variant==4)op(&step,0xad);mem(&step,0x28,2,0);lset(&step,3);
 lget(&step,0);lget(&step,3);op(&step,0x11);leb(&step,WASM_BLOCK_TYPE);leb(&step,0);lset(&step,1);
 lget(&step,2);icon(&step,1);op(&step,0x6b);lset(&step,2);op(&step,0x0c);leb(&step,0);op(&step,0x0b);op(&step,0x0b);lget(&step,1);op(&step,0x0b);function(&codes,&step);
 if(wasi){
  Buf sched=buffer(s);leb(&sched,1);leb(&sched,4);byte(&sched,0x7f);
  op(&sched,0x02);byte(&sched,0x40);op(&sched,0x03);byte(&sched,0x40);
  icon(&sched,0);lset(&sched,3);icon(&sched,0);lset(&sched,0);
  op(&sched,0x02);byte(&sched,0x40);op(&sched,0x03);byte(&sched,0x40);
  lget(&sched,0);op(&sched,0x23);leb(&sched,1);icon(&sched,1);op(&sched,0x6b);op(&sched,0x4f);op(&sched,0x0d);leb(&sched,1);
  icon(&sched,0x4000000);lget(&sched,0);icon(&sched,4096);op(&sched,0x6c);op(&sched,0x6a);lset(&sched,1);
  lget(&sched,1);mem(&sched,0x28,2,140);icon(&sched,2);op(&sched,0x47);op(&sched,0x04);byte(&sched,0x40);
  lget(&sched,3);icon(&sched,1);op(&sched,0x6a);lset(&sched,3);
  lget(&sched,1);mem(&sched,0x28,2,140);op(&sched,0x45);op(&sched,0x04);byte(&sched,0x40);
  lget(&sched,1);lget(&sched,1);mem(&sched,0x28,2,136);icon(&sched,10000);callraw(&sched,first+c.nblocks+5);lset(&sched,2);
  lget(&sched,1);lget(&sched,2);mem(&sched,0x36,2,136);
  lget(&sched,2);op(&sched,0x45);op(&sched,0x04);byte(&sched,0x40);lget(&sched,1);icon(&sched,2);mem(&sched,0x36,2,140);op(&sched,0x0b);
  op(&sched,0x0b);op(&sched,0x0b);
  lget(&sched,0);icon(&sched,1);op(&sched,0x6a);lset(&sched,0);op(&sched,0x0c);leb(&sched,0);op(&sched,0x0b);op(&sched,0x0b);
  lget(&sched,3);op(&sched,0x45);op(&sched,0x0d);leb(&sched,1);op(&sched,0x0c);leb(&sched,0);op(&sched,0x0b);op(&sched,0x0b);
  op(&sched,0x0b);function(&codes,&sched);
  icon(&componentstart,0x4000094);mem(&componentstart,0x28,2,0);op(&componentstart,0x0b);function(&codes,&componentstart);
 }
 section(&m,10,&codes);
 /* One byte per 4 KiB guest page (16 GiB virtual ceiling). Bits 0/1
  * are read/write and bit 3 records a live mapping, including PROT_NONE.
  * Only the initial 128 MiB needs a nonzero initializer. Runtime mappings
  * update the otherwise-zero table through trusted service implementations. */
 B *permissions=(B*)s->alloc(32768);zero(permissions,32768);
 for(U i=0x4400;i<0x8000;i++)permissions[i]=11;
 for(U i=0x5000;i<0x5400;i++)permissions[i]=0;
 for(U i=0;i<np;i++){B *h=c.image+ph+i*ps;if(rd(h,4)==1){
  U va=rd(h+16,8),ms=rd(h+40,8),fl=rd(h+4,4);
  for(U page=va/4096;page<(va+ms+4095)/4096;page++)permissions[page]=(B)(8|((fl&4)?1:0)|((fl&2)?2:0));
 }}
 leb(&datas,loads+2);for(U i=0;i<np;i++){B *h=c.image+ph+i*ps;if(rd(h,4)==1)data(&datas,rd(h+16,8),c.image+rd(h+8,8),rd(h+32,8));}
 data(&datas,0x2000000,c.blockid,span*4);data(&datas,0x5000000,permissions,32768);section(&m,11,&datas);
 if(s->variant==5)return wasm_write_text(s,&m,path);
 if(s->variant==9){Buf component=buffer(s);bytes(&component,wasm_component_prefix,sizeof(wasm_component_prefix));section(&component,1,&m);bytes(&component,wasm_component_suffix,sizeof(wasm_component_suffix));return s->write(path,(U)component.data,component.n);}
 return s->write(path,(U)m.data,m.n);
}
