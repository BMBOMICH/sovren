/* Actual kernel short writev and EINTR/EIO injection for the static compiler. */
#include <sys/ptrace.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/user.h>
#include <unistd.h>
#include <signal.h>
#include <errno.h>
#include <string.h>
#include <stdio.h>
int main(int argc,char **argv) {
    if(argc<3) return 2;
    pid_t pid=fork();
    if(pid<0) return 2;
    if(!pid) {
        if(ptrace(PTRACE_TRACEME,0,0,0)<0) _exit(126);
        raise(SIGSTOP); execvp(argv[2],argv+2); _exit(127);
    }
    int status,entering=1,injected=0,override=0,restore=0;
    int stdout_mode=!strncmp(argv[1],"stdout-",7);
    const char *mode=stdout_mode?argv[1]+7:argv[1];
    unsigned long slot=0,old_length=0,old_count=0;
    if(waitpid(pid,&status,0)<0) return 2;
    if(ptrace(PTRACE_SETOPTIONS,pid,0,PTRACE_O_TRACESYSGOOD|PTRACE_O_EXITKILL)<0) return 125;
    if(ptrace(PTRACE_SYSCALL,pid,0,0)<0) return 125;
    for(;;) {
        if(waitpid(pid,&status,0)<0) { if(errno==EINTR) continue; return 125; }
        if(WIFEXITED(status)) {
            if(!injected) fprintf(stderr,"no matching syscall; child exited %d\n",WEXITSTATUS(status));
            return injected?WEXITSTATUS(status):125;
        }
        if(WIFSIGNALED(status)) return 128+WTERMSIG(status);
        if(!WIFSTOPPED(status)) continue;
        int sig=WSTOPSIG(status),deliver=0;
        if(sig==(SIGTRAP|0x80)) {
            struct user_regs_struct r;
            if(ptrace(PTRACE_GETREGS,pid,0,&r)<0) return 125;
            if(entering&&!injected&&(stdout_mode?(r.orig_rax==1&&r.rdi==1&&r.rdx>1):(r.orig_rax==20&&r.rdi>2))) {
                injected=1;
                if(!strcmp(mode,"short")) {
                    if(stdout_mode) {
                    if(r.rdx<2) return 125;
                    old_count=r.rdx;r.rdx=1;restore=2;
                    } else {
                    slot=r.rsi+8; errno=0;
                    old_length=(unsigned long)ptrace(PTRACE_PEEKDATA,pid,(void*)slot,0);
                    if(errno||old_length<8) return 125;
                    old_count=r.rdx;r.rdx=1;restore=1;
                    if(ptrace(PTRACE_POKEDATA,pid,(void*)slot,(void*)7)<0) return 125;
                    }
                } else {
                    override=!strcmp(mode,"eintr")?EINTR:EIO;
                    r.orig_rax=(unsigned long)-1;
                }
                if(ptrace(PTRACE_SETREGS,pid,0,&r)<0) return 125;
            } else if(!entering) {
                if(restore) {
                    if(restore==1&&ptrace(PTRACE_POKEDATA,pid,(void*)slot,(void*)old_length)<0) return 125;
                    r.rdx=old_count;restore=0;
                    if(ptrace(PTRACE_SETREGS,pid,0,&r)<0) return 125;
                }
                if(override) {
                    r.rax=(unsigned long)-override;override=0;
                    if(ptrace(PTRACE_SETREGS,pid,0,&r)<0) return 125;
                }
            }
            entering=!entering;
        } else if(sig!=SIGTRAP&&sig!=SIGSTOP) {
            if(sig==SIGSEGV) {
                struct user_regs_struct r;
                if(ptrace(PTRACE_GETREGS,pid,0,&r)==0)
                    fprintf(stderr,"fault rip=%llx rsi=%llx rdi=%llx rdx=%llx rcx=%llx rsp=%llx r9=%llx\n",r.rip,r.rsi,r.rdi,r.rdx,r.rcx,r.rsp,r.r9);
            }
            deliver=sig;
        }
        if(ptrace(PTRACE_SYSCALL,pid,0,deliver)<0) return 125;
    }
}
