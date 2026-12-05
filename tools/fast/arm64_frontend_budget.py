#!/usr/bin/env python3
"""T5 exact-image checks and three CPU-0 runs. QEMU never proves native speed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
import time
ROOT = Path(__file__).resolve().parents[2]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(command, **kw):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,command)],cwd=ROOT,check=True,capture_output=True,timeout=18,**kw)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline',type=Path)
    ap.add_argument('--source',type=Path,default=ROOT/'tools/fast/native_core_arm64.sov')
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    assert str(ROOT).startswith('/tmp/') and os.sched_getaffinity(0)=={0}, 'run in /tmp with taskset -c 0'
    native=platform.machine().lower() in ('aarch64','arm64')
    runner=[] if native else ['qemu-aarch64']
    cc=ROOT/'compilers/drivers/sovren-backend-arm64.pack'
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-t5-') as td:
        d=Path(td)
        run(['python3','-B',ROOT/'tools/fast/gen_arm64_frontend.py'])
        check=d/'check'
        run(['aarch64-linux-gnu-gcc','-O2','-static','-Wall','-Wextra','-Werror',ROOT/'tools/fast/arm64_frontend_checks.c',ROOT/'tools/fast/arm64_frontend_checks.S',ROOT/'tools/fast/arm64_frontend.S','-o',check])
        p=run([*runner,check])
        rows.append(dict(name='guarded-vector-tails-hash-collisions-and-fallback',passed=True,stdout=p.stdout.decode(),binary_sha256=sha(check)))
        fixed=[]
        seed=cc
        for gen in range(3):
            out=d/f'gen{gen}'
            run([*runner,seed,ROOT/'tools/fast/native_core_arm64.sov','-o',out,'--unsafe','--allow-fs'])
            fixed.append(sha(out)); seed=out
        assert len(set([sha(cc),*fixed]))==1
        rows.append(dict(name='shipped==gen1==gen2==gen3',passed=True,sha256=fixed))
        core=(ROOT/'tools/fast/native_core_arm64.sov').read_text()
        anchor='  compile_src(nlen)\n'
        assert core.count(anchor)==1
        diagnostic=d/'diagnostic.sov'
        diagnostic.write_text(core.replace(anchor,anchor+'  print frontend_active\n'))
        dc=d/'diagnostic'
        run([*runner,cc,diagnostic,'-o',dc,'--unsafe','--allow-fs'])
        controls=[]
        for label,source,want in (
                ('exact',core,b'1\n'),
                ('modified-body',core.replace('  h: 5381\n','  h: 5382\n',1),b'0\n')):
            probe=d/(label+'.sov');probe.write_text(source)
            result=run([*runner,dc,probe,'-o',d/label,'--unsafe','--allow-fs'])
            assert result.stdout==want and not result.stderr,(label,result.stdout,result.stderr)
            controls.append(dict(name=label,source_sha256=sha(probe),stdout=result.stdout.decode()))
        rows.append(dict(name='exact-source-accept-and-modified-body-decline',passed=True,controls=controls))
        timing=[]
        for label,compiler in ([('before',a.baseline)] if a.baseline else [])+[('after',cc)]:
            samples=[]; hashes=[]
            for i in range(3):
                image=d/(label+str(i))
                cmd=[*runner,compiler,a.source,'-o',image,'--unsafe','--allow-fs']
                start=time.perf_counter_ns()
                p=run(cmd)
                samples.append((time.perf_counter_ns()-start)/1e6)
                assert not p.stdout and not p.stderr
                hashes.append(sha(image))
            assert len(set(hashes))==1
            median=statistics.median(samples)
            timing.append(dict(label=label,compiler_sha256=sha(compiler),samples_ms=samples,median_ms=median,mb_per_s=a.source.stat().st_size/1000/median,output_sha256=hashes[0],command=list(map(str,cmd)),scope='complete fresh compile, including QEMU startup and bounded supervisor'))
        # Same-source output equality proves the lookup/hash rewrite preserves
        # the emitted image, even when its internal bucket layout changes.
        if len(timing)==2: assert timing[0]['output_sha256']==timing[1]['output_sha256'],timing
    doc=dict(schema=1,item='T5',date='2026-11-28',compiler_sha256=sha(cc),core_sha256=sha(ROOT/'tools/fast/native_core_arm64.sov'),source_sha256=sha(a.source),source_bytes=a.source.stat().st_size,host=platform.uname()._asdict(),cpu_pin='taskset -c 0',scheduler=dict(policy=os.sched_getscheduler(0),priority=os.sched_getparam(0).sched_priority),runner=runner,native_verified=native,rows=rows,timing=timing,frontend_budget_mb_per_s=90,frontend_budget_qualified=False,limitation='Full compiler QEMU wall time is not isolated frontend throughput or native ARM64 certification. Native speed budget remains open until measured on hardware.')
    if len(timing)==2: doc['same_source_speedup']=timing[0]['median_ms']/timing[1]['median_ms']
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(doc,indent=2)+'\n')
    print(json.dumps({'checks':len(rows),'timing':timing,'native_verified':native}))
if __name__=='__main__': main()
