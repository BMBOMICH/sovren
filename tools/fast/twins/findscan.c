/* tests/exec/findscan.sov: 3000 real glibc searches over a 160 KiB haystack. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    size_t n = 10;
    char *hay = malloc(n);
    if (!hay) return 2;
    memcpy(hay, "abcdefghij", n);
    for (int i = 0; i < 14; ++i) {
        char *next = malloc(2 * n);
        if (!next) { free(hay); return 2; }
        memcpy(next, hay, n);
        memcpy(next + n, hay, n);
        free(hay);
        hay = next;
        n *= 2;
    }
    long sum = 0;
    for (int i = 0; i < 3000; ++i) {
        /* memmem is pure in glibc headers. Keep each read in the workload. */
        __asm__ volatile ("" : : "r"(hay) : "memory");
        const char *match = memmem(hay, n, "ghijabz", 7);
        sum += match ? match - hay : -1;
    }
    printf("%ld\n%zu\n", sum, n);
    free(hay);
    return 0;
}
