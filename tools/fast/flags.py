#!/usr/bin/env python3
"""CLI surface and atomic output (Sub-batch A / N09, N27, N28, N44).

There is exactly one compiler mode.  Anything that would select a different
one - -O0/-O1/-O2/-O3/-Os/--release/--debug - and any unknown option is an
error with exit 2 and a plain message, never an output file.  The accepted
flags are the five the contract names, and nothing else.

The output path is written through a sibling temp file that is created with
O_EXCL|O_NOFOLLOW and renamed into place, so
  * a symlink at the destination is replaced, its target is never touched, and
  * a failed compile leaves no output file behind.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
HELLO = ROOT / 'tests' / 'hello.sov'

REJECT = ['-O0', '-O1', '-O2', '-O3', '-Os', '-Oz', '--release', '--debug',
          '--optimize', '--fast', '-fno-check']
ACCEPT = ['--unsafe', '--no-simd', '--allow-fs', '--allow-net', '-g']


def run(args, cwd=ROOT):
    return subprocess.run([str(CC)] + args, cwd=cwd, capture_output=True)


def case_reject(tmp):
    bad = []
    for flag in REJECT:
        out = tmp / f'out{flag.replace("-", "_")}'
        r = run([str(HELLO), '-o', str(out), flag])
        msg = (r.stderr + r.stdout).decode(errors='replace')
        if r.returncode != 2:
            bad.append(f'{flag}: exit {r.returncode}')
        elif 'unknown option' not in msg:
            bad.append(f'{flag}: {msg.strip()[:60]!r}')
        elif out.exists():
            bad.append(f'{flag}: wrote an output file')
    if bad:
        return '; '.join(bad[:4])
    return f'pass ({len(REJECT)} mode/unknown flags rejected, exit 2)'


def case_accept(tmp):
    bad = []
    for flag in ACCEPT:
        out = tmp / f'ok{flag.replace("-", "_")}'
        r = run([str(HELLO), '-o', str(out), flag])
        if flag == '-g' and r.returncode == 0 and out.is_file():
            # The engine returns positioned metadata; the CLI attaches DWARF.
            if not r.stdout.startswith(b'SOVDBG2\n') or not r.stdout.endswith(b'END\n'):
                bad.append('-g: missing debug metadata')
        if r.returncode != 0 or not out.is_file():
            bad.append(f'{flag}: exit {r.returncode} {(r.stderr or r.stdout).decode()[:60]!r}')
    if bad:
        return '; '.join(bad)
    return f'pass ({len(ACCEPT)} contract flags accepted)'


def case_no_input(tmp):
    r = run([])
    msg = (r.stderr + r.stdout).decode(errors='replace')
    if r.returncode != 2 or 'no input' not in msg:
        return f'exit {r.returncode}: {msg.strip()[:60]!r}'
    return 'pass (exit 2, no input file)'


def case_atomic(tmp):
    victim = tmp / 'victim.txt'
    victim.write_text('do not touch\n')
    out = tmp / 'prog'
    if out.exists() or out.is_symlink():
        out.unlink()
    os.symlink(victim, out)
    r = run([str(HELLO), '-o', str(out)])
    if r.returncode != 0:
        return f'compile failed: {(r.stderr or r.stdout).decode()[:80]}'
    if victim.read_text() != 'do not touch\n':
        return 'the symlink target was overwritten'
    if out.is_symlink():
        return 'the destination is still a symlink'
    mode = out.stat().st_mode & 0o777
    if mode & 0o111 == 0:
        return f'output mode {mode:o} is not executable'
    if (tmp / 'prog.sovtmp').exists():
        return 'a temp file was left behind'
    # a failed compile must not produce an output file at all
    broken = tmp / 'broken.sov'
    broken.write_text('main:\n    print missing_symbol\n')
    out2 = tmp / 'broken'
    r = run([str(broken), '-o', str(out2)])
    if r.returncode == 0 or out2.exists():
        return 'a failed compile left an output file'
    return f'pass (symlink replaced, victim intact, mode {mode:o}, no temp left)'


CASES = [
    ('N09  mode/unknown flags', case_reject),
    ('N28  contract flags', case_accept),
    ('N44  no input', case_no_input),
    ('N27  atomic output', case_atomic),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-flags-'))
    bad = 0
    try:
        for name, fn in CASES:
            try:
                res = fn(tmp)
            except subprocess.TimeoutExpired:
                res = 'timeout'
            ok = res.startswith('pass')
            print(f'{"ok  " if ok else "FAIL"} {name:<24} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(CASES) - bad}/{len(CASES)} CLI cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
