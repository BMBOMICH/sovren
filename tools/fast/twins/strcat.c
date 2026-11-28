/* 30k value-semantic eight-byte appends, old value released after copy. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
__attribute__((noinline,noipa)) static char *cat(const char *a,const char *b) { size_t na=strlen(a),nb=strlen(b); char *p=malloc(na+nb+1); if(!p) exit(3); memcpy(p,a,na); memcpy(p+na,b,nb+1); return p; }
int main(void) { char *s=calloc(1,1); if(!s)return 3; for(int i=0;i<30000;i++){char *p=cat(s,"abcdefgh");free(s);s=p;} printf("%zu\n",strlen(s));free(s);return 0; }
