#include <stdio.h>
int main(void){ long lit=0;
  for(long y=0;y<240;y++) for(long x=0;x<320;x++){ long dx=x-160,dy=y-120; long d2=dx*dx+dy*dy; if(d2<10000) lit++; }
  printf("%ld\n",lit); return 0; }
