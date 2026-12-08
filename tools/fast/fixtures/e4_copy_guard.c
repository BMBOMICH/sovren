#define _GNU_SOURCE
#include <sys/mman.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
extern void *k_mcopy(void*,const void*,long);
int main(void){
 unsigned char *a=mmap(0,12288,0,0x22,-1,0),*b=mmap(0,12288,0,0x22,-1,0);
 if(a==(void*)-1||b==(void*)-1||mprotect(a+4096,4096,3)||mprotect(b+4096,4096,3))return 2;
 unsigned count=0;
 for(int n=0;n<=4096;n++)for(int end=0;end<4;end++){
  unsigned char *s=a+4096+((end&1)?4096-n:0),*d=b+4096+((end&2)?4096-n:0);
  memset(a+4096,0x51,4096);memset(b+4096,0xa7,4096);
  for(int i=0;i<n;i++)s[i]=(i*19+n)%251;
  if(k_mcopy(d,s,n)!=d||memcmp(d,s,n))return 3;
  for(int i=0;i<d-(b+4096);i++)if(b[4096+i]!=0xa7)return 4;
  for(int i=(d-b)+n;i<8192;i++)if(b[i]!=0xa7)return 5;
  count++;
 }
 for(int sa=0;sa<32;sa++)for(int da=0;da<32;da++)for(int n=0;n<512;n++){
  unsigned char expected[1024];memset(a+4096,0x51,4096);
  for(int i=0;i<1024;i++)a[4096+i]=expected[i]=(i*19+n)%251;
  memmove(expected+da,expected+64+sa,n);
  k_mcopy(a+4096+da,a+4096+64+sa,n);
  if(memcmp(expected,a+4096,1024))return 6;
  count++;
 }
 munmap(a,12288);munmap(b,12288);
 for(int off=0;off<32;off++)for(int tail=0;tail<4;tail++){
  size_t n=1048576+tail,span=((n+8191)/4096)*4096;
  a=mmap(0,span+8192,0,0x22,-1,0);b=mmap(0,span+8192,0,0x22,-1,0);
  if(a==(void*)-1||b==(void*)-1||mprotect(a+4096,span,3)||mprotect(b+4096,span,3))return 7;
  unsigned char *src=a+4096+span-n,*dst=b+4096+off;
  memset(src,0x51,n);memset(b+4096,0xa7,span);
  if(k_mcopy(dst,src,n)!=dst||memcmp(dst,src,n))return 8;
  if(off&&dst[-1]!=0xa7)return 9;
  if(dst[n]!=0xa7)return 10;
  munmap(a,span+8192);munmap(b,span+8192);count++;
 }
 // Complete and partial two-page groups at every cache-line alignment,
 // with source and destination independently ending at an inaccessible page.
 const size_t tails[]={0,1,31,63,64,127,128,4095,4096,4097,8191,8192,8193,16383};
 for(int side=0;side<2;side++)for(int off=0;off<64;off++)
 for(size_t ti=0;ti<sizeof(tails)/sizeof(tails[0]);ti++){
  size_t n=1048576+tails[ti],span=((n+8191)/4096)*4096;
  a=mmap(0,span+8192,0,0x22,-1,0);b=mmap(0,span+8192,0,0x22,-1,0);
  if(a==(void*)-1||b==(void*)-1||mprotect(a+4096,span,3)||mprotect(b+4096,span,3))return 13;
  unsigned char *src=a+4096+(side?off:span-n),*dst=b+4096+(side?span-n:off);
  memset(a+4096,0x51,span);memset(b+4096,0xa7,span);
  for(size_t i=0;i<n;i++)src[i]=(unsigned char)((i*19+i/4093)%251);
  if(k_mcopy(dst,src,n)!=dst||memcmp(dst,src,n))return 14;
  for(unsigned char *p=b+4096;p<dst;p++)if(*p!=0xa7)return 15;
  for(unsigned char *p=dst+n;p<b+4096+span;p++)if(*p!=0xa7)return 16;
  munmap(a,span+8192);munmap(b,span+8192);count++;
 }
 // Large forward overlap must keep stream order even at page-sized offsets.
 for(int delta=1;delta<=8192;delta*=2){
  size_t n=1024*1024+384, len=n+(size_t)delta;
  unsigned char *data=malloc(len),*want=malloc(len);
  if(!data||!want)return 11;
  for(size_t i=0;i<len;i++)data[i]=want[i]=(unsigned char)((i*13+i/4093)%251);
  memmove(want,want+delta,n);
  if(k_mcopy(data,data+delta,n)!=data||memcmp(data,want,len))return 12;
  free(data);free(want);count++;
 }
 printf("%u page-boundary and forward-overlap cases passed\n",count);
 return 0;
}
