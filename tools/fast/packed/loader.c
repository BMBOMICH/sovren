/* Complete ELF mapping from anonymous memory. No disk files or W+X pages. */
#include "LzmaDec.h"
#include "Bra.h"
typedef unsigned long long U;
extern const unsigned char packed_start[],packed_end[];
static long sys(long n,long a,long b,long c,long d,long e,long f){
 register long r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;
 long result;__asm__ volatile("syscall":"=a"(result):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");return result;
}
static void die(void){const char msg[]="sovren: invalid compiler envelope\n";sys(1,2,(long)msg,sizeof(msg)-1,0,0,0);sys(60,126,0,0,0,0,0);__builtin_unreachable();}
void *memcpy(void *to,const void *from,SizeT n){Byte*d=to;const Byte*s=from;for(SizeT i=0;i<n;i++)d[i]=s[i];return to;}
void *memset(void *to,int c,SizeT n){Byte*d=to;for(SizeT i=0;i<n;i++)d[i]=c;return to;}
static void *allocate(ISzAllocPtr unused,SizeT n){(void)unused;long p=sys(9,0,n,3,34,-1,0);if(p<0)die();return (void*)p;}
static void release(ISzAllocPtr unused,void*p){(void)unused;(void)p;}
static U rd(const Byte*p,int n){U v=0;for(int i=0;i<n;i++)v|=(U)p[i]<<(i*8);return v;}
static void wr(Byte*p,U v,int n){for(int i=0;i<n;i++)p[i]=v>>(i*8);}
__attribute__((noreturn)) void unpack_start(U *stack){
 const Byte *p=packed_start;
 U decoded=rd(p,4),length=rd(p+4,4);p+=8;
 if(decoded>16777216||length+1>(U)(packed_end-p)||length<5)die();
 Byte *raw=allocate(0,decoded);SizeT out=decoded,in=length;ELzmaStatus status;
 volatile ISzAlloc allocator;allocator.Alloc=allocate;allocator.Free=release;
 Byte properties[5]={*p++,0,0,128,0};
 if(LzmaDecode(raw,&out,p,&in,properties,5,LZMA_FINISH_END,&status,(ISzAllocPtr)&allocator)||out!=decoded||in!=length||status!=LZMA_STATUS_FINISHED_WITH_MARK)die();
 UInt32 state=0;z7_BranchConvSt_X86_Dec(raw,decoded,0,&state);
 U bytes=rd(raw,4);Byte*image=raw+4;
 if(bytes+4!=decoded||bytes<64)die();
 for(U pos=0;pos+7<=bytes;){
  if((image[pos]&240)==64&&(image[pos+1]==137||image[pos+1]==139||image[pos+1]==141)&&(image[pos+2]&199)==5){
   wr(image+pos+3,rd(image+pos+3,4)-pos-7,4);pos+=7;
  }else pos++;
 }
 if(rd(image,4)!=0x464c457f||image[4]!=2||image[5]!=1||rd(image+16,2)!=3||rd(image+18,2)!=62)die();
 U ph=rd(image+32,8),stride=rd(image+54,2),number=rd(image+56,2),span=0;
 if(stride!=56||ph>bytes||number>(bytes-ph)/stride)die();
 for(U i=0;i<number;i++){
  Byte*h=image+ph+i*stride;U type=rd(h,4),flags=rd(h+4,4);
  if(type!=1)continue;
  U off=rd(h+8,8),va=rd(h+16,8),fs=rd(h+32,8),ms=rd(h+40,8);
  if((flags&3)==3||off>bytes||fs>bytes-off||fs>ms||va>16777216||ms>16777216-va||((off^va)&4095))die();
  if(va+ms>span)span=va+ms;
 }
 span=(span+4095)&~4095ULL;if(!span)die();
 long mapped=sys(9,0,span,0,34,-1,0);if(mapped<0)die();Byte*base=(Byte*)mapped;
 for(U i=0;i<number;i++){
  Byte*h=image+ph+i*stride;if(rd(h,4)!=1)continue;
  U off=rd(h+8,8),va=rd(h+16,8),fs=rd(h+32,8),ms=rd(h+40,8),start=va&~4095ULL,size=((va+ms+4095)&~4095ULL)-start;
  if(sys(10,(long)(base+start),size,3,0,0,0))die();
  memcpy(base+va,image+off,fs);
 }
 // Reject permission aliases before enabling execution, including page tails.
 for(U pg=0;pg<span;pg+=4096){
  U flags=0;
  for(U i=0;i<number;i++){Byte*h=image+ph+i*stride;U va=rd(h+16,8),ms=rd(h+40,8);if(rd(h,4)==1&&pg<va+ms&&pg+4096>va)flags|=rd(h+4,4);}
  if((flags&3)==3)die();U prot=((flags&4)?1:0)|((flags&2)?2:0)|((flags&1)?4:0);
  if(sys(10,(long)(base+pg),4096,prot,0,0,0))die();
 }
 U entry=rd(image+24,8);if(entry>=span)die();
 U*aux=stack+stack[0]+2;while(*aux)aux++;aux++;
 for(;aux[0];aux+=2){if(aux[0]==3)aux[1]=(U)base+ph;if(aux[0]==4)aux[1]=stride;if(aux[0]==5)aux[1]=number;if(aux[0]==7)aux[1]=0;if(aux[0]==9)aux[1]=(U)base+entry;}
 sys(11,(long)raw,decoded,0,0,0,0);
 __asm__ volatile("mov %0,%%rsp;xor %%edx,%%edx;jmp *%1"::"r"(stack),"r"(base+entry):"rdx","memory");
 __builtin_unreachable();
}
