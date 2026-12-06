/* ILP32 Darwin bridge: native pointers and timeval use 32-bit fields. */
/* Darwin x86-64 services for the Linux-shaped Sovren runtime.
 * Structure layouts and syscall numbers come from xnu-10002.41.9.
 * Unsupported services return ENOSYS rather than reporting success.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned short W;
typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
static I raw(U n,U a,U b,U c,U d,U e,U f) {
 register U x0 __asm__("x0")=a,x1 __asm__("x1")=b;
 register U x2 __asm__("x2")=c,x3 __asm__("x3")=d;
 register U x4 __asm__("x4")=e,x5 __asm__("x5")=f;
 register U x16 __asm__("x16")=n;
 __asm__ volatile("svc #0x80; b.cc 1f; neg x0,x0; 1:"
  : "+r"(x0),"+r"(x1) : "r"(x2),"r"(x3),"r"(x4),"r"(x5),"r"(x16)
  : "cc","memory");
 if(n==2 && (I)x0>=0 && x1)return 0;
 return (I)x0;
}
static I error(I r) {
 if(r>=0)return r;
 switch(-r) {
 case 11:return -35; case 35:return -11; case 36:return -115; case 37:return -114;
 case 38:return -88; case 39:return -89; case 40:return -90; case 41:return -91;
 case 42:return -92; case 43:return -93; case 44:return -94; case 45:return -95;
 case 46:return -96; case 47:return -97; case 48:return -98; case 49:return -99;
 case 50:return -100; case 51:return -101; case 52:return -102; case 53:return -103;
 case 54:return -104; case 55:return -105; case 56:return -106; case 57:return -107;
 case 58:return -108; case 59:return -109; case 60:return -110; case 61:return -111;
 case 62:return -40; case 63:return -36; case 64:return -112; case 65:return -113;
 case 66:return -39; case 67:return -11; case 69:return -122; case 70:return -116;
 case 78:return -38; case 89:return -125; case 92:return -84; case 93:return -61;
 case 94:return -74; case 95:return -72; case 96:return -60; case 97:return -67;
 case 98:return -95; default:return r;
 }
}
static I call(U n,U a,U b,U c,U d,U e,U f) {return error(raw(n,a,b,c,d,e,f));}
/* XNU's Intel clock_timebase_info returns 1:1 nanoseconds. Use the trap
 * anyway so the bridge checks that contract at runtime. Mach errors are
 * kernel return codes, rather than carry-flag Unix errno values. */
static I mach(U n,U argument) {
 register U x0 __asm__("x0")=argument;
 register U x16 __asm__("x16")=(U)-(I)n;
 __asm__ volatile("svc #0x80" : "+r"(x0) : "r"(x16) : "cc","memory");
 return (I)x0;
}
static I absolute_time(U *value) {
 D ratio[2]={0,0};
 if(mach(89,(U)ratio)!=0 || ratio[1]==0)return -95;
 U ticks=0;I r=call(116,0,0,(U)&ticks,0,0,0);if(r<0)return r;
 U whole=ticks/ratio[1],part=ticks%ratio[1];
 if(ratio[0] && whole>~(U)0/ratio[0])return -75;
 *value=whole*ratio[0]+part*ratio[0]/ratio[1];return 0;
}
static I clock_get(U clock,U output) {
 if(!output)return -14;
 U *timespec=(U*)output;
 if(clock==0) {D tv[2]={0,0};I r=call(116,(U)tv,0,0,0,0,0);if(r<0)return r;
   timespec[0]=tv[0];timespec[1]=(U)tv[1]*1000;return 0;}
 if(clock==1) {U now=0;I r=absolute_time(&now);if(r<0)return r;
   timespec[0]=now/1000000000;timespec[1]=now%1000000000;return 0;}
 return -22;
}
static I sleep_relative(U request,U remainder) {
 if(!request)return -14;
 U *ts=(U*)request;
 if((I)ts[0]<0 || ts[1]>=1000000000)return -22;
 if(ts[0]>18446744072ULL)return -75;
 U duration=ts[0]*1000000000+ts[1],now=0;
 I r=absolute_time(&now);if(r<0)return r;
 if(duration>~now)return -75;
 U deadline=now+duration;
 r=mach(90,deadline);
 if(r==0)return 0;
 if(r!=14)return -5; /* KERN_ABORTED -> EINTR */
 if(remainder) {U after=0;I q=absolute_time(&after);if(q<0)return q;
   U left=after<deadline?deadline-after:0;U *rest=(U*)remainder;
   rest[0]=left/1000000000;rest[1]=left%1000000000;}
 return -4;
}
static U openflags(U f) {
 U r=f&3;
 if(f&64)r|=0x200; if(f&128)r|=0x800; if(f&256)r|=0x20000;
 if(f&512)r|=0x400; if(f&1024)r|=8; if(f&2048)r|=4;
 if(f&4096)r|=0x400000; if(f&0x100000)r|=0x80;
 if(f&0x10000)r|=0x100000; if(f&0x20000)r|=0x100; if(f&0x80000)r|=0x1000000;
 return r;
}
static I stat_call(U n,U a,U b,U c,U flags) {
 U buf[18];
 I r=n==5?call(339,a,(U)buf,0,0,0,0):
     n==262?call(470,a==(U)-100?(U)-2:a,b,(U)buf,flags,0,0):
     call(n==6?340:338,a,(U)buf,0,0,0,0);
 if(r<0)return r;
 B *out=(B*)(n==262?c:b);if(!out)return -14;
 for(U i=0;i<144;++i)out[i]=0;
 U *q=(U*)out;B *s=(B*)buf;
 q[0]=*(D*)(s+0);q[1]=buf[1];q[2]=*(W*)(s+6);
 *(D*)(out+24)=*(W*)(s+4);*(D*)(out+28)=*(D*)(s+16);*(D*)(out+32)=*(D*)(s+20);
 q[5]=*(D*)(s+24);q[6]=buf[12];q[7]=*(D*)(s+112);q[8]=buf[13];
 for(U i=0;i<6;++i)q[9+i]=buf[4+i];
 return 0;
}
/* Private compiler service: validate a writable stack page without changing
 * its protection. Darwin mincore also succeeds for PROT_NONE guard pages.
 * proc_regioninfo is the 96-byte layout in the pinned XNU proc_info.h.
 */
