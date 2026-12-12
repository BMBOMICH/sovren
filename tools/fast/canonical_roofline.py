#!/usr/bin/env python3
"""Newly pinned canonical matmul/math, serial C twins and independent outputs.

Every invocation compiles both languages afresh. An eight-byte elapsed-ns
prefix is excluded from the pinned result hash. Complete result payloads
are compared byte-for-byte, including all 65536 matrix elements or all
1000 math values quantized outside the timed loop to six decimal places.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import statistics
import struct
import tempfile
import time

from loop_bench import wait_process

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'tools/fast/targets/canonical_roofline.json'


def reference(name):
    if name == 'matmul256':
        a = [[((i * 256 + k) * 17 + 3) % 31 - 15 for k in range(256)] for i in range(256)]
        columns = [[((k * 256 + j) * 13 + 11) % 29 - 14 for k in range(256)] for j in range(256)]
        values = [sum(x * y for x, y in zip(row, col)) for row in a for col in columns]
    else:
        assert name == 'math1000'
        x = 1.0; values = []
        for _ in range(1000):
            x = math.exp(math.sin(math.sqrt(x)))
            values.append(int(x * 1000000.0))
    return struct.pack('<' + str(len(values)) + 'q', *values)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', choices=['matmul256', 'math1000'])
    ap.add_argument('--repeat', type=int, default=15)
    ap.add_argument('--verify-only', action='store_true')
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    args = ap.parse_args()
    assert 1 <= args.repeat <= 151
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cpu = min(os.sched_getaffinity(0)); os.sched_setaffinity(0, {cpu})
    manifest = json.loads(MANIFEST.read_text()); cc = ROOT / args.compiler
    result = dict(provenance=manifest['provenance'], compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  manifest_sha256=hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
                  gcc_version=wait_process(['gcc', '--version']).stdout.decode().splitlines()[0],
                  host=list(os.uname()), pinned_cpu=cpu, processes='fresh, serial, alternating order',
                  timing='blocking wait; monotonic wall clock; in-process CLOCK_MONOTONIC kernel ns', rows=[])
    with tempfile.TemporaryDirectory(prefix='sov-canonical-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        for row in manifest['rows']:
            if args.only and row['name'] != args.only: continue
            source = ROOT / row['source']; twin = ROOT / row['twin']
            assert hashlib.sha256(source.read_bytes()).hexdigest() == row['source_sha256'], 'unpinned Sovren source'
            assert hashlib.sha256(twin.read_bytes()).hexdigest() == row['twin_sha256'], 'unpinned C source'
            expected = reference(row['name'])
            assert len(expected) == row['result_bytes']
            assert hashlib.sha256(expected).hexdigest() == row['result_sha256'], 'independent output reference changed'
            images = {'sov': t / 'sov', 'gcc': t / 'gcc'}
            commands = {'sov': [str(cc), str(source), '-o', str(images['sov'])],
                        'gcc': ['gcc', *row['gcc_flags'], str(twin), '-o', str(images['gcc']), *row['link_flags']]}
            for lane, command in commands.items():
                p = wait_process(command, cwd=ROOT)
                assert p.returncode == 0, (row['name'], lane, 'build', p.returncode, p.stderr[-500:])
            kernel = {k: [] for k in images}; wall = {k: [] for k in images}
            repeats = 1 if args.verify_only else args.repeat
            for sample in range(repeats):
                for lane in (list(images) if sample % 2 == 0 else list(images)[::-1]):
                    start = time.perf_counter_ns(); p = wait_process([str(images[lane])], cwd=ROOT)
                    elapsed = time.perf_counter_ns() - start
                    assert p.returncode == 0, (row['name'], lane, 'run', p.returncode, p.stderr[-500:])
                    assert len(p.stdout) == 8 + len(expected), (row['name'], lane, 'output length', len(p.stdout))
                    assert p.stdout[8:] == expected, (row['name'], lane, 'byte mismatch', hashlib.sha256(p.stdout[8:]).hexdigest())
                    measured = struct.unpack('<Q', p.stdout[:8])[0]
                    assert 0 < measured <= elapsed, (row['name'], lane, 'invalid kernel clock', measured, elapsed)
                    kernel[lane].append(measured); wall[lane].append(elapsed)
            med = lambda x: {k: round(statistics.median(v) / 1000, 3) for k, v in x.items()}
            data = dict(row, commands=commands, repeat=repeats, image_sha256={k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in images.items()},
                        kernel_samples_ns=kernel, wall_samples_ns=wall, kernel_median_us=med(kernel), wall_median_us=med(wall),
                        kernel_ratio=round(statistics.median(kernel['sov']) / statistics.median(kernel['gcc']), 3),
                        wall_ratio=round(statistics.median(wall['sov']) / statistics.median(wall['gcc']), 3), byte_equal=True, independent_reference=True)
            result['rows'].append(data)
            print(row['name'], 'byte-equal', len(expected), 'B', 'kernel_us', data['kernel_median_us'], 'ratio', data['kernel_ratio'], flush=True)
    result['passed'] = True
    if args.output: (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print(f"{len(result['rows'])}/{len(result['rows'])} newly pinned canonical rows verified")


if __name__ == '__main__': main()
