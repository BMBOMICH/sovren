#!/usr/bin/env python3
"""Fresh-process translation wall time inside a bounded external supervisor.

Run this probe under `timeout -k 2s 15s`. The watchdog and Python startup are
outside the measured interval. Each sample spawns and reaps a new compiler;
only the OS page cache is warm. No compiler process, output or result is reused.
"""
import argparse
import json
import os
import resource
import statistics
import sys
import time


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--runs', type=int, default=31, choices=range(1, 102))
    ap.add_argument('--warmup', type=int, default=3, choices=range(0, 8))
    ap.add_argument('command', nargs=argparse.REMAINDER)
    a = ap.parse_args()
    command = a.command[1:] if a.command[:1] == ['--'] else a.command
    if not command:
        ap.error('a compiler command is required')
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    actions = [(os.POSIX_SPAWN_OPEN, fd, '/dev/null', os.O_WRONLY, 0o600)
               for fd in (1, 2)]
    samples, faults, users, systems = [], [], [], []
    for i in range(a.warmup + a.runs):
        start = time.perf_counter_ns()
        pid = os.posix_spawn(command[0], command, os.environ, file_actions=actions)
        _, status, usage = os.wait4(pid, 0)
        elapsed = time.perf_counter_ns() - start
        if os.waitstatus_to_exitcode(status):
            raise SystemExit(f'compiler sample failed: {os.waitstatus_to_exitcode(status)}')
        if i >= a.warmup:
            samples.append(elapsed)
            faults.append(usage.ru_minflt)
            users.append(usage.ru_utime)
            systems.append(usage.ru_stime)
    print(json.dumps(dict(command=command, pinned_cpu=cpu, runs=a.runs,
                         timing='CLOCK_MONOTONIC parent spawn-to-reap wall time; fresh compiler per sample; watchdog outside timing',
                         samples_ns=samples, median_ms=statistics.median(samples) / 1e6,
                         minimum_ms=min(samples) / 1e6,
                         minor_faults=faults, median_minor_faults=statistics.median(faults),
                         median_user_ms=statistics.median(users) * 1000,
                         median_system_ms=statistics.median(systems) * 1000)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
