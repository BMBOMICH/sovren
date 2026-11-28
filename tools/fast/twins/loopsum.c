/* Exact tests/exec/loopsum.sov: twenty 2.9M-term sums of squares. */
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
__attribute__((noinline,noipa)) static int64_t squares(int64_t n) { int64_t s=0; for(int64_t i=1;i<=n;i++) s+=i*i; return s; }
int main(void) { int64_t total=0; for(int r=0;r<20;r++) total+=squares(2900000)/1000000000; printf("%" PRId64 "\n",total); return 0; }
