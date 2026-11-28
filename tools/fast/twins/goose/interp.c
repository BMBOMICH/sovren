#include <stdio.h>
#include <stdlib.h>
int main(void){ unsigned char *p=malloc(4); p[0]=1;p[1]=2;p[2]=3;p[3]=0;
  long long acc=0; int pc=0;
  for(long i=0;i<1000000;i++){ int op=p[pc]; if(op==1) acc+=3; if(op==2) acc+=5; if(op==3) acc+=7;
    pc++; if(pc>=3) pc=0; }
  printf("%lld\n",acc); return 0; }
