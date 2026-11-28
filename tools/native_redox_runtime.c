/* Native Redox syscall API 0.5.4. See the adjacent pinned source and MIT license.
 * Argument slices, Map and Stat are translated explicitly. This bridge targets
 * the documented 0.5.4 API, not the newer scheme-v2 process ABI.
 */
typedef unsigned long long U;typedef long long I;typedef unsigned int D;typedef unsigned short W;typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
#include "abi/redox-0.5.4/native_constants.h"
static I call(U n,U a,U b,U c,U d,U e,U f) {
 register U r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;U out;
 __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","cc","memory");return (I)out;
}
static U length(U a){if(!a)return 0;U n=0;while(((B*)a)[n])n++;return n;}
static U openflags(U f,U mode){
 U out=((f&3)+1)<<16;
 if(f&64)out|=0x02000000;if(f&128)out|=0x08000000;if(f&512)out|=0x04000000;
 if(f&1024)out|=0x00080000;if(f&2048)out|=0x00040000;
 if(f&65536)out|=0x10000000;if(f&131072)out|=0x80000000;if(f&524288)out|=0x01000000;
 return out|(mode&4095);
}
static I open(U path,U flags,U mode){return call(SYS_OPEN,path,length(path),openflags(flags,mode),0,0,0);}
static U prot(U p){return ((p&1)?0x40000:0)|((p&2)?0x20000:0)|((p&4)?0x10000:0);}
static I stat(U n,U a,U b,U c,U f){
 U path=n==262?b:a;I fd;
 if(n==262 && (f&~0x1100ULL))return -22;
 if(n==262 && !path)return -14;
 if(n==262 && !*(B*)path && (f&0x1000))fd=(I)a;
 else if(n==5)fd=(I)a;
 else {
  if(!path)return -14;
  if(n==262 && (I)a!=-100 && *(B*)path!='/')return -95;
  U flags=0x20000000ULL; /* O_STAT: metadata access, no file contents. */
  if(n==6 || (n==262 && (f&0x100)))flags|=0xc0000000ULL; /* O_SYMLINK | O_NOFOLLOW. */
  fd=call(SYS_OPEN,path,length(path),flags,0,0,0);
 }
 if(fd<0)return fd;
 B native[104]={0};I r=call(SYS_FSTAT,(U)fd,(U)native,sizeof(native),0,0,0);
 if(n!=5 && !(n==262 && !*(B*)path && (f&0x1000)))call(SYS_CLOSE,(U)fd,0,0,0,0,0);if(r<0)return r;
 B*out=(B*)(n==262?c:b);if(!out)return -14;for(U i=0;i<144;i++)out[i]=0;
 U*q=(U*)out;U*s=(U*)native;q[0]=s[0];q[1]=s[1];q[2]=*(D*)(native+20);
 *(D*)(out+24)=*(W*)(native+16);*(D*)(out+28)=*(D*)(native+24);*(D*)(out+32)=*(D*)(native+28);
 q[6]=s[4];q[7]=*(D*)(native+40);q[8]=s[6];
 q[9]=s[9];q[10]=*(D*)(native+80);q[11]=s[7];q[12]=*(D*)(native+64);q[13]=s[11];q[14]=*(D*)(native+96);return 0;
}
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f){
 if(n==0)return call(SYS_READ,a,b,c,0,0,0);
 if(n==1)return call(SYS_WRITE,a,b,c,0,0,0);
 if(n==2)return open(a,b,c);
 if(n==257){if((I)a!=-100 && b && *(B*)b!='/')return -95;return open(b,c,d);}
 if(n==3)return call(SYS_CLOSE,a,0,0,0,0,0);
 if(n==4||n==5||n==6||n==262)return stat(n,a,b,c,d);
 if(n==8)return call(SYS_LSEEK,a,b,c,0,0,0);
 if(n==9){struct {U offset,size,flags,address;} map={f,b,prot(c)|(d&3),a};
  if(d&16)map.flags|=4;
  return call(SYS_FMAP,(d&32)?(U)-1:e,(U)&map,sizeof(map),0,0,0);}
 if(n==10)return call(SYS_MPROTECT,a,b,prot(c),0,0,0);
 if(n==11)return call(SYS_FUNMAP,a,b,0,0,0,0);
 if(n==35)return call(SYS_NANOSLEEP,a,b,0,0,0,0);
 if(n==39||n==186)return call(SYS_GETPID,0,0,0,0,0,0);
 if(n==60||n==231)return call(SYS_EXIT,a,0,0,0,0,0);
 if(n==61)return call(SYS_WAITPID,a,b,c,0,0,0);
 if(n==62)return call(SYS_KILL,a,b,0,0,0,0);
 if(n==72)return call(SYS_FCNTL,a,b,c,0,0,0);
 if(n==74||n==75)return call(SYS_FSYNC,a,0,0,0,0,0);
 if(n==77)return call(SYS_FTRUNCATE,a,b,0,0,0,0);
 if(n==90){I fd=open(a,0,0);if(fd<0)return fd;I r=call(SYS_FCHMOD,fd,b,0,0,0,0);call(SYS_CLOSE,fd,0,0,0,0,0);return r;}
 if(n==91)return call(SYS_FCHMOD,a,b,0,0,0,0);
 if(n==228)return call(SYS_CLOCK_GETTIME,a,b,0,0,0,0);
 return -38;
}
H I _sov_redox_syscall(U n,U a,U b,U c,U d,U e,U f){return bp_dispatch(n,a,b,c,d,e,f);}
