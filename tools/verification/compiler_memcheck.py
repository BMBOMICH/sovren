#!/usr/bin/env python3
"""Memcheck the actual self-hosted x86-64 compiler on generated inputs."""
from __future__ import annotations

import hashlib
import argparse
import json
import os
from pathlib import Path
import platform
import random
import resource
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
CC = Path(os.environ.get('SOVREN_SECURITY_X64_COMPILER', str(ROOT / 'compilers/linux/compiler')))
MACHINE = subprocess.run(['lscpu', '--json'], capture_output=True, text=True, check=True)
CPU = {row['field'].rstrip(':'): row['data'] for row in json.loads(MACHINE.stdout)['lscpu']}
INPUTS = [CC, ROOT/'tools/fast/native_core.sov', ROOT/'tools/verification/fuzz.py']
FLAGS = ['--quiet', '--tool=memcheck', '--error-exitcode=99', '--leak-check=no',
         '--errors-for-leak-kinds=none', '--track-origins=yes', '--undef-value-errors=yes']


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(argv, *, cwd=ROOT):
    start = time.monotonic()
    result = subprocess.run(list(map(str, argv)), cwd=cwd, capture_output=True, timeout=30)
    return dict(command=list(map(str, argv)), exit=result.returncode,
                elapsed_seconds=time.monotonic()-start, stdout=result.stdout.decode(errors='replace'),
                stderr=result.stderr.decode(errors='replace'), stdout_sha256=digest(result.stdout),
                stderr_sha256=digest(result.stderr))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    version = subprocess.run(['valgrind', '--version'], capture_output=True, text=True, check=True).stdout.strip()
    rng = random.Random(233240)
    cases = []
    for i in range(16):
        x, y, z = (rng.randrange(-1000, 1001) for _ in range(3))
        op = rng.choice(('+', '-', '*'))
        expected = {'+': x+y, '-': x-y, '*': x*y}[op] + z
        cases.append((f'arithmetic-{i}', f'calc a b c:\n    return (a {op} b) + c\nmain:\n    print calc({x}, {y}, {z})\n', f'{expected}\n'))
    malformed = [
        'main:\n    print absent_symbol\n',
        'main:\n    print _sov_unresolved_runtime()\n',
        'main:\n    if 1 -> print 1\n',
        'main:\n    print 1 ;; print 2\n',
        'use:\n    string\nmain:\n    return 0\n',
        'main:\n    print (((1\n',
        'main:\n    print 1 +\n',
        'main:\n\tprint 1\n',
    ]
    cases.extend((f'rejection-{i}', source, None) for i, source in enumerate(malformed))
    rows = []
    with tempfile.TemporaryDirectory(prefix='agent05-memcheck-', dir='/tmp') as td:
        directory = Path(td)
        for name, text, expected in cases:
            src, out = directory/(name+'.sov'), directory/name
            src.write_text(text)
            cmd = ['valgrind', *FLAGS, CC, src, '-o', out]
            build = run(cmd)
            good = build['exit'] == (0 if expected is not None else 2)
            no_memory_errors = build['exit'] != 99 and 'Invalid read' not in build['stderr'] and 'Invalid write' not in build['stderr']
            if expected is None:
                good = good and no_memory_errors and bool(build['stderr']) and not out.exists()
                execution = None
            else:
                good = good and no_memory_errors and out.is_file()
                execution = run([out]) if out.is_file() and no_memory_errors else None
                good = good and execution is not None and (execution['exit'], execution['stdout'], execution['stderr']) == (0, expected, '')
            rows.append(dict(name=name, source_sha256=digest(text.encode()), expected_stdout=expected,
                             build=build, execution=execution, passed=bool(good)))
            if not good:
                raise AssertionError((name, build, execution))
    result = dict(schema=1, item='S04-compiler-memcheck', passed=True,
                  base_commit=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip(),
                  harness_sha256=digest(Path(__file__).read_bytes()),
                  host=dict(system=platform.platform(), kernel=platform.release(), machine=platform.machine(),
                            cpu=CPU, valgrind=version), memory_limit_bytes=1024**3,
                  compiler_path=os.path.relpath(CC,ROOT), compiler_sha256=digest(CC.read_bytes()),
                  core_source_sha256=digest(INPUTS[1].read_bytes()),
                  fuzzer_source_sha256=digest(INPUTS[2].read_bytes()),
                  cases=len(rows), positive_cases=sum(row['expected_stdout'] is not None for row in rows),
                  malformed_cases=sum(row['expected_stdout'] is None for row in rows), checks=rows,
                  limitations=['Memcheck instruments the distributed x86-64 compiler executable on the native Linux target. It does not instrument the ARM64 compiler, emitted programs, or every code path. Leak checking is disabled; runtime contract gates cover cleanup separately.'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(json.dumps(dict(item=result['item'], passed=result['passed'], cases=result['cases'],
                          output=str(args.output))))


if __name__ == '__main__':
    main()
