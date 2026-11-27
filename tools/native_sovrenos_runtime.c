/* Linux-shaped Sovren services over the sovrenos kernel ABI.
 * Numbers and structure layout are checked against pinned vendor headers
 * (tools/bsd_abi.json) and SovrenOS abi/syscalls.sov.
 * Hand-maintained native INT 0x80 bridge; never Linux syscall instructions.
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
 __asm__ volatile("int $0x80"
  : "=a"(result) : "a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9)
  : "rcx","r11","cc","memory");
 return (I)result;
}
static I call(U n,U a,U b,U c,U d,U e,U f) {
 return raw(n,a,b,c,d,e,f);
}
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f) {
 if(n==0)return call(11,a,b,c,d,e,f);
 if(n==1)return call(12,a,b,c,d,e,f);
 if(n==3)return call(13,a,b,c,d,e,f);
 if(n==9) {
  /* Native MMAP_ANON takes length, not Linux's six mmap arguments. */
  if(a || (d & 0x22)!=0x22 || e!=(U)-1 || f || c!=3)return -22;
  return call(18,b,0,0,0,0,0);
 }
 if(n==10)return call(34,a,b,c,d,e,f);
 if(n==25)return call(39,a,b,c,d,0,0);
 if(n==11)return call(19,a,b,c,d,e,f);
 if(n==22)return call(21,a,b,c,d,e,f);
 if(n==28)return call(35,a,b,c,d,e,f);
 if(n==39)return call(45,a,b,c,d,e,f);
 if(n==57)return call(4,a,b,c,d,e,f);
 if(n==231)return call(60,a,0,0,0,0,0);
 if(n==60)return call(60,a,b,c,d,e,f);
 if(n==62)return call(51,a,b,c,d,e,f);
 if(n==83)return call(66,a,b,c,d,e,f);
 if(n==87)return call(67,a,b,c,d,e,f);
 if(n==149)return call(37,a,b,c,d,e,f);
 if(n==186)return call(45,a,b,c,d,e,f);
 return -38; /* Native ENOSYS; never invent success for unmapped services. */
}
H I _sov_sovrenos_syscall(U n,U a,U b,U c,U d,U e,U f) {
 return bp_dispatch(n,a,b,c,d,e,f);
}
