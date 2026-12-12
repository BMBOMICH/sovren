/* A bounded batch of explicit argv vectors in a disposable ARM64 Linux guest.
 * Host inputs appear as files under /job. Only requested outputs leave the VM.
 * Run without networking, mounts to the host, or a shell command channel. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <dirent.h>
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>
#include <time.h>

enum {
    MAX_ARGS = 256, MAX_LINE = 65536, MAX_CASES = 4096, MAX_FILE = 16 << 20,
    MAX_MAILBOX = 64 << 20
};
static FILE *mailbox;
static size_t mailbox_size;
static volatile sig_atomic_t active;
static volatile sig_atomic_t expired;

static void deadline(int signo) {
    (void)signo;
    if (active > 0) {
        expired = 1;
        kill(-(pid_t)active, SIGKILL);
        kill((pid_t)active, SIGKILL);
    }
}

static void fatal(const char *msg) {
    fprintf(stderr, "SOVREN-VM ERROR %s\n", msg);
    sync();
    reboot(RB_POWER_OFF);
    _exit(1);
}

static char *line(FILE *plan) {
    char *p = NULL;
    size_t cap = 0;
    ssize_t n = getline(&p, &cap, plan);
    if (n <= 0 || n > MAX_LINE || p[n - 1] != '\n' ||
        memchr(p, 0, (size_t)n) != NULL)
        fatal("malformed plan line");
    p[n - 1] = '\0';
    return p;
}

static int number(FILE *plan, int min, int max) {
    char *text = line(plan), *tail = NULL;
    long n = strtol(text, &tail, 10);
    if (tail == text || *tail || n < min || n > max)
        fatal("malformed plan number");
    free(text);
    return (int)n;
}

static void send_bytes(const void *p, size_t n) {
    if (mailbox_size + n > MAX_MAILBOX || fwrite(p, 1, n, mailbox) != n)
        fatal("writing artifact mailbox");
    mailbox_size += n;
}

static void kill_guest_children(void) {
    /* Process groups do not catch a child that calls setsid(). The guest
     * init is PID 1 in its private namespace, so sweep remaining user
     * processes before exporting results and repeat after a short yield. */
    for (int pass = 0; pass < 3; ++pass) {
        DIR *dir = opendir("/proc");
        if (!dir) fatal("open proc for child cleanup");
        struct dirent *entry;
        while ((entry = readdir(dir)) != NULL) {
            char *tail = NULL;
            long pid = strtol(entry->d_name, &tail, 10);
            if (tail == entry->d_name || *tail || pid <= 1 || pid == (long)getpid())
                continue;
            if (kill((pid_t)pid, SIGKILL) && errno != ESRCH)
                fatal("kill leftover guest process");
        }
        closedir(dir);
        usleep(10000);
    }
}

static void transfer(const char *path, int optional) {
    unsigned char buf[4096];
    struct stat st;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 && optional && errno == ENOENT) {
        const uint64_t missing = UINT64_MAX;
        send_bytes(&missing, sizeof missing);
        return;
    }
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) ||
        st.st_size < 0 || st.st_size > MAX_FILE)
        fatal("invalid captured file");
    FILE *file = fdopen(fd, "rb");
    if (!file)
        fatal("open capture stream");
    uint64_t size = (uint64_t)st.st_size;
    send_bytes(&size, sizeof size);
    for (size_t left = size; left > 0;) {
        size_t n = left > sizeof buf ? sizeof buf : left;
        if (fread(buf, 1, n, file) != n)
            fatal("short captured file");
        send_bytes(buf, n);
        left -= n;
    }
    if (getc(file) != EOF || ferror(file) || fclose(file))
        fatal("captured file changed");
}

static FILE *open_mailbox(void) {
    unsigned int major, minor;
    FILE *device = fopen("/sys/class/block/vda/dev", "r");
    if (!device || fscanf(device, "%u:%u", &major, &minor) != 2 || fclose(device))
        fatal("virtio result disk unavailable");
    if (mknod("/dev/results", S_IFBLK | 0600, makedev(major, minor)))
        fatal("make result disk node");
    FILE *stream = fopen("/dev/results", "wbe");
    if (!stream)
        fatal("open result disk");
    return stream;
}

