"""Fresh pinned process measurements shared by the E-series acceptance gates.

Report both elapsed wall time and wait4 child CPU usage. Elapsed time is the acceptance metric. Child CPU time is diagnostic on a
shared host; no sample is discarded.
"""
import hashlib
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
COMPILER = ROOT / 'compilers/linux/compiler'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(command, **kwargs):
    p = subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True,
                       timeout=120, **kwargs)
    if p.returncode:
        raise RuntimeError((list(map(str, command)), p.returncode, p.stdout[-2000:], p.stderr[-2000:]))
    return p.stdout


def build_sov(source, image, *flags):
    return run([COMPILER, source, '-o', image, *flags])


def compare(images, expected=None, samples=3, cpu='0'):
    assert len(images) == 2, 'comparison requires exactly two lanes'
    numerator, denominator = list(images)
    times = {name: [] for name in images}
    output = expected
    for index in range(samples):
        order = list(images)[::1 if index % 2 == 0 else -1]
        for name in order:
            command = ['taskset', '-c', cpu]
            if os.environ.get('SOV_BENCH_FIFO') == '1':
                command += ['chrt', '-f', '1']
            command += [str(images[name])]
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.perf_counter_ns()
            got = run(command)
            elapsed = time.perf_counter_ns() - start
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            consumed = round((after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e9)
            if output is None:
                output = got
            if got != output:
                raise AssertionError((name, got[:200], output[:200]))
            times[name].append(dict(cpu_ns=consumed, wall_ns=elapsed,
                                    voluntary_switches=after.ru_nvcsw-before.ru_nvcsw,
                                    involuntary_switches=after.ru_nivcsw-before.ru_nivcsw))
    cpu_ms = {k: statistics.median(x['cpu_ns'] for x in v)/1e6 for k,v in times.items()}
    wall_ms = {k: statistics.median(x['wall_ns'] for x in v)/1e6 for k,v in times.items()}
    return dict(samples=times, median_cpu_ms=cpu_ms, median_wall_ms=wall_ms,
                ratio=wall_ms[numerator]/wall_ms[denominator], cpu_ratio=cpu_ms[numerator]/cpu_ms[denominator], wall_ratio=wall_ms[numerator]/wall_ms[denominator],
                comparison_metric='median elapsed wall time; child user+system CPU retained as diagnostics',
                sample_count=samples, cpu_pin='taskset -c '+cpu,
                scheduler='SCHED_FIFO priority 1' if os.environ.get('SOV_BENCH_FIFO') == '1' else 'inherited',
                stdout_sha256=hashlib.sha256(output).hexdigest(), byte_equal=True,
                image_sha256={k:sha(v) for k,v in images.items()})


def host():
    return dict(platform=platform.platform(), uname=list(platform.uname()),
                affinity=sorted(os.sched_getaffinity(0)), compiler_sha256=sha(COMPILER),
                gcc=run(['gcc','--version']).decode().splitlines()[0],
                working_tree=str(ROOT), no_disk_compilation_caches=True)
