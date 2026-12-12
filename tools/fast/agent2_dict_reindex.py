#!/usr/bin/env python3
"""Index rebuilds: exact scalar oracle, guard pages, duplicates and fallback."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
HARNESS=r"""
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
extern long dictreindex(uint64_t*,uint64_t*);
static uint32_t seed=912543;
static uint32_t rnd(void){seed^=seed<<13;seed^=seed>>17;return seed^=seed<<5;}
static uint64_t hash(const unsigned char *p){
 uint64_t h=1469598103934665603ull;while(*p)h=(h^*p++)*1099511628211ull;return h&0x7fffffffffffffffull;
}
static void reference(uint64_t *p,uint64_t *ks){
 for(uint64_t i=0;i<ks[1];i++){
  unsigned char *k=(void*)(uintptr_t)ks[i+2];uint64_t h=hash(k)&p[1];
  while(p[h+2]&&strcmp((void*)(uintptr_t)ks[p[h+2]+1],(void*)k))h=(h+1)&p[1];
  p[h+2]=i+1;
 }
}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d\n",__LINE__);return 1;}}while(0)
int main(void){
 unsigned char *pool=mmap(0,8192*1024,3,0x22,-1,0);CHECK(pool!=(void*)-1);
 for(int i=0;i<1024;i++)CHECK(mprotect(pool+i*8192+4096,4096,0)==0);
 int cases=0;
 for(int cap=64;cap<=1024;cap*=2)for(int trial=0;trial<24;trial++){
  int n=trial?rnd()%(cap*3/4):0;uint64_t *ks=calloc(n+2,8),*a=calloc(cap+2,8),*b=calloc(cap+2,8);
  CHECK(ks&&a&&b);ks[0]=ks[1]=n;a[0]=b[0]=cap;a[1]=b[1]=cap-1;
  for(int i=0;i<n;i++){
   int len=rnd()%98;unsigned char *s=pool+i*8192+4095-len;s[len]=0;
   for(int j=0;j<len;j++)s[j]=1+rnd()%255;
   if(i&&i%7==0){
    unsigned char *k=(void*)(uintptr_t)ks[2+rnd()%i];len=strlen((void*)k);s=pool+i*8192+4095-len;memcpy(s,k,len+1);
   }
   ks[i+2]=(uintptr_t)s;
  }
  reference(a,ks);CHECK(dictreindex(b,ks)==1);CHECK(!memcmp(a,b,(cap+2)*8));
  reference(a,ks);CHECK(dictreindex(b,ks)==1);CHECK(!memcmp(a,b,(cap+2)*8));
  free(ks);free(a);free(b);cases+=2;
 }
 for(int fault=0;fault<8;fault++){
  uint64_t a[66]={64,63},b[66],ks[4]={2,2,0,0};
  if(fault==0)a[0]=32;
  if(fault==1)a[0]=a[1]=0;
  if(fault==2)a[0]=a[1]=128;
  if(fault==3)a[0]=96;
  if(fault==4)a[0]=1073741825;
  if(fault==5)ks[1]=UINT64_MAX;
  if(fault==6)ks[1]=64;
  if(fault==7)ks[0]=1;
  memcpy(b,a,sizeof a);CHECK(dictreindex(a,ks)==0);CHECK(!memcmp(a,b,sizeof a));cases++;
 }
 munmap(pool,8192*1024);printf("%d exact index/guard/decline cases\n",cases);return 0;
}
"""
def run(cmd):
 return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 cc=ROOT/a.compiler;asm=(ROOT/'tools/fast/kernels_small_runtime.S').read_text();asm=asm[asm.index('# Rebuild a dictionary'):];rows=[]
 with tempfile.TemporaryDirectory(prefix='sov-dict-reindex-') as td:
  t=Path(td);c=t/'oracle.c';c.write_text(HARNESS);src=t/'reindex.S'
  for name,source in [('native',asm),('wrong-hash',asm.replace('1099511628211','1099511628213',1)),('first-duplicate-wins',asm.replace('mov [rdi+r8*8+16],r13','cmp qword ptr [rdi+r8*8+16],0\n    jne .Lri_next\n    mov [rdi+r8*8+16],r13',1))]:
   src.write_text('.intel_syntax noprefix\n'+source+'\n.section .note.GNU-stack,"",@progbits\n');out=t/name;p=run(['gcc','-O2','-no-pie',c,src,'-o',out]);assert p.returncode==0,(name,p.stderr)
   p=run([out]);assert (p.returncode==0)==(name=='native'),(name,p.returncode,p.stdout,p.stderr)
   rows.append(dict(name=name,passed=True,result=p.stdout.decode() if name=='native' else 'negative control rejected'))
  core=(ROOT/'tools/fast/native_core.sov').read_text();needle='if es_dictreindex > 0 and';assert core.count(needle)==1
  ds=t/'disabled.sov';ds.write_text(core.replace(needle,'if es_dictreindex < 0 and',1));disabled=t/'disabled-compiler'
  p=run([cc,ds,'-o',disabled,'--unsafe','--allow-fs']);assert p.returncode==0,p.stderr
  for lane,builder in [('native',cc),('source-fallback',disabled)]:
   src=t/'dict.sov';src.write_text(unsafe_tasks('''use dict
use num
main:
    d: dict_new()
    i: 0
    as long as i < 3000
        d: dict_set(d,num_text(i),i * 3)
        i: i + 1
    i: 2999
    as long as i >= 0
        print dict_get(d,num_text(i))
        i: i - 1
    idx: dictx_idx(d)
    i: 0
    as long as i < peek_i64(idx,0)
        print peek_i64(idx,16 + i * 8)
        i: i + 1
'''))
   out=t/('dict-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(lane,p.stderr);p=run([out]);assert p.returncode==0,(lane,p.returncode,p.stderr)
   data=list(map(int,p.stdout.split()));assert data[:3000]==list(range(8997,-1,-3)),lane
   if lane=='native':reference=p.stdout
   else:assert p.stdout==reference,'native/source full table differs'
   rows.append(dict(name=lane,result_sha256=hashlib.sha256(p.stdout).hexdigest(),passed=True))
 result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),assembly_sha256=hashlib.sha256(asm.encode()).hexdigest(),cases=rows,passed=True)
 if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
 print(len(rows),'dictionary rebuild/oracle lanes passed')
if __name__=='__main__':main()
