#include <stdio.h>
#include <stdlib.h>
int main(void){ long w=256,h=256,np=w*h; long long *a=malloc(8*np),*b=malloc(8*np);
  for(long i=0;i<np;i++) a[i]=i%251;
  for(int pass=0;pass<3;pass++){ for(long y=0;y<h;y++) for(long x=0;x<w;x++){ long idx=y*w+x;
        long long s=a[idx]; if(x>0) s+=a[idx-1]; if(x<w-1) s+=a[idx+1]; s/=3; b[idx]=s; }
    for(long i=0;i<np;i++) a[i]=b[i]; }
  long long t=0; for(long i=0;i<np;i++) t+=a[i]%1000; printf("%lld\n",t); return 0; }
