#!/usr/bin/env python3
"""Fresh 256-cubed explicit FMA GEMM versus naive and blocked GCC AVX2/FMA."""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile
from pathlib import Path
from canonical_roofline import reference
ROOT=Path(__file__).resolve().parents[2]
SOV='''use matmul
now ts:
    dummy: syscall(228,1,ts,0,0,0,0)
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
output p n:
    sent: 0
    as long as sent < n
        got: syscall(1,1,p + sent,n - sent,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
main:
    a: _sov_alloc(524288)
    b: _sov_alloc(524288)
    c: _sov_alloc(524288)
    clock: _sov_alloc(16)
    stamp: _sov_alloc(8)
    i: 0
    as long as i < 65536
        av: (i * 17 + 3) % 31 - 15
        bv: (i * 13 + 11) % 29 - 14
        poke_i64(a,i * 8,f64_div(f64_from_i64(av),4620693217682128896))
        poke_i64(b,i * 8,f64_div(f64_from_i64(bv),4625196817309499392))
        i: i + 1
    start: now(clock)
    matmul_f64(a,b,c,256)
    elapsed: now(clock) - start
    poke_i64(stamp,0,elapsed)
    output(stamp,8)
    return output(c,524288)
'''
C='''#include <stdlib.h>
#include <stdint.h>
#include <unistd.h>
#include <time.h>
#include <math.h>
#include <immintrin.h>
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
__attribute__((noinline)) static void gemm(const double *restrict a,const double *restrict b,double *restrict c,int n){
#ifndef BLOCKED
for(int i=0;i<n;i++)for(int j=0;j<n;j++){double s=0;for(int k=0;k<n;k++)s=fma(a[i*n+k],b[k*n+j],s);c[i*n+j]=s;}
#else
for(int ii=0;ii<n;ii+=32)for(int jj=0;jj<n;jj+=64)for(int kk=0;kk<n;kk+=64){
 int ie=ii+32<n?ii+32:n,je=jj+64<n?jj+64:n,ke=kk+64<n?kk+64:n;
 for(int i=ii;i<ie;i+=4)for(int j=jj;j<je;j+=8){
  __m256d acc[4][2];for(int r=0;r<4;r++)for(int v=0;v<2;v++)acc[r][v]=kk?_mm256_loadu_pd(c+(i+r)*n+j+v*4):_mm256_setzero_pd();
  for(int k=kk;k<ke;k++){__m256d x=_mm256_loadu_pd(b+k*n+j),y=_mm256_loadu_pd(b+k*n+j+4);
   for(int r=0;r<4;r++){__m256d aa=_mm256_broadcast_sd(a+(i+r)*n+k);acc[r][0]=_mm256_fmadd_pd(aa,x,acc[r][0]);acc[r][1]=_mm256_fmadd_pd(aa,y,acc[r][1]);}}
  for(int r=0;r<4;r++)for(int v=0;v<2;v++)_mm256_storeu_pd(c+(i+r)*n+j+v*4,acc[r][v]);
 }}
#endif
}
int main(void){int n=256;double *a=malloc(524288),*b=malloc(524288),*c=malloc(524288);if(!a||!b||!c)return 1;
for(int i=0;i<65536;i++){a[i]=((i*17+3)%31-15)/8.;b[i]=((i*13+11)%29-14)/16.;}
uint64_t start=now();gemm(a,b,c,n);uint64_t elapsed=now()-start;write(1,&elapsed,8);size_t sent=0;while(sent<524288){ssize_t got=write(1,(char*)c+sent,524288-sent);if(got<=0)return 1;sent+=got;}return 0;}
'''
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=9);ap.add_argument('--output');args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    integers=struct.unpack('<65536q',reference('matmul256'));expected=struct.pack('<65536d',*(x/128 for x in integers));cc=ROOT/args.compiler
    samples={k:[] for k in ['sov','gcc_naive','gcc_blocked']}
    with tempfile.TemporaryDirectory(prefix='sov-gemm-roof-') as td:
        t=Path(td);ss=t/'gemm.sov';cs=t/'gemm.c';ss.write_text(SOV);cs.write_text(C);images={k:t/k for k in samples}
        commands=[[cc,ss,'-o',images['sov'],'--unsafe'],['gcc','-O3','-march=native','-flto',cs,'-o',images['gcc_naive'],'-lm'],['gcc','-O3','-march=native','-flto','-DBLOCKED',cs,'-o',images['gcc_blocked'],'-lm']]
        for cmd in commands:
            p=run(cmd);assert p.returncode==0,(cmd,p.returncode,p.stderr)
        for i in range(args.repeat):
            for lane in list(images) if i%2==0 else list(images)[::-1]:
                p=run([images[lane]]);assert p.returncode==0,(lane,p.returncode,p.stderr)
                assert p.stdout[8:]==expected,(lane,'all-cell FMA differential')
                samples[lane].append(struct.unpack_from('<Q',p.stdout)[0])
        hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in images.items()}
    med={k:statistics.median(v) for k,v in samples.items()};ratios={k:med['sov']/med[k] for k in ['gcc_naive','gcc_blocked']}
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),dimension=256,scalar_type='binary64; explicit ascending-k fused multiply-add',source_sha256=hashlib.sha256(SOV.encode()).hexdigest(),twin_sha256=hashlib.sha256(C.encode()).hexdigest(),scope='one matrix call; allocation, input construction and output excluded',processes='fresh serial alternating pinned processes',samples_ns=samples,median_us={k:v/1000 for k,v in med.items()},ratios=ratios,all_65536_cells_equal=True,result_sha256=hashlib.sha256(expected).hexdigest(),image_sha256=hashes)
    if args.output:(ROOT/args.output).write_text(json.dumps(report,indent=2)+'\n')
    print(report['median_us'],'ratios',ratios)
if __name__=='__main__':main()
