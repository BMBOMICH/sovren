#!/usr/bin/env python3
"""Allocator, OOM and release contracts (Sub-batch 1 / P0.2, P0.3, P0.8).

Each case is a generated program compiled by the shipped compiler.  The
expected outcome is an exit code and, for the failure cases, the presence of a
specific diagnostic - never a signal.

  P0.3/M1  an allocation the heap cannot satisfy exits 3 with
           "sovren: out of memory (<n> bytes)"
  P0.2     mem_free of a misaligned pointer exits 71, of the same block twice
           exits 73, of a null pointer is a no-op
  P0.8     1,000,000 x (allocate 32 bytes, free it) stays inside the 8 ms budget
           and the process peak RSS stays under 1 MB
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
CHURN_N = 1_000_000
TARGET_MS = 8.0
RSS_BUDGET_KB = 1024


def compile_run(tmp, name, body):
    src = tmp / f'{name}.sov'
    src.write_text(body)
    out = tmp / name
    r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return None, f'compile failed: {(r.stderr or r.stdout).decode()[:160]}'
    # /usr/bin/time -v gives the child's peak RSS in KiB
    timed = subprocess.run(['/usr/bin/time', '-f', 'RSS %M', str(out)],
                           capture_output=True, timeout=300)
    return timed, None


def case_oom(tmp):
    t, err = compile_run(tmp, 'oom', 'use mem\nmain:\n'
                         '    p: mem_new(4611686018427387904)\n    print 1\n')
    if err:
        return err
    text = (t.stdout + t.stderr).decode(errors='replace')
    if t.returncode != 3:
        return f'exit {t.returncode}, want 3 (signal {t.returncode < 0})'
    if 'out of memory' not in text:
        return f'no OOM diagnostic: {text.strip()[:120]}'
    return 'pass (exit 3, diagnostic)'


def case_double_free(tmp):
    t, err = compile_run(tmp, 'dbl', 'use mem\nmain:\n    p: mem_new(64)\n'
                         '    mem_free(p)\n    mem_free(p)\n    print 1\n')
    if err:
        return err
    text = (t.stderr + t.stdout).decode(errors='replace')
    if t.returncode != 73 or 'double free' not in text:
        return f'exit {t.returncode}: {text.strip()[:120]}'
    return 'pass (exit 73)'


def case_misaligned(tmp):
    t, err = compile_run(tmp, 'mis', 'use mem\nmain:\n    p: mem_new(64)\n'
                         '    mem_free(p + 1)\n    print 1\n')
    if err:
        return err
    text = (t.stderr + t.stdout).decode(errors='replace')
    if t.returncode != 71 or 'misaligned' not in text:
        return f'exit {t.returncode}: {text.strip()[:120]}'
    return 'pass (exit 71)'


def case_null_free(tmp):
    t, err = compile_run(tmp, 'null', 'use mem\nmain:\n    p: 0\n    mem_free(p)\n'
                         '    q: mem_new(128)\n    mem_zero(q, 128)\n'
                         '    print peek_i64(q, 8)\n    mem_free(q)\n')
    if err:
        return err
    if t.returncode != 0 or t.stdout.strip() != b'0':
        return f'exit {t.returncode}, stdout {t.stdout[:40]!r}'
    return 'pass (null free is a no-op)'


def case_churn(tmp):
    body = ('use mem\nmain:\n'
            '    i: 0\n'
            f'    as long as i < {CHURN_N}\n'
            '        p: mem_new(32)\n'
            '        mem_free(p)\n'
            '        i: i + 1\n'
            '    print i\n')
    src = tmp / 'churn.sov'
    src.write_text(body)
    out = tmp / 'churn'
    r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return f'compile failed: {(r.stderr or r.stdout).decode()[:160]}'
    timed = subprocess.run(['/usr/bin/time', '-f', 'RSS %M', str(out)],
                           capture_output=True, timeout=300)
    text = timed.stderr.decode(errors='replace')
    if timed.returncode != 0 or timed.stdout.strip() != str(CHURN_N).encode():
        return f'exit {timed.returncode}, stdout {timed.stdout[:40]!r}'
    rss = 0
    for line in text.splitlines():
        if line.startswith('RSS '):
            rss = int(line.split()[1])
    # Wall time includes process startup.  The budget is for the churn loop, so
    # compare medians of the same binary and a null loop after warmup.
    import statistics
    import time
    null_src = tmp / 'nulloop.sov'
    null_src.write_text('main:\n    i: 0\n    as long as i < %d\n        i: i + 1\n'
                        '    print i\n' % CHURN_N)
    null_out = tmp / 'nulloop'
    r = subprocess.run([str(CC), str(null_src), '-o', str(null_out), '--unsafe'],
                       capture_output=True)
    if r.returncode != 0:
        return f'null-loop compile failed: {(r.stderr or r.stdout).decode()[:120]}'
    def median_ms(cmd):
        for _ in range(3):
            subprocess.run(cmd, capture_output=True, timeout=300, check=True)
        samples = []
        for _ in range(11):
            t0 = time.perf_counter_ns()
            subprocess.run(cmd, capture_output=True, timeout=300, check=True)
            samples.append((time.perf_counter_ns() - t0) / 1_000_000.0)
        return statistics.median(samples)

    dt = median_ms([str(out)])
    base = median_ms([str(null_out)])
    churn_ms = max(dt - base, 0.0)
    if churn_ms > TARGET_MS:
        return f'{churn_ms:.1f} ms churn > {TARGET_MS:.0f} ms target'
    if rss and rss > RSS_BUDGET_KB:
        return f'peak RSS {rss} KB > {RSS_BUDGET_KB} KB budget'
    return f'pass ({churn_ms:.1f} ms, peak RSS {rss} KB, target {TARGET_MS:.0f} ms)'


def case_strcat_growth(tmp):
    from runtime_strcat_growth import qualify
    report = qualify(CC)
    return f"pass ({len(report['cases'])} whole-mapping growth cases, {report['assertions']} assertions)"


CASES = [
    ('P0.3  out of memory', case_oom),
    ('P0.2  double free', case_double_free),
    ('P0.2  misaligned free', case_misaligned),
    ('P0.2  null free', case_null_free),
    ('P0.8  1M x 32 B churn', case_churn),
    ('self-append ownership', case_strcat_growth),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    if not Path('/usr/bin/time').is_file():
        print('SKIP: /usr/bin/time is not installed (needed for peak RSS)', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-mem-'))
    bad = 0
    try:
        for name, fn in CASES:
            try:
                res = fn(tmp)
            except subprocess.TimeoutExpired:
                res = 'timeout'
            ok = res.startswith('pass')
            print(f'{"ok  " if ok else "FAIL"} {name:<24} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(CASES) - bad}/{len(CASES)} memory cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
