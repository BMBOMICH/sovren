#!/usr/bin/env python3
"""Fresh TCC/Sovren compile timings with independent execution contracts.

The retained medium/large Sovren programs deliberately reach checked overflow;
the C fixtures use the TCC x86-64 wrapping execution contract. Both are checked
before timings are accepted. Their distinct arithmetic semantics are explicit.
"""
import argparse
import hashlib
import json
import os
import re
import signal
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path("/root/sovren-fast")
MIN, MAX, MASK = -(1 << 63), (1 << 63) - 1, (1 << 64) - 1


def signed(value):
    value &= MASK
    return value - (1 << 64) if value > MAX else value


def checked(value):
    if not MIN <= value <= MAX:
        raise OverflowError
    return value


def oracle(source, wrapping):
    """Evaluate the retained arithmetic independently of either executable."""
    calls = [(int(a), int(b)) for a, b in re.findall(r's.*?(?:bench_fn|f)(\d+)\(s,\s*(\d+)\)', source)]
    if not calls:
        raise ValueError('benchmark has no retained calls')
    value = 0
    for number, factor in calls:
        try:
            if wrapping:
                x = signed(signed(value * factor) + number)
                y = signed((x & MASK) ^ (signed(value << 3) & MASK))
                y = signed(y - factor) if y > number * 7 else signed(y + value)
                value = signed(value + signed(y + (x >> 2)))
            else:
                x = checked(checked(value * factor) + number)
                y = signed((x & MASK) ^ (checked(value * 8) & MASK))
                y = checked(y - factor) if y > number * 7 else checked(y + value)
                quotient = abs(x) // 4 * (-1 if x < 0 else 1)
                value = checked(value + checked(y + quotient))
        except OverflowError:
            return (-signal.SIGILL, b'', b'')
    return (value & 63, b'', b'') if wrapping else (0, f'{value}\n'.encode(), b'')


def run(command):
    return subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=15)


def execute(image, expected):
    result = run([image])
    actual = (result.returncode, result.stdout, result.stderr)
    if actual != expected:
        raise RuntimeError(f'{image.name}: execution {actual!r}, expected {expected!r}')
    return dict(returncode=result.returncode, stdout=result.stdout.decode(), stderr=result.stderr.decode())


def bench(command, count):
    samples = []
    for _ in range(count):
        start = time.perf_counter_ns()
        result = run(command)
        elapsed = time.perf_counter_ns() - start
        if result.returncode or result.stdout or result.stderr:
            raise RuntimeError(f'compile failed: {command!r}: {result.returncode}, {result.stdout!r}, {result.stderr!r}')
        samples.append(elapsed)
    return dict(samples_ns=samples, median_ms=statistics.median(samples) / 1e6,
                successful_compiler_return_codes=[0] * count)


def bench_pair(commands, count):
    """Rotate compiler order so a timed batch cannot favor one host interval."""
    samples = [[], []]
    order = []
    for trial in range(count):
        lanes = (0, 1) if trial % 2 == 0 else (1, 0)
        order.append(list(lanes))
        for lane in lanes:
            measured = bench(commands[lane], 1)
            samples[lane].extend(measured['samples_ns'])
    return ([dict(samples_ns=values, median_ms=statistics.median(values) / 1e6,
                  successful_compiler_return_codes=[0] * len(values))
             for values in samples], order)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    compiler = args.compiler.resolve()
    tcc = ROOT / 'tests/tccinst/bin/tcc'
    if not os.access(tcc, os.X_OK):
        raise RuntimeError(f'TCC is not executable: {tcc}')
    if hasattr(os, 'sched_getaffinity'):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    rows = []
    print(f"{'case':12} {'bytes':>9} {'tcc ms':>9} {'sov ms':>9} {'ratio':>8}")
    with tempfile.TemporaryDirectory(prefix='sov-tccbench-') as directory:
        directory = Path(directory)
        for name in ('s', 'm', 'l'):
            csource = ROOT / f'tests/tccbench/{name}.c'
            ssource = ROOT / f'tests/tccbench/{name}.sov'
            cimage, simage = directory / (name + '-c'), directory / (name + '-sov')
            ccommand = [tcc, '-B' + str(ROOT / 'tests/tccinst/lib/tcc'), '-o', cimage, csource]
            scommand = [compiler, ssource, '-o', simage]
            (ct, st), sample_order = bench_pair((ccommand, scommand), 7)
            controls = dict(c=execute(cimage, oracle(csource.read_text(), True)),
                            sov=execute(simage, oracle(ssource.read_text(), False)))
            ratio = st['median_ms'] / ct['median_ms']
            rows.append(dict(case=name, source_bytes=ssource.stat().st_size,
                             source_sha256=hashlib.sha256(ssource.read_bytes()).hexdigest(),
                             c_source_sha256=hashlib.sha256(csource.read_bytes()).hexdigest(),
                             tcc=ct, sov=st, execution=controls, ratio=ratio,
                             compile_sample_order=[['tcc' if lane == 0 else 'sov' for lane in order]
                                                   for order in sample_order],
                             parity_limit=1.0, passed=ratio <= 1.0))
            print(f"{name:12} {ssource.stat().st_size:9} {ct['median_ms']:9.3f} {st['median_ms']:9.3f} {ratio:7.3f}x")
        source = Path('/root/sovren-fast/work/completion-20261207/feature-bce-intervals/native_core.sov')
        image = directory / 'self'
        timing = bench([compiler, source, '-o', image, '--unsafe', '--allow-fs'], 5)
        generation = directory / 'self-next'
        result = run([image, source, '-o', generation, '--unsafe', '--allow-fs'])
        if result.returncode or result.stdout or result.stderr or image.read_bytes() != generation.read_bytes():
            raise RuntimeError('full native compiler self-build is not a fixed point')
        timing.update(source_bytes=source.stat().st_size,
                      source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                      output_sha256=hashlib.sha256(image.read_bytes()).hexdigest(), fixed_point=True)
        print(f"{'SOVREN self':12} {source.stat().st_size:9} {'':>9} {timing['median_ms']:9.3f}")
    report = dict(schema=1, compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  tcc_sha256=hashlib.sha256(tcc.read_bytes()).hexdigest(), cases=rows,
                  self_compile=timing, passed=all(row['passed'] for row in rows),
                  execution_contract='C: TCC x86-64 signed wrapping/shift; Sovren: checked arithmetic and truncating division',
                  timing='fresh processes, rotating compiler order within each case, OS page cache warm, no build-result cache; compiler return code and exact outputs checked')
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
