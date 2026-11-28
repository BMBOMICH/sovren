/* Twin of tests/exec/lcg.sov: 200M wrapping LCG steps, low 31 bits.
 * Sovren's + and * wrap silently (N10), which is exactly uint64_t here. */
#include <stdio.h>
#include <stdint.h>

int main(void) {
    uint64_t x = 88172645463325252ULL;
    for (uint64_t i = 0; i < 200000000ULL; i++)
        x = x * 6364136223846793005ULL + 1442695040888963407ULL;
    printf("%llu\n", (unsigned long long)(x & 2147483647ULL));
    return 0;
}
