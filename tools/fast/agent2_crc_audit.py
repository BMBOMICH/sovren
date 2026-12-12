#!/usr/bin/env python3
"""Pinned 16-MiB IEEE CRC-32, independent zlib digest, GCC/zlib throughput."""
import argparse,hashlib,json,os,resource,statistics,subprocess,tempfile,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
N=16*1024*1024
SOV='''# unsafe-module
use crc32
use mem
now ts:
    unsafe:
        dummy: syscall(228,1,ts,0,0,0,0)
        return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
main:
    unsafe:
        p: mem_new(16777216)
        mem_zero(p,16777216)
        ts: _sov_alloc(16)
        t0: now(ts)
        c: crc32_bytes(p,16777216)
        elapsed: now(ts) - t0
        print elapsed
        print c
'''
C=r'''#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <zlib.h>
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
int main(void){unsigned char *p=calloc(16777216,1);if(!p)return 3;for(int i=0;i<16777216;i+=4096)((volatile unsigned char*)p)[i]=0;uint64_t t=now();unsigned long c=crc32(0,p,16777216);t=now()-t;printf("%llu\n%lu\n",(unsigned long long)t,c);free(p);return 0;}
'''
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def sha(x):return hashlib.sha256(x).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--repeat',type=int,default=5);ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cc=ROOT/'compilers/linux/compiler';samples={'sov':[],'gcc_zlib':[]};expected=0
    for _ in range(N//65536):expected=zlib.crc32(bytes(65536),expected)
    with tempfile.TemporaryDirectory(prefix='sov-agent2-crc-') as td:
        t=Path(td);ss=t/'crc.sov';cs=t/'crc.c';ss.write_text(SOV);cs.write_text(C);images={k:t/k for k in samples}
        for command in ([cc,ss,'-o',images['sov']],['gcc','-O3','-march=native',cs,'-o',images['gcc_zlib'],'-lz']):
            p=run(command);assert p.returncode==0,(command,p.returncode,p.stderr)
        for i in range(a.repeat):
            for lane in list(images) if i%2==0 else list(images)[::-1]:
                p=run([images[lane]]);assert p.returncode==0,(lane,p.returncode,p.stderr)
                ns,crc=map(int,p.stdout.split());assert ns>0 and crc==expected,(lane,ns,crc,expected);samples[lane].append(ns)
    med={k:statistics.median(v)/1e6 for k,v in samples.items()}
    result=dict(compiler_sha256=sha(cc.read_bytes()),fixture='16 MiB zero bytes, IEEE reflected CRC-32',work_units=N,metric='bytes',source_sha256=sha(SOV.encode()),twin_sha256=sha(C.encode()),gcc_flags=['-O3','-march=native','-lz'],sov_flags=[],zlib_version=zlib.ZLIB_RUNTIME_VERSION,expected_crc=expected,scope='in-process clock; allocation, pre-touch and output excluded; pinned serial alternating fresh processes',samples_ns=samples,median_ms=med,ratio=med['sov']/med['gcc_zlib'],target_ms=6,target_met=med['sov']<=6,bytes_per_second={k:N*1000/v for k,v in med.items()},byte_oracle_passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
