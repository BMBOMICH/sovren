/* First-party readable WAT serializer for modules produced by this backend. */
typedef struct {const B *p;U n,at;State *s;} WRead;
static U wu(WRead *r){U v=0;int shift=0;while(r->at<r->n&&shift<64){B b=r->p[r->at++];v|=(U)(b&127)<<shift;shift+=7;if(!(b&128))return v;}r->s->error_op=251;return 0;}
static I ws(WRead *r){U v=0;int shift=0;B b=0;do{if(r->at>=r->n||shift>=64){r->s->error_op=252;return 0;}b=r->p[r->at++];v|=(U)(b&127)<<shift;shift+=7;}while(b&128);if(shift<64&&(b&64))v|=~0ULL<<shift;return (I)v;}
static int wb(WRead *r){if(r->at>=r->n){r->s->error_op=253;return 0;}return r->p[r->at++];}
static void wt(Buf *b,const char *s){bytes(b,s,length((const B*)s));}
static void wd(Buf *b,U n){B digits[24];int i=0;do{digits[i++]=(B)('0'+n%10);n/=10;}while(n);while(i)byte(b,digits[--i]);}
static void wi(Buf *b,I n){if(n<0){byte(b,'-');wd(b,(U)(-(n+1))+1);}else wd(b,n);}
static void wh(Buf *b,U n,int width){const char *d="0123456789abcdef";for(int i=width-1;i>=0;i--)byte(b,d[(n>>(i*4))&15]);}
static void wq(Buf *b,const B *p,U n){byte(b,'"');for(U i=0;i<n;i++){B c=p[i];if(c>=32&&c<=126&&c!='"'&&c!='\\')byte(b,c);else{byte(b,'\\');wh(b,c,2);}}byte(b,'"');}
static void wn(Buf *b,WRead *r){U n=wu(r);if(n>r->n-r->at){r->s->error_op=254;return;}wq(b,r->p+r->at,n);r->at+=n;}
static const char *wtype(int n){return n==0x7f?"i32":n==0x7e?"i64":n==0x7d?"f32":n==0x7c?"f64":n==0x7b?"v128":n==0x70?"funcref":"externref";}
static void wf64(Buf *b,U bits){if(bits>>63)byte(b,'-');U exp=(bits>>52)&2047,mant=bits&0xfffffffffffffULL;if(exp==2047){if(mant){wt(b,"nan:0x");wh(b,mant,13);}else wt(b,"inf");return;}wt(b,exp?"0x1.":"0x0.");wh(b,mant,13);byte(b,'p');wi(b,exp?(I)exp-1023:-1022);}
static const char *numeric(int code){switch(code){
 case 0x45:return "i32.eqz";
 case 0x46:return "i32.eq";
 case 0x47:return "i32.ne";
 case 0x48:return "i32.lt_s";
 case 0x49:return "i32.lt_u";
 case 0x4a:return "i32.gt_s";
 case 0x4b:return "i32.gt_u";
 case 0x4c:return "i32.le_s";
 case 0x4d:return "i32.le_u";
 case 0x4e:return "i32.ge_s";
 case 0x4f:return "i32.ge_u";
 case 0x50:return "i64.eqz";
 case 0x51:return "i64.eq";
 case 0x52:return "i64.ne";
 case 0x53:return "i64.lt_s";
 case 0x54:return "i64.lt_u";
 case 0x55:return "i64.gt_s";
 case 0x56:return "i64.gt_u";
 case 0x57:return "i64.le_s";
 case 0x58:return "i64.le_u";
 case 0x59:return "i64.ge_s";
 case 0x5a:return "i64.ge_u";
 case 0x5b:return "f32.eq";
 case 0x5c:return "f32.ne";
 case 0x5d:return "f32.lt";
 case 0x5e:return "f32.gt";
 case 0x5f:return "f32.le";
 case 0x60:return "f32.ge";
 case 0x61:return "f64.eq";
 case 0x62:return "f64.ne";
 case 0x63:return "f64.lt";
 case 0x64:return "f64.gt";
 case 0x65:return "f64.le";
 case 0x66:return "f64.ge";
 case 0x67:return "i32.clz";
 case 0x68:return "i32.ctz";
 case 0x69:return "i32.popcnt";
 case 0x6a:return "i32.add";
 case 0x6b:return "i32.sub";
 case 0x6c:return "i32.mul";
 case 0x6d:return "i32.div_s";
 case 0x6e:return "i32.div_u";
 case 0x6f:return "i32.rem_s";
 case 0x70:return "i32.rem_u";
 case 0x71:return "i32.and";
 case 0x72:return "i32.or";
 case 0x73:return "i32.xor";
 case 0x74:return "i32.shl";
 case 0x75:return "i32.shr_s";
 case 0x76:return "i32.shr_u";
 case 0x77:return "i32.rotl";
 case 0x78:return "i32.rotr";
 case 0x79:return "i64.clz";
 case 0x7a:return "i64.ctz";
 case 0x7b:return "i64.popcnt";
 case 0x7c:return "i64.add";
 case 0x7d:return "i64.sub";
 case 0x7e:return "i64.mul";
 case 0x7f:return "i64.div_s";
 case 0x80:return "i64.div_u";
 case 0x81:return "i64.rem_s";
 case 0x82:return "i64.rem_u";
 case 0x83:return "i64.and";
 case 0x84:return "i64.or";
 case 0x85:return "i64.xor";
 case 0x86:return "i64.shl";
 case 0x87:return "i64.shr_s";
 case 0x88:return "i64.shr_u";
 case 0x89:return "i64.rotl";
 case 0x8a:return "i64.rotr";
 case 0x8b:return "f32.abs";
 case 0x8c:return "f32.neg";
 case 0x8d:return "f32.ceil";
 case 0x8e:return "f32.floor";
 case 0x8f:return "f32.trunc";
 case 0x90:return "f32.nearest";
 case 0x91:return "f32.sqrt";
 case 0x92:return "f32.add";
 case 0x93:return "f32.sub";
 case 0x94:return "f32.mul";
 case 0x95:return "f32.div";
 case 0x96:return "f32.min";
 case 0x97:return "f32.max";
 case 0x98:return "f32.copysign";
 case 0x99:return "f64.abs";
 case 0x9a:return "f64.neg";
 case 0x9b:return "f64.ceil";
 case 0x9c:return "f64.floor";
 case 0x9d:return "f64.trunc";
 case 0x9e:return "f64.nearest";
 case 0x9f:return "f64.sqrt";
 case 0xa0:return "f64.add";
 case 0xa1:return "f64.sub";
 case 0xa2:return "f64.mul";
 case 0xa3:return "f64.div";
 case 0xa4:return "f64.min";
 case 0xa5:return "f64.max";
 case 0xa6:return "f64.copysign";
 case 0xa7:return "i32.wrap_i64";
 case 0xa8:return "i32.trunc_f32_s";
 case 0xa9:return "i32.trunc_f32_u";
 case 0xaa:return "i32.trunc_f64_s";
 case 0xab:return "i32.trunc_f64_u";
 case 0xac:return "i64.extend_i32_s";
 case 0xad:return "i64.extend_i32_u";
 case 0xae:return "i64.trunc_f32_s";
 case 0xaf:return "i64.trunc_f32_u";
 case 0xb0:return "i64.trunc_f64_s";
 case 0xb1:return "i64.trunc_f64_u";
 case 0xb2:return "f32.convert_i32_s";
 case 0xb3:return "f32.convert_i32_u";
 case 0xb4:return "f32.convert_i64_s";
 case 0xb5:return "f32.convert_i64_u";
 case 0xb6:return "f32.demote_f64";
 case 0xb7:return "f64.convert_i32_s";
 case 0xb8:return "f64.convert_i32_u";
 case 0xb9:return "f64.convert_i64_s";
 case 0xba:return "f64.convert_i64_u";
 case 0xbb:return "f64.promote_f32";
 case 0xbc:return "i32.reinterpret_f32";
 case 0xbd:return "i64.reinterpret_f64";
 case 0xbe:return "f32.reinterpret_i32";
 case 0xbf:return "f64.reinterpret_i64";
 default:return 0;}}
