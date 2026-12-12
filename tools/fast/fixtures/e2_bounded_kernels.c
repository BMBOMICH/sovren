#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
extern long numinto(char*,long,long),countbytes(const void*,long,long);
static int declines;
long numinto_slow(char*p,long cap,long n){(void)p;(void)cap;(void)n;declines++;return -777;}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d\n",__LINE__);return 1;}}while(0)
int main(void){
 unsigned char *p=mmap(0,12288,0,0x22,-1,0);CHECK(p!=(void*)-1&&mprotect(p+4096,4096,3)==0);
 for(long n=0;n<100000;n++){
  char expected[32];int len=snprintf(expected,sizeof(expected),"%ld",n);
  char *dst=(char*)p+8192-len-1;memset(p+4096,0xa7,4096);
  CHECK(numinto(dst,len+1,n)==len&&strcmp(dst,expected)==0&&dst[-1]==(char)0xa7);
 }
 for(int cap=0;cap<6;cap++){char dst[32];memset(dst,0xa7,32);CHECK(numinto(dst,cap,99999)==-777&&dst[0]==(char)0xa7);}
 CHECK(numinto((char*)p,32,-1)==-777&&numinto((char*)p,32,100000)==-777);
 CHECK(countbytes(p,0,10)==0&&countbytes(p,-1,10)==0&&countbytes(p,100,-1)==0&&countbytes(p,100,256)==0);
 unsigned long cases=0;
 for(int off=0;off<32;off++)for(int n=0;n<257;n++)for(int b=0;b<256;b++){
  unsigned char *s=p+8192-n-off;for(int i=0;i<n;i++)s[i]=(i*73+n+off)&255;
  long expected=0;for(int i=0;i<n;i++)expected+=s[i]==b;
  CHECK(countbytes(s,n,b)==expected);cases++;
 }
 printf("100000 decimal boundaries, %lu byte-count cases, %d declines passed\n",cases,declines);
 return 0;
}
