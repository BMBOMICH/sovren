/* Independent MENUET64 verification loader for QEMU x86-64 user execution.
 * Original image bytes execute unchanged. Linux's protection fault on the
 * native INT 0x60 instruction rendezvous models Menuet's documented kernel
 * interface. This does not establish native MenuetOS deployment support.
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
#include <ucontext.h>
#include <unistd.h>
typedef uint64_t U;
struct Allocation {void *p;U n;struct Allocation *next;};
static struct Allocation *allocations;static U text_y=20,live_bytes,allocation_count,image_end;
static volatile sig_atomic_t in_fault;
static U last_pc,last_call,call_count,last_a,last_b;
static void sample(int sig,siginfo_t*info,void*ctx){
 (void)sig;(void)info;ucontext_t*u=ctx;
 dprintf(2,"guest sample: pc=%llx calls=%llu last=%llu a=%llu b=%llu last_pc=%llx live=%llu allocations=%llu handler=%d\n",(unsigned long long)u->uc_mcontext.gregs[REG_RIP],(unsigned long long)call_count,(unsigned long long)last_call,(unsigned long long)last_a,(unsigned long long)last_b,(unsigned long long)last_pc,(unsigned long long)live_bytes,(unsigned long long)allocation_count,in_fault);
 alarm(5);
}
static U menuet_error(int e){switch(e){case ENOENT:return 5;case ENOTDIR:return 6;case EIO:return 10;case ENOSPC:return 18;case EROFS:return 12;case EISDIR:return 14;case EEXIST:return 16;default:return 21;}}
static U dispatch(U n,U a,U b,U c,U d,U e,U*second){
 if(n==512)_exit(0);
 if(n==0)return 0; /* Window creation is modeled; this runner has no GUI. */
 if(n==4){
  if(!(e&(1ULL<<60))||c<text_y||(c-text_y)%14)_exit(125);
  for(U i=text_y;i<c;i+=14)if(write(1,"\n",1)!=1)_exit(125);
  size_t count=strlen((char*)a);if(write(1,(void*)a,count)!=(ssize_t)count)_exit(125);text_y=c;return 0;
 }
 if(n==63){if(a!=1&&a!=3)_exit(125);*second=0;return 0;}
 if(n==111)return getpid();
 if(n==64){
  if(a==2){if(b>1024ULL*1024*1024-live_bytes){dprintf(2,"verification allocation limit: request=%llu live=%llu count=%llu\n",(unsigned long long)b,(unsigned long long)live_bytes,(unsigned long long)allocation_count);return 1;}void*p=malloc(b);if(!p)return 1;struct Allocation*r=malloc(sizeof(*r));if(!r){free(p);return 1;}*r=(struct Allocation){p,b,allocations};allocations=r;live_bytes+=b;allocation_count++;return (U)p;}
  if(a==3){struct Allocation **r=&allocations;while(*r&&(*r)->p!=(void*)b)r=&(*r)->next;if(!*r)return 1;struct Allocation*old=*r;*r=old->next;live_bytes-=old->n;allocation_count--;free(old->p);free(old);return 0;}
  if(a==4){if(!b){U count=0;for(struct Allocation*r=allocations;r;r=r->next)count++;return count;}if(b==1)return 0;U index=(b-2)/2;struct Allocation*r=allocations;while(r&&index--)r=r->next;return r?(b%2?r->n:(U)r->p):0;}
  _exit(125);
 }
 if(n==58){
  *second=0;
  if(a==0){int fd=open((char*)e,O_RDONLY);if(fd<0)return menuet_error(errno);struct stat s;if(fstat(fd,&s)){U error=menuet_error(errno);close(fd);return error;}*second=s.st_size;if(c&&d){U bytes=c*512;if(c>SIZE_MAX/512){close(fd);return 20;}memset((void*)d,0,bytes);ssize_t got=pread(fd,(void*)d,bytes,b*512);if(got<0){U error=menuet_error(errno);close(fd);return error;}}close(fd);return 0;}
  if(a==1){int fd=open((char*)e,O_WRONLY|O_CREAT|O_EXCL,0666);if(fd<0)return menuet_error(errno);U done=0;while(done<c){ssize_t wrote=write(fd,(void*)(d+done),c-done);if(wrote<=0){U error=menuet_error(errno);close(fd);return error;}done+=wrote;}if(close(fd))return menuet_error(errno);return 0;}
  if(a==2)return unlink((char*)e)?menuet_error(errno):0;
  _exit(125);
 }
 _exit(125);
}
static void fault(int sig,siginfo_t*info,void*ctx){
 (void)sig;(void)info;ucontext_t *u=ctx;greg_t*r=u->uc_mcontext.gregs;
 U at=r[REG_RIP];if(at>=image_end-2){dprintf(2,"fault outside image: pc=%llx address=%p\n",(unsigned long long)at,info->si_addr);_exit(125);}
 if(in_fault){dprintf(2,"nested verification fault: pc=%llx address=%p prior_pc=%llx syscall=%llu\n",(unsigned long long)at,info->si_addr,(unsigned long long)last_pc,(unsigned long long)last_call);_exit(125);}
 in_fault=1;last_pc=at;last_call=r[REG_RAX];
 call_count++;last_a=r[REG_RBX];last_b=r[REG_RCX];
 unsigned char*pc=(void*)at;if(pc[0]!=0xcd||pc[1]!=0x60){dprintf(2,"unmodeled fault at %llx address=%p\n",(unsigned long long)at,info->si_addr);_exit(125);}
 U second=r[REG_RBX];U ret=dispatch(r[REG_RAX],r[REG_RBX],r[REG_RCX],r[REG_RDX],r[REG_R8],r[REG_R9],&second);
 r[REG_RAX]=ret;r[REG_RBX]=second;r[REG_RIP]+=2;
 in_fault=0;
}
extern void enter_menuet(U entry,U stack);
int main(int argc,char**argv){
 if(argc<2)return 125;int fd=open(argv[1],O_RDONLY);struct stat s;if(fd<0||fstat(fd,&s)||s.st_size<64)return 125;
 unsigned char *raw=malloc(s.st_size);if(read(fd,raw,s.st_size)!=s.st_size)return 125;close(fd);
 U *h=(void*)raw;if(memcmp(raw,"MENUET64",8)||h[1]!=1||h[3]!=(U)s.st_size||h[2]<64||h[2]>=h[3]||h[4]>=0xf000000||h[6]<h[3]||h[6]+8192>=h[5]||h[5]>=h[4])return 125;
 U n=(h[4]+4095)&~4095ULL,entry=h[2],stack=h[5],param=h[6];image_end=h[3];
 void *mapped=mmap(0,n,7,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0);if(mapped==MAP_FAILED){perror("Menuet map");return 125;}
 memcpy(mapped,raw,s.st_size);free(raw);
 unsigned char *p=(void*)param;U used=0;
 for(int i=2;i<argc;i++){size_t count=strlen(argv[i]);if(used+count+4>8192)return 125;if(i>2)p[used++]=' ';p[used++]='"';memcpy(p+used,argv[i],count);used+=count;p[used++]='"';}p[used]=0;
 void *alt=mmap(0,4*1024*1024,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(alt==MAP_FAILED)return 125;
 stack_t st={.ss_sp=alt,.ss_size=4*1024*1024};if(sigaltstack(&st,0))return 125;
 struct sigaction sa={.sa_sigaction=fault,.sa_flags=SA_SIGINFO|SA_ONSTACK|SA_NODEFER};sigemptyset(&sa.sa_mask);if(sigaction(SIGSEGV,&sa,0))return 125;
 if(getenv("SOVREN_GUEST_DIAGNOSTIC")){struct sigaction ds={.sa_sigaction=sample,.sa_flags=SA_SIGINFO|SA_ONSTACK};sigemptyset(&ds.sa_mask);sigaction(SIGALRM,&ds,0);alarm(5);}
 enter_menuet(entry,stack);return 125;
}
