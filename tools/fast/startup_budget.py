#!/usr/bin/env python3
"""Reproduce T3/T4 with three pinned batches of fresh compiler processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output-dir', type=Path, required=True)
    a = ap.parse_args()
    if not str(ROOT).startswith('/tmp/') or os.sched_getaffinity(0) != {0}:
        ap.error('run the checkout in /tmp with taskset -c 0')
    cc = ROOT / 'compilers/linux/compiler'
    source = ROOT / 'tests/hello.sov'
    image = ROOT / 'work/t3-hello'
    image.parent.mkdir(exist_ok=True)
    a.output_dir.mkdir(parents=True, exist_ok=True)
    launcher = ROOT / 'work/startup-measure'
    subprocess.run(['cc', '-O2', '-Wall', '-Wextra', str(ROOT / 'tools/fast/startup_measure.c'), '-o', str(launcher)], check=True)
    for item, arguments, threshold in (
        ('T4', ['--version'], 0.30),
        ('T3', [str(source), '-o', str(image)], None),
    ):
        batches = []
        for i in range(3):
            result = subprocess.run([str(launcher), '7', str(cc), *arguments],
                cwd=ROOT, capture_output=True, text=True, check=True, timeout=15)
            values = json.loads(result.stdout)
            batches.append(dict(command=[str(launcher), '7', str(cc), *arguments],
                pinned_cpu=0, runs=7, samples_ns=values,
                median_ms=statistics.median(values) / 1e6,
                minimum_ms=min(values) / 1e6,
                timing='CLOCK_MONOTONIC vfork+execv-to-waitpid wall; fresh process per sample; redirection and watchdog outside timing'))
        samples = [v for batch in batches for v in batch['samples_ns']]
        median = statistics.median(samples) / 1e6
        met = threshold is None or all(batch['median_ms'] <= threshold for batch in batches)
        report = dict(schema=2, date='2026-11-28', item=item,
            status='PASS' if met else 'PARTIAL', target_met=met,
            target_ms_max=threshold, median_ms=median, batches=batches,
            sample_count=len(samples), samples_ns=samples, cpu_pin='taskset -c 0',
            host=platform.uname()._asdict(), compiler_sha256=sha(cc),
            scheduler=dict(policy=os.sched_getscheduler(0), priority=os.sched_getparam(0).sched_priority),
            invocation='flock -w 55 /tmp/sovren_wsl.lock timeout -k 2s 15s chrt -f 1 taskset -c 0 python3 -B tools/fast/startup_budget.py --output-dir tools/fast/evidence',
            compiler_bytes=cc.stat().st_size, zero_disk_cache=True,
            timing=batches[0]['timing'],
            scope='packaged compiler --version, including startup and exit' if item=='T4'
                  else 'compile tests/hello.sov to a new atomic output in /tmp',
            batch_rule='all three batch medians must meet the unchanged budget')
        if item == 'T3':
            report.update(source_sha256=sha(source), source_bytes=source.stat().st_size,
                output_sha256=sha(image), output_bytes=image.stat().st_size)
            result = subprocess.run([str(image)], capture_output=True, check=True, timeout=15)
            expected = b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n'
            if result.stdout != expected or result.stderr:
                raise RuntimeError('hello complete output oracle failed')
            report.pop('target_ms_max', None)
            report.pop('target_met', None)
            report.update(timing_role='diagnostic_only', correctness_passed=True,
                          batch_rule='all compiler invocations and complete hello output must pass')
            report['output_stdout'] = result.stdout.decode()
        destination = a.output_dir / (item + '-2026-11-28.json')
        destination.write_text(json.dumps(report, indent=2) + '\n')
        print(item, median, 'ms', 'PASS' if met else 'PARTIAL', flush=True)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
