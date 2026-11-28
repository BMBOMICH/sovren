#include <stdio.h>
#include <stdlib.h>
int main(void){ long n=20000; unsigned char *seen=calloc(n,1); long long *q=malloc(8*n);
  long head=0,tail=1; q[0]=0; seen[0]=1; long vis=0;
  while(head<tail){ long cur=q[head++]; vis++;
    long n1=(cur+1)%n, n2=(cur*7+3)%n;
    if(!seen[n1]){seen[n1]=1;q[tail++]=n1;} if(!seen[n2]){seen[n2]=1;q[tail++]=n2;} }
  printf("%ld\n",vis); return 0; }
