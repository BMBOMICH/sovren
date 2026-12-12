/* Linux-shaped Sovren services over the openbsd kernel ABI.
 * Numbers and structure layout are checked against pinned vendor headers
 * (tools/bsd_abi.json). Stat and flag layouts are translated explicitly.
 * No source translations or process state are retained across invocations.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned short W;
typedef unsigned char B;
#define H __attribute__((visibility("hidden")))

static __attribute__((noinline)) I raw(U n,U a,U b,U c,U d,U e,U f,U g) {
 register U r10 __asm__("r10")=d;
 register U r8 __asm__("r8")=e;
 register U r9 __asm__("r9")=f;
 U result;
 __asm__ volatile("sub $16,%%rsp; mov %[arg7],8(%%rsp); syscall; jnc 1f; neg %%rax; 1: add $16,%%rsp"
  : "=a"(result) : "a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9),[arg7]"r"(g)
  : "rcx","r11","cc","memory");
 return (I)result;
}
static I call(U n,U a,U b,U c,U d,U e,U f) {
 return raw(n,a,b,c,d,e,f,0);
}
static U openflags(U f) {
 U r=f&3;if(f&64)r|=0x200;if(f&128)r|=0x800;if(f&512)r|=0x400;
 if(f&1024)r|=8;if(f&2048)r|=4;if(f&131072)r|=0x100;if(f&524288)r|=0x10000;return r;
}
/* OpenBSD/amd64 sys/sys/stat.h: native size 128 bytes. The compiler and
 * shared runtime consume the Linux x86-64 144-byte stat layout.
 * syscalls.master assigns stat=38, lstat=40, fstatat=42 and fstat=53. */
static I stat_call(U n,U a,U b,U c,U flags) {
 U buf[16];
 I r;
 if(n==5)r=call(53,a,(U)buf,0,0,0,0);
 else if(n==262)r=call(42,a,b,(U)buf,flags&0x100?2:0,0,0);
 else if(n==6)r=call(40,a,(U)buf,0,0,0,0);
 else r=call(38,a,(U)buf,0,0,0,0);
 if(r<0)return r;
 B *out=(B*)(n==262?c:b);if(!out)return -14;
 for(U i=0;i<144;++i)out[i]=0;
 U *q=(U*)out;B *s=(B*)buf;
 q[0]=*(D*)(s+4);q[1]=buf[1];q[2]=*(D*)(s+16);
 *(D*)(out+24)=*(D*)s;*(D*)(out+28)=*(D*)(s+20);*(D*)(out+32)=*(D*)(s+24);
 q[5]=*(D*)(s+28);q[6]=buf[10];q[7]=*(D*)(s+96);q[8]=buf[11];
 for(U i=0;i<6;++i)q[9+i]=buf[4+i];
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

 if(n==0)return call(3,a,b,c,d,e,f);
 if(n==1)return call(4,a,b,c,d,e,f);
 if(n==2)return call(5,a,openflags(b),c,0,0,0);
 if(n==3)return call(6,a,b,c,d,e,f);
 if(n==7)return call(252,a,b,c,d,e,f);
 if(n==8)return call(166,a,b,c,d,e,f);
 /* Current sys_mmap(49) has six arguments; only obsolete pad_mmap(197)
  * inserted a padding word. Preserve nonzero file offsets in argument six. */
 if(n==9) {U flags=d&0x13;if(d&32)flags|=0x1000;return call(49,a,b,c,flags,e,f);}
 if(n==10)return call(74,a,b,c,d,e,f);
 if(n==11)return call(73,a,b,c,d,e,f);
 if(n==13)return call(46,a,b,c,d,e,f);
 if(n==16)return call(54,a,b,c,d,e,f);
 if(n==22)return call(263,a,b,c,d,e,f);
 if(n==28)return call(75,a,b,c,d,e,f);
 if(n==33)return call(90,a,b,c,d,e,f);
 if(n==35)return call(91,a,b,c,d,e,f);
 if(n==39)return call(20,a,b,c,d,e,f);
 if(n==41)return call(97,a,b,c,d,e,f);
 if(n==42)return call(98,a,b,c,d,e,f);
 if(n==43)return call(30,a,b,c,d,e,f);
 if(n==44)return call(133,a,b,c,d,e,f);
 if(n==45)return call(29,a,b,c,d,e,f);
 if(n==49)return call(104,a,b,c,d,e,f);
 if(n==50)return call(106,a,b,c,d,e,f);
 if(n==57)return call(2,a,b,c,d,e,f);
 if(n==59)return call(59,a,b,c,d,e,f);
 if(n==60)return call(1,a,b,c,d,e,f);
 if(n==61)return call(11,a,b,c,d,e,f);
 if(n==62)return call(122,a,b,c,d,e,f);
 if(n==74)return call(95,a,b,c,d,e,f);
 if(n==77)return call(168,a,b,c,d,e,f);
 if(n==79)return call(304,a,b,c,d,e,f);
 if(n==80)return call(12,a,b,c,d,e,f);
 if(n==82)return call(128,a,b,c,d,e,f);
 if(n==83)return call(136,a,b,c,d,e,f);
 if(n==84)return call(137,a,b,c,d,e,f);
 if(n==87)return call(10,a,b,c,d,e,f);
 if(n==90)return call(15,a,b,c,d,e,f);
 if(n==91)return call(124,a,b,0,0,0,0);
 if(n==102)return call(24,a,b,c,d,e,f);
 if(n==104)return call(47,a,b,c,d,e,f);
 if(n==107)return call(25,a,b,c,d,e,f);
 if(n==149)return call(203,a,b,c,d,e,f);
 if(n==186)return call(20,a,b,c,d,e,f);
 if(n==202)return call(83,a,b,c,d,e,f);
 if(n==228)return call(87,a,b,c,d,e,f);
 if(n==257)return call(321,a,b,openflags(c),d,0,0);
 if(n==4||n==5||n==6||n==262)return stat_call(n,a,b,c,d);
 if(n==263)return call(325,a,b,c,d,e,f);
 if(n==318) {
  if(c&~3ULL)return -22;
  U done=0;
  while(done<b){U take=b-done;if(take>256)take=256;I rc=call(7,a+done,take,0,0,0,0);if(rc<0)return done?(I)done:rc;done+=take;}
  return (I)done;
 }
 return -331; /* ENOSYS probe: unmapped service */
}
H I _sov_openbsd_syscall(U n,U a,U b,U c,U d,U e,U f) {
 return bp_dispatch(n,a,b,c,d,e,f);
}
