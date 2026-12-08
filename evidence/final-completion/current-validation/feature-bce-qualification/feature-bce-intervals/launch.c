/* Fresh exec-to-reap timing. Run under a bounded, CPU-pinned supervisor. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long long now_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
    return (long long)t.tv_sec * 1000000000 + t.tv_nsec;
}
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    int runs = atoi(argv[1]);
    if (runs < 1 || runs > 101) return 2;
    /* Redirect once before timing; the child inherits these descriptors. */
    int fd = open("/dev/null", O_WRONLY), output = dup(1);
    if (fd < 0 || output < 0 || dup2(fd, 1) < 0 || dup2(fd, 2) < 0) return 2;
    close(fd);
    FILE *report = fdopen(output, "w");
    if (!report) return 2;
    fprintf(report, "[");
    for (int i = -2; i < runs; ++i) {
        long long start = now_ns();
        pid_t child = vfork();
        /* No child-side work is allowed between vfork and exec/_exit. */
        if (child == 0) { execv(argv[2], argv + 2); _exit(127); }
        if (child < 0) return 2;
        int status;
        if (waitpid(child, &status, 0) < 0 || !WIFEXITED(status) || WEXITSTATUS(status)) return 1;
        long long elapsed = now_ns() - start;
        if (i >= 0) fprintf(report, "%s%lld", i ? "," : "", elapsed);
    }
    fprintf(report, "]\n");
    return 0;
}
