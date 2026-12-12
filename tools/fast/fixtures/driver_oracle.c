#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static int64_t combine(const int64_t v[8]) {
    return (v[0] - v[1]) * v[2] + v[3] / v[4] + (v[5] + v[6]) * v[7];
}

static int64_t sample(int64_t n, int64_t seed) {
    int64_t subtotal = seed;
    for (int64_t i = 0; i < n; ++i) {
        int64_t x = (i * 19 + seed) % 97;
        int64_t y = 1 + (i & 7);
        const int64_t parts[8] = {x, 3, y, x - 11, y, i, 3, -2};
        int64_t a = combine(parts);
        if (x % 3 == 0) {
            subtotal += a;
        } else {
            subtotal -= (x - a) / 3;
        }
    }
    return subtotal;
}

int main(void) {
#ifdef _WIN32
    if (_setmode(_fileno(stdout), _O_BINARY) < 0) return 11;
#endif
    const int64_t counts[] = {0, 1, 2, 31, 64, 257};
    const int64_t seeds[] = {-115, 0, 123};
    for (unsigned s = 0; s < sizeof seeds / sizeof seeds[0]; ++s) {
        for (unsigned n = 0; n < sizeof counts / sizeof counts[0]; ++n) {
            printf("%" PRId64 "\n", sample(counts[n], seeds[s]));
        }
    }
    return 7;
}
