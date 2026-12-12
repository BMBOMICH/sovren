"""Raw process batches for native Linux or an explicit ARM64 Linux guest.

This module transports observations. Callers retain their original correctness
oracles and case populations. A successful compiler without an image cannot
execute, and a failed compiler never launches its output.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def native_arm64():
    return platform.system() == 'Linux' and platform.machine().lower() in ('aarch64', 'arm64')

def arguments(parser):
    parser.add_argument('--arm64-kernel', type=Path, default=os.environ.get('SOVREN_ARM64_KERNEL'))
    parser.add_argument('--artifacts', type=Path, help='New directory for sources, images and original process streams')

def text_process(row):
    if row is None:
        return None
    return {key: (value.decode('utf-8', 'replace') if isinstance(value, bytes) else value)
            for key, value in row.items()}

def _process(command, cwd, timeout):
    started = time.monotonic()
    process = subprocess.Popen(list(map(str, command)), cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    timed_out = False
    try:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate(timeout=2)
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    return dict(status='timeout' if timed_out else 'signal' if process.returncode < 0 else 'exit',
                rc=124 if timed_out else process.returncode, stdout=stdout, stderr=stderr,
                seconds=time.monotonic()-started, command=list(map(str, command)))

def run_batch(*, compiler, cases, lane, evidence, kernel=None, child_timeout=15, installation_root=ROOT):
    compiler, evidence = Path(compiler).resolve(), Path(evidence)
    if lane not in ('x86', 'arm64') or not cases or len(cases) > 2048:
        raise ValueError('unsupported lane or empty/oversize case batch')
    if type(child_timeout) is not int or not 1 <= child_timeout <= 120:
        raise ValueError('case deadline must be an integer in 1..120')
    if lane == 'arm64' and not native_arm64():
        if kernel is None or not Path(kernel).is_file():
            raise ValueError('ARM64 contract execution requires native Linux ARM64 or --arm64-kernel')
        from arm64_cases import run_cases
        observed = run_cases(compiler=compiler, cases=cases, kernel=Path(kernel), evidence=evidence,
                             child_timeout=child_timeout, installation_root=installation_root)
        return [dict(row, build=text_process(row['build']), execute=text_process(row['execute']))
                for row in observed]
    evidence.mkdir(parents=True, exist_ok=False)
    identity = sha(compiler.read_bytes())
    observed = []
    try:
        for index, case in enumerate(cases):
            source = evidence/f'input{index:04}.sov'
            image = evidence/f'output{index:04}'
            raw = case['source']
            source.write_bytes(raw.encode('utf-8') if isinstance(raw, str) else raw)
            build = _process([compiler, source, '-o', image, *case.get('flags', [])], ROOT, child_timeout)
            execute = None
            # Preserve partial images as evidence; their compiler failure still propagates.
            data = image.read_bytes() if image.is_file() else None
            if build['status'] == 'exit' and build['rc'] == 0 and data is not None and case.get('execute', True):
                execute = _process([image, *case.get('args', [])], ROOT, child_timeout)
            for kind, process in (('build', build), ('execute', execute)):
                if process is not None:
                    for stream in ('stdout', 'stderr'):
                        (evidence/f'{index:04}-{kind}.{stream}').write_bytes(process[stream])
            observed.append(dict(name=case.get('name', str(index)), image=data,
                                 source_sha256=sha(source.read_bytes()),
                                 build=text_process(build), execute=text_process(execute)))
        return observed
    finally:
        def serial(value):
            if isinstance(value, bytes):
                return dict(bytes=len(value), sha256=sha(value))
            if isinstance(value, dict):
                return {key: serial(item) for key, item in value.items()}
            if isinstance(value, list):
                return [serial(item) for item in value]
            return value
        result = dict(schema=1, execution_scope='Native Linux '+lane+' process batch',
                      compiler_sha256=identity, compiler_drift=sha(compiler.read_bytes()) != identity,
                      child_timeout_seconds=child_timeout, expected_cases=len(cases),
                      complete=len(observed) == len(cases), rows=serial(observed))
        (evidence/'cases.json').write_text(json.dumps(result, indent=2)+'\n')
