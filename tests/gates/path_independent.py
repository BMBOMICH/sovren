#!/usr/bin/env python3
"""Verify path-independent native, PE, Mach-O, and Wasm output bytes.

Each checked-in target compiler runs in its normal mode. Every sample compiles
identical source bytes from two different working directories and writes
different output filenames.
"""
import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = b'main:\n    print "path-independent"\n'
TARGETS = (
    ('ELF-x86_64', 'compilers/linux/compiler', b'\x7fELF'),
    ('PE-ARM64', 'compilers/windows/arm64/compiler', b'MZ'),
    ('Mach-O-macos', 'compilers/apple/macos/compiler', b'\xcf\xfa\xed\xfe'),
    ('Wasm32', 'compilers/webassembly/wasm32-unknown-unknown/compiler', b'\x00asm'),
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cpu_model():
    try:
        for line in Path('/proc/cpuinfo').read_text().splitlines():
            if line.lower().startswith('model name'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or 'unknown'


def compile_one(compiler, cwd, output_name):
    command = [str(compiler), 'probe.sov', '-o', output_name]
    started = time.perf_counter_ns()
    result = subprocess.run(command, cwd=cwd, capture_output=True, timeout=60)
    elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
    output = cwd / output_name
    if result.returncode != 0 or not output.is_file():
        raise RuntimeError(
            f'command failed ({result.returncode}): {command!r}\n'
            f'stdout={result.stdout.decode(errors="replace")}\n'
            f'stderr={result.stderr.decode(errors="replace")}'
        )
    return command, elapsed_ms, output.read_bytes(), output


def run(evidence_path, artifact_parent):
    # Output bytes must not depend on the scheduler; isolate the gate on one CPU.
    if hasattr(os, 'sched_setaffinity'):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else []
    if len(affinity) != 1:
        raise SystemExit(f'pin this gate to one CPU; current affinity={affinity}')

    artifact_parent.mkdir(parents=True, exist_ok=True)
    artifact_root = Path(tempfile.mkdtemp(prefix='r20-path-independent-', dir=artifact_parent))
    source_sha = digest(SOURCE)
    host = {
        'system': platform.system(),
        'release': platform.release(),
        'machine': platform.machine(),
        'cpu_model': cpu_model(),
    }
    evidence = {
        'schema': 1,
        'item': 'R20',
        'status': 'PASS',
        'source_sha256': source_sha,
        'host': host,
        'cpu_pin': affinity,
        'sample_count': 3,
        'artifact_root': str(artifact_root.resolve()),
        'comparison': 'same source bytes in different working directories; distinct output filenames',
        'targets': [],
    }

    for target, compiler_rel, magic in TARGETS:
        target_compiler = ROOT / compiler_rel
        if not target_compiler.is_file():
            raise SystemExit(f'missing target compiler: {target_compiler}')
        target_compiler_sha = digest(target_compiler.read_bytes())
        samples = []
        for sample in range(1, 4):
            pair_root = artifact_root / target / f'sample-{sample}'
            left = pair_root / 'cwd-left'
            right = pair_root / 'cwd-right'
            left.mkdir(parents=True)
            right.mkdir(parents=True)
            (left / 'probe.sov').write_bytes(SOURCE)
            (right / 'probe.sov').write_bytes(SOURCE)
            left_name = f'{target}-left-{sample}.bin'
            right_name = f'{target}-renamed-{sample}.bin'
            left_cmd, left_ms, left_bytes, left_path = compile_one(
                target_compiler, left, left_name)
            right_cmd, right_ms, right_bytes, right_path = compile_one(
                target_compiler, right, right_name)
            left_sha, right_sha = digest(left_bytes), digest(right_bytes)
            if not left_bytes.startswith(magic) or not right_bytes.startswith(magic):
                raise RuntimeError(f'{target}: unexpected output magic')
            if left_sha != right_sha or left_bytes != right_bytes:
                raise RuntimeError(
                    f'{target}: path/output-name dependent bytes: {left_sha} != {right_sha}'
                )
            samples.append({
                'sample': sample,
                'command': [left_cmd, right_cmd],
                'compiler_sha256': target_compiler_sha,
                'source_sha256': source_sha,
                'host': host,
                'cpu_pin': affinity,
                'sample_count': 3,
                'elapsed_ms': left_ms + right_ms,
                'artifact_path': [str(left_path.resolve()), str(right_path.resolve())],
                'artifact_sha256': [left_sha, right_sha],
                'byte_count': len(left_bytes),
            })
        target_evidence = {
            'target': target,
            'compiler_path': str(target_compiler),
            'compiler_sha256': target_compiler_sha,
            'magic_hex': magic.hex(),
            'sample_count': 3,
            'median_ms': statistics.median(s['elapsed_ms'] for s in samples),
            'source_sha256': source_sha,
            'host': host,
            'cpu_pin': affinity,
            'command': samples[-1]['command'],
            'artifact_path': [p for sample in samples for p in sample['artifact_path']],
            'samples': samples,
        }
        evidence['targets'].append(target_evidence)
        print(f"PASS {target}: sha256={samples[-1]['artifact_sha256'][0]} samples=3 "
              f"median_pair_ms={target_evidence['median_ms']:.3f}")

    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence, indent=2) + '\n')
    print(f'evidence: {evidence_path.resolve()}')
    print(f'artifacts: {artifact_root.resolve()}')
    return evidence


