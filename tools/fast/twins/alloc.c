/* Exact public concatenate/length workload; allocation cannot be folded away. */
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
__attribute__((noinline,noipa)) static char *cat(const char *a,const char *b) { size_t na=strlen(a),nb=strlen(b); char *p=malloc(na+nb+1); if(!p) exit(3); memcpy(p,a,na); memcpy(p+na,b,nb+1); return p; }
int main(void) { int64_t sum=0; for(int i=0;i<2000000;i++) {char *p=cat("hello ","world!"); sum+=strlen(p); free(p);} printf("%" PRId64 "\n",sum); return 0; }
