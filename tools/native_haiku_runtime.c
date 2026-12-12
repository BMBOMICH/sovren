/* Haiku AMD64 services, checked against tools/abi/haiku vendor headers.
 * Linux-shaped service arguments are converted before the native trap.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
extern H I hk_raw9(U,U,U,U,U,U,U,U,U,U);
static I error(I r) {
 if((U)r>=0x80000000ULL && (U)r<=0xffffffffULL)r=(int)r;
 if(r>=0)return r;
 if(r==-2147483648LL)return -12;
 if(r==-2147483647LL)return -5;
 if(r==-2147483646LL)return -13;
 if(r==-2147483643LL)return -22;
 if(r==-2147483638LL)return -4;
 if(r==-2147483637LL)return -11;
 if(r==-2147483633LL)return -1;
 if(r==-2147478783LL)return -14;
 if(r==-2147459072LL)return -9;
 if(r==-2147459070LL)return -17;
 if(r==-2147459069LL)return -2;
 if(r==-2147454967LL)return -38;
 return -5;
}
static I call(U n,U a,U b,U c,U d,U e,U f) {
 return error(hk_raw9(n,a,b,c,d,e,f,0,0,0));
}
static U openflags(U f) {
 U r=f&3;
 if(f&64)r|=0x200; if(f&128)r|=0x100;
 if(f&512)r|=0x400; if(f&1024)r|=0x800;
 if(f&2048)r|=0x80;
 return r;
}
struct Stat {int dev; I ino; D mode,nlink,uid,gid; I size; int rdev,blksize; I times[8]; D type; I blocks;};
_Static_assert(sizeof(struct Stat)==128,"Haiku native stat layout");
static I chmod(U path,U mode) {
 struct Stat st={0};st.mode=(D)mode;
 return call(157,(U)-100,path,1,(U)&st,sizeof(st),1);
}
static I readable(U address,U size,int writable) {
 D prot=0,lock=0;I r=call(219,0,address,(U)&prot,(U)&lock,0,0);
 if(r<0)return r;
 if(writable && !(prot&2))return -13;
 if(size>4096 || address%4096)return -22;
 return 0;
}
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f) {
 if(n==19 || n==20) {
  if(c>1024)return -22;
  if(c && !b)return -14;
  U *v=(U*)b; I total=0;
  for(U i=0;i<c;++i) {
   U size=v[2*i+1];
   if(size>0x7fffffffffffffffULL-(U)total)return -22;
   if(!size)continue;
   I done=bp_dispatch(n==19?0:1,a,v[2*i],size,0,0,0);
   if(done<0)return total?total:done;
   total+=done;
   if((U)done<size)break;
  }
  return total;
 }

 if(n==0)return call(149,a,(U)-1,b,c,0,0);
 if(n==1)return call(151,a,(U)-1,b,c,0,0);
 if(n==2)return call(114,(U)-100,a,openflags(b),c,0,0);
 if(n==257)return call(114,a,b,openflags(c),d,0,0);
 if(n==3)return call(158,a,0,0,0,0,0);
 if(n==8)return call(121,a,b,c,0,0,0);
 if(n==9) {
  if(!b || ((d&3)!=1 && (d&3)!=2))return -22;
  U addr=a,prot=c&7;if(d&16384)prot|=4096;
  I r=error(hk_raw9(214,(U)"sovren mapping",(U)&addr,(d&16)?1:6,b,prot,(d&2)?1:0,1,(d&32)?(U)-1:e,f));
  return r<0?r:(I)addr;
 }
 if(n==10)return call(216,a,b,c&7,0,0,0);
 if(n==11)return call(215,a,b,0,0,0,0);
 if(n==27){I r=readable(a,b,0);if(r>=0 && c)*(B*)c=1;return r;}
 if(n==65536)return readable(a,b,1);
 if(n==28){if(c>4)return -95;return call(218,a,b,c==4?5:c,0,0,0);}
 if(n==60 || n==231)return call(41,a,0,0,0,0,0);
 if(n==4||n==5||n==6||n==262) {
  struct Stat st;
  U fd=n==5?a:n==262?a:(U)-100;
  U path=n==5?0:n==262?b:a;
  I rc=call(156,fd,path,(n==6||(n==262&&(d&256)))?0:1,(U)&st,sizeof(st),0);
  if(rc<0)return rc;
  B *out=(B*)(n==262?c:b);if(!out)return -14;
  for(U i=0;i<144;i++)out[i]=0;
  U *q=(U*)out;q[0]=(D)st.dev;q[1]=st.ino;q[2]=st.nlink;
  *(D*)(out+24)=st.mode;*(D*)(out+28)=st.uid;*(D*)(out+32)=st.gid;
  q[5]=(D)st.rdev;q[6]=st.size;q[7]=st.blksize;q[8]=st.blocks;
  for(U i=0;i<6;i++)q[9+i]=st.times[i];return 0;
 }
 if(n==91) {struct Stat st={0};st.mode=(D)b;return call(157,a,0,1,(U)&st,sizeof(st),1);}
 if(n==39) {B info[512]={0};I rc=call(69,0,(U)info,160,0,0,0);return rc<0?rc:*(int*)info;}
 if(n==82)return call(129,(U)-100,a,(U)-100,b,0,0);
 if(n==87)return call(128,(U)-100,a,0,0,0,0);
 if(n==90)return chmod(a,b);
 if(n==318) {
  if(c&~3ULL)return -22;
  I fd=call(114,(U)-100,(U)"/dev/urandom",0,0,0,0);if(fd<0)return fd;
  I rc=call(149,(U)fd,(U)-1,a,b,0,0);call(158,(U)fd,0,0,0,0,0);return rc;
 }
 return -38;
}
