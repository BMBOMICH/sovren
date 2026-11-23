#include <stdio.h>
static long long node(long long d){ return d==0?1:1+node(d-1)+node(d-1); }
int main(void){ long long t=0; for(int i=0;i<1024;i++) t+=node(10); printf("%lld\n",t); return 0; }
