#include <stdio.h>
#include <stdlib.h>
int main(void){ long n=200000; long long *a=malloc(sizeof(long long)*n); for(long i=0;i<n;i++) a[i]=i;
  long long s=0; for(long i=0;i<n;i++) s+=a[i]; printf("%lld\n",s); return 0; }
