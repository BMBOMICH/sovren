#!/usr/bin/env python3
"""Hash-only FNV clock; retain all 24 original string doublings and exact output."""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CLOCK='''now ts:
    dummy: syscall(228,1,ts,0,0,0,0)
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
emit p:
    return syscall(1,1,p,8,0,0,0)
'''
def sha(x):return hashlib.sha256(x).hexdigest()
def run(cmd):
    start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18);return p,time.perf_counter_ns()-start

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--repeat',type=int,default=5);ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    original=(ROOT/'tests/exec/fnv.sov').read_text();twin=(ROOT/'tools/fast/twins/fnv.c').read_text()
    source=CLOCK+original.replace('    h: 0 -','    ts: _sov_alloc(16)\n    stamp: _sov_alloc(8)\n    start: now(ts)\n    h: 0 -',1).replace('    print h','    elapsed: now(ts) - start\n    poke_i64(stamp,0,elapsed)\n    emit(stamp)\n    print h',1)
    c=twin.replace('int main(void) {','#include <time.h>\n#include <unistd.h>\nstatic uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}\nint main(void) {',1).replace('    uint64_t h =','    uint64_t start=now();\n    uint64_t h =',1).replace('    int64_t signed_h;','    uint64_t elapsed=now()-start;write(1,&elapsed,8);\n    int64_t signed_h;',1)
    expected=next(x['stdout_sha256'] for x in json.loads((ROOT/'tools/fast/targets/bench_manifest.json').read_text())['rows'] if x['name']=='fnv')
    cc=ROOT/'compilers/linux/compiler';samples={'sov':[],'gcc':[]};walls={k:[] for k in samples}
    with tempfile.TemporaryDirectory(prefix='sov-agent2-fnv-') as td:
        t=Path(td);ss=t/'fnv.sov';cs=t/'fnv.c';ss.write_text(source);cs.write_text(c);images={k:t/k for k in samples}
        for cmd in ([cc,ss,'-o',images['sov']],['gcc','-O3','-march=native','-flto',cs,'-o',images['gcc']]):
            p,_=run(cmd);assert p.returncode==0,(cmd,p.returncode,p.stderr)
        for i in range(a.repeat):
            for lane in list(images) if i%2==0 else list(images)[::-1]:
                p,wall=run([images[lane]]);assert p.returncode==0 and sha(p.stdout[8:])==expected,(lane,p.returncode,p.stdout[:100],p.stderr)
                ns=struct.unpack('<Q',p.stdout[:8])[0];assert 0<ns<=wall,(lane,ns,wall);samples[lane].append(ns);walls[lane].append(wall)
    med={k:statistics.median(v)/1e6 for k,v in samples.items()}
    result=dict(compiler_sha256=sha(cc.read_bytes()),source_sha256=sha(original.encode()),twin_sha256=sha(twin.encode()),clocked_source_sha256=sha(source.encode()),clocked_twin_sha256=sha(c.encode()),work_units=16777216,metric='bytes',scope='16 MiB FNV-1a only; same original 24 materialized doublings outside timer; output excluded',samples_ns=samples,wall_samples_ns=walls,median_ms=med,ratio=med['sov']/med['gcc'],target_ms=[14,25],target_met=med['sov']<=25,result_sha256=expected,gcc_flags=['-O3','-march=native','-flto'],sov_flags=[],provenance='Clocked copy of the surviving tests/exec/fnv.sov; primary full-process parity remains separately recorded')
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
