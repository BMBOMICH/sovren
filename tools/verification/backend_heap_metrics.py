#!/usr/bin/env python3
"""Measure backend logical heap events and verify their replay on both ISAs."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/verification'))
from arm64_guest import run_guest

MARKER = 'SOVREN_BACKEND_HEAP_EVENT_V1'
SUMMARY = 'SOVREN_BACKEND_HEAP_V1'
I64_MAX = (1 << 63) - 1


def sha(data):
    if isinstance(data, Path):
        data = data.read_bytes()
    return hashlib.sha256(data).hexdigest()


def replay(stdout, *, capacity=I64_MAX):
    lines = stdout.splitlines()
    live = peak = 0
    valid = True
    events = []
    summary = None
    i = 0
    while i < len(lines):
        if lines[i] == MARKER:
            kind = lines[i + 1]
            if kind == 'A':
                size = int(lines[i + 2])
                events.append(dict(kind='allocate', bytes=size))
                if size < 0 or size > capacity or live > capacity - size:
                    valid = False
                else:
                    live += size
                    peak = max(peak, live)
                i += 3
                continue
            if kind == 'R':
                old, new, replaced = map(int, lines[i + 2:i + 5])
                events.append(dict(kind='replace', old_bytes=old,
                                   new_bytes=new, old_replaced=bool(replaced)))
                if old < 0 or new < 0 or old > live or new > capacity:
                    valid = False
                else:
                    transient = live - old + new if replaced else live + new
                    next_live = live - old + new
                    if transient > capacity or next_live > capacity:
                        valid = False
                    else:
                        live = next_live
                        peak = max(peak, transient)
                i += 5
                continue
            raise ValueError(f'unknown backend heap event {kind!r}')
        if lines[i] == SUMMARY:
            summary = dict(live_bytes=int(lines[i + 1]),
                           peak_bytes=int(lines[i + 2]),
                           counter_valid=int(lines[i + 3]))
            i += 4
            continue
        i += 1
    if summary is None:
        raise ValueError('backend heap summary is missing')
    return dict(events=events, event_count=len(events), replayed_live_bytes=live,
                replayed_peak_bytes=peak, replay_valid=valid, summary=summary,
                ledger_matches=(valid and summary == dict(
                    live_bytes=live, peak_bytes=peak, counter_valid=1)))


def command(args, cwd, env, timeout=300):
    start = time.perf_counter_ns()
    p = subprocess.run(list(map(str, args)), cwd=cwd, env=env,
                       capture_output=True, timeout=timeout)
    return dict(argv=list(map(str, args)), returncode=p.returncode,
                wall_ns=time.perf_counter_ns() - start,
                stdout=p.stdout, stderr=p.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--x64-compiler', type=Path, required=True)
    ap.add_argument('--arm64-compiler', type=Path, required=True)
    ap.add_argument('--kernel', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--artifacts', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=3)
    a = ap.parse_args()
    for path in (a.x64_compiler, a.arm64_compiler, a.kernel):
        if not path.is_file():
            ap.error(f'missing input: {path}')
    if a.repeat < 3 or not a.output.is_absolute() or not a.artifacts.is_absolute():
        ap.error('repeat must be >=3 and output/artifacts must be absolute paths')
    if not str(a.output).startswith(('/tmp/', '/var/tmp/')) or not str(a.artifacts).startswith(('/tmp/', '/var/tmp/')):
        ap.error('all report and artifact paths must stay under /tmp or /var/tmp')
    os.environ['SOVREN_ARM64_KERNEL'] = str(a.kernel)
    os.environ['TMPDIR'] = '/tmp'
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.artifacts.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, item='M21', created_utc=datetime.datetime.now(
        datetime.timezone.utc).isoformat(), repeat=a.repeat,
        artifacts=str(a.artifacts),
        independent_oracle='Python arbitrary-precision replay of recorded allocate/replace events with signed-64-bit cap checks',
        targets=dict(x64_compiler=dict(path=str(a.x64_compiler), sha256=sha(a.x64_compiler)),
                     arm64_compiler=dict(path=str(a.arm64_compiler), sha256=sha(a.arm64_compiler)),
                     arm64_kernel=dict(path=str(a.kernel), sha256=sha(a.kernel))),
        cases=[])
    with tempfile.TemporaryDirectory(prefix='sov-m21-heap-', dir='/tmp') as td:
        temp = Path(td)
        minimal = temp / 'minimal.sov'
        minimal.write_text('main:\n    return 0\n')
        hello = ROOT / 'tests/hello.sov'
        xcore = ROOT / 'tools/fast/native_core.sov'
        acore = ROOT / 'tools/fast/native_core_arm64.sov'
        cases = [('minimal282B', minimal, [], b''),
                 ('hello4104B', hello, [],
                  b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n'),
                 ('x64core', xcore, ['--unsafe', '--allow-fs'],
                  b'sovren 1.0 (single-pass core)\n')]
        x64_rows = []
        env = dict(os.environ, SOVREN_HEAP_METRICS='1')
        quiet = []
        for flag in ('--version', '--help'):
            p = command([a.x64_compiler, flag], ROOT, env, 30)
            assert p['returncode'] == 0 and SUMMARY.encode() not in p['stdout']
            quiet.append(dict(flag=flag, returncode=p['returncode'],
                              stdout=p['stdout'].decode(errors='replace'),
                              telemetry_absent=True))
        for name, source, flags, expected in cases:
            for rep in range(a.repeat):
                image = temp / f'x64-{name}-{rep}'
                result = command([a.x64_compiler, source, '-o', image, *flags], ROOT, env)
                assert result['returncode'] == 0 and image.is_file(), (name, rep, result['stderr'][-1000:])
                run = command([image, '--version'] if name == 'x64core' else [image], ROOT, os.environ, 30)
                assert run['returncode'] == 0 and run['stdout'] == expected, (name, rep, run['returncode'], run['stdout'])
                if name == 'minimal282B':
                    assert image.stat().st_size == 282
                if name == 'hello4104B':
                    assert image.stat().st_size == 4104
                if name == 'x64core':
                    assert image.stat().st_size > 0
                heap = replay(result['stdout'].decode())
                assert heap['ledger_matches'], (name, rep, heap['summary'])
                retained = a.artifacts / f'x64-{name}-{rep}'
                retained.write_bytes(image.read_bytes())
                x64_rows.append(dict(lane='native x86-64 WSL', name=name,
                    repeat=rep, source_sha256=sha(source),
                    output_path=str(retained), output_bytes=retained.stat().st_size,
                    output_sha256=sha(retained), compile_wall_ns=result['wall_ns'],
                    compile_stdout=result['stdout'].decode(errors='replace'),
                    compile_stderr=result['stderr'].decode(errors='replace'),
                    execute_stdout=run['stdout'].decode(errors='replace'),
                    execute_returncode=run['returncode'], heap=heap))
        report['x64_version_help'] = quiet
        report['cases'].extend(x64_rows)

        # The guest wrapper sets only the opt-in inherited marker, then execs
        # the existing ARM64 driver. Guest init and its security configuration
        # remain unchanged.
        wrapper_c = temp / 'heap_env.c'
        wrapper_c.write_text('''#define _GNU_SOURCE\n#include <stdlib.h>\n#include <unistd.h>\nint main(int argc,char **argv){if(argc<2)return 2;if(setenv("SOVREN_HEAP_METRICS","1",1))return 3;execv(argv[1],argv+1);return 127;}\n''')
        wrapper = temp / 'heap-env-wrapper'
        built = command(['aarch64-linux-gnu-gcc', '-Os', '-static', '-Wall', '-Wextra', '-Werror', wrapper_c, '-o', wrapper], ROOT, os.environ, 60)
        assert built['returncode'] == 0, built['stderr']
        wrapper.chmod(0o755)
        guest_inputs = {
            'compilers/linux/arm64/compiler.arm64': a.arm64_compiler,
            'tools/fast/rt_arm64.sov': ROOT / 'tools/fast/rt_arm64.sov',
            'tools/fast/native_core_arm64.sov': acore,
            'library/sys.sov': ROOT / 'library/sys.sov',
            'tests/minimal.sov': minimal,
            'tests/hello.sov': hello,
            'tools/heap-env-wrapper': wrapper,
        }
        guest_commands = []
        guest_exports = []
        requires = []
        compile_positions = []
        for rep in range(a.repeat):
            for name, source, flags, expected in [
                    ('minimal282B', '/job/tests/minimal.sov', [], b''),
                    ('hello4104B', '/job/tests/hello.sov', [],
                     b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n'),
                    ('ARM64core', '/job/tools/fast/native_core_arm64.sov',
                     ['--unsafe', '--allow-fs'], b'sovren 1.0 (single-pass core)\n')]:
                out_name = f'{name}-{rep}'
                argv = ['/job/tools/heap-env-wrapper',
                        '/job/compilers/linux/arm64/compiler.arm64', source,
                        '-o', '/job/' + out_name, *flags]
                if name == 'ARM64core':
                    argv += []
                compile_positions.append(dict(name=name, repeat=rep, command_index=len(guest_commands), expected=expected))
                guest_commands.append(argv); requires.append(None)
                run_args = ['/job/' + out_name, '--version'] if name == 'ARM64core' else ['/job/' + out_name]
                requires.append(len(guest_commands) - 1)
                guest_commands.append(run_args)
                guest_exports.append(out_name)
        guest_receipt = a.artifacts / 'arm64-guest'
        statuses, images = run_guest(kernel=a.kernel, inputs=guest_inputs,
            commands=guest_commands, exports=guest_exports, evidence=guest_receipt,
            command_timeout=120, timeout=360, requires=requires)
        arm_rows=[]
        image_at=0
        for row in compile_positions:
            ci=row['command_index'];ri=ci+1;name=row['name'];rep=row['repeat']
            assert statuses[ci]['status']=='exit' and statuses[ci]['rc']==0, (name,rep,statuses[ci])
            assert statuses[ri]['status']=='exit' and statuses[ri]['rc']==0 and statuses[ri]['stdout']==row['expected'],(name,rep,statuses[ri])
            image=images[image_at];image_at+=1;assert image is not None
            heap=replay(statuses[ci]['stdout'].decode())
            assert heap['ledger_matches'],(name,rep,heap['summary'])
            if name == 'ARM64core':
                assert len(image) > 0
            else:
                assert len(image) > 0
            retained=a.artifacts/f'arm64-{name}-{rep}';retained.write_bytes(image)
            arm_rows.append(dict(lane='AArch64 Linux full-system QEMU TCG; no native hardware claim',
                name=name,repeat=rep,source_sha256=sha(minimal if name=='minimal282B' else hello if name=='hello4104B' else acore),
                output_path=str(retained),output_bytes=len(image),output_sha256=sha(image),
                compile_stdout=statuses[ci]['stdout'].decode(errors='replace'),
                compile_stderr=statuses[ci]['stderr'].decode(errors='replace'),
                execute_stdout=statuses[ri]['stdout'].decode(errors='replace'),
                execute_returncode=statuses[ri]['rc'],heap=heap))
        status_rows = [dict(**{k:v for k,v in s.items() if k not in ('stdout','stderr')},
                            stdout=s['stdout'].decode(errors='replace'),
                            stderr=s['stderr'].decode(errors='replace')) for s in statuses]
        report['arm64_guest'] = dict(scope='Full-system AArch64 Linux guest, not native hardware',
            statuses=status_rows,runner=str(guest_receipt),cases=arm_rows)
        report['cases'].extend(arm_rows)
    report['passed'] = len(report['cases']) == a.repeat * 6 and all(r['heap']['ledger_matches'] for r in report['cases'])
    a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(dict(passed=report['passed'], rows=len(report['cases']),
                          output=str(a.output), artifacts=str(a.artifacts)), indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
