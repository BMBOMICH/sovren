#include <stdio.h>
#include <string.h>
int main(void){ const char *src="((a(b(c(d(e))))) ((f)(g)) (h(i(j))))"; long n=(long)strlen(src);
  long depth=0,peak=0,nodes=0;
  for(long i=0;i<n;i++){ char c=src[i]; if(c=='('){depth++;nodes++;if(depth>peak)peak=depth;} if(c==')')depth--; }
  printf("%ld\n%ld\n",nodes,peak); return 0; }
