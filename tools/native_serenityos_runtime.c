/* Sovren runtime services over the pinned Serenity x86-64 ABI.
 * Native arguments are RDX,RDI,RBX,RSI, not Linux's argument registers.
 * Structs follow tools/abi/serenityos/{Syscall.h,stat.h,types.h}.
 * Unavailable facilities return ENOSYS; no successful service is fabricated.
 */
typedef unsigned long long U; typedef long long I;
typedef unsigned int D; typedef unsigned short W; typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
#include "abi/serenityos/native_constants.h"
static I call(U n,U a,U b,U c,U d) {
 U result;
 __asm__ volatile("syscall" : "=a"(result)
  : "a"(n),"d"(a),"D"(b),"b"(c),"S"(d)
  : "rcx","r11","cc","memory");
 return sr_error((I)result);
}
typedef struct {const B *text;U len;} String;
static String str(U p) {String s={(B*)p,0};if(p)while(s.text[s.len])s.len++;return s;}
static U flags(U f) {
 U out=(f&3)==0?1:(f&3)==1?2:3;
 if(f&64)out|=8;if(f&128)out|=16;if(f&512)out|=64;
 if(f&1024)out|=128;if(f&2048)out|=256;if(f&65536)out|=512;
 if(f&131072)out|=1024;if(f&524288)out|=2048;return out;
}
static I open(U fd,U path,U f,U mode) {
 struct {int fd;String path;int opts;W mode;} p={(int)fd,str(path),(int)flags(f),(W)mode};
 return call(SC_open,(U)&p,0,0,0);
}
static I stat(U n,U a,U b,U c,U f) {
 B native[136]={0};I r;
 if(n==5)r=call(SC_fstat,a,(U)native,0,0);
 else {struct {String path;void*buf;int fd;int follow;} p={str(n==262?b:a),native,n==262?(int)a:-100,(n==6||(f&256))?0:1};r=call(SC_stat,(U)&p,0,0,0);}
 if(r<0)return r;B *out=(B*)(n==262?c:b);if(!out)return -14;
 for(U i=0;i<144;i++)out[i]=0;U*q=(U*)out;U*s=(U*)native;
 q[0]=s[0];q[1]=s[1];q[2]=s[3];*(D*)(out+24)=*(W*)(native+16);
 *(D*)(out+28)=*(D*)(native+32);*(D*)(out+32)=*(D*)(native+36);
 q[5]=s[5];q[6]=s[6];q[7]=s[7];q[8]=s[8];
 for(U i=0;i<6;i++)q[9+i]=s[9+i];return 0;
}
static I stack_page(U addr,U size) {
 U base=0,length=0;I r=call(SC_get_stack_bounds,(U)&base,(U)&length,0,0);
 if(r<0)return r;
 if(addr<base||size>length||addr-base>length-size)return -14;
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

 if(n==65536)return stack_page(a,b);
 if(n==0)return call(SC_read,a,b,c,0);
 if(n==1)return call(SC_write,a,b,c,0);
 if(n==2)return open((U)-100,a,b,c);
 if(n==257)return open(a,b,c,d);
 if(n==3)return call(SC_close,a,0,0,0);
 if(n==4||n==5||n==6||n==262)return stat(n,a,b,c,d);
 if(n==8){I offset=(I)b;I r=call(SC_lseek,a,(U)&offset,c,0);return r<0?r:offset;}
 if(n==9){
  struct {void*addr;U size,alignment;int prot,flags,fd;I offset;String name;} p={(void*)a,b,4096,(int)c,(int)(d&0x33),(int)e,(I)f,{0,0}};
  if(d&0x4000)p.flags|=0x80;
  return call(SC_mmap,(U)&p,0,0,0);
 }
 if(n==10)return call(SC_mprotect,a,b,c,0);
 if(n==11)return call(SC_munmap,a,b,0,0);
 if(n==28){U native=c==4?3:c==3?4:c==1?6:c==2?5:c;if(c>4)return -95;return call(SC_madvise,a,b,native,0);}
 if(n==35){struct {int clock,flags;U req,rem;} p={1,0,a,b};return call(SC_clock_nanosleep,(U)&p,0,0,0);}
 if(n==39||n==186)return call(n==39?SC_getpid:SC_gettid,0,0,0,0);
 if(n==57)return call(SC_fork,0,0,0,0);
 if(n==60||n==231)return call(SC_exit,a,0,0,0);
 if(n==62)return call(SC_kill,a,b,0,0);
 if(n==72)return call(SC_fcntl,a,b,c,0);
 if(n==74||n==75)return call(SC_fsync,a,0,0,0);
 if(n==77)return call(SC_ftruncate,a,b,0,0);
 if(n==82){struct {int oldfd;String oldpath;int newfd;String newpath;} p={-100,str(a),-100,str(b)};return call(SC_rename,(U)&p,0,0,0);}
 if(n==87){String path=str(a);return call(SC_unlink,(U)-100,(U)path.text,path.len,0);}
 if(n==90){struct {int fd;String path;W mode;int follow;} p={-100,str(a),(W)b,1};return call(SC_chmod,(U)&p,0,0,0);}
 if(n==91)return call(SC_fchmod,a,b,0,0);
 if(n==228)return call(SC_clock_gettime,a,b,0,0);
 if(n==318){if(c&~3ULL)return -22;return call(SC_getrandom,a,b,c,0);}
 return -38;
}
H I _sov_serenityos_syscall(U n,U a,U b,U c,U d,U e,U f) {return bp_dispatch(n,a,b,c,d,e,f);}
