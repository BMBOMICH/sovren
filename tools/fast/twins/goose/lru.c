#include <stdio.h>
#include <stdlib.h>
int main(void){ long slots=256; long long *keys=malloc(8*slots),*vals=malloc(8*slots);
  for(long i=0;i<slots;i++){keys[i]=-1;vals[i]=0;}
  long long hits=0,seq=12345;
  for(long i=0;i<200000;i++){ seq=(seq*1103515245LL+12345)%2147483648LL; long long k=(seq/65536)%1024; long slot=(long)(k%slots);
    if(keys[slot]==k){hits++;vals[slot]++;} else {keys[slot]=k;vals[slot]=1;} }
  printf("%lld\n",hits); return 0; }
