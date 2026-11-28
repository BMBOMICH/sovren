#!/usr/bin/env python3
"""Fresh serial baseline/candidate timing of a partially constant pure call.

The same source is compiled by both compilers. Arguments are unknown inside
the counted loop; the mode is known at the step -> choose call site. The
independent Python formula checks every fresh process's complete stdout.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
SOURCE='''choose x mode:
    if mode is 1
        return x + 7
    return x * 3
step x:
    return choose(x, 1)
main:
    total: 0
    i: 0
    as long as i < 2000000
        total: total + step(i)
        i: i + 1
    print total
'''

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--baseline',required=True)
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--repeat',type=int,default=9)
    ap.add_argument('--output')
    a=ap.parse_args()
    if a.repeat<1:ap.error('repeat must be positive')
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    compilers={name:(ROOT/path).resolve() for name,path in [('baseline',a.baseline),('candidate',a.compiler)]}
    expected=str(2000000*1999999//2+7*2000000).encode()+b'\n'
    with tempfile.TemporaryDirectory(prefix='sov-specialize-bench-') as td:
        tmp=Path(td);src=tmp/'calls.sov';src.write_text(SOURCE)
        images={}
        for lane,cc in compilers.items():
            images[lane]=tmp/lane
            p=subprocess.run([str(cc),str(src),'-o',str(images[lane])],cwd=ROOT,capture_output=True,timeout=4)
            assert p.returncode==0,(lane,p.returncode,p.stderr)
        times={lane:[] for lane in compilers}
        for sample in range(a.repeat):
            for lane in (['baseline','candidate'] if sample%2==0 else ['candidate','baseline']):
                t0=time.perf_counter_ns()
                p=subprocess.run([str(images[lane])],cwd=ROOT,capture_output=True,timeout=4)
                ns=time.perf_counter_ns()-t0
                assert p.returncode==0 and p.stdout==expected,(lane,p.returncode,p.stdout)
                times[lane].append(ns)
        result={'source':SOURCE,'source_sha256':hashlib.sha256(SOURCE.encode()).hexdigest(),
                'compiler_sha256':{lane:hashlib.sha256(cc.read_bytes()).hexdigest() for lane,cc in compilers.items()},
                'image_bytes':{lane:path.stat().st_size for lane,path in images.items()},
                'repeat':a.repeat,'samples_ns':times,'verified_stdout':expected.decode().strip(),
                'scope':'process startup, two million calls, checksum output; serial interleaved fresh pinned processes',
                'stats':{lane:{'min_ns':min(v),'median_ns':round(statistics.median(v))} for lane,v in times.items()},
                'candidate_over_baseline_median':statistics.median(times['candidate'])/statistics.median(times['baseline'])}
        print(json.dumps(result,indent=2))
        if a.output:Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
