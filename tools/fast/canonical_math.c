/* Newly pinned 2026-11-26 fixture; not the missing Nov 17 source. */
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

__attribute__((noinline,noipa))
static void canonical_math(double *out, int64_t n) {
    double x = 1.0;
    for (int64_t i = 0; i < n; ++i) {
        x = sqrt(x);
        x = sin(x);
        x = exp(x);
        out[i] = x;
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
    double *out = malloc(8000);
    int64_t *quantized = malloc(8000);
    if (!out || !quantized) return 1;
    uint64_t t0 = now();
    canonical_math(out, 1000);
    uint64_t elapsed = now() - t0;
    for (int64_t i = 0; i < 1000; ++i)
        quantized[i] = (int64_t)(out[i] * 1000000.0);
    int failed = send_all(&elapsed, 8) || send_all(quantized, 8000);
    free(out); free(quantized);
    return failed;
}
