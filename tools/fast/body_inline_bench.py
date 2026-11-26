#!/usr/bin/env python3
"""Fresh serial pure-branch call benchmark, exact checksum and independent GCC."""
from pathlib import Path
import subprocess,tempfile,struct,statistics,resource,json,hashlib,os,argparse
ap=argparse.ArgumentParser();ap.add_argument('--baseline',required=True);a=ap.parse_args()
r=Path(__file__).resolve().parents[2];os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
s='''choose x mode:
    if mode is 1
        return x + 7
    return x * 3
kernel n:
    total: 0
    i: 0
    as long as i < n
        total: total + choose(i,band(i,1))
        i: i + 1
    return total
main:
    clock: _sov_alloc(16)
    out: _sov_alloc(16)
    dummy: syscall(228,1,clock,0,0,0,0)
    start: peek_i64(clock,0) * 1000000000 + peek_i64(clock,8)
    result: kernel(2000000)
    dummy: syscall(228,1,clock,0,0,0,0)
    elapsed: peek_i64(clock,0) * 1000000000 + peek_i64(clock,8) - start
    poke_i64(out,0,elapsed)
    poke_i64(out,8,result)
    dummy: syscall(1,1,out,16,0,0,0)
'''
c='''#include <stdint.h>
#include <unistd.h>
#include <time.h>
static int64_t choose(int64_t x,int64_t mode){if(mode==1)return x+7;return x*3;}
__attribute__((noinline,noipa)) static int64_t kernel(int64_t n){int64_t s=0;for(int64_t i=0;i<n;i++)s+=choose(i,i&1);return s;}
static int64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ll+t.tv_nsec;}
int main(){int64_t start=now(),v=kernel(2000000),out[2]={now()-start,v};write(1,out,sizeof out);}
'''
def run(cmd):
 p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=r,capture_output=True,timeout=18)
 assert p.returncode==0,(cmd,p.returncode,p.stderr)
 return p.stdout
with tempfile.TemporaryDirectory(prefix='sov-body-bench-') as td:
 t=Path(td);src=t/'b.sov';src.write_text(s);cs=t/'b.c';cs.write_text(c)
 images={lane:t/lane for lane in ['baseline','candidate','gcc']}
 for lane,cc in [('baseline',(r/a.baseline).resolve()),('candidate',r/'compilers/linux/compiler')]:run([cc,src,'-o',images[lane]])
 run(['gcc','-O3','-march=native','-flto',cs,'-o',images['gcc']])
 times={k:[] for k in images};expected=sum(i+7 if i&1 else i*3 for i in range(2000000))
 for i in range(7):
  for k in list(images)[::1 if i%2==0 else -1]:
   ns,value=struct.unpack('<qq',run([images[k]]));assert value==expected,(k,value,expected);times[k].append(ns)
 report=dict(source=s,source_sha256=hashlib.sha256(s.encode()).hexdigest(),twin=c,twin_sha256=hashlib.sha256(c.encode()).hexdigest(),compiler_sha256=hashlib.sha256((r/'compilers/linux/compiler').read_bytes()).hexdigest(),scope='kernel only; fresh serial alternating pinned processes; full i64 checksum verified',expected=expected,samples_ns=times,median_us={k:statistics.median(v)/1000 for k,v in times.items()},image_bytes={k:v.stat().st_size for k,v in images.items()})
 (r/'tools/fast/evidence/body-inline-bench.json').write_text(json.dumps(report,indent=2)+'\n');print(report['median_us'],report['image_bytes'])
