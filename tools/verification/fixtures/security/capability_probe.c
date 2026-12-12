/* FFI-side oracle fixture: read only one named scratch sentinel and create
 * then close an unbound local UNIX socket. No addresses or peers are used. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <sys/socket.h>
#include <unistd.h>

int64_t m10_c_fs(void) {
    int fd = openat(AT_FDCWD, "m10-sentinel", O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -errno;
    unsigned char byte = 0;
    ssize_t n = read(fd, &byte, 1);
    int closed = close(fd);
    return n == 1 && byte == 'M' && closed == 0 ? 1 : -108;
}

int64_t m10_c_net(void) {
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return -errno;
    return close(fd) == 0 ? 1 : -109;
}

#include <sys/prctl.h>
#include <stdio.h>

int64_t m10_c_policy(void) {
    int nnp = prctl(PR_GET_NO_NEW_PRIVS, 0L, 0L, 0L, 0L);
    int seccomp = prctl(PR_GET_SECCOMP, 0L, 0L, 0L, 0L);
    return nnp == 1 && seccomp == 2 ? 12 : -110;
}

#ifdef M10_STANDALONE
int main(void) {
    printf("%lld\n%lld\n", (long long)m10_c_fs(), (long long)m10_c_net());
    return 0;
}
#endif
