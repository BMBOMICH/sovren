/* Newly pinned 2026-11-26 fixture; not the missing Nov 17 source. */
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

__attribute__((noinline,noipa))
static void canonical_matmul(const int64_t *a, const int64_t *b,
                             int64_t *c, int64_t n) {
    for (int64_t i = 0; i < n; ++i)
        for (int64_t j = 0; j < n; ++j) {
            int64_t s = 0;
            for (int64_t k = 0; k < n; ++k)
                s = s + a[i * n + k] * b[k * n + j];
            c[i * n + j] = s;
        }
}
static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) _exit(2);
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}
static int send_all(const void *data, size_t n) {
    const unsigned char *p = data;
    while (n) {
        ssize_t got = write(1, p, n);
        if (got <= 0) return 1;
        p += got; n -= got;
    }
    return 0;
}
int main(void) {
    int64_t *a = malloc(524288), *b = malloc(524288), *c = malloc(524288);
    if (!a || !b || !c) return 1;
    for (int64_t i = 0; i < 65536; ++i) {
        a[i] = (i * 17 + 3) % 31 - 15;
        b[i] = (i * 13 + 11) % 29 - 14;
    }
    uint64_t t0 = now();
    canonical_matmul(a, b, c, 256);
    uint64_t elapsed = now() - t0;
    int failed = send_all(&elapsed, 8) || send_all(c, 524288);
    free(a); free(b); free(c);
    return failed;
}