def aggregate(evidence_path, runs):
    targets = []
    for first in runs[0]['targets']:
        target_runs = [next(t for t in run['targets'] if t['target'] == first['target'])
                       for run in runs]
        samples = []
        for run_number, target_run in enumerate(target_runs, 1):
            for sample in target_run['samples']:
                samples.append({'run': run_number, **sample})
        elapsed = [sample['elapsed_ms'] for sample in samples]
        targets.append({
            'target': first['target'],
            'compiler_path': first['compiler_path'],
            'compiler_sha256': first['compiler_sha256'],
            'source_sha256': first['source_sha256'],
            'host': first['host'],
            'cpu_pin': first['cpu_pin'],
            'sample_count': len(samples),
            'median_ms': statistics.median(elapsed),
            'command': [command for target_run in target_runs
                        for command in target_run['command']],
            'artifact_path': [path for sample in samples
                              for path in sample['artifact_path']],
            'artifact_sha256': [sha for sample in samples
                                for sha in sample['artifact_sha256']],
            'samples': samples,
        })
    evidence = {
        'schema': 1,
        'item': 'R20',
        'status': 'PASS',
        'gate_command': ('taskset -c ' + str(runs[0]['cpu_pin'][0]) +
                         ' python3 ' + ' '.join(sys.argv)),
        'run_count': len(runs),
        'source_sha256': runs[0]['source_sha256'],
        'host': runs[0]['host'],
        'cpu_pin': runs[0]['cpu_pin'],
        'comparison': 'different working directories and output filenames; full byte equality',
        'targets': targets,
    }
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(evidence, indent=2) + '\n')
    print(f'combined evidence: {evidence_path.resolve()}')
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--artifact-parent', type=Path)
    args = parser.parse_args()
    if args.evidence is None:
        args.evidence = Path(tempfile.mkdtemp(prefix='r20-evidence-')) / 'R20.json'
    if args.artifact_parent is None:
        args.artifact_parent = Path(tempfile.mkdtemp(prefix='r20-artifacts-'))
    runs = []
    for run_number in range(1, 4):
        run_dir = args.artifact_parent / f'gate-run-{run_number}'
        run_dir.mkdir(parents=True, exist_ok=True)
        run_evidence = run_dir / 'run.json'
        runs.append(run(run_evidence, run_dir))
        run_evidence.unlink()
    return aggregate(args.evidence, runs)


if __name__ == '__main__':
    raise SystemExit(main())
