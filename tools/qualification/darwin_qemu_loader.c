/* Verification runner: executes Apple instructions with QEMU's AArch64 CPU.
 * Only Darwin SVC #0x80 kernel entry instructions become SIGTRAP rendezvous.
 * Compiler instructions and emitted target files retain their original bytes.
 * This is CPU/runtime compatibility evidence, not Apple device validation.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

typedef uint64_t U;
typedef int64_t I;
struct Region {U lo,hi;int prot;};
static struct Region *regions;
static size_t region_count,region_capacity;
int ilp32;
static U syscall_count,last_syscall,last_guest_pc;
static U allocation_sizes[64],allocation_requests[64];
static void sample(int sig,siginfo_t*info,void*context){
 (void)sig;(void)info;ucontext_t*u=context;
 dprintf(2,"guest sample: pc=%llx calls=%llu last=%llu last_pc=%llx regions=%zu\n",(unsigned long long)u->uc_mcontext.pc,(unsigned long long)syscall_count,(unsigned long long)last_syscall,(unsigned long long)last_guest_pc,region_count);
 alarm(5);
}
static void reserve_regions(size_t needed){
 if(needed<=region_capacity)return;
 size_t cap=region_capacity?region_capacity:256;
 while(cap<needed){if(cap>SIZE_MAX/2/sizeof(*regions))_exit(125);cap*=2;}
 void *next=realloc(regions,cap*sizeof(*regions));
 if(!next){perror("verification region allocation");_exit(125);}
 regions=next;region_capacity=cap;
}
static void coalesce_regions(void){
 size_t count=0;
 for(size_t i=0;i<region_count;i++){
  struct Region r=regions[i];
  if(count&&regions[count-1].hi==r.lo&&regions[count-1].prot==r.prot)regions[count-1].hi=r.hi;
  else regions[count++]=r;
 }
 region_count=count;
}
static void add_region(U a,U n,int p){
 size_t lo=0,hi=region_count;
 while(lo<hi){size_t m=lo+(hi-lo)/2;if(regions[m].lo<a)lo=m+1;else hi=m;}
 reserve_regions(region_count+1);
 memmove(regions+lo+1,regions+lo,(region_count-lo)*sizeof(*regions));
 regions[lo]=(struct Region){a,a+n,p};region_count++;
 if(lo&&regions[lo-1].hi==a&&regions[lo-1].prot==p){
  regions[lo-1].hi=a+n;memmove(regions+lo,regions+lo+1,(region_count-lo-1)*sizeof(*regions));region_count--;lo--;
 }
 if(lo+1<region_count&&regions[lo].hi==regions[lo+1].lo&&regions[lo+1].prot==p){
  regions[lo].hi=regions[lo+1].hi;memmove(regions+lo+1,regions+lo+2,(region_count-lo-2)*sizeof(*regions));region_count--;
 }
}
static void change(U a,U n,int p){
 size_t cap=region_count*3+1,count=0;
 struct Region *out=malloc(cap*sizeof(*out));
 if(!out){perror("verification region split");_exit(125);}
 for(size_t i=0;i<region_count;i++){
  struct Region r=regions[i];
  if(r.hi<=a||r.lo>=a+n){out[count++]=r;continue;}
  if(r.lo<a)out[count++]=(struct Region){r.lo,a,r.prot};
  if(p>=0)out[count++]=(struct Region){r.lo>a?r.lo:a,r.hi<a+n?r.hi:a+n,p};
  if(r.hi>a+n)out[count++]=(struct Region){a+n,r.hi,r.prot};
 }
 reserve_regions(count);memcpy(regions,out,count*sizeof(*out));region_count=count;free(out);coalesce_regions();
}
static U round_page(U n){return (n+16383)&~16383ULL;}
static U map_guest(U n,int p){
 U a=ilp32?0x10000000ULL:0x1000000000ULL;n=round_page(n);
 /* The region vector is sorted. A single pass finds the first free gap. */
 for(size_t i=0;i<region_count;i++){
  if(regions[i].hi<=a)continue;
  if(regions[i].lo>=a+n)break;
  a=round_page(regions[i].hi);
 }
 if(!n||a+n<a||(ilp32&&a+n>0x100000000ULL)){
  U total=0;for(size_t i=0;i<region_count;i++)total+=regions[i].hi-regions[i].lo;
  dprintf(2,"verification VA allocation failed: request=%llu candidate=%llx mapped=%llu regions=%zu\n",(unsigned long long)n,(unsigned long long)a,(unsigned long long)total,region_count);
  for(size_t i=0;i<64;i++)if(allocation_requests[i])dprintf(2,"VA histogram: floor=%llx count=%llu requested=%llu\n",(unsigned long long)(1ULL<<i),(unsigned long long)allocation_requests[i],(unsigned long long)allocation_sizes[i]);
  errno=ENOMEM;return -1;
 }
 size_t bucket=0;for(U value=n;value>1;value>>=1)bucket++;allocation_sizes[bucket]+=n;allocation_requests[bucket]++;
 void*r=mmap((void*)a,n,p,MAP_PRIVATE|MAP_ANONYMOUS|MAP_NORESERVE|MAP_FIXED_NOREPLACE,-1,0);
 if(r==MAP_FAILED)return -1;add_region((U)r,n,p);return (U)r;
}
static int open_flags(U f){int p=f&3;if(f&0x200)p|=O_CREAT;if(f&0x400)p|=O_TRUNC;if(f&0x800)p|=O_EXCL;if(f&8)p|=O_APPEND;if(f&4)p|=O_NONBLOCK;return p;}
static int darwin_errno(int e){switch(e){case EAGAIN:return 35;case ENOSYS:return 78;case EOVERFLOW:return 84;case ENAMETOOLONG:return 63;case ELOOP:return 62;default:return e;}}
static void w16(void*p,unsigned v){uint16_t t=v;memcpy(p,&t,2);}
static void w32(void*p,unsigned v){uint32_t t=v;memcpy(p,&t,4);}
static void w64(void*p,U v){memcpy(p,&v,8);}
static I dispatch(U nr,U a,U b,U c,U d,U e,U f,U*second){
 switch(nr){
 case 1:_exit((int)a);
 case 3:return read(a,(void*)b,c);
 case 4:return write(a,(void*)b,c);
 case 5:return open((char*)a,open_flags(b),c);
 case 463:return openat((I)a==-2?AT_FDCWD:(int)a,(char*)b,open_flags(c),d);
 case 6:return close(a);
 case 199:return lseek(a,(I)b,c);
 case 197:{U n=round_page(b);if(!(d&0x1000)){errno=ENOTSUP;return -1;}if(d&16){void*p=mmap((void*)a,n,c,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0);if(p==MAP_FAILED)return -1;change(a,n,-1);add_region(a,n,c);return a;}return (I)map_guest(n,c);}
 case 74:{U n=round_page(b);I r=mprotect((void*)a,n,c);if(!r)change(a,n,c);return r;}
 case 73:{U n=round_page(b);I r=munmap((void*)a,n);if(!r)change(a,n,-1);return r;}
 case 75:return madvise((void*)a,b,c);
 case 78:{U count=(b+16383)/16384;for(U k=0;k<count;k++){U at=a+k*16384;int found=0;for(unsigned i=0;i<region_count;i++)if(at>=regions[i].lo&&at<regions[i].hi){found=1;break;}if(!found){errno=ENOMEM;return -1;}}memset((void*)c,1,count);return 0;}
 case 20:return getpid();
 case 15:return chmod((char*)a,b);
 case 338:case 339:case 340:case 470:{
  struct stat s;I r=nr==339?fstat(a,&s):nr==470?fstatat((I)a==-2?AT_FDCWD:(int)a,(char*)b,&s,d&0x20?AT_SYMLINK_NOFOLLOW:0):nr==340?lstat((char*)a,&s):stat((char*)a,&s);
  if(r<0)return r;unsigned char*p=(void*)(nr==470?c:b);memset(p,0,144);w32(p,s.st_dev);w16(p+4,s.st_mode);w16(p+6,s.st_nlink);w64(p+8,s.st_ino);w32(p+16,s.st_uid);w32(p+20,s.st_gid);w32(p+24,s.st_rdev);w64(p+96,s.st_size);w64(p+104,s.st_blocks);w32(p+112,s.st_blksize);return 0;
 }
 case 336:for(unsigned i=0;i<region_count;i++){struct Region r=regions[i];if(d>=r.lo&&d<r.hi){if(a!=2||c!=7||f<96)break;memset((void*)e,0,96);w32((void*)e,r.prot);w64((void*)(e+80),r.lo);w64((void*)(e+88),r.hi-r.lo);return 96;}}errno=EFAULT;return -1;
 case 116:{struct timespec t;clock_gettime(CLOCK_REALTIME,&t);if(a){if(ilp32){w32((void*)a,t.tv_sec);w32((void*)(a+4),t.tv_nsec/1000);}else{w64((void*)a,t.tv_sec);w32((void*)(a+8),t.tv_nsec/1000);}}clock_gettime(CLOCK_MONOTONIC,&t);*second=(U)t.tv_sec*1000000000+t.tv_nsec;return 0;}
 case (U)-89:w32((void*)a,1);w32((void*)(a+4),1);return 0;
 default:errno=ENOSYS;return -1;
 }
}
static void trap(int signal,siginfo_t*info,void*context){
 (void)signal;(void)info;ucontext_t*u=context;U*r=(U*)u->uc_mcontext.regs;
 if(*(uint32_t*)u->uc_mcontext.pc!=0xd420fc00){I ignored=write(2,"unexpected trap\n",16);(void)ignored;_exit(125);}
 syscall_count++;last_syscall=r[16];last_guest_pc=u->uc_mcontext.pc;
 static U trace_count;
 if(getenv("SOVREN_GUEST_TRACE_ALLOCATION")&&r[16]==197&&r[1]==573440&&trace_count++<3){
  dprintf(2,"allocation caller: lr=%llx fp=%llx\n",(unsigned long long)r[30],(unsigned long long)r[29]);
  U fp=r[29];for(unsigned i=0;i<12&&fp>=0xf0000000&&fp+16<0xf1000000;i++){
   U*q=(void*)fp;dprintf(2,"frame: %llx return=%llx\n",(unsigned long long)fp,(unsigned long long)q[1]);if(q[0]<=fp)break;fp=q[0];
  }
  U sp=u->uc_mcontext.sp;unsigned hits=0;
  for(U at=sp;at<sp+32768&&at+8<0xf1000000&&hits<40;at+=8){U value=*(U*)at;if(value>=0x40004000&&value<0x40200000){dprintf(2,"stack-code: %llx value=%llx\n",(unsigned long long)at,(unsigned long long)value);hits++;}}
 }
 errno=0;U second=r[1];I v=dispatch(r[16],r[0],r[1],r[2],r[3],r[4],r[5],&second);
 if(v<0){r[0]=darwin_errno(errno?errno:EIO);u->uc_mcontext.pstate|=1U<<29;}
 else{r[0]=v;u->uc_mcontext.pstate&=~(1U<<29);}
 r[1]=second;u->uc_mcontext.pc+=4;
}
extern void enter_guest(U entry,U sp,U argc,U argv);
int main(int argc,char**argv){
 if(argc<2)return 125;int fd=open(argv[1],O_RDONLY);struct stat fs;if(fd<0||fstat(fd,&fs))return 125;
 unsigned char*raw=malloc(fs.st_size);if(read(fd,raw,fs.st_size)!=fs.st_size)return 125;close(fd);
 uint32_t*head=(void*)raw;ilp32=head[1]==0x0200000c;U offset=ilp32?28:32,entry=0,text=0;
 for(unsigned i=0;i<head[4];i++){
  uint32_t*cmd=(void*)(raw+offset);
  if(cmd[0]==1||cmd[0]==25){U va,n,fo,sz;int prot;
   if(cmd[0]==1){uint32_t*q=cmd+6;va=q[0];n=q[1];fo=q[2];sz=q[3];prot=q[5];}
   else{U*q=(void*)(cmd+6);va=q[0];n=q[1];fo=q[2];sz=q[3];prot=((uint32_t*)(q+4))[1];}
   if(n&&prot){if(fo+sz>(U)fs.st_size)return 125;U aligned=round_page(n);void*p=mmap((void*)va,aligned,3,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);if(p==MAP_FAILED){perror("load map");return 125;}memcpy(p,raw+fo,sz);
    if(prot&4)for(U at=16384;at+4<=sz;at+=4)if(*(uint32_t*)(raw+fo+at)==0xd4001001)*(uint32_t*)((U)p+at)=0xd420fc00;
    if(mprotect(p,aligned,prot)){perror("load protect");return 125;}add_region(va,aligned,prot);if(!fo)text=va;
   }
  }else if(cmd[0]==0x80000028)memcpy(&entry,cmd+2,8);
  offset+=cmd[1];
 }
 free(raw);if(!entry||!text)return 125;
 void*alt=mmap(0,4*1024*1024,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);stack_t st={.ss_sp=alt,.ss_size=4*1024*1024};sigaltstack(&st,0);
 struct sigaction sa={.sa_sigaction=trap,.sa_flags=SA_SIGINFO|SA_ONSTACK};sigemptyset(&sa.sa_mask);sigaction(SIGTRAP,&sa,0);
 if(getenv("SOVREN_GUEST_DIAGNOSTIC")){struct sigaction ds={.sa_sigaction=sample,.sa_flags=SA_SIGINFO|SA_ONSTACK};sigemptyset(&ds.sa_mask);sigaction(SIGALRM,&ds,0);alarm(5);}
 U stack=ilp32?0xf0000000ULL:0x700000000000ULL,n=16*1024*1024;void*p=mmap((void*)stack,n,3,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);if(p==MAP_FAILED)return 125;add_region(stack,n,3);
 U sp=stack+n-65536,vec=sp+256,strings=vec+8*argc;
 for(int i=1;i<argc;i++){U len=strlen(argv[i])+1;memcpy((void*)strings,argv[i],len);if(ilp32)w32((void*)(vec+(i-1)*4),strings);else w64((void*)(vec+(i-1)*8),strings);strings+=len;}
 enter_guest(text+entry,sp,argc-1,vec);return 125;
}
