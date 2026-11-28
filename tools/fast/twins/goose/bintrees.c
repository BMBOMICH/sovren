#include <stdio.h>
#include <stdlib.h>
int main(void){ long cap=20000; long long *left=malloc(8*cap),*right=malloc(8*cap),*key=malloc(8*cap);
  long n=0; long long seq=7;
  for(long i=0;i<cap;i++){ seq=(seq*1103515245LL+12345)%2147483648LL; long long v=seq%100003;
    if(n==0){key[0]=v;left[0]=-1;right[0]=-1;n=1;}
    else { long cur=0,placed=0; while(!placed){ long long k=key[cur];
        if(v<k){ long long nx=left[cur]; if(nx<0){key[n]=v;left[n]=-1;right[n]=-1;left[cur]=n;n++;placed=1;} else cur=(long)nx; }
        if(v>=k){ long long nx=right[cur]; if(nx<0){key[n]=v;left[n]=-1;right[n]=-1;right[cur]=n;n++;placed=1;} else cur=(long)nx; } } } }
  printf("%ld\n",n); return 0; }
