/* tests/exec/sortqs.sov: identical LCG input and output checks, using glibc qsort. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

static int cmp(const void *a, const void *b) {
    int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
    return (x > y) - (x < y);
}

int main(void) {
    const size_t n = 1000000;
    int64_t *v = malloc(n * sizeof *v);
    if (!v) return 2;
    uint64_t x = 123456789;
    for (size_t i = 0; i < n; ++i) {
        x = (x * UINT64_C(1103515245) + 12345) & UINT64_C(2147483647);
        v[i] = (int64_t)x;
    }
    qsort(v, n, sizeof *v, cmp);
    size_t bad = 0;
    for (size_t i = 1; i < n; ++i) bad += v[i - 1] > v[i];
    printf("%zu\n%" PRId64 "\n", bad, v[n / 2]);
    free(v);
    return 0;
}
