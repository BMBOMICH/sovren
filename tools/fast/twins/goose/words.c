#include <stdio.h>
#include <stdlib.h>
int main(void){ long n=262144; unsigned char *b=malloc(n+1);
  for(long i=0;i<n;i++){ b[i]=(unsigned char)(97+(i%26)); if(i%7==6) b[i]=32; } b[n]=0;
  long long *c=calloc(26,sizeof(long long));
  for(long i=0;i<n;i++){ unsigned char ch=b[i]; if(ch>=97) c[ch-97]++; }
  long long s=0; for(int i=0;i<26;i++) s+=c[i]*(i+1); printf("%lld\n",s); return 0; }
