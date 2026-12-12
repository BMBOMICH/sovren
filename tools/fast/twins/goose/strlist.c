#include <stdio.h>
#include <string.h>
#include <stdlib.h>
int main(void){ const char *b="0123456789abcdef0123456789abcdef"; char *s=malloc(64); size_t len=0; s[0]=0;
  for(int i=0;i<2000;i++){ len+=32; s=realloc(s,len+1); memcpy(s+len-32,b,32); s[len]=0; }
  printf("%zu\n",len); return 0; }
