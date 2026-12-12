#include <stdio.h>
int main(void){ long long x=1;
  for(long i=0;i<2000000;i++){ x=x*1664525LL+1013904223LL; x%=1000000007LL; if(x<0) x+=1000000007LL; }
  printf("%lld\n",x); return 0; }