static const char *memoryname(int code){switch(code){
 case 0x28:return "i32.load";
 case 0x29:return "i64.load";
 case 0x2a:return "f32.load";
 case 0x2b:return "f64.load";
 case 0x2c:return "i32.load8_s";
 case 0x2d:return "i32.load8_u";
 case 0x2e:return "i32.load16_s";
 case 0x2f:return "i32.load16_u";
 case 0x30:return "i64.load8_s";
 case 0x31:return "i64.load8_u";
 case 0x32:return "i64.load16_s";
 case 0x33:return "i64.load16_u";
 case 0x34:return "i64.load32_s";
 case 0x35:return "i64.load32_u";
 case 0x36:return "i32.store";
 case 0x37:return "i64.store";
 case 0x38:return "f32.store";
 case 0x39:return "f64.store";
 case 0x3a:return "i32.store8";
 case 0x3b:return "i32.store16";
 case 0x3c:return "i64.store8";
 case 0x3d:return "i64.store16";
 case 0x3e:return "i64.store32";
 default:return 0;}}
static void wexpr(Buf *b,WRead *r){int op=wb(r);wt(b,"(");wt(b,op==0x42?"i64.const ":"i32.const ");wi(b,ws(r));wt(b,")");if(wb(r)!=0x0b)r->s->error_op=255;}
static void winstructions(Buf *b,WRead *r){int depth=0;
 while(r->at<r->n&&!r->s->error_op){int code=wb(r);const char *name=numeric(code);wt(b,"  ");
  if(name)wt(b,name);
  else if(code==0)wt(b,"unreachable");else if(code==1)wt(b,"nop");
  else if(code==2||code==3||code==4){wt(b,code==2?"block":code==3?"loop":"if");I typ=ws(r);if(typ!=-64){wt(b," (result ");wt(b,wtype((int)typ&127));wt(b,")");}depth++;}
  else if(code==5)wt(b,"else");
  else if(code==11){if(!depth){wt(b,")\n");return;}depth--;wt(b,"end");}
  else if(code==12||code==13||code==16){wt(b,code==12?"br ":code==13?"br_if ":"call ");wd(b,wu(r));}
  else if(code==15)wt(b,"return");
  else if(code==17){U typ=wu(r),tab=wu(r);if(tab)r->s->error_op=17;wt(b,"call_indirect (type ");wd(b,typ);wt(b,")");}
  else if(code==26)wt(b,"drop");else if(code==27)wt(b,"select");
  else if(code>=32&&code<=36){wt(b,code==32?"local.get ":code==33?"local.set ":code==34?"local.tee ":code==35?"global.get ":"global.set ");wd(b,wu(r));}
  else if(memoryname(code)){wt(b,memoryname(code));U align=wu(r),off=wu(r);wt(b," offset=");wd(b,off);wt(b," align=");wd(b,1ULL<<align);}
  else if(code==0x3f||code==0x40){wt(b,code==0x3f?"memory.size":"memory.grow");if(wu(r))r->s->error_op=code;}
  else if(code==0x41||code==0x42){wt(b,code==0x41?"i32.const ":"i64.const ");wi(b,ws(r));}
  else if(code==0x44){if(r->n-r->at<8){r->s->error_op=code;return;}wt(b,"f64.const ");wf64(b,rd(r->p+r->at,8));r->at+=8;}
  else if(code==0xfc){U extra=wu(r);if(extra==6)wt(b,"i64.trunc_sat_f64_s");else if(extra==10){wt(b,"memory.copy");if(wu(r)||wu(r))r->s->error_op=code;}else if(extra==11){wt(b,"memory.fill");if(wu(r))r->s->error_op=code;}else r->s->error_op=code;}
  else r->s->error_op=code?code:256;
  wt(b,"\n");
 }
}
static U wasm_write_text(State *s,Buf *module,U path){
 WRead r={module->data,module->n,8,s};Buf out=buffer(s);U *ftypes=0,nfunc=0,nimport=0;wt(&out,"(module\n");
 while(r.at<r.n&&!s->error_op){int id=wb(&r);U len=wu(&r);if(len>r.n-r.at){s->error_op=250;return 0;}WRead sec={r.p+r.at,len,0,s};r.at+=len;U n;
  switch(id){
  case 1:n=wu(&sec);for(U i=0;i<n;i++){if(wb(&sec)!=0x60){s->error_op=260;return 0;}wt(&out," (type (func");U p=wu(&sec);if(p){wt(&out," (param");for(U j=0;j<p;j++){wt(&out," ");wt(&out,wtype(wb(&sec)));}wt(&out,")");}U q=wu(&sec);if(q){wt(&out," (result");for(U j=0;j<q;j++){wt(&out," ");wt(&out,wtype(wb(&sec)));}wt(&out,")");}wt(&out,"))\n");}break;
  case 2:n=wu(&sec);for(U i=0;i<n;i++){wt(&out," (import ");wn(&out,&sec);wt(&out," ");wn(&out,&sec);int kind=wb(&sec);if(kind!=0){s->error_op=261;return 0;}wt(&out," (func (type ");wd(&out,wu(&sec));wt(&out,")))\n");nimport++;}break;
  case 3:nfunc=wu(&sec);ftypes=(U*)s->alloc(nfunc*8);for(U i=0;i<nfunc;i++)ftypes[i]=wu(&sec);break;
  case 4:n=wu(&sec);for(U i=0;i<n;i++){int typ=wb(&sec),flags=wb(&sec);wt(&out," (table ");wd(&out,wu(&sec));if(flags&1){wt(&out," ");wd(&out,wu(&sec));}wt(&out," ");wt(&out,wtype(typ));wt(&out,")\n");}break;
  case 5:n=wu(&sec);for(U i=0;i<n;i++){int flags=wb(&sec);wt(&out," (memory ");if(flags&4)wt(&out,"i64 ");wd(&out,wu(&sec));if(flags&1){wt(&out," ");wd(&out,wu(&sec));}if(flags&2)wt(&out," shared");wt(&out,")\n");}break;
  case 7:n=wu(&sec);for(U i=0;i<n;i++){wt(&out," (export ");wn(&out,&sec);int kind=wb(&sec);wt(&out,kind==0?" (func ":kind==1?" (table ":kind==2?" (memory ":" (global ");wd(&out,wu(&sec));wt(&out,"))\n");}break;
  case 9:n=wu(&sec);for(U i=0;i<n;i++){if(wu(&sec)){s->error_op=262;return 0;}wt(&out," (elem ");wexpr(&out,&sec);U count=wu(&sec);for(U j=0;j<count;j++){wt(&out," ");wd(&out,wu(&sec));}wt(&out,")\n");}break;
  case 10:n=wu(&sec);if(n!=nfunc){s->error_op=263;return 0;}for(U i=0;i<n;i++){U size=wu(&sec);if(size>sec.n-sec.at){s->error_op=264;return 0;}WRead body={sec.p+sec.at,size,0,s};sec.at+=size;wt(&out," (func (type ");wd(&out,ftypes[i]);wt(&out,")");U groups=wu(&body);for(U g=0;g<groups;g++){U count=wu(&body);int typ=wb(&body);wt(&out," (local");for(U j=0;j<count;j++){wt(&out," ");wt(&out,wtype(typ));}wt(&out,")");}wt(&out,"\n");winstructions(&out,&body);}break;
  case 11:n=wu(&sec);for(U i=0;i<n;i++){if(wu(&sec)){s->error_op=265;return 0;}wt(&out," (data ");wexpr(&out,&sec);wt(&out," ");U count=wu(&sec);if(count>sec.n-sec.at){s->error_op=266;return 0;}wq(&out,sec.p+sec.at,count);sec.at+=count;wt(&out,")\n");}break;
  case 0:break;
  default:s->error_op=267;return 0;
  }
 }
 wt(&out,")\n");if(s->error_op)return 0;return s->write(path,(U)out.data,out.n);
}
