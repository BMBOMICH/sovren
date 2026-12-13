#!/usr/bin/env python3
"""Fresh, source-pinned release populations on a named native or QEMU lane."""
from __future__ import annotations
import argparse
import datetime
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from common import ROOT, constrain, pins, run, sha
from native_fleet import PROFILES, native_image


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--suite', choices=('R2', 'R3', 'R4', 'R5'), required=True)
    ap.add_argument('--profile', choices=('linux-x64', 'linux-arm64', 'macos-arm64', 'macos-x64', 'windows-x64'), required=True)
    ap.add_argument('--runner', default='', help='Explicit QEMU user runner; never native certification')
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    constrain()
    before = pins()
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    system, machines, relative = PROFILES[a.profile]
    host_matches = platform.system() == system and platform.machine().lower() in machines
    emulated = bool(a.runner)
    allowed_emulation = (a.profile == 'linux-arm64' and platform.system() == 'Linux'
                         and shlex.split(a.runner)[0].endswith('qemu-aarch64')) if emulated else False
    compiler = ROOT / relative
    container_ok, description = native_image(compiler, system, 'arm64' in a.profile)
    observations = [dict(name='host-and-runner', passed=(allowed_emulation if emulated else host_matches),
                         host_matches_profile=host_matches, runner=shlex.split(a.runner)),
                    dict(name='compiler-container', passed=container_ok, description=description)]
    rows = []
    population_metadata = {}
    with tempfile.TemporaryDirectory(prefix='sov-qualification-') as td:
        scratch = Path(td)
        selected_compiler = compiler
        if all(r['passed'] for r in observations) and system == 'Darwin':
            selected_compiler = scratch / 'compiler.macos'
            shutil.copy2(compiler, selected_compiler)
            signed = run(['codesign', '--force', '--sign', '-', selected_compiler])
            observations.append(dict(name='ad-hoc-sign-compiler-copy', passed=signed['rc'] == 0,
                                     result=signed, signed_sha256=sha(selected_compiler.read_bytes())))
        if all(r['passed'] for r in observations) and a.suite in ('R3', 'R4', 'R5'):
            if a.suite == 'R3':
                from workload_population import qualify
            elif a.suite == 'R4':
                from library_population import qualify
            else:
                from goose_population import qualify
            rows, required_population, population_metadata = qualify(selected_compiler, a.runner, scratch)
        if all(r['passed'] for r in observations) and a.suite == 'R2':
            for shard in range(1, 17):
                evidence = scratch / f'conformance-{shard}.json'
                command = [sys.executable, '-B', ROOT/'tools/verification/conformance.py',
                           '--compiler', selected_compiler, '--runner', a.runner,
                           '--shard', f'{shard}/16', '--output', evidence]
                result = run(command)
                payload = json.loads(evidence.read_bytes()) if evidence.is_file() else None
                rows.append(dict(name=f'conformance233-{shard:02}', command=list(map(str, command)),
                                 result=result, evidence=payload,
                                 passed=result['rc'] == 0 and bool(payload and payload['pass_all'])))
                print(f"{a.profile} {shard}/16 {'PASS' if rows[-1]['passed'] else 'FAIL'}", flush=True)
    if a.suite == 'R2':
        cases = [case for row in rows for case in (row.get('evidence') or {}).get('rows', [])]
        required_population = 233
    else:
        cases = rows
        required_population = population_metadata.get('current_combined_inventory', 0)
    population_complete = required_population > 0 and len(cases) == required_population and len({r['name'] for r in cases}) == required_population
    after = pins()
    result = dict(schema=1, kind='release-qualification', suite=a.suite, profile=a.profile,
                  recorded_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), git_commit=commit,
                  host=platform.platform(), working_directory=str(ROOT),
                  cpu_affinity=sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else None,
                  compiler=relative, compiler_sha256=sha(compiler.read_bytes()) if compiler.is_file() else None,
                  input_sha256=before, input_drift=before != after, runner=shlex.split(a.runner),
                  execution='QEMU user emulation' if emulated else 'native host',
                  native_verified=before == after and host_matches and not emulated and population_complete and all(r['passed'] for r in observations+rows),
                  observations=observations, rows=rows, required_population=required_population, total=len(cases),
                  population_metadata=population_metadata,
                  passed=sum(r['passed'] for r in cases), population_complete=population_complete,
                  pass_all=population_complete and before == after and all(r['passed'] for r in observations+rows),
                  scope='All retained cases for the named population; per-row execution limits are explicit. No historical timing or foreign native claim.')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(f"{a.suite} {a.profile}: {result['passed']}/{result['total']}; complete={population_complete}", flush=True)
    return 0 if result['pass_all'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
