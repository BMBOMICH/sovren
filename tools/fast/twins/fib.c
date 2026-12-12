/* Twin of tests/exec/fib.sov: fib(34), signed 64-bit, decimal + newline. */
#include <stdio.h>

static long long fib(long long n) {
    if (n < 2) return n;
    return fib(n - 1) + fib(n - 2);
}

int main(void) {
    printf("%lld\n", fib(34));
    return 0;
}
