"""Bounded, serial profiling of the exact shipped self-build; no cached results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
KERNEL_PERF = Path('/usr/lib/linux-tools') / os.uname().release / 'bin/perf'
PERF = str(KERNEL_PERF) if KERNEL_PERF.is_file() else shutil.which('perf')
CC = ROOT / 'compilers/linux/compiler'
SRC = ROOT / 'tools/fast/native_core.sov'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--loop', type=Path)
    p.add_argument('--seconds', type=float, default=11.5)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    if not PERF:
        p.error('perf is not installed for this Linux kernel')
    if not 0 < a.seconds <= 11.5:
        p.error('--seconds must be positive and at most 11.5')
    resource.setrlimit(resource.RLIMIT_AS, (1073741824, 1073741824))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    if a.loop:
        end = time.monotonic() + a.seconds
        ns = []
        faults0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt
        while time.monotonic() < end:
            t0 = time.perf_counter_ns()
            subprocess.run(['timeout', '-k', '2s', '15s', str(CC), str(SRC), '-o',
                            str(a.loop), '--unsafe', '--allow-fs'], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=14)
            ns.append(time.perf_counter_ns() - t0)
        assert hashlib.sha256(a.loop.read_bytes()).digest() == hashlib.sha256(CC.read_bytes()).digest()
        print(json.dumps({'runs': len(ns), 'median_ms': statistics.median(ns) / 1e6,
                          'min_ms': min(ns) / 1e6,
                          'minor_faults_per_run': (resource.getrusage(resource.RUSAGE_CHILDREN).ru_minflt - faults0) / len(ns)}))
        return
    report = {'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'compiler_sha256': hashlib.sha256(CC.read_bytes()).hexdigest(),
              'source_sha256': hashlib.sha256(SRC.read_bytes()).hexdigest(),
              'command': [str(CC), str(SRC), '-o', '<temporary image>', '--unsafe', '--allow-fs'],
              'cpu': cpu, 'perf': PERF, 'host': list(os.uname()), 'windows': []}
    with tempfile.TemporaryDirectory(prefix='sov-profile-') as td:
        td = Path(td)
        runner = [sys.executable, str(Path(__file__).resolve()), '--loop', str(td / 'image'), '--seconds', str(a.seconds)]
        for i in range(10):
            if i < 4:
                command = [PERF, 'stat', '-x', ';', '-e', 'cycles:u,instructions:u,page-faults,task-clock', '--', *runner]
            else:
                command = [PERF, 'record', '-q', '-e', 'cycles:u', '-F', '997', '-m', '64', '-o', str(td / 'perf.data'), '--', *runner]
            result = subprocess.run(['timeout', '-k', '2s', '15s', *command], cwd=ROOT,
                                    capture_output=True, text=True, timeout=18)
            if result.returncode:
                raise SystemExit(f'profile {i}: {result.returncode}\n{result.stderr}')
            row = {'kind': 'stat' if i < 4 else 'record', 'loop': json.loads(result.stdout), 'stderr': result.stderr}
            if i >= 4:
                r = subprocess.run(['timeout', '-k', '2s', '15s', PERF, 'report', '--stdio', '--no-children',
                                    '-g', 'none', '--percent-limit', '0.01', '-n', '-i', str(td / 'perf.data')],
                                   capture_output=True, text=True, timeout=18, check=True)
                row['report'] = r.stdout
                for f in (td / 'perf.data', td / 'perf.data.old'):
                    f.unlink(missing_ok=True)
            report['windows'].append(row)
            if a.output:
                a.output.write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps({'window': i + 1, 'kind': row['kind'], **row['loop']}), flush=True)


if __name__ == '__main__':
    main()
