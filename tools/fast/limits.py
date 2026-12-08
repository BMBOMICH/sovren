#!/usr/bin/env python3
"""Hard limits, resource caps and path independence (Sub-batch 1).

Every case is generated fresh in a private directory, compiled by the shipped
x86-64 compiler and then run; the expected stdout is computed in Python from
the same workload. Former source and data caps must now grow and preserve
the complete input.

  P0.1  16,384 locals compile and run, compile < 200 ms
  N34   one function of 640,000 statements (8.3 MB of source) runs correctly
  P3.3  40 MiB input -> compiles and prints the true length
  P3.3  6.3 MB literal -> compiles and prints the true length
  P0.5  6.0 MB literal -> compiles and prints the true length
  N26   the same compiler copied outside the tree still finds the library from
        the working directory, and reports a clear error when neither root has
        it (this is the bug that a stale /tools/fast/rt.sov used to hide)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'


def bounded_run(cmd, **kwargs):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, cmd)], **kwargs)


def build(src, out, extra=()):
    return bounded_run([str(CC), str(src), '-o', str(out), '--unsafe', *extra],
                          capture_output=True)


def run(exe, timeout=120):
    return bounded_run([str(exe)], capture_output=True, timeout=timeout)


def case_locals(tmp):
    n = 16384
    lines = ['main:']
    for i in range(n):
        lines.append(f'    v{i}: {i % 97}')
    lines.append('    s: 0')
    for i in range(0, n, 64):
        lines.append(f'    s: s + v{i}')
    lines.append('    print s')
    src = tmp / 'locals16k.sov'
    src.write_text('\n'.join(lines) + '\n')
    want = str(sum(i % 97 for i in range(0, n, 64))).encode()
    t0 = time.monotonic()
    r = build(src, tmp / 'locals16k')
    ms = (time.monotonic() - t0) * 1000
    if r.returncode != 0:
        return f'compile failed: {r.stderr.decode()[:120]}'
    got = run(tmp / 'locals16k').stdout.strip()
    if got != want:
        return f'wrong sum {got!r} != {want!r}'
    if ms > 200:
        return f'compile {ms:.0f} ms > 200 ms budget'
    return f'pass ({ms:.0f} ms)'


def case_bigfn(tmp):
    n = 640000
    lines = ['main:', '    s: 0']
    for i in range(n):
        lines.append(f'    s: s + {i % 7}')
    lines.append('    print s')
    src = tmp / 'bigfn8mb.sov'
    src.write_text('\n'.join(lines) + '\n')
    size = src.stat().st_size
    want = str(sum(i % 7 for i in range(n))).encode()
    r = build(src, tmp / 'bigfn8mb')
    if r.returncode != 0:
        return f'compile failed ({size} B): {r.stderr.decode()[:120]}'
    executed = run(tmp / 'bigfn8mb')
    if executed.returncode != 0:
        return f'run exit {executed.returncode}: {executed.stderr.decode()[:120]}'
    got = executed.stdout.strip()
    if got != want:
        return f'wrong sum {got!r} != {want!r}'
    return f'pass ({size / 1e6:.1f} MB single function)'


def case_cap(tmp, nbytes, want_msg):
    body = 'a' * nbytes
    tag = f'cap{nbytes}'
    src = tmp / f'{tag}.sov'
    src.write_text('use string\nmain:\n    s: "' + body + '"\n    print str_len(s)\n')
    r = build(src, tmp / tag)
    err = (r.stderr + r.stdout).decode(errors='replace')
    if want_msg:
        if r.returncode != 2 or want_msg not in err:
            return f'expected {want_msg!r}/exit 2, got exit {r.returncode}: {err.strip()[:120]}'
        pos = err.split(':', 2)
        if len(pos) < 3 or not pos[1].isdigit():
            return f'diagnostic has no file:line:col: {err.strip()[:120]}'
        return 'pass (positioned, exit 2)'
    if r.returncode != 0:
        return f'compile failed: {err.strip()[:120]}'
    got = run(tmp / tag).stdout.strip()
    if got != str(len(body)).encode():
        return f'wrong length {got!r}'
    return 'pass (compiles, correct length)'


def case_paths(tmp):
    # A compiler copied outside the tree has to fall back to the working
    # directory; from an unrelated directory it must say so instead of
    # compiling with a dangling include root.
    outside = tmp / 'elsewhere'
    outside.mkdir()
    copy = outside / 'compiler'
    shutil.copyfile(CC, copy)
    os.chmod(copy, 0o755)
    hello = ROOT / 'tests' / 'hello.sov'
    ok = bounded_run([str(copy), str(hello), '-o', str(outside / 'h')],
                        cwd=ROOT, capture_output=True)
    if ok.returncode != 0:
        return f'cwd fallback failed: {(ok.stderr or ok.stdout).decode()[:120]}'
    bad = bounded_run([str(copy), str(hello), '-o', str(outside / 'h2')],
                         cwd=str(outside), capture_output=True)
    msg = (bad.stderr + bad.stdout).decode(errors='replace')
    if bad.returncode == 0:
        return 'compiled with no library root instead of failing'
    # A copied compiler outside the tree fails closed at the first missing
    # installation artifact: either the driver index or the library root.
    if 'library/sys.sov' not in msg and 'compilers/drivers/index.json' not in msg:
        return f'unclear message: {msg.strip()[:120]}'
    return 'pass (cwd fallback + clear failure)'


def case_includes(tmp):
    # P0.9: the streaming loader supports 41 files and 155 KB of expanded source,
    # with one 150 KB module of 6,000 statements, must compile and run.
    d = tmp / 'inc'
    d.mkdir()
    for k in range(40):
        (d / f'f{k}.sov').write_text(f'include_value{k}: {k}\n')
    body = '\n'.join(f'    poke_byte(z, {i}, 0)' for i in range(6000))
    (d / 'big.sov').write_text('big_task:\n    z: _sov_alloc(8192)\n' + body + '\n    return 0\n')
    src = ''.join(f'include f{k}.sov\n' for k in range(40))
    src += 'include big.sov\nmain:\n    print include_value0 + include_value39\n    print big_task()\n'
    main = d / 'all.sov'
    main.write_text(src)
    total = sum((d / f'f{k}.sov').stat().st_size for k in range(40)) + (d / 'big.sov').stat().st_size
    out = d / 'all'
    r = bounded_run([str(CC), str(main), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return f'{total} bytes over 41 files: {(r.stderr or r.stdout).decode()[:100]}'
    run = bounded_run([str(out)], capture_output=True)
    got = run.stdout.decode().split()
    if got[:2] != ['39', '0']:
        return f'ran and printed {got[:2]}, expected [39, 0]'
    return f'pass ({total} bytes over 41 files, one 150 KB module)'


CASES = [
    ('P0.1  16384 locals', case_locals),
    ('N34   8 MB function', case_bigfn),
    ('P3.3  40 MiB input', lambda t: case_cap(t, 40 * 1024 * 1024, None)),
    ('P3.3  6.3 MB data', lambda t: case_cap(t, 6300000, None)),
    ('P0.5  6.0 MB data', lambda t: case_cap(t, 6000000, None)),
    ('P0.9  41 includes / 155 KB', case_includes),
    ('N26   path independence', case_paths),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-limits-'))
    bad = 0
    try:
        for name, fn in CASES:
            t0 = time.monotonic()
            try:
                res = fn(tmp)
            except subprocess.TimeoutExpired:
                res = 'timeout'
            ok = res.startswith('pass')
            print(f'{"ok  " if ok else "FAIL"} {name:<26} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(CASES) - bad}/{len(CASES)} limit cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
