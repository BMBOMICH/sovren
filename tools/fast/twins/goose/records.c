#include <stdio.h>
#include <stdlib.h>
int main(void){ long n=10000; long long *p=malloc(8*n);
  for(long i=0;i<n;i++) p[i]=(long long)((i*2654435761ULL)%1000003);
  long long s=0; for(long i=0;i<n;i++) s+=p[i]*(i%7+1); printf("%lld\n",s); return 0; }
