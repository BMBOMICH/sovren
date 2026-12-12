/* Same line construction, fifteen doublings, file write/read and LF count. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(void) {
  const char *fragment="0123456789abcdef0123456789abcde\n";
  size_t part=strlen(fragment),n=16*part;
  char *s=malloc(n);if(!s)return 3;
  for(int i=0;i<16;i++)memcpy(s+i*part,fragment,part);
  for(int i=0;i<15;i++){char *p=malloc(n*2);if(!p){free(s);return 3;}memcpy(p,s,n);memcpy(p+n,s,n);free(s);s=p;n*=2;}
  char path[96];snprintf(path,sizeof(path),"/tmp/sovren-io-twin-%ld.txt",(long)getpid());
  FILE *f=fopen(path,"wb");if(!f){free(s);return 2;}
  int ok=fwrite(s,1,n,f)==n;ok&=fclose(f)==0;
  char *got=malloc(n);if(!got){unlink(path);free(s);return 3;}
  f=fopen(path,"rb");if(!f){unlink(path);free(got);free(s);return 2;}
  ok&=fread(got,1,n,f)==n;ok&=fclose(f)==0;ok&=memcmp(s,got,n)==0;
  size_t lines=0;for(size_t i=0;i<n;i++)lines+=got[i]=='\n';
  unlink(path);free(got);free(s);if(!ok)return 2;
  printf("%zu\n%zu\n",lines,n);return 0;
}
