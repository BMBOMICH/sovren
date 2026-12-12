/* Count one fresh compiler/program process without timing the Python caller. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long long now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC_RAW, &t))
        return -1;
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}

static long long micros(struct timeval t) {
    return (long long)t.tv_sec * 1000000LL + t.tv_usec;
}

int main(int argc, char **argv) {
    if (argc < 4)
        return 125;
    int out = open(argv[1], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    int err = open(argv[2], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (out < 0 || err < 0)
        return 125;
    long long start = now();
    pid_t child = fork();
    if (child == 0) {
        if (dup2(out, STDOUT_FILENO) < 0 || dup2(err, STDERR_FILENO) < 0)
            _exit(126);
        execv(argv[3], argv + 3);
        perror("execv");
        _exit(127);
    }
    if (child < 0)
        return 125;
    close(out);
    close(err);
    int status = 0;
    struct rusage use;
    pid_t waited;
    do waited = wait4(child, &status, 0, &use); while (waited < 0 && errno == EINTR);
    long long stop = now();
    if (waited != child || start < 0 || stop <= start ||
        (!WIFEXITED(status) && !WIFSIGNALED(status)))
        return 125;
    int rc = WIFEXITED(status) ? WEXITSTATUS(status) : -WTERMSIG(status);
    printf("%d %lld %lld %lld %ld\n", rc, stop - start,
           micros(use.ru_utime), micros(use.ru_stime), use.ru_maxrss);
    return 0;
}
