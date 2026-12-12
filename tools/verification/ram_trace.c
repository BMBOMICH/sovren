#define _GNU_SOURCE
#include <sys/ptrace.h>
#include <sys/wait.h>
#include <sys/uio.h>
#include <sys/user.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/resource.h>
#include <elf.h>
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#define MAXP 64
#define MAXS 128
struct sample {unsigned long vm,rss,pss,uss,anon,heap,stack,hwm,vpeak,anonrss,filemap;};
struct stage {pid_t pid;char exe[256];struct sample peak,last;unsigned long syscalls,initial_sp,low,paintlo,painthi,painted,steps,stack_sample_peak;int paint_ok,expanded;};
struct process {pid_t pid;int stage,alive;};
static struct process ps[MAXP];static struct stage stages[MAXS];static int np,ns,paint,failed;
static struct sample tree;
static unsigned long pgsz;
static int hwm_reset_failures;
static void reset_hwm(pid_t pid){char p[64];snprintf(p,sizeof p,"/proc/%d/clear_refs",pid);int fd=open(p,O_WRONLY);if(fd<0){hwm_reset_failures++;return;}if(write(fd,"5",1)!=1)hwm_reset_failures++;close(fd);}

static unsigned long mx(unsigned long a,unsigned long b){return a>b?a:b;}
static int procidx(pid_t pid){for(int i=0;i<np;i++)if(ps[i].pid==pid)return i;if(np==MAXP)exit(3);int k=np++;ps[k]=(struct process){.pid=pid,.stage=-1,.alive=1};return k;}
static void maxsample(struct sample*a,struct sample b){a->vm=mx(a->vm,b.vm);a->vpeak=mx(a->vpeak,b.vpeak);a->anonrss=mx(a->anonrss,b.anonrss);a->filemap=mx(a->filemap,b.filemap);a->rss=mx(a->rss,b.rss);a->pss=mx(a->pss,b.pss);a->uss=mx(a->uss,b.uss);a->anon=mx(a->anon,b.anon);a->heap=mx(a->heap,b.heap);a->stack=mx(a->stack,b.stack);a->hwm=mx(a->hwm,b.hwm);}
static struct sample readsample(pid_t pid,unsigned long *sl,unsigned long *sh){
 struct sample a={0};char path[64],line[1024];snprintf(path,sizeof path,"/proc/%d/smaps",pid);FILE*f=fopen(path,"r");
 unsigned long lo=0,hi=0;char perms[8],name[768];int region=0;
 if(f){while(fgets(line,sizeof line,f)){
  unsigned long off,inode;unsigned int ma,mi;int at=0;
  if(sscanf(line,"%lx-%lx %7s %lx %x:%x %lu %n",&lo,&hi,perms,&off,&ma,&mi,&inode,&at)==7){
   name[0]=0;if(at>0)snprintf(name,sizeof name,"%s",line+at);name[strcspn(name,"\n")]=0;
   char *p=name;while(*p==' ')p++;
   a.vm+=hi-lo;if(inode||!strchr(perms,'w'))a.filemap+=hi-lo;region=0;
   if(strstr(p,"[heap]")){a.heap+=hi-lo;region=1;}
   if(strstr(p,"[stack]")){a.stack+=hi-lo;*sl=lo;*sh=hi;region=2;}
   if((!*p||strstr(p,"[anon"))&&strchr(perms,'w'))a.anon+=hi-lo;
   (void)region;
  }else{
   unsigned long n;
   if(sscanf(line,"Rss: %lu kB",&n)==1)a.rss+=n*1024;else if(sscanf(line,"Anonymous: %lu kB",&n)==1)a.anonrss+=n*1024;
   else if(sscanf(line,"Pss: %lu kB",&n)==1)a.pss+=n*1024;
   else if(sscanf(line,"Private_Clean: %lu kB",&n)==1)a.uss+=n*1024;
   else if(sscanf(line,"Private_Dirty: %lu kB",&n)==1)a.uss+=n*1024;
  }
 }fclose(f);}
 snprintf(path,sizeof path,"/proc/%d/status",pid);f=fopen(path,"r");if(f){while(fgets(line,sizeof line,f)){unsigned long n;if(sscanf(line,"VmHWM: %lu kB",&n)==1)a.hwm=n*1024;else if(sscanf(line,"VmPeak: %lu kB",&n)==1)a.vpeak=n*1024;}fclose(f);}return a;
}
static unsigned long getsp(pid_t pid){
#ifdef __aarch64__
 struct {uint64_t r[31],sp,pc,pstate;} regs;
 struct iovec v={&regs,sizeof regs};if(ptrace(PTRACE_GETREGSET,pid,(void*)NT_PRSTATUS,&v))return 0;return regs.sp;
#else
 struct user_regs_struct regs;if(ptrace(PTRACE_GETREGS,pid,0,&regs))return 0;return regs.rsp;
#endif
}
static void paintstack(pid_t pid,struct stage*s){
 unsigned long lo=0,hi=0;readsample(pid,&lo,&hi);unsigned long sp=getsp(pid);
 s->initial_sp=sp;s->low=sp;s->paintlo=lo;s->painthi=sp&~7ul;
 if(!lo||s->painthi<lo||s->painthi-lo>1048576)return;
 char path[64];snprintf(path,sizeof path,"/proc/%d/mem",pid);int fd=open(path,O_RDWR);if(fd<0)return;
 unsigned char data[4096];for(int i=0;i<4096;i++)data[i]=(unsigned char)(0xa5^(i*73));
 int ok=1;for(unsigned long at=lo;at<s->painthi;){size_t n=s->painthi-at;if(n>sizeof data)n=sizeof data;if(pwrite(fd,data,n,at)!=(ssize_t)n){ok=0;break;}at+=n;}
 close(fd);s->paint_ok=ok;s->painted=s->painthi-lo;
}
static void scanstack(pid_t pid,struct stage*s,unsigned long maplo){
 unsigned long sp=getsp(pid);if(sp){s->low=s->low? (sp<s->low?sp:s->low):sp;s->stack_sample_peak=mx(s->stack_sample_peak,s->initial_sp>sp?s->initial_sp-sp:0);}
 if(!paint||!s->paint_ok)return;
 if(maplo && maplo<s->paintlo){s->expanded=1;s->low=maplo;}
 char path[64];snprintf(path,sizeof path,"/proc/%d/mem",pid);int fd=open(path,O_RDONLY);if(fd<0)return;
 unsigned char data[4096];for(unsigned long at=s->paintlo;at<s->painthi;){size_t n=s->painthi-at;if(n>sizeof data)n=sizeof data;ssize_t k=pread(fd,data,n,at);if(k<=0)break;int found=0;for(ssize_t i=0;i<k;i++)if(data[i]!=(unsigned char)(0xa5^(i*73))){unsigned long p=at+i;if(p<s->low)s->low=p;found=1;break;}if(found)break;at+=k;}close(fd);
}
static void observe(pid_t pid,int pi){
 if(ps[pi].stage<0)return;
 struct stage*s=&stages[ps[pi].stage];unsigned long lo=0,hi=0;struct sample a=readsample(pid,&lo,&hi);s->last=a;maxsample(&s->peak,a);s->steps++;
 if(!s->initial_sp){s->initial_sp=getsp(pid);s->low=s->initial_sp;}
 scanstack(pid,s,lo);
 struct sample sum={0};for(int i=0;i<np;i++)if(ps[i].alive&&ps[i].stage>=0){unsigned long l=0,h=0;struct sample b=(ps[i].pid==pid?a:readsample(ps[i].pid,&l,&h));sum.vm+=b.vm;sum.vpeak+=b.vpeak;sum.rss+=b.rss;sum.pss+=b.pss;sum.uss+=b.uss;sum.anon+=b.anon;sum.heap+=b.heap;sum.stack+=b.stack;sum.hwm+=b.hwm;}maxsample(&tree,sum);
}
static void printsample(FILE*f,struct sample a){fprintf(f,"{\"mapped_bytes\":%lu,\"mapped_pages\":%lu,\"rss_bytes\":%lu,\"pss_bytes\":%lu,\"uss_bytes\":%lu,\"anonymous_rw_mapping_bytes\":%lu,\"brk_heap_mapping_bytes\":%lu,\"stack_mapping_bytes\":%lu,\"kernel_VmHWM_bytes\":%lu,\"kernel_VmPeak_bytes\":%lu,\"anonymous_resident_bytes\":%lu,\"file_or_readonly_mapping_bytes\":%lu}",a.vm,a.vm/pgsz,a.rss,a.pss,a.uss,a.anon,a.heap,a.stack,a.hwm,a.vpeak,a.anonrss,a.filemap);}
int main(int argc,char**argv){
 if(argc<4)return 2;
 paint=atoi(argv[1]);pgsz=sysconf(_SC_PAGESIZE);FILE*result=fopen(argv[2],"w");if(!result)return 2;
 pid_t child=fork();if(child<0)return 2;if(!child){
  int fd=open("/dev/null",O_WRONLY);dup2(fd,1);close(fd);ptrace(PTRACE_TRACEME,0,0,0);raise(SIGSTOP);execv(argv[3],argv+3);_exit(127);
 }
 int status;waitpid(child,&status,0);procidx(child);
 long opts=PTRACE_O_TRACESYSGOOD|PTRACE_O_TRACEEXEC|PTRACE_O_TRACEFORK|PTRACE_O_TRACEVFORK|PTRACE_O_TRACECLONE|PTRACE_O_TRACEEXIT|PTRACE_O_EXITKILL;
 if(ptrace(PTRACE_SETOPTIONS,child,0,opts)){perror("ptrace options");return 3;}ptrace(PTRACE_SYSCALL,child,0,0);
 int root_rc=-999;
 while(1){
  pid_t pid=waitpid(-1,&status,__WALL);if(pid<0){if(errno==EINTR)continue;break;}
  int i=procidx(pid);
  if(WIFEXITED(status)||WIFSIGNALED(status)){ps[i].alive=0;if(pid==child)root_rc=WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);continue;}
  if(!WIFSTOPPED(status))continue;
  int sig=WSTOPSIG(status),event=(unsigned)status>>16;
  if(sig==(SIGTRAP|0x80)&&ps[i].stage>=0){struct{unsigned char op,pad[3];unsigned int arch;unsigned long long ip,sp,nr,args[6];}info={0};if(ptrace(0x420e,pid,sizeof(info),&info)>0&&info.op==1)stages[ps[i].stage].syscalls++;}
  if(event==PTRACE_EVENT_EXEC){
   if(ns==MAXS)return 3;
   int st=ns++;ps[i].stage=st;stages[st].pid=pid;char path[64];snprintf(path,sizeof path,"/proc/%d/exe",pid);ssize_t n=readlink(path,stages[st].exe,sizeof stages[st].exe-1);if(n>0)stages[st].exe[n]=0;
   reset_hwm(pid);if(paint)paintstack(pid,&stages[st]);
   observe(pid,i);
  }else if(event==PTRACE_EVENT_FORK||event==PTRACE_EVENT_VFORK||event==PTRACE_EVENT_CLONE){
   unsigned long next=0;ptrace(PTRACE_GETEVENTMSG,pid,0,&next);int j=procidx(next);if(ns==MAXS)return 3;int st=ns++;ps[j].stage=st;stages[st].pid=next;if(ps[i].stage>=0)snprintf(stages[st].exe,sizeof stages[st].exe,"%s",stages[ps[i].stage].exe);
   observe(pid,i);
  }else if(event==PTRACE_EVENT_EXIT||sig==SIGSTOP||sig==(SIGTRAP|0x80))observe(pid,i);
  int deliver=(!event&&sig!=SIGTRAP&&sig!=(SIGTRAP|0x80)&&sig!=SIGSTOP)?sig:0;
  if(ptrace(PTRACE_SYSCALL,pid,0,deliver)&&errno!=ESRCH)failed=1;
 }
 fprintf(result,"{\"schema\":1,\"mode\":\"%s\",\"root_rc\":%d,\"page_bytes\":%lu,\"tracer_error\":%s,\"process_count\":%d,\"tree_observed_peak\":",paint?"stack-paint":"resident",root_rc,pgsz,failed?"true":"false",np);printsample(result,tree);fprintf(result,",\"stages\":[");
 for(int i=0;i<ns;i++){struct stage*s=&stages[i];if(i)fputc(',',result);fprintf(result,"{\"pid\":%d,\"image\":\"",s->pid);for(char*p=s->exe;*p;p++){if(*p=='"'||*p==92)fputc(92,result);if(*p>=32)fputc(*p,result);}fprintf(result,"\",\"samples\":%lu,\"syscall_entries\":%lu,\"peak\":",s->steps,s->syscalls);printsample(result,s->peak);fprintf(result,",\"last\":");printsample(result,s->last);fprintf(result,",\"entry_sp\":%lu,\"syscall_boundary_stack_depth_bytes\":%lu,\"painted_bytes\":%lu,\"paint_ok\":%s,\"stack_expanded_below_paint\":%s,\"stack_write_highwater_bytes\":%lu}",s->initial_sp,s->stack_sample_peak,s->painted,s->paint_ok?"true":"false",s->expanded?"true":"false",s->initial_sp>s->low?s->initial_sp-s->low:0);}
 fprintf(result,"],\"hwm_reset_failures\":%d}\n",hwm_reset_failures);fclose(result);return failed||root_rc?1:0;
}
