#!/usr/bin/env python3
"""Interleaved A/B harness (posix_spawn, no build caches).

usage:  python3 ab.py A_exe A_args... -- B_exe B_args...

Warms up, then alternates A/B for --rounds cycles (default 21), swapping the
order each cycle so drift cancels. Reports min/median wall time per side, the
median delta, and mean minor faults per run per side.
"""
import os, resource, sys, time, statistics

def split(argv):
    if '--' in argv:
        i = argv.index('--')
        return argv[:i], argv[i+1:]
    raise SystemExit(__doc__)

def run(exe, args):
    a0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt
    t0 = time.perf_counter()
    pid = os.posix_spawn(exe, [exe] + args, os.environ)
    _, status = os.waitpid(pid, 0)
    dt = (time.perf_counter() - t0) * 1000.0
    a1 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt
    if status != 0:
        raise SystemExit(f"{exe} exited {status}")
    return dt, a1 - a0

def main():
    a, b = split(sys.argv[1:])
    rounds = 21
    if a and a[0].startswith('--rounds='):
        rounds = int(a[0].split('=')[1]); a = a[1:]
    if b and b[0].startswith('--rounds='):
        rounds = int(b[0].split('=')[1]); b = b[1:]
    for _ in range(3):
        run(a[0], a[1:]); run(b[0], b[1:])
    ta, tb, fa, fb = [], [], [], []
    for i in range(rounds):
        order = (a, b) if i % 2 == 0 else (b, a)
        for exe in order:
            dt, fl = run(exe[0], exe[1:])
            (ta if exe is a else tb).append(dt)
            (fa if exe is a else fb).append(fl)
    da, db = statistics.median(ta), statistics.median(tb)
    print(f"A min={min(ta):.3f} med={da:.3f} | B min={min(tb):.3f} med={db:.3f} | "
          f"delta_med={db-da:+.3f}ms | minflt A={sum(fa)/len(fa):.1f} B={sum(fb)/len(fb):.1f}")

if __name__ == '__main__':
    main()
