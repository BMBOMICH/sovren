#include <stdio.h>
#include <stdlib.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#include <string.h>

int main(void) {
    const char *names[] = {"aslr", "unmodified", "write-rx-denied", "write-rx-control",
                          "exec-stack-denied", "exec-stack-control", "exec-rw-denied", "exec-rw-control",
                          "secret-default", "secret-net-only", "secret-fs-only", "secret-allowed"};
    struct rlimit core = {0, 0};
    struct utsname host;
    if (setrlimit(RLIMIT_CORE, &core) || uname(&host)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    printf("SOVREN-KERNEL %s %s\n", host.machine, host.release);
    for (size_t i = 0; i < sizeof names / sizeof names[0]; ++i) {
        int samples = i == 0 ? 8 : 1;
        for (int sample = 0; sample < samples; ++sample) {
            char path[80];
            int status = 0;
            snprintf(path, sizeof path, "/%s", names[i]);
            printf("SOVREN-CASE %s %d\n", names[i], sample);
            pid_t pid = fork();
            if (pid == 0) {
                if (strcmp(names[i], "secret-net-only") == 0)
                    execl(path, path, "--allow-net", (char *)NULL);
                else if (strcmp(names[i], "secret-fs-only") == 0)
                    execl(path, path, "--allow-fs", (char *)NULL);
                else if (strcmp(names[i], "secret-allowed") == 0)
                    execl(path, path, "--allow-net", "--allow-fs", (char *)NULL);
                else
                    execl(path, path, (char *)NULL);
                _exit(127);
            }
            if (pid < 0 || waitpid(pid, &status, 0) != pid) return 3;
            int code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
            printf("SOVREN-STATUS %d\n", code);
        }
    }
    puts("SOVREN-GUEST-DONE");
    sync();
    reboot(RB_POWER_OFF);
    return 4;
}
