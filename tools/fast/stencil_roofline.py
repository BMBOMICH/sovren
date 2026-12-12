#!/usr/bin/env python3
"""Clock the unchanged Goose blur loops; output every cell for differential QA.

Temporary copies add clocks and binary output only. Tracked workload sources
remain untouched. Timing covers all three passes and copies, excluding input
construction, allocation and output. GCC lanes use both -O2 and -O3 native.
"""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
HELPERS='''now ts:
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
'''
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=11);ap.add_argument('--output');args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    sov=(ROOT/'tests/goose/blur.sov').read_text();c=(ROOT/'tools/fast/twins/goose/blur.c').read_text()
    sovtimed=HELPERS+sov.replace('    pass: 0\n','    ts: _sov_alloc(16)\n    stamp: _sov_alloc(8)\n    start: now(ts)\n    pass: 0\n',1)
    at=sovtimed.index('    t: 0\n');sovtimed=sovtimed[:at]+'''    elapsed: now(ts) - start
    poke_i64(stamp,0,elapsed)
    output(stamp,8)
    output(a,524288)
'''
    ctimed='#include <time.h>\n#include <stdint.h>\n#include <unistd.h>\nstatic uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}\n'+c
    ctimed=ctimed.replace('  for(int pass=0;','  uint64_t start=now();\n  for(int pass=0;',1)
    at=ctimed.index('  long long t=0;');ctimed=ctimed[:at]+'  uint64_t elapsed=now()-start;write(1,&elapsed,8);write(1,a,8*np);return 0;}\n'
    values=[i%251 for i in range(65536)]
    for _ in range(3):
        values=[(values[y*256+x]+(values[y*256+x-1] if x else 0)+(values[y*256+x+1] if x<255 else 0))//3 for y in range(256) for x in range(256)]
    expected=struct.pack('<65536q',*values);samples={k:[] for k in ['sov','gcc_O2','gcc_O3_native']};cc=ROOT/args.compiler
    with tempfile.TemporaryDirectory(prefix='sov-stencil-roof-') as td:
        t=Path(td);ss=t/'blur.sov';cs=t/'blur.c';ss.write_text(sovtimed);cs.write_text(ctimed)
        images={k:t/k for k in samples}
        for lane,command in [('sov',[cc,ss,'-o',images['sov'],'--unsafe']),('gcc_O2',['gcc','-O2',cs,'-o',images['gcc_O2']]),('gcc_O3_native',['gcc','-O3','-march=native',cs,'-o',images['gcc_O3_native']])]:
            p=run(command);assert p.returncode==0,(lane,p.returncode,p.stderr)
        for i in range(args.repeat):
            for lane in list(images) if i%2==0 else list(images)[::-1]:
                p=run([images[lane]]);assert p.returncode==0,(lane,p.returncode,p.stderr)
                assert p.stdout[8:]==expected,(lane,'cell mismatch')
                samples[lane].append(struct.unpack_from('<Q',p.stdout)[0])
        hashes={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in images.items()}
    med={k:statistics.median(v) for k,v in samples.items()};ratios={k:med['sov']/med[k] for k in ['gcc_O2','gcc_O3_native']}
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(sov.encode()).hexdigest(),twin_sha256=hashlib.sha256(c.encode()).hexdigest(),clocked_source_sha256=hashlib.sha256(sovtimed.encode()).hexdigest(),clocked_twin_sha256=hashlib.sha256(ctimed.encode()).hexdigest(),scope='original three passes and copies; clocks/output added only in ephemeral copies',processes='fresh serial alternating processes, one pinned CPU',samples_ns=samples,median_us={k:v/1000 for k,v in med.items()},ratios=ratios,target=1.0,target_met=ratios['gcc_O2']<=1.0,all_65536_cells_equal=True,result_sha256=hashlib.sha256(expected).hexdigest(),image_sha256=hashes)
    if args.output:(ROOT/args.output).write_text(json.dumps(report,indent=2)+'\n')
    print(report['median_us'],'ratios',ratios,'target',report['target_met'])
if __name__=='__main__':main()
