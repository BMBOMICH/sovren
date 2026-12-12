#include <stdio.h>
#include <stdlib.h>
int main(void){ long n=1024,steps=200; long long *x=malloc(8*n),*v=malloc(8*n);
  for(long i=0;i<n;i++){ x[i]=i*977; v[i]=3+i%11; }
  for(long s=0;s<steps;s++) for(long i=0;i<n;i++){ long long t=x[i]+v[i]; if(t>1000000000LL) t%=1000000007LL; x[i]=t; }
  long long t=0; for(long i=0;i<n;i++) t+=x[i]%1000; printf("%lld\n",t); return 0; }
