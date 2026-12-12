/* Linux-shaped Sovren services over the FreeBSD 14 amd64 kernel ABI.
 * Numbers and structure layout are checked against pinned vendor headers.
 * No source translations or process state are retained across invocations.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned short W;
typedef unsigned char B;
#define H __attribute__((visibility("hidden")))

static I raw(U n,U a,U b,U c,U d,U e,U f) {
 register U r10 __asm__("r10")=d;
 register U r8 __asm__("r8")=e;
 register U r9 __asm__("r9")=f;
 U result;
 __asm__ volatile("syscall; jnc 1f; neg %%rax; 1:"
  : "=a"(result) : "a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9)
  : "rcx","r11","cc","memory");
 return (I)result;
}
static I error(I r) {
 if(r>=0)return r;
 switch(-r) {
 case 11:return -35;
 case 35:return -11; case 36:return -115; case 37:return -114;
 case 38:return -88; case 39:return -89; case 40:return -90;
 case 41:return -91; case 42:return -92; case 43:return -93;
 case 44:return -94; case 45:return -95; case 46:return -96;
 case 47:return -97; case 48:return -98; case 49:return -99;
 case 50:return -100; case 51:return -101; case 52:return -102;
 case 53:return -103; case 54:return -104; case 55:return -105;
 case 56:return -106; case 57:return -107; case 58:return -108; case 59:return -109;
 case 60:return -110; case 61:return -111; case 62:return -40;
 case 63:return -36; case 64:return -112; case 65:return -113;
 case 66:return -39; case 67:return -11; case 68:return -87;
 case 69:return -122; case 70:return -116; case 71:return -66;
 case 77:return -37; case 78:return -38; case 79:return -22;
 case 80:case 81:return -13; case 82:return -43; case 83:return -42;
 case 84:return -75; case 85:return -125; case 86:return -84;
 case 87:return -61; case 88:return -22; case 89:return -74;
 case 90:return -72; case 91:return -67; case 92:return -71;
 case 93:case 94:return -1; case 95:return -131; case 96:return -130;
 case 97:return -5;
 default:return r;
 }
}
static I call(U n,U a,U b,U c,U d,U e,U f) {
 return error(raw(n,a,b,c,d,e,f));
}
static U openflags(U f) {
 U r=f&3;
 if(f&64)r|=0x200; if(f&128)r|=0x800;
 if(f&256)r|=0x8000; if(f&512)r|=0x400;
 if(f&1024)r|=8; if(f&2048)r|=4;
 if(f&4096)r|=0x1000000;
 if(f&0x100000)r=(r&~0x1000000ULL)|0x80;
 if(f&0x4000)r|=0x10000;
 if(f&0x10000)r|=0x20000;
 if(f&0x20000)r|=0x100;
 if(f&0x80000)r|=0x100000;
 if(f&0x200000)r|=0x400000;
 return r;
}
static I stat_call(U n,U a,U b,U c,U flags) {
 U buf[28];
 I r=n==5?call(551,a,(U)buf,0,0,0,0):
   call(552,n==262?a:(U)-100,n==262?b:a,(U)buf,flags,0,0);
 if(r<0)return r;
 B *out=(B*)(n==262?c:b);
 if(!out)return -14;
 for(U i=0;i<144;++i)out[i]=0;
 U *q=(U*)out;
 q[0]=buf[0];q[1]=buf[1];q[2]=buf[2];
 *(D*)(out+24)=*(W*)((B*)buf+24);
 *(D*)(out+28)=*(D*)((B*)buf+28);*(D*)(out+32)=*(D*)((B*)buf+32);
 q[5]=buf[5];q[6]=buf[14];q[7]=*(D*)((B*)buf+128);q[8]=buf[15];
 for(U i=0;i<6;++i)q[9+i]=buf[6+i];
 return 0;
}
static I action(U sig,U act,U old,U size) {
 if(size!=8)return -22;
 B next[32],prior[32];
 for(U i=0;i<32;++i){next[i]=0;prior[i]=0;}
 if(act) {
  U *src=(U*)act;*(U*)next=src[0];
  U f=src[1];D target=0;
  if(f&1)target|=8; /* SA_NOCLDSTOP */
  if(f&2)target|=0x20; /* SA_NOCLDWAIT */
  if(f&4)target|=0x40; /* SA_SIGINFO */
  if(f&0x08000000)target|=1; /* SA_ONSTACK */
  if(f&0x10000000)target|=2; /* SA_RESTART */
  if(f&0x40000000)target|=0x10; /* SA_NODEFER */
  if(f&0x80000000)target|=4; /* SA_RESETHAND */
  *(D*)(next+8)=target;*(U*)(next+12)=src[3];
 }
 I r=call(416,sig,act?(U)next:0,old?(U)prior:0,0,0,0);
 if(r<0)return r;
 if(old) {
  U *dst=(U*)old;dst[0]=*(U*)prior;dst[1]=0;dst[2]=0;dst[3]=*(U*)(prior+12);
  D f=*(D*)(prior+8);
  if(f&8)dst[1]|=1;if(f&0x20)dst[1]|=2;if(f&0x40)dst[1]|=4;
  if(f&1)dst[1]|=0x08000000;if(f&2)dst[1]|=0x10000000;
  if(f&0x10)dst[1]|=0x40000000;if(f&4)dst[1]|=0x80000000;
 }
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

 if(n==0)return call(3,a,b,c,0,0,0);
 if(n==1)return call(4,a,b,c,0,0,0);
 if(n==2)return call(5,a,openflags(b),c,0,0,0);
 if(n==3)return call(6,a,0,0,0,0,0);
 if(n==4||n==5||n==6||n==262)return stat_call(n,a,b,c,n==6?0x200:(n==262?(d&0x100?0x200:0):0));
 if(n==8)return call(478,a,b,c,0,0,0);
 if(n==9) {
  if(!b)return -22;
  U flags=d&3;
  if(d&0x10)flags|=0x10;if(d&0x20)flags|=0x1000;
  if(d&0x40)flags|=0x80000;if(d&0x20000)flags|=0x400;
  I r=call(477,a,b,c,flags,e,f);
  return r;
 }
 if(n==10)return call(74,a,b,c,0,0,0);
 if(n==11)return call(73,a,b,0,0,0,0);
 if(n==13)return action(a,b,c,d);
 if(n==15)return call(417,a,0,0,0,0,0);
 if(n==16)return -38; /* Linux/FreeBSD ioctl request and termios layouts differ. */
 if(n==17)return call(475,a,b,c,d,0,0);
 if(n==18)return call(476,a,b,c,d,0,0);
 if(n==21)return call(33,a,b,0,0,0,0);
 if(n==22||n==293)return call(542,a,n==293?openflags(b):0,0,0,0,0);
 if(n==24)return call(331,0,0,0,0,0,0);
 if(n==26) {
  U flags=0;
  if(c&1)flags|=1; /* MS_ASYNC */
  if(c&2)flags|=2; /* MS_INVALIDATE */
  if(c&4)flags|=0; /* MS_SYNC is zero on FreeBSD */
  if(c&~7ULL || ((c&5)==5))return -22;
  return call(65,a,b,flags,0,0,0);
 }
 if(n==27)return call(78,a,b,c,0,0,0);
 if(n==28) {
  if(c==16)return call(75,a,b,8,0,0,0);
  if(c==17)return call(75,a,b,9,0,0,0);
  if(c==0||c==1||c==2||c==3||c==4)return call(75,a,b,c,0,0,0);
  return -95;
 }
 if(n==32)return call(41,a,0,0,0,0,0);
 if(n==33)return call(90,a,b,0,0,0,0);
 if(n==35)return call(240,a,b,0,0,0,0);
 if(n==39)return call(20,0,0,0,0,0,0);
 if(n==57)return call(2,0,0,0,0,0,0);
 if(n==59)return call(59,a,b,c,0,0,0);
 if(n==60||n==231)return call(1,a,0,0,0,0,0);
 if(n==61)return call(7,a,b,c,d,0,0);
 if(n==72)return call(92,a,b,c,0,0,0);
 if(n==74||n==75)return call(95,a,0,0,0,0,0);
 if(n==76)return call(479,a,b,0,0,0,0);
 if(n==77)return call(480,a,b,0,0,0,0);
 if(n==79) {
  I r=call(326,a,b,0,0,0,0);if(r<0)return r;
  U i=0;while(((B*)a)[i])++i;return i+1;
 }
 if(n==80)return call(12,a,0,0,0,0,0);
 if(n==81)return call(13,a,0,0,0,0,0);
 if(n==82)return call(128,a,b,0,0,0,0);
 if(n==83)return call(136,a,b,0,0,0,0);
 if(n==84)return call(137,a,0,0,0,0,0);
 if(n==87)return call(10,a,0,0,0,0,0);
 if(n==89)return call(58,a,b,c,0,0,0);
 if(n==90)return call(15,a,b,0,0,0,0);
 if(n==91)return call(124,a,b,0,0,0,0);
 if(n==95)return call(60,a,0,0,0,0,0);
 if(n==102)return call(24,0,0,0,0,0,0);
 if(n==104)return call(47,0,0,0,0,0,0);
 if(n==107)return call(25,0,0,0,0,0,0);
 if(n==108)return call(43,0,0,0,0,0,0);
 if(n==110)return call(39,0,0,0,0,0,0);
 if(n==149)return call(203,a,b,0,0,0,0);
 if(n==150)return call(204,a,b,0,0,0,0);
 if(n==186) {U tid=0;I r=call(432,(U)&tid,0,0,0,0,0);return r<0?r:(I)tid;}
 if(n==228||n==229) {
  U id=a==0?0:a==1?4:a==2?15:a==3?14:a==4?12:(U)-1;
  if(id==(U)-1)return -22;
  return call(n==228?232:234,id,b,0,0,0,0);
 }
 if(n==257)return call(499,a,b,openflags(c),d,0,0);
 if(n==263)return call(503,a,b,c&0x200?0x800:0,0,0,0);
 if(n==318)return call(563,a,b,c,0,0,0);
 return -38;
}
