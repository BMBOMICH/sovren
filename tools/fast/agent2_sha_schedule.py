#!/usr/bin/env python3
"""Eight-block SHA schedule: randomized state/K, exact guards and scalar alias order."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
HARNESS=r"""#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <stdlib.h>
extern void k_sha256_sw(uint32_t*,void*,long,uint32_t*);
extern void k_sha256_avx2(uint32_t*,void*,long,uint32_t*);
static uint32_t seed=127;static uint32_t rnd(void){seed^=seed<<13;seed^=seed>>17;return seed^=seed<<5;}
int main(void){
  unsigned char *p=mmap(0,49152,3,0x22,-1,0);if(p==(void*)-1)return 2;
  if(mprotect(p,4096,0)||mprotect(p+45056,4096,0))return 3;
  uint32_t k[64],a[8],b[8];
  int tests=0;
  for(int n=0;n<=513;n++)for(int shift=0;shift<=3;shift++){
    for(int i=0;i<64;i++)k[i]=rnd();
    for(int i=0;i<8;i++)a[i]=b[i]=rnd();
    for(int i=0;i<n*64+shift;i++)p[45056-n*64-shift+i]=rnd();
    void *in=p+45056-n*64-shift;
    k_sha256_sw(a,in,n,k);k_sha256_avx2(b,in,n,k);
    if(memcmp(a,b,sizeof(a))){fprintf(stderr,"n %d shift %d\n",n,shift);return 4;}
    tests++;
  }
  printf("%d random state/K, count/alignment guard cases\n",tests);

  for(int n=8;n<=33;n++)for(int off=0;off<=n*64+32;off+=7){
    unsigned char a[4096],b[4096];
    for(int i=0;i<4096;i++)a[i]=rnd();
    memcpy(b,a,4096);
    k_sha256_sw((uint32_t*)(a+off),a+64,n,k);
    k_sha256_avx2((uint32_t*)(b+off),b+64,n,k);
    if(memcmp(a,b,4096)){fprintf(stderr,"input/state overlap %d %d\n",n,off);return 5;}
    tests++;
  }
  for(int n=8;n<=33;n++)for(int off=0;off<256;off+=3){
    unsigned char a[512],b[512];
    for(int i=0;i<512;i++)a[i]=rnd();
    memcpy(b,a,512);
    k_sha256_sw((uint32_t*)(a+off),p+4096,n,(uint32_t*)(a+32));
    k_sha256_avx2((uint32_t*)(b+off),p+4096,n,(uint32_t*)(b+32));
    if(memcmp(a,b,512)){fprintf(stderr,"key/state overlap %d %d\n",n,off);return 6;}
    tests++;
  }
  for(int n=-17;n<=0;n++){
    for(int i=0;i<8;i++)a[i]=b[i]=rnd();
    k_sha256_avx2(b,0,n,0);
    if(memcmp(a,b,32))return 7;
    tests++;
  }
  printf("%d total sequential-state/overlap/zero/negative cases\n",tests);
  munmap(p,49152);
  return 0;
}
"""
def run(cmd):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
    assert p.returncode==0,(cmd,p.returncode,p.stdout[-500:],p.stderr[-500:])
    return p
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler
    names=['tools/fast/kernels_sha256_avx2.S','tools/fast/kernels_sha256.S']
    with tempfile.TemporaryDirectory(prefix='sov-sha-schedule-') as td:
        t=Path(td);src=t/'sha.S';src.write_text(''.join((ROOT/n).read_text() for n in names))
        c=t/'check.c';c.write_text(HARNESS);out=t/'check'
        run(['gcc','-O2','-no-pie',c,src,'-o',out]);result=run([out]).stdout.decode()
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names},result=result,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(result,end='')
if __name__=='__main__':main()
