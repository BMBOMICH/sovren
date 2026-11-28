"""Paired fresh-process map/math measurements for pure floating summaries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import struct
import sys
import tempfile
import time
import resource

r = Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name == 'fast' else Path('/root/sovren_fast')
sys.path.insert(0, str(r / 'tools/fast'))
from loop_bench import wait_process

source = '''use f64
add_pair x y:
    return f64_add(f64_mul(x,y),f64_from_i64(1))
add_map a b d n:
    i: 0
    as long as i < n
        x: peek_i64(a,i * 8)
        y: peek_i64(b,i * 8)
        poke_i64(d,i * 8,add_pair(x,y))
        i: i + 1
    return 0
stamp ts:
    syscall(228,1,ts,0,0,0,0)
    sec: peek_i64(ts,0)
    ns: peek_i64(ts,8)
    return sec * 1000000000 + ns
main:
    n: 1000000
    a: _sov_alloc(n * 8)
    b: _sov_alloc(n * 8)
    d: _sov_alloc(n * 8)
    clock: _sov_alloc(16)
    out: _sov_alloc(16)
    i: 0
    as long as i < n
        poke_i64(a,i * 8,f64_from_i64(i % 1000))
        poke_i64(b,i * 8,f64_from_i64(i % 17))
        i: i + 1
    start: stamp(clock)
    rep: 0
    as long as rep < 10
        add_map(a,b,d,n)
        rep: rep + 1
    finished: stamp(clock)
    sum: 0
    i: 0
    as long as i < n
        sum: sum + f64_to_i64(peek_i64(d,i * 8))
        i: i + 1
    poke_i64(out,0,finished - start)
    poke_i64(out,8,sum)
    syscall(1,1,out,16,0,0,0)
'''
ap = argparse.ArgumentParser()
ap.add_argument('--compiler', default='compilers/linux/compiler')
ap.add_argument('--baseline', required=True)
ap.add_argument('--only', choices=['map', 'math1000'], default='map')
ap.add_argument('--repeat', type=int, default=31)
ap.add_argument('--output')
args = ap.parse_args(); assert 1 <= args.repeat <= 151
resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
cpu = min(os.sched_getaffinity(0)); os.sched_setaffinity(0, {cpu})
if args.only == 'math1000': source = (r / 'tools/fast/canonical_math.sov').read_text()
with tempfile.TemporaryDirectory(prefix='sov-float-inline-bench-', dir=os.environ.get('TMPDIR')) as td:
    tmp = Path(td); src = tmp / (args.only + '.sov'); src.write_text(source); images = {}; commands = {}; compilers = {}
    for lane, cc in [('baseline', r / args.baseline), ('sov', r / args.compiler)]:
        compilers[lane] = hashlib.sha256(cc.read_bytes()).hexdigest()
        out = tmp / lane
        commands[lane] = list(map(str, [cc, src, '-o', out]))
        p = wait_process(commands[lane], cwd=r)
        assert p.returncode == 0, (lane, p.returncode, p.stderr[-400:])
        images[lane] = out
    samples = {k: [] for k in images}; walls = {k: [] for k in images}
    checksum = sum((i % 1000) * (i % 17) + 1 for i in range(1000000))
    expected = struct.pack('<Q', checksum)
    if args.only == 'math1000':
        from canonical_roofline import reference
        expected = reference('math1000')
    for sample in range(args.repeat):
        for lane in (list(images) if sample % 2 == 0 else list(images)[::-1]):
            start = time.perf_counter_ns(); p = wait_process([str(images[lane])], cwd=r); wall = time.perf_counter_ns() - start
            assert p.returncode == 0 and p.stdout[8:] == expected, (lane, p.returncode, p.stderr)
            elapsed = struct.unpack('<Q', p.stdout[:8])[0]; assert 0 < elapsed <= wall
            samples[lane].append(elapsed)
            walls[lane].append(wall)
    payload = dict(workload=args.only, compiler_sha256=compilers['sov'], baseline_compiler_sha256=compilers['baseline'],
                   source_sha256=hashlib.sha256(source.encode()).hexdigest(), result_sha256=hashlib.sha256(expected).hexdigest(),
                   source=source, commands=commands, pinned_cpu=cpu, repeat=args.repeat,
                   image_sha256={k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in images.items()},
                   processes='fresh, serial, alternating order', timing='CLOCK_MONOTONIC kernel; perf_counter_ns wall; blocking waits',
                   samples_ns=samples, wall_samples_ns=walls,
                   median_ns={k: statistics.median(v) for k, v in samples.items()},
                   paired_ratio=statistics.median(x / y for x, y in zip(samples['sov'], samples['baseline'])), passed=True)
    if args.output: (r / args.output).write_text(json.dumps(payload, indent=2) + '\n')
    print({k: v for k, v in payload.items() if k in ('workload','repeat','median_ns','paired_ratio','passed')})
