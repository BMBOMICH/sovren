/* Exact tests/exec/divbench.sov: 30M signed division/remainder pairs. */
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
int main(void) { int64_t s=0; for(int64_t i=1;i<30000001;i++) s+=1000000007/i+1000000007%(i+7); printf("%" PRId64 "\n",s); return 0; }
