#!/usr/bin/env python3
"""Absolute timing for one engine: interleaved-independent repeats.

usage:  python3 sp.py EXE ARGS...
Reports min / median / mean / max wall ms and mean minor faults per run.
"""
import os, resource, sys, time, statistics

def run(exe, args):
    f0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt
    t0 = time.perf_counter()
    pid = os.posix_spawn(exe, [exe] + args, os.environ)
    _, status = os.waitpid(pid, 0)
    dt = (time.perf_counter() - t0) * 1000.0
    f1 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt
    if status != 0:
        raise SystemExit(f"{exe} exited {status}")
    return dt, f1 - f0

def main():
    exe, args = sys.argv[1], sys.argv[2:]
    n = 41
    for _ in range(5):
        run(exe, args)
    ts, fs = [], []
    for _ in range(n):
        dt, fl = run(exe, args)
        ts.append(dt); fs.append(fl)
    print(f"min={min(ts):.3f}ms median={statistics.median(ts):.3f}ms "
          f"mean={statistics.mean(ts):.3f}ms max={max(ts):.3f}ms minflt/run={sum(fs)/len(fs):.0f}")

if __name__ == '__main__':
    main()
