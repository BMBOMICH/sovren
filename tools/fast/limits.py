#!/usr/bin/env python3
"""Hard limits, resource caps and path independence (Sub-batch 1).

Every case is generated fresh in a private directory, compiled by the shipped
x86-64 compiler and then run; the expected stdout is computed in Python from
the same workload. The documented physical-source cap is independent of
the growing aggregate source and data buffers.

  P0.1  16,384 locals compile and run, compile < 200 ms
  N34   one function of 640,000 statements (8.3 MB of source) runs correctly
  C01   exactly 32 MiB physical files succeed; one extra byte rejects cleanly
  C01   more than 40 MiB across individually bounded files preserves all data
  P3.3  6.3 MB literal -> compiles and prints the true length
  P0.5  6.0 MB literal -> compiles and prints the true length
  N26   the same compiler copied outside the tree still finds the library from
        the working directory, and reports a clear error when neither root has
        it (this is the bug that a stale /tools/fast/rt.sov used to hide)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
PHYSICAL_SOURCE_MAX = 32 * 1024 * 1024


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


def write_exact_source(path, size, body):
    """Count every byte, including the comment marker, wrapper and newline."""
    payload = body.encode('ascii')
    padding = size - len(payload) - 2
    if padding < 0:
        raise ValueError('requested file size is too small')
    path.write_bytes(b'#' + b'x' * padding + b'\n' + payload)
    if path.stat().st_size != size:
        raise AssertionError('physical-size fixture drift')


def case_physical_boundary(tmp, *, oversized=False, included=False):
    label = f"physical-{'include' if included else 'root'}-{'over' if oversized else 'exact'}"
    directory = tmp / label
    directory.mkdir()
    physical = directory / 'physical.sov'
    size = PHYSICAL_SOURCE_MAX + int(oversized)
    body = ('boundary_value:\n    return 73\n' if included else
            'main:\n    print 73\n')
    write_exact_source(physical, size, body)
    source = physical
    if included:
        source = directory / 'main.sov'
        source.write_text('include physical.sov\nmain:\n    print boundary_value()\n')
    out = directory / 'image'
    # A failed build must also remove a stale, seemingly successful artifact.
    if oversized:
        out.write_bytes(b'stale artifact must be removed')
    built = build(source, out)
    diagnostics = (built.stderr + built.stdout).decode(errors='replace')
    if oversized:
        if (built.returncode != 2 or out.exists() or
                'source size exceeds the supported representation' not in diagnostics or
                not re.search(r':\d+:\d+: error:', diagnostics)):
            return f'unclean {size}-byte rejection: exit {built.returncode}, artifact={out.exists()}, {diagnostics[:120]!r}'
        return f'pass ({size} physical bytes, positioned exit 2, no artifact)'
    if built.returncode != 0 or not out.is_file():
        return f'exact boundary compile exit {built.returncode}: {diagnostics[:120]!r}'
    executed = run(out)
    if (executed.returncode, executed.stdout, executed.stderr) != (0, b'73\n', b''):
        return f'boundary sentinel failed: exit {executed.returncode}'
    return f'pass ({size} physical bytes, live EOF sentinel)'


def case_aggregate(tmp):
    directory = tmp / 'aggregate'
    directory.mkdir()
    length = 14 * 1024 * 1024
    modules = []
    for i in range(3):
        module = directory / f'part{i}.sov'
        module.write_text(f'aggregate_part{i}:\n    s: "' + chr(97 + i) * length +
                          '"\n    return str_len(s)\n')
        modules.append(module)
    source = directory / 'main.sov'
    source.write_text('use string\n' + ''.join(f'include part{i}.sov\n' for i in range(3)) +
                      'main:\n' + ''.join(f'    print aggregate_part{i}()\n' for i in range(3)))
    files = [source, *modules]
    total = sum(f.stat().st_size for f in files)
    if total <= 40 * 1024 * 1024 or any(f.stat().st_size > PHYSICAL_SOURCE_MAX for f in files):
        raise AssertionError('aggregate fixture does not meet the source contract')
    out = directory / 'image'
    built = build(source, out)
    if built.returncode != 0 or not out.is_file():
        return f'aggregate compile exit {built.returncode}: {(built.stderr + built.stdout)[:120]!r}'
    executed = run(out)
    expected = (str(length) + '\n').encode() * 3
    if (executed.returncode, executed.stdout, executed.stderr) != (0, expected, b''):
        return f'aggregate data not preserved: exit {executed.returncode}, stdout={executed.stdout[:120]!r}, stderr={executed.stderr[:120]!r}'
    return f'pass ({total} source bytes across {len(files)} bounded physical files, all 3 payloads live)'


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
    ('C01   32 MiB root succeeds', lambda t: case_physical_boundary(t)),
    ('C01   32 MiB + 1 root rejects', lambda t: case_physical_boundary(t, oversized=True)),
    ('C01   32 MiB include succeeds', lambda t: case_physical_boundary(t, included=True)),
    ('C01   32 MiB + 1 include rejects', lambda t: case_physical_boundary(t, oversized=True, included=True)),
    ('C01   >40 MiB aggregate', case_aggregate),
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
