#!/usr/bin/env python3
"""ChaCha vector kernels versus independent rounds and original alias order."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE='745578ae90f059d02247faa29cc50bbc42cf0a4f'
HARNESS=r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
extern void k_chacha20(void*,const void*,void*,long,long);
extern void k_chacha20_old(void*,const void*,void*,long,long);
static uint32_t seed=1729;
static uint32_t rnd(void){seed^=seed<<13;seed^=seed>>17;return seed^=seed<<5;}
static uint32_t rot(uint32_t x,int n){return(x<<n)|(x>>(32-n));}
#define QR(a,b,c,d) a+=b;d=rot(d^a,16);c+=d;b=rot(b^c,12);a+=b;d=rot(d^a,8);c+=d;b=rot(b^c,7)
static void oracle(uint32_t *st,unsigned char *in,unsigned char *out,int n){
 for(int pos=0;pos<n;pos+=64){
  uint32_t z[16],x[16];memcpy(z,st,64);z[12]+=(unsigned)pos/64;memcpy(x,z,64);
  for(int r=0;r<10;r++){
   QR(x[0],x[4],x[8],x[12]);QR(x[1],x[5],x[9],x[13]);QR(x[2],x[6],x[10],x[14]);QR(x[3],x[7],x[11],x[15]);
   QR(x[0],x[5],x[10],x[15]);QR(x[1],x[6],x[11],x[12]);QR(x[2],x[7],x[8],x[13]);QR(x[3],x[4],x[9],x[14]);
  }
  for(int i=0;i<16;i++){uint32_t a;memcpy(&a,in+pos+i*4,4);a^=x[i]+z[i];memcpy(out+pos+i*4,&a,4);}
 }
}
#define CK(x) do{if(!(x)){fprintf(stderr,"line %d n %d off %d\n",__LINE__,n,off);return 1;}}while(0)
int main(void){
 unsigned char a[24576],b[24576],want[12288];uint32_t st[16];unsigned cases=0;int n=0,off=0;
 for(n=0;n<=8192;n+=7){
  for(int j=0;j<16;j++)st[j]=rnd();
  for(int j=0;j<12288;j++)a[j]=rnd();memset(b,165,sizeof b);memcpy(want,b,sizeof want);
  int count=n/128*128;oracle(st,a,want,count);k_chacha20(st,a,b,n,0);
  CK(!memcmp(b,want,sizeof want));cases++;
 }
 for(n=384;n<=2048;n+=128)for(off=-96;off<=96;off++){
  for(int j=0;j<16;j++)st[j]=rnd();
  for(int j=0;j<24576;j++)a[j]=rnd();memcpy(b,a,sizeof a);
  k_chacha20(st,a+4096,a+4096+off,n,0);
  k_chacha20_old(st,b+4096,b+4096+off,n,0);
  CK(!memcmp(a,b,sizeof a));cases++;
 }
 for(n=512;n<=2048;n+=128)for(off=-64;off<=n+64;off+=13){
  for(int j=0;j<24576;j++)a[j]=rnd();memcpy(b,a,sizeof a);
  k_chacha20(a+4096+off,a+8192,a+4096,n,0);
  k_chacha20_old(b+4096+off,b+8192,b+4096,n,0);
  CK(!memcmp(a,b,sizeof a));cases++;
 }
 unsigned char *p=mmap(0,20480,3,0x22,-1,0);CK(p!=(void*)-1);CK(!mprotect(p,4096,0)&&!mprotect(p+16384,4096,0));
 for(n=512;n<=8192;n+=128)for(off=0;off<=3;off++){
  for(int j=0;j<16;j++)st[j]=rnd();st[12]=UINT32_MAX-3;
  unsigned char *in=p+16384-n-off;for(int j=0;j<n;j++)in[j]=rnd();memset(a,165,sizeof a);memset(b,165,sizeof b);
  oracle(st,in,a,n);k_chacha20(st,in,b,n,0);CK(!memcmp(a,b,sizeof a));cases++;
 }
 munmap(p,20480);printf("%u %u\n",cases,!!(__builtin_cpu_supports("avx512f") && __builtin_cpu_supports("avx512vl")));return 0;
}
'''
def run(cmd):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
    assert p.returncode==0,(cmd,p.returncode,p.stdout[-500:],p.stderr[-500:])
    return p
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;asm=(ROOT/'tools/fast/kernels_c3.S').read_text()
    old=run(['git','show',BASE+':tools/fast/kernels_c3.S']).stdout.decode()
    def select(s):return s[s.index('    .macro C_ROTL'):s.index('    .size k_chacha20,.-k_chacha20')+len('    .size k_chacha20,.-k_chacha20')]
    with tempfile.TemporaryDirectory(prefix='sov-cha8-') as td:
        t=Path(td);c=t/'check.c';c.write_text(HARNESS);cur=t/'new.S';cur.write_text(select(asm));prev=t/'old.S';prev.write_text(select(old).replace('k_chacha20','k_chacha20_old'));out=t/'check'
        run(['gcc','-O2','-no-pie',c,cur,prev,'-o',out]);count,evex_lane=map(int,run([out]).stdout.split())
        mutants=[('counter',select(asm).replace('    addl $8,624(%rsp)','    addl $4,624(%rsp)',1)),('overlap',select(asm).replace('    cmp %rsi,%r8\n    ja .Lcha_base','    cmp %rsi,%r8\n    nop',1))]
        if evex_lane:
            mutants.append(('counter16',select(asm).replace('    addl $16,48(%rsp)','    addl $8,48(%rsp)',1)))
        for name,source in mutants:
            assert source!=select(asm),name
            cur.write_text(source);run(['gcc','-O2','-no-pie',c,cur,prev,'-o',out])
            p=subprocess.run(['timeout','-k','2s','15s',out],cwd=ROOT,capture_output=True,timeout=18)
            assert p.returncode!=0,(name,'mutation survived')

    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),kernel_sha256=hashlib.sha256(asm.encode()).hexdigest(),original_commit=BASE,cases=count,native_evex_rotate_lane_executed=bool(evex_lane),native_sixteen_block_lane_executed=bool(evex_lane),rejected_mutants=len(mutants),oracle='independent scalar arbitrary-state ChaCha rounds; original four-block overlap/store order',passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(count,'independent state, counter, bounds, alignment and original overlap cases')
if __name__=='__main__':main()
