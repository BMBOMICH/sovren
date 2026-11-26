#!/usr/bin/env python3
"""Fresh alternating canonical math timings, retained series versus current library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import struct
import tempfile
import time

from canonical_roofline import reference
from f64_transcendentals import RETAINED, function
from loop_bench import wait_process

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--repeat',type=int,default=101); ap.add_argument('--output')
    ap.add_argument('--baseline-fixture',default='tools/fast/fixtures/f64_series_reference.sov'); args = ap.parse_args()
    assert 1 <= args.repeat <= 151
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3)); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cpu = min(os.sched_getaffinity(0)); os.sched_setaffinity(0,{cpu})
    current = (ROOT/'library/core/f64.sov').read_text(); old = current
    retained = (ROOT/args.baseline_fixture).read_text()
    names = ['f64_exp'] if args.baseline_fixture.endswith(('f64_exp_estrin_reference.sov','f64_exp_taylor_reference.sov')) else ['f64_exp','f64_poly_sin','f64_poly_cos']
    if args.baseline_fixture.endswith('f64_reduction_reference.sov'): names = ['f64_red']
    if args.baseline_fixture.endswith('f64_trig_dispatch_reference.sov'): names = ['f64_sin','f64_cos']
    if args.baseline_fixture.endswith('f64_small_trig_reference.sov'): names = ['f64_poly_sin','f64_poly_cos']
    for name in names:
        old = old.replace(function(old,name),function(retained,name))
    fixture = (ROOT/'tools/fast/canonical_math.sov').read_text().replace('use f64\n','')
    expected = reference('math1000'); info = {}; commands = {}
    with tempfile.TemporaryDirectory(prefix='sov-f64-trans-bench-',dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td); images = {}
        for name,library in [('retained',old),('sov',current)]:
            src = tmp/(name+'.sov'); src.write_text(library+'\n'+fixture); image = tmp/name
            command = list(map(str,[ROOT/'compilers/linux/compiler',src,'-o',image])); commands[name] = command
            p = wait_process(command,cwd=ROOT); assert p.returncode == 0,(name,p.returncode,p.stderr[-500:])
            images[name] = image
            info[name] = dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),library_sha256=hashlib.sha256(library.encode()).hexdigest(),image_sha256=hashlib.sha256(image.read_bytes()).hexdigest())
        samples = {name:[] for name in images}; walls = {name:[] for name in images}
        for i in range(args.repeat):
            for name in (list(images) if i%2 == 0 else list(images)[::-1]):
                start = time.perf_counter_ns(); p = wait_process([str(images[name])],cwd=ROOT); elapsed = time.perf_counter_ns()-start
                assert p.returncode == 0 and p.stdout[8:] == expected,(name,p.returncode,p.stderr[-400:])
                ns = struct.unpack('<Q',p.stdout[:8])[0]; assert 0 < ns <= elapsed
                samples[name].append(ns); walls[name].append(elapsed)
    result = dict(compiler_sha256=hashlib.sha256((ROOT/'compilers/linux/compiler').read_bytes()).hexdigest(),
                  fixture_sha256=hashlib.sha256((ROOT/'tools/fast/canonical_math.sov').read_bytes()).hexdigest(),
                  baseline_fixture=args.baseline_fixture,baseline_fixture_sha256=hashlib.sha256(retained.encode()).hexdigest(),
                  result_sha256=hashlib.sha256(expected).hexdigest(),info=info,commands=commands,pinned_cpu=cpu,repeat=args.repeat,
                  processes='fresh, serial, alternating order',timing='CLOCK_MONOTONIC kernel; blocking waits; perf_counter_ns wall',
                  samples_ns=samples,wall_samples_ns=walls,median_ns={k:statistics.median(v) for k,v in samples.items()},
                  paired_ratio=statistics.median(x/y for x,y in zip(samples['sov'],samples['retained'])),passed=True)
    if args.output: (ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print({k:result[k] for k in ('repeat','median_ns','paired_ratio','passed')})


if __name__ == '__main__': main()
