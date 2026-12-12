#include <stdio.h>
int main(void){ long long s=1;
  for(long i=0;i<5000000;i++){ s=(s*1103515245LL+12345)%2147483648LL; if(s%3==0) s+=7; }
  printf("%lld\n",s); return 0; }
