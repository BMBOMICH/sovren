/* tests/exec/fnv.sov: 24 materialized doublings followed by a 16 MiB FNV-1a. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    size_t n = 1;
    unsigned char *s = malloc(n);
    if (!s) return 2;
    s[0] = 'a';
    for (int i = 0; i < 24; ++i) {
        unsigned char *next = malloc(2 * n);
        if (!next) { free(s); return 2; }
        memcpy(next, s, n);
        memcpy(next + n, s, n);
        free(s);
        s = next;
        n *= 2;
    }
    uint64_t h = UINT64_C(14695981039346656037);
    for (size_t i = 0; i < n; ++i)
        h = (h ^ s[i]) * UINT64_C(1099511628211);
    int64_t signed_h;
    memcpy(&signed_h, &h, sizeof h);
    printf("%" PRId64 "\n%zu\n", signed_h, n);
    free(s);
    return 0;
}