static I writable_page(U address,U size) {
 U region[12];
 I pid=call(20,0,0,0,0,0,0);if(pid<0)return pid;
 I r=call(336,2,(U)pid,7,address,(U)region,sizeof(region));
 if(r<0)return r;
 if(r!=sizeof(region))return -14;
 if(!(*(D*)region&2))return -13;
 if(address<region[10] || size>region[11] || address-region[10]>region[11]-size)return -14;
 return 0;
}
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f) {
 if(n==65536)return writable_page(a,b);
 if(n==0)return call(3,a,b,c,0,0,0);
 if(n==1)return call(4,a,b,c,0,0,0);
 if(n==2)return call(5,a,openflags(b),c,0,0,0);
 if(n==3)return call(6,a,0,0,0,0,0);
 if(n==4||n==5||n==6||n==262)return stat_call(n,a,b,c,n==6?0x20:(n==262?(d&0x100?0x20:0):0));
 if(n==8)return call(199,a,b,c,0,0,0);
 if(n==9) {U flags=d&3;if(d&0x10)flags|=0x10;if(d&0x20)flags|=0x1000;
   return call(197,a,b,c,flags,e,f);}
 if(n==10)return call(74,a,b,c,0,0,0);
 if(n==11)return call(73,a,b,0,0,0,0);
 if(n==16) {
  if(b==0x5413)return call(54,a,0x40087468,c,0,0,0);
  if(b==0x541b)return call(54,a,0x4004667f,c,0,0,0);
  if(b==0x5421)return call(54,a,0x8004667e,c,0,0,0);
  return -38;
 }
 if(n==17)return call(153,a,b,c,d,0,0);
 if(n==18)return call(154,a,b,c,d,0,0);
 if(n==21)return call(33,a,b,0,0,0,0);
 if(n==26)return call(65,a,b,c,0,0,0);
 if(n==27)return call(78,a,b,c,0,0,0);
 if(n==28) {if(c>4)return -95;return call(75,a,b,c,0,0,0);}
 if(n==32)return call(41,a,0,0,0,0,0);
 if(n==33)return call(90,a,b,0,0,0,0);
 if(n==35)return sleep_relative(a,b);
 if(n==39)return call(20,0,0,0,0,0,0);
 if(n==57)return call(2,0,0,0,0,0,0);
 if(n==59)return call(59,a,b,c,0,0,0);
 if(n==60||n==231)return call(1,a,0,0,0,0,0);
 if(n==61)return call(7,a,b,c,d,0,0);
 if(n==62)return call(37,a,b,0,0,0,0);
 if(n==72) {if(b>4)return -38;return call(92,a,b,b==4?openflags(c):c,0,0,0);}
 if(n==74||n==75)return call(95,a,0,0,0,0,0);
 if(n==76)return call(200,a,b,0,0,0,0);
 if(n==77)return call(201,a,b,0,0,0,0);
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
 if(n==96)return call(116,a,b,0,0,0,0);
 if(n==102)return call(24,0,0,0,0,0,0);
 if(n==104)return call(47,0,0,0,0,0,0);
 if(n==107)return call(25,0,0,0,0,0,0);
 if(n==108)return call(43,0,0,0,0,0,0);
 if(n==110)return call(39,0,0,0,0,0,0);
 if(n==149)return call(203,a,b,0,0,0,0);
 if(n==150)return call(204,a,b,0,0,0,0);
 if(n==228)return clock_get(a,b);
 /* Linux renameat retains both directory descriptors and both paths. */
 if(n==264)return call(465,a==(U)-100?(U)-2:a,b,c==(U)-100?(U)-2:c,d,0,0);
 if(n==257)return call(463,a==(U)-100?(U)-2:a,b,openflags(c),d,0,0);
 if(n==263) {if(c&~0x200ULL)return -22;return call(472,a==(U)-100?(U)-2:a,b,c&0x200?0x80:0,0,0,0);}
 if(n==318) {
  if(c&~3ULL)return -22;
  U done=0;while(done<b){U chunk=b-done;if(chunk>256)chunk=256;
   I r=call(500,a+done,chunk,0,0,0,0);if(r<0)return done?(I)done:r;done+=chunk;}
  return (I)done;
 }
 return -38;
}
