/* Linux-shaped Sovren services over the NetBSD 10 amd64 kernel ABI.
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
 case 1:return -1;
 case 2:return -2;
 case 3:return -3;
 case 4:return -4;
 case 5:return -5;
 case 6:return -6;
 case 7:return -7;
 case 8:return -8;
 case 9:return -9;
 case 10:return -10;
 case 11:return -35;
 case 12:return -12;
 case 13:return -13;
 case 14:return -14;
 case 15:return -15;
 case 16:return -16;
 case 17:return -17;
 case 18:return -18;
 case 19:return -19;
 case 20:return -20;
 case 21:return -21;
 case 22:return -22;
 case 23:return -23;
 case 24:return -24;
 case 25:return -25;
 case 26:return -26;
 case 27:return -27;
 case 28:return -28;
 case 29:return -29;
 case 30:return -30;
 case 31:return -31;
 case 32:return -32;
 case 33:return -33;
 case 34:return -34;
 case 35:return -11;
 case 36:return -115;
 case 37:return -114;
 case 38:return -88;
 case 39:return -89;
 case 40:return -90;
 case 41:return -91;
 case 42:return -92;
 case 43:return -93;
 case 44:return -94;
 case 45:return -95;
 case 46:return -96;
 case 47:return -97;
 case 48:return -98;
 case 49:return -99;
 case 50:return -100;
 case 51:return -101;
 case 52:return -102;
 case 53:return -103;
 case 54:return -104;
 case 55:return -105;
 case 56:return -106;
 case 57:return -107;
 case 58:return -108;
 case 59:return -109;
 case 60:return -110;
 case 61:return -111;
 case 62:return -40;
 case 63:return -36;
 case 64:return -112;
 case 65:return -113;
 case 66:return -39;
 case 67:return -11;
 case 68:return -87;
 case 69:return -122;
 case 70:return -116;
 case 71:return -66;
 case 72:return -5;
 case 73:return -5;
 case 74:return -5;
 case 75:return -5;
 case 76:return -5;
 case 77:return -37;
 case 78:return -38;
 case 79:return -22;
 case 80:return -13;
 case 81:return -13;
 case 82:return -43;
 case 83:return -42;
 case 84:return -75;
 case 85:return -84;
 case 86:return -5;
 case 87:return -125;
 case 88:return -74;
 case 89:return -61;
 case 90:return -63;
 case 91:return -60;
 case 92:return -62;
 case 93:return -5;
 case 94:return -72;
 case 95:return -67;
 case 96:return -71;
 case 97:return -130;
 case 98:return -131;
 default:return -5;
 }
}
static I call(U n,U a,U b,U c,U d,U e,U f) {
 return error(raw(n,a,b,c,d,e,f));
}
/* DragonFly syscall arguments beyond the sixth are read at rsp+8.
 * Its mmap retains a padding argument before the seventh, offset argument. */
static I call7(U n,U a,U b,U c,U d,U e,U f,U g) {
 register U r10 __asm__("r10")=d;
 register U r8 __asm__("r8")=e;
 register U r9 __asm__("r9")=f;
 U result;
 __asm__ volatile("sub $16, %%rsp; mov %7, 8(%%rsp); syscall; "
  "jnc 1f; neg %%rax; 1: add $16, %%rsp"
  : "=a"(result) : "a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(g),"r"(r9)
  : "rcx","r11","cc","memory");
 return error((I)result);
}
static U openflags(U f) {
 U r=f&3;
 if(f&64)r|=0x200;if(f&128)r|=0x800;if(f&256)r|=0x8000;
 if(f&512)r|=0x400;if(f&1024)r|=8;if(f&2048)r|=4;
 if(f&4096)r|=0x10000;if(f&0x100000)r|=0x80;
 if(f&0x4000)r|=0x80000;if(f&0x10000)r|=0x200000;
 if(f&0x20000)r|=0x100;if(f&0x80000)r|=0x400000;
 return r;
}
static U dirfd(U f) {return f;}
/* NetBSD stat50: dev64, mode32, inode64, nlink32, uid32, gid32,
 * rdev64, four timespec64 values, size64, blocks64, block size32.
 * Offsets follow the pinned stat.h and types.h; native checks follow. */
static I stat_call(U n,U a,U b,U c,U flags) {
 U buf[20];I r;
 if(n==5)r=call(440,a,(U)buf,0,0,0,0);
 else if(n==262)r=call(466,a,b,(U)buf,flags,0,0);
 else r=call(n==6?441:439,a,(U)buf,0,0,0,0);
 if(r<0)return r;
 B *out=(B*)(n==262?c:b);if(!out)return -14;
 for(U i=0;i<144;++i)out[i]=0;
 B *in=(B*)buf;U *q=(U*)out;
 q[0]=buf[0];q[1]=buf[2];q[2]=*(D*)(in+24);
 *(D*)(out+24)=*(D*)(in+8);*(D*)(out+28)=*(D*)(in+28);
 *(D*)(out+32)=*(D*)(in+32);q[5]=buf[5];
 q[6]=buf[14];q[7]=*(D*)(in+128);q[8]=buf[15];
 for(U i=0;i<6;++i)q[9+i]=buf[6+i];
 return 0;
}
/* Private operation: test real VM protection without changing guard
 * pages. NetBSD mincore reports its reserved PROT_NONE stack as mapped.
 * vm.proc.map supports a 64-byte prefix of kinfo_vmentry; protection is
 * at byte 48. The temporary map is released before every return. */
