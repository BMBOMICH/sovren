/* Trace one local ARM64 fixture and optionally inject a single startup error.
 * The successful lane executes its unmodified syscalls on the test kernel. */
#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <linux/audit.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <linux/ptrace.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>
#include <asm/ptrace.h>

enum stage {
    NONE, DUMPABILITY, TLS_MAP, POLICY_MAP, NO_NEW_PRIVS, POLICY_INSTALL,
    POLICY_UNMAP, FORBIDDEN, EXIT_GROUP
};

static const char *const names[] = {
    "none", "dumpability", "tls-map", "policy-map", "no-new-privs", "policy-install",
    "policy-unmap", "forbidden", "exit-group"
};

static void fail(const char *why) {
    fprintf(stderr, "m01trace error %s: %s\n", why, strerror(errno));
    exit(125);
}

static enum stage identify(const struct ptrace_syscall_info *info,
                           int *maps, uint64_t policy_map) {
    const __u64 *a = info->entry.args;
    switch (info->entry.nr) {
    case SYS_prctl:
        if (a[0] == 4 && a[1] == 0)
            return DUMPABILITY;                 /* PR_SET_DUMPABLE */
        if (a[0] == 38 && a[1] == 1)
            return NO_NEW_PRIVS;                /* PR_SET_NO_NEW_PRIVS */
        if (a[0] == 22 && a[1] == 2)
            return POLICY_INSTALL;              /* PR_SET_SECCOMP, MODE_FILTER */
        return NONE;
    case SYS_mmap:
        if (!a[0] && a[1] == 4096 && a[2] == 3 && a[3] == 34 && a[4] == UINT64_MAX && !a[5]) {
            ++*maps;
            if (*maps == 1)
                return TLS_MAP;
            if (*maps == 2)
                return POLICY_MAP;
        }
        return NONE;
    case SYS_munmap:
        return policy_map && a[0] == policy_map && a[1] == 4096 ? POLICY_UNMAP : NONE;
    case SYS_getpriority:
        return !a[0] && !a[1] ? FORBIDDEN : NONE;
    case SYS_exit_group:
        return EXIT_GROUP;
    default:
        return NONE;
    }
}

static int error_for(enum stage stage) {
    switch (stage) {
    case TLS_MAP:
    case POLICY_MAP:
        return ENOMEM;
    case POLICY_INSTALL:
    case POLICY_UNMAP:
        return EINVAL;
    default:
        return EPERM;
    }
}

static void suppress(pid_t pid) {
    /* Change only the syscall number. Restore a synthetic error after the
     * exit stop confirms the original request was suppressed. */
    int skipped = -1;
    struct iovec io = {.iov_base = &skipped, .iov_len = sizeof skipped};
    if (ptrace(PTRACE_SETREGSET, pid, (void *)(uintptr_t)NT_ARM_SYSTEM_CALL, &io))
        fail("suppress syscall");
}

static void return_error(pid_t pid, int err) {
    struct user_pt_regs regs = {0};
    struct iovec io = {.iov_base = &regs, .iov_len = sizeof regs};
    if (ptrace(PTRACE_GETREGSET, pid, (void *)(uintptr_t)NT_PRSTATUS, &io) ||
        io.iov_len != sizeof regs)
        fail("read syscall return register");
    regs.regs[0] = (uint64_t)(int64_t)-err;
    if (ptrace(PTRACE_SETREGSET, pid, (void *)(uintptr_t)NT_PRSTATUS, &io))
        fail("write injected syscall error");
}

static void verify_suppressed(pid_t pid) {
    int number = 0;
    struct iovec io = {.iov_base = &number, .iov_len = sizeof number};
    if (ptrace(PTRACE_GETREGSET, pid, (void *)(uintptr_t)NT_ARM_SYSTEM_CALL, &io) ||
        io.iov_len != sizeof number || number != -1)
        fail("syscall number was not suppressed");

}

