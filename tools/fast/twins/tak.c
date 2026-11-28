/* Twin of tests/exec/tak.sov: tak(24,16,8) with signed 64-bit words. */
#include <stdio.h>

static long long tak(long long x, long long y, long long z) {
    if (x <= y) return z;
    long long a = tak(x - 1, y, z);
    long long b = tak(y - 1, z, x);
    long long c = tak(z - 1, x, y);
    return tak(a, b, c);
}

int main(void) {
    printf("%lld\n", tak(24, 16, 8));
    return 0;
}