int main(void) {
    FILE *plan;
    int count;
    struct sigaction action = {.sa_handler = deadline};
    const struct rlimit memory = {1UL << 30, 1UL << 30};
    const struct rlimit filesize = {MAX_FILE, MAX_FILE};
    const struct rlimit no_core = {0, 0};
    if (setvbuf(stdout, NULL, _IOLBF, 0) || sigemptyset(&action.sa_mask) ||
        sigaction(SIGALRM, &action, NULL) || setrlimit(RLIMIT_CORE, &no_core))
        fatal("initializing init");
    if (mount("proc", "/proc", "proc", 0, NULL) ||
        mount("sysfs", "/sys", "sysfs", 0, NULL) || chdir("/job"))
        fatal("setting job directory");
    /* A disposable kernel may have no RTC/HCTOSYS driver. Initialize wall
     * time explicitly so certificate validity uses the recorded host date. */
    FILE *clock_input = fopen("/clock", "re");
    long long clock_seconds, clock_nanos;
    if (!clock_input || fscanf(clock_input, "%lld %lld", &clock_seconds, &clock_nanos) != 2 ||
        clock_seconds < 0 || clock_nanos < 0 || clock_nanos >= 1000000000 ||
        fclose(clock_input))
        fatal("reading real-time clock");
    struct timespec wall = {(time_t)clock_seconds, (long)clock_nanos};
    if ((long long)wall.tv_sec != clock_seconds || clock_settime(CLOCK_REALTIME, &wall))
        fatal("initializing real-time clock");
    mailbox = open_mailbox();
    plan = fopen("/plan", "re");
    if (!plan)
        fatal("opening plan");
    char *version = line(plan);
    if (strcmp(version, "SOVREN-PLAN-2"))
        fatal("unsupported plan format");
    free(version);
    count = number(plan, 1, MAX_CASES);
    int succeeded[MAX_CASES] = {0};
    for (int i = 0; i < count; ++i) {
        int argc = number(plan, 1, MAX_ARGS);
        int timeout = number(plan, 1, 120);
        int requires = number(plan, -1, i - 1);
        char *argv[MAX_ARGS + 1];
        int status = 0;
        for (int j = 0; j < argc; ++j)
            argv[j] = line(plan);
        argv[argc] = NULL;
        if (requires >= 0 && !succeeded[requires]) {
            const uint64_t empty = 0;
            printf("SOVREN-VM RESULT %d skipped 125\n", i);
            send_bytes(&empty, sizeof empty);
            send_bytes(&empty, sizeof empty);
            for (int j = 0; j < argc; ++j)
                free(argv[j]);
            continue;
        }
        expired = 0;
        pid_t pid = fork();
        if (pid == 0) {
            if (setpgid(0, 0) ||
                !freopen("/dev/null", "r", stdin) ||
                !freopen("/captures/stdout", "wb", stdout) ||
                !freopen("/captures/stderr", "wb", stderr) ||
                setrlimit(RLIMIT_AS, &memory) || setrlimit(RLIMIT_FSIZE, &filesize) ||
                setgroups(0, NULL) || setgid(65534) || setuid(65534))
                _exit(126);
            execv(argv[0], argv);
            perror("execv");
            _exit(127);
        }
        if (pid < 0)
            fatal("fork");
        active = pid;
        alarm((unsigned int)timeout);
        pid_t waited;
        do waited = waitpid(pid, &status, 0); while (waited < 0 && errno == EINTR);
        alarm(0);
        active = 0;
        if (waited != pid)
            fatal("waitpid");
        succeeded[i] = !expired && WIFEXITED(status) && WEXITSTATUS(status) == 0;
        /* Do not leave an orphan running after its command ends. */
        kill(-pid, SIGKILL);
        kill_guest_children();
        if (expired)
            printf("SOVREN-VM RESULT %d timeout 124\n", i);
        else if (WIFEXITED(status))
            printf("SOVREN-VM RESULT %d exit %d\n", i, WEXITSTATUS(status));
        else if (WIFSIGNALED(status))
            printf("SOVREN-VM RESULT %d signal %d\n", i, WTERMSIG(status));
        else
            fatal("invalid wait status");
        transfer("/captures/stdout", 0);
        transfer("/captures/stderr", 0);
        if (unlink("/captures/stdout") || unlink("/captures/stderr"))
            fatal("missing output capture");
        for (int j = 0; j < argc; ++j)
            free(argv[j]);
    }
    count = number(plan, 0, MAX_CASES);
    for (int i = 0; i < count; ++i) {
        char *path = line(plan);
        transfer(path, 1);
        free(path);
    }
    if (getc(plan) != EOF || ferror(plan) || fclose(plan))
        fatal("trailing plan data");
    const char signature[] = "SOVRENVM1";
    send_bytes(signature, sizeof signature - 1);
    if (fflush(mailbox) || fsync(fileno(mailbox)) || fclose(mailbox))
        fatal("flush result disk");
    printf("SOVREN-VM DONE %zu\n", mailbox_size);
    sync();
    reboot(RB_POWER_OFF);
    return 1;
}
