#!/usr/bin/env python3
"""Kernel-only clocks on the pinned 1M-i64 x100 array_sum fixture."""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile,time
from pathlib import Path
from loop_bench import SUM_SOV,SUM_C
ROOT=Path(__file__).resolve().parents[2]
CLOCK='''now ts:
    dummy: syscall(228,1,ts,0,0,0,0)
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
emit p:
    return syscall(1,1,p,8,0,0,0)
'''
SOV=CLOCK+SUM_SOV.replace('    total: 0','    ts: _sov_alloc(16)\n    stamp: _sov_alloc(8)\n    start: now(ts)\n    total: 0').replace('    print total','    elapsed: now(ts) - start\n    poke_i64(stamp,0,elapsed)\n    emit(stamp)\n    print total')
C=SUM_C.replace('#include <stdio.h>','#include <stdio.h>\n#include <time.h>\n#include <unistd.h>\nstatic uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}').replace('    uint64_t total=0;','    uint64_t start=now();\n    uint64_t total=0;').replace('    printf(', '    uint64_t elapsed=now()-start;write(1,&elapsed,8);\n    printf(')
def run(cmd):
    start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18);return p,time.perf_counter_ns()-start

def sha(x):return hashlib.sha256(x).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=5);ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cc=ROOT/a.compiler;samples={'sov':[],'gcc':[]};walls={k:[] for k in samples}
    with tempfile.TemporaryDirectory(prefix='sov-agent2-sum-') as td:
        t=Path(td);ss=t/'sum.sov';cs=t/'sum.c';ss.write_text(SOV);cs.write_text(C);images={k:t/k for k in samples}
        for cmd in ([cc,ss,'-o',images['sov']],['gcc','-O3','-march=native',cs,'-o',images['gcc']]):
            p,_=run(cmd);assert p.returncode==0,(cmd,p.returncode,p.stderr)
        for i in range(a.repeat):
            for lane in list(images) if i%2==0 else list(images)[::-1]:
                p,wall=run([images[lane]]);assert p.returncode==0 and p.stdout[8:]==b'49950000000\n',(lane,p.returncode,p.stdout[:100],p.stderr)
                ns=struct.unpack('<Q',p.stdout[:8])[0];assert 0<ns<=wall,(lane,ns,wall);samples[lane].append(ns);walls[lane].append(wall)
    med={k:statistics.median(v)/1e6 for k,v in samples.items()}
    result=dict(compiler_sha256=sha(cc.read_bytes()),source_sha256=sha(SUM_SOV.encode()),twin_sha256=sha(SUM_C.encode()),clocked_source_sha256=sha(SOV.encode()),clocked_twin_sha256=sha(C.encode()),work_units=100000000,metric='i64 elements',logical_input_bytes=800000000,scope='100 calls to reduce 1M i64 elements; input allocation/construction and output excluded',samples_ns=samples,wall_samples_ns=walls,median_ms=med,ratio=med['sov']/med['gcc'],target_ms=[9,15],target_met=med['sov']<=15,result_sha256=sha(b'49950000000\n'),gcc_flags=['-O3','-march=native'],sov_flags=[],provenance='Newly pinned existing SUM_SOV fixture; original November 17 source is not established')
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