static I writable_page(U address,U size) {
 D name[5]={2,16,1,0xffffffffU,64};U bytes=0;
 I r=call(202,(U)name,5,0,(U)&bytes,0,0);
 if(r<0)return r;
 if(bytes>10*1024*1024ULL)return -7;
 U capacity=(bytes+4096+4095)&~4095ULL;
 I area=call7(197,0,capacity,3,0x1002,(U)-1,0,0);
 if(area<0)return area;
 bytes=capacity;r=call(202,(U)name,5,(U)area,(U)&bytes,0,0);
 I answer=r<0?r:-14;
 if(r>=0 && bytes<=capacity) {
  for(U at=0;at+64<=bytes;at+=64) {
   B *entry=(B*)(U)area+at;U start=*(U*)entry,end=*(U*)(entry+8);
   if(address>=start && address<end) {
    answer=(*(D*)(entry+48)&2) && size<=end-address?0:-13;
    break;
   }
  }
 }
 call(73,(U)area,capacity,0,0,0,0);return answer;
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

 if(n==65536)return writable_page(a,b);
 if(n==0)return call(3,a,b,c,0,0,0);
 if(n==1)return call(4,a,b,c,0,0,0);
 if(n==2)return call(5,a,openflags(b),c,0,0,0);
 if(n==3)return call(6,a,0,0,0,0,0);
 if(n==4||n==5||n==6||n==262)return stat_call(n,a,b,c,n==6?1:(n==262?(d&0x100?1:0):0));
 if(n==8)return call(199,a,0,b,c,0,0);
 if(n==9) {
  if(!b)return -22;
  U flags=d&3;
  if(d&0x10)flags|=0x10;if(d&0x20)flags|=0x1000;
  if(d&0x40)return -95;if(d&0x20000)flags|=0x400;
  I r=call7(197,a,b,c,flags,e,0,f);
  return r;
 }
 if(n==10)return call(74,a,b,c,0,0,0);
 if(n==11)return call(73,a,b,0,0,0,0);
 if(n==13||n==15)return -38;

 if(n==16)return -38; /* Linux/FreeBSD ioctl request and termios layouts differ. */
 if(n==17)return call(173,a,b,c,0,d,0);
 if(n==18)return call(174,a,b,c,0,d,0);
 if(n==21)return call(33,a,b,0,0,0,0);
 if(n==22||n==293)return call(453,a,n==293?openflags(b):0,0,0,0,0);
 if(n==24)return call(350,0,0,0,0,0,0);
 if(n==26) {
  U flags=0;
  if(c&1)flags|=1; /* MS_ASYNC */
  if(c&2)flags|=2; /* MS_INVALIDATE */
  if(c&4)flags|=4; /* NetBSD MS_SYNC */
  if(c&~7ULL || ((c&5)==5))return -22;
  return call(277,a,b,flags,0,0,0);
 }
 if(n==27)return call(78,a,b,c,0,0,0);
 if(n==28) {
  if(c==16||c==17)return -95;

  if(c==0||c==1||c==2||c==3||c==4)return call(75,a,b,c,0,0,0);
  return -95;
 }
 if(n==32)return call(41,a,0,0,0,0,0);
 if(n==33)return call(90,a,b,0,0,0,0);
 if(n==35)return call(430,a,b,0,0,0,0);
 if(n==39)return call(20,0,0,0,0,0,0);
 if(n==57)return call(2,0,0,0,0,0,0);
 if(n==59)return call(59,a,b,c,0,0,0);
 if(n==60||n==231)return call(1,a,0,0,0,0,0);
 if(n==61)return call(449,a,b,c,d,0,0);
 if(n==72)return call(92,a,b,c,0,0,0);
 if(n==74)return call(95,a,0,0,0,0,0);
 if(n==75)return call(95,a,0,0,0,0,0);
 if(n==76)return call(200,a,0,b,0,0,0);
 if(n==77)return call(201,a,0,b,0,0,0);
 if(n==79) {
  I r=call(296,a,b,0,0,0,0);if(r<0)return r;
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
 if(n==96)return call(418,a,b,0,0,0,0);
 if(n==102)return call(24,0,0,0,0,0,0);
 if(n==104)return call(47,0,0,0,0,0,0);
 if(n==107)return call(25,0,0,0,0,0,0);
 if(n==108)return call(43,0,0,0,0,0,0);
 if(n==110)return call(39,0,0,0,0,0,0);
 if(n==149)return call(203,a,b,0,0,0,0);
 if(n==150)return call(204,a,b,0,0,0,0);
 if(n==186)return call(311,0,0,0,0,0,0);
 if(n==228||n==229) {
  U id=a==0?0:a==1?3:a==2?0x40000000:a==3?0x20000000:a==4?3:(U)-1;
  if(id==(U)-1)return -22;
  return call(n==228?427:429,id,b,0,0,0,0);
 }
 if(n==257)return call(468,dirfd(a),b,openflags(c),d,0,0);
 if(n==263)return call(471,dirfd(a),b,c&0x200?2:0,0,0,0);
 if(n==318)return call(91,a,b,c,0,0,0);
 return -38;
}
