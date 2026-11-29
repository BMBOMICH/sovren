/* PID 1 of the ARM64 seccomp qualification initramfs. */
#include <stdio.h>
#include <stdlib.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <sys/utsname.h>
#include <unistd.h>
int main(void) {
    const char *names[] = {"/none", "/fs", "/net", "/both", "/none-raw", "/fs-raw", "/net-raw", "/both-raw"};
    setvbuf(stdout, NULL, _IONBF, 0);
    struct utsname host;
    if (uname(&host) != 0) return 2;
    printf("SOVREN-KERNEL %s %s\n", host.machine, host.release);
    for (size_t i=0; i<sizeof names/sizeof names[0]; ++i) {
        printf("SOVREN-CASE %s\n", names[i]+1);
        pid_t pid = fork(); int status = 0;
        if (pid == 0) {execl(names[i], names[i], (char *)NULL); _exit(127);}
        if (pid < 0 || waitpid(pid,&status,0) != pid || !WIFEXITED(status)) puts("SOVREN-STATUS error");
        else printf("SOVREN-STATUS %d\n", WEXITSTATUS(status));
    }
    puts("SOVREN-GUEST-DONE");
    sync(); reboot(RB_POWER_OFF); return 1;
}