static void trace_child(char *const argv[], enum stage fault, int block_exit) {
    int status, maps = 0, injections = 0, pending = 0;
    enum stage stage = NONE;
    uint64_t policy_map = 0;
    unsigned long seq = 0;
    pid_t pid = fork();
    if (pid == 0) {
        if (ptrace(PTRACE_TRACEME, 0, NULL, NULL) || raise(SIGSTOP))
            _exit(125);
        execv(argv[0], argv);
        perror("m01trace execv");
        _exit(127);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid ||
        !WIFSTOPPED(status) || WSTOPSIG(status) != SIGSTOP)
        fail("tracee stop");
    if (ptrace(PTRACE_SETOPTIONS, pid, NULL,
               PTRACE_O_EXITKILL | PTRACE_O_TRACEEXEC | PTRACE_O_TRACESYSGOOD))
        fail("trace options");
    for (int signal_to_deliver = 0;;) {
        if (ptrace(PTRACE_SYSCALL, pid, NULL, signal_to_deliver) || waitpid(pid, &status, 0) != pid)
            fail("trace next syscall");
        if (WIFEXITED(status) || WIFSIGNALED(status))
            break;
        if (!WIFSTOPPED(status) || ++seq > 50000)
            fail("unexpected trace status");
        signal_to_deliver = WSTOPSIG(status);
        if ((status >> 16) == PTRACE_EVENT_EXEC) {
            signal_to_deliver = 0;
            continue;
        }
        if (signal_to_deliver != (SIGTRAP | 0x80))
            continue;
        signal_to_deliver = 0;
        struct ptrace_syscall_info info = {0};
        if (ptrace(PTRACE_GET_SYSCALL_INFO, pid, sizeof info, &info) < 0 ||
            info.arch != AUDIT_ARCH_AARCH64)
            fail("read AArch64 syscall state");
        if (info.op == PTRACE_SYSCALL_INFO_ENTRY) {
            if (pending)
                fail("injected syscall missed return stop");
            stage = identify(&info, &maps, policy_map);
            if (stage == EXIT_GROUP)
                fprintf(stderr, "m01trace exit-group arg %llu\n",
                        (unsigned long long)info.entry.args[0]);
            if (stage != NONE && (stage == fault || (block_exit && stage == EXIT_GROUP))) {
                pending = error_for(stage);
                suppress(pid);
                ++injections;
            }
        } else if (info.op == PTRACE_SYSCALL_INFO_EXIT) {
            long long observed = info.exit.rval;
            if (pending) {
                verify_suppressed(pid);
                return_error(pid, pending);
            }
            if (stage != NONE)
                fprintf(stderr, "m01trace %s result %lld injected %d\n",
                        names[stage], pending ? (long long)-pending : observed, pending);
            if (stage == POLICY_MAP && !pending && observed > 0)
                policy_map = (uint64_t)observed;
            pending = 0;
            stage = NONE;
        } else {
            fail("unexpected syscall stop");
        }
    }
    if (pending || injections != (!!fault + block_exit))
        fail("required injection did not execute exactly once");
    fprintf(stderr, "m01result %s %d injected %d\n",
            WIFEXITED(status) ? "exit" : "signal",
            WIFEXITED(status) ? WEXITSTATUS(status) : WTERMSIG(status), injections);
}

int main(int argc, char *argv[]) {
    if (argc < 3) {
        fputs("usage: arm64-startup-trace CASE IMAGE [ARG ...]\n", stderr);
        return 125;
    }
    int block_exit = !strcmp(argv[1], "blocked-exit");
    enum stage stage = NONE;
    if (block_exit) {
        stage = POLICY_INSTALL;
    } else if (strcmp(argv[1], "none")) {
        for (enum stage e = DUMPABILITY; e <= POLICY_UNMAP; ++e)
            if (!strcmp(argv[1], names[e]))
                stage = e;
        if (stage == NONE)
            return 125;
    }
    trace_child(argv + 2, stage, block_exit);
    return 0; /* Child exit/signal is reported separately, with trace data. */
}
