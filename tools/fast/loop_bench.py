#!/usr/bin/env python3
"""Paired C3b loop measurements; fresh compiles, verified answers, serial runs.

fpdot uses the existing 10,000 x 300 source and an independent gcc -O2 twin.
array_sum uses a pinned 1,000,000 x 100 workload and gcc -O3 -march=native.
blur uses the unchanged Goose-16 256x256 three-pass source, default checked
Sovren compilation and its gcc -O2 twin. --baseline adds a third compiler lane.
Reported times include process startup and input construction in both languages.
Raw serial samples and image hashes are retained.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import statistics
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
DOT_C=r"""#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
__attribute__((noinline,noipa))
static double dot(const double *a, const double *b, int64_t n) {
    double s = 0;
    for (int64_t i = 0; i < n; ++i) s = s + a[i] * b[i];
    return s;
}
int main(void) {
    double *a = malloc(80016), *b = malloc(80016);
    if (!a || !b) return 1;
    for (int64_t i = 0; i < 10000; ++i) {
        a[i] = (double)(i + 1) / 7;
        b[i] = (double)(i + 3) / 11;
    }
    double acc = 1;
    for (int64_t r = 0; r < 300; ++r) acc += dot(a,b,10000);
    printf("%lld\n", (long long)(int64_t)acc);
    free(a); free(b);
    return 0;
}
"""
SUM_SOV="""reduce a n:
    s: 0
    i: 0
    as long as i < n
        s: s + peek_i64(a, i * 8)
        i: i + 1
    return s
main:
    a: _sov_alloc(8000000)
    i: 0
    as long as i < 1000000
        poke_i64(a, i * 8, i % 1000)
        i: i + 1
    total: 0
    r: 0
    as long as r < 100
        total: total + reduce(a, 1000000)
        r: r + 1
    print total
"""
SUM_C=r"""#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
__attribute__((noinline,noipa))
static uint64_t reduce(const uint64_t *a,int64_t n) {
    uint64_t s=0;
    for(int64_t i=0;i<n;i++) s+=a[i];
    return s;
}
int main(void) {
    uint64_t *a=malloc(8000000);
    if(!a) return 1;
    for(int64_t i=0;i<1000000;i++) a[i]=i%1000;
    uint64_t total=0;
    for(int r=0;r<100;r++) total+=reduce(a,1000000);
    printf("%llu\n",(unsigned long long)total);
    free(a);
    return 0;
}
"""

def wait_process(command, timeout=4, cwd=None):
    """Bounded blocking reap: Popen timeout polling biases millisecond runs."""
    child=subprocess.Popen(command,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    expired=False
    def alarm(signum,frame):
        nonlocal expired
        expired=True
        child.kill()
    previous=signal.signal(signal.SIGALRM,alarm)
    signal.setitimer(signal.ITIMER_REAL,timeout)
    try:
        out,err=child.communicate()
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,previous)
    if expired:
        raise subprocess.TimeoutExpired(command,timeout,output=out,stderr=err)
    return subprocess.CompletedProcess(command,child.returncode,out,err)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--only',choices=['fpdot','array_sum','blur'],default='fpdot')
    ap.add_argument('--repeat',type=int,default=11)
    ap.add_argument('--output')
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--baseline')
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cc=ROOT/a.compiler
    with tempfile.TemporaryDirectory(prefix='sov-loop-bench-') as td:
        tmp=Path(td)
        src=ROOT/'tests/exec/fpdot.sov'
        cflags=['-O2']
        twin=DOT_C
        expected=b'1299285759741\n'
        if a.only=='array_sum':
            src=tmp/'sum.sov'; src.write_text(SUM_SOV)
            cflags=['-O3','-march=native']
            twin=SUM_C
            expected=b'49950000000\n'
        sov_flags=['--unsafe']
        if a.only=='blur':
            src=ROOT/'tests/goose/blur.sov'
            twin=(ROOT/'tools/fast/twins/goose/blur.c').read_text()
            cflags=['-O2']
            sov_flags=[]
            expected=None
        csrc=tmp/'twin.c'; csrc.write_text(twin)
        sov=tmp/'sov'; gcc=tmp/'gcc'
        for cmd in ([cc,src,'-o',sov,*sov_flags],['gcc',*cflags,csrc,'-o',gcc]):
            p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)
            assert p.returncode==0,(cmd,p.stderr)
        images={'sov':sov,'gcc':gcc}
        if a.baseline:
            before=tmp/'baseline'
            p=subprocess.run(list(map(str,[ROOT/a.baseline,src,'-o',before,*sov_flags])),cwd=ROOT,capture_output=True,timeout=4)
            assert p.returncode==0,('baseline compile',p.stderr)
            images['baseline']=before
        if expected is None:
            p=subprocess.run([str(gcc)],capture_output=True,timeout=4)
            assert p.returncode==0,('reference',p.returncode,p.stderr)
            expected=p.stdout
        times={k:[] for k in images}
        for sample in range(a.repeat):
            order=list(images) if sample%2==0 else list(images)[::-1]
            for lane in order:
                start=time.perf_counter_ns()
                p=wait_process([str(images[lane])])
                elapsed=(time.perf_counter_ns()-start)/1000
                assert p.returncode==0 and p.stdout==expected,(lane,p.returncode,p.stdout)
                times[lane].append(elapsed)
        stats={k:{'min_us':round(min(v)),'median_us':round(statistics.median(v))} for k,v in times.items()}
        result={'workload':a.only,'compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),
                'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),
                'twin_sha256':hashlib.sha256(twin.encode()).hexdigest(),
                'sov_flags':sov_flags,'samples_us':times,
                'image_sha256':{k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in images.items()},
                'baseline_compiler_sha256':hashlib.sha256((ROOT/a.baseline).read_bytes()).hexdigest() if a.baseline else None,
                'gcc_flags':cflags,'repeat':a.repeat,'verified_stdout':expected.decode().strip(),
                'processes':'fresh, serial, interleaved, pinned to one allowed CPU',
                'scope':'process startup, input construction, kernel, output',
                'timing_method':'monotonic_ns; blocking communicate/waitpid; 4s SIGALRM child kill; no timeout polling',
                'stats':stats,'ratio_min':round(min(times['sov'])/min(times['gcc']),3),
                'ratio_median':round(statistics.median(times['sov'])/statistics.median(times['gcc']),3)}
        print(json.dumps(result,indent=2))
        if a.output: Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__': main()
