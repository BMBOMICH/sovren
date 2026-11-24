#!/usr/bin/env python3
"""Binary size, image layout and front-end throughput (batch B: N36, P4.1, P4.2, §4A).

Everything here is measured on this checkout in this process; nothing is
inferred. Each row prints the plan's staged target next to the measured value so
a gap is visible in the gate's own output rather than only in a document.

The gate enforces a regression ceiling, not the staged target: the tree must not
get worse, and the targets stay on the record until they are met. When a target
is met the row says `target met` and the ceiling stops mattering.

Targets from the master plan:
  use string          <= 2 KB          (prelude DCE)
  use f64            <= 1.5 KB         (prelude DCE)
  hello               <= 4.3 KB        (W^X, PIE, NX preserved)
  hello (zero data)     1 page         (RX-only image)
  self-compile        <= 2.5-3.3 ms    (<= sa)
  hello compile       <= 0.6 ms
  front end            90-150 MB/s

What the layout row proves (P4.2): the image is the ELF header, the program
headers, the notes and the data in *one* writable page, followed by one
read-only+executable page of code.  There is no dedicated header page, no page
of alignment between the header and the data, and no W+X page anywhere.

The remaining gap to the size targets is the mandatory startup chain, not
padding: `main: return 0` compiles to the same ~12 KB because _sov_startup,
_sov_seccomp and the class allocator are reachability seeds of every image.
The floor row measures exactly that number so it cannot grow unnoticed.
"""
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
CORE = ROOT / 'tools' / 'fast' / 'native_core.sov'

# tools/fast/native_core.sov: DAT_AT.  The bytes before it in the first load are
# the ELF header, the program headers and the two notes.
HDR = 640

STRING_PROG = """use string
main:
    s: str_cut('hello world', 0, 5)
    print s
"""
F64_PROG = """use f64
main:
    print f64_div(1.0, 4.0)
"""
FLOOR_PROG = """main:
    return 0
"""


def build(tmp, name, src):
    p = tmp / f'{name}.sov'
    p.write_text(src)
    out = tmp / name
    r = subprocess.run([str(CC), str(p), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f'{name}: compile failed: {(r.stderr or r.stdout).decode()[:160]}')
    return out


def timed(cmd, runs=5):
    ts = []
    for _ in range(runs):
        t0 = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True)
        ts.append(time.perf_counter() - t0)
        if r.returncode != 0:
            raise SystemExit(f'{cmd[0]}: exit {r.returncode}')
    return statistics.median(ts)


def kb(n):
    return n / 1024.0


def elf_loads(b):
    """(offset, vaddr, filesz, flags) for every PT_LOAD, in header order."""
    phoff = struct.unpack_from('<Q', b, 32)[0]
    phentsize, phnum = struct.unpack_from('<HH', b, 54)
    loads = []
    for i in range(phnum):
        off = phoff + i * phentsize
        typ, flags = struct.unpack_from('<II', b, off)
        f_off, va, _pa, fsz = struct.unpack_from('<QQQQ', b, off + 8)
        if typ == 1:
            loads.append((f_off, va, fsz, flags))
    return loads


def case_sizes(tmp):
    """Binary sizes for the three reference programs plus the runtime floor."""
    hello = build(tmp, 'hello', (ROOT / 'tests' / 'hello.sov').read_text())
    string = build(tmp, 's_string', STRING_PROG)
    f64 = build(tmp, 's_f64', F64_PROG)
    floor = build(tmp, 's_floor', FLOOR_PROG)
    # Ceilings are the measured post-DCE values plus a small margin, so a
    # regression that re-links the runtime fails here instead of shipping.
    rows = [('hello', hello, 4.3, 13.2), ('use string', string, 2.0, 13.3),
            ('use f64', f64, 1.5, 18.2), ('floor (main: return 0)', floor, 4.0, 12.4)]
    bad = []
    parts = []
    met = 0
    for name, path, target, ceiling in rows:
        n = path.stat().st_size
        ok = n <= ceiling * 1024
        if n <= target * 1024:
            met += 1
            parts.append(f'{name} {kb(n):.1f} KB / {target} KB target met')
        else:
            parts.append(f'{name} {kb(n):.1f} KB / {target} KB')
        if not ok:
            bad.append(f'{name} {kb(n):.1f} KB past the {ceiling} KB ceiling')
    if bad:
        return '; '.join(bad)
    return 'pass (' + ', '.join(parts) + ')'


def case_layout(tmp):
    """P4.2: one RW page holding header+data, one RX page holding the code."""
    hello = build(tmp, 'hello', (ROOT / 'tests' / 'hello.sov').read_text())
    b = hello.read_bytes()
    loads = elf_loads(b)
    bad = []
    if len(loads) != 2:
        bad.append(f'{len(loads)} PT_LOADs, want 2')
    rw = [l for l in loads if (l[3] & 3) == 2]
    rx = [l for l in loads if (l[3] & 3) == 1]
    if len(rw) != 1 or len(rx) != 1:
        bad.append('not exactly one RW and one RX load')
    if any((l[3] & 3) == 3 for l in loads):
        bad.append('a load is both writable and executable')
    if bad:
        return '; '.join(bad)
    roff, rva, rfsz, _f = rw[0]
    coff, cva, cfsz, _f2 = rx[0]
    if roff != 0:
        bad.append(f'header/data load at {roff:#x}, want 0')
    if rfsz > 4096:
        bad.append(f'header+data {rfsz} B does not fit one page')
    if rfsz < HDR:
        bad.append(f'header+data {rfsz} B shorter than the {HDR} B header')
    if coff != 4096 or cva != 4096:
        bad.append(f'code load at file {coff:#x} va {cva:#x}, want 0x1000')
    if coff + cfsz != len(b):
        bad.append('code is not the tail of the file')
    if bad:
        return '; '.join(bad)
    pad = 4096 - rfsz
    return (f'pass hdr {HDR} B + data {rfsz - HDR} B in page 0, pad {pad} B, '
            f'code {kb(cfsz):.1f} KB RX, 0 W+X pages')


def case_speed(tmp):
    """Self-compile and hello compile time, plus front-end MB/s."""
    hello_src = ROOT / 'tests' / 'hello.sov'
    out = tmp / 'perf'
    cc = str(CC)
    # warm the page cache so the number is the compiler, not the disk
    subprocess.run([cc, str(hello_src), '-o', str(out), '--unsafe'], capture_output=True)
    subprocess.run([cc, str(CORE), '-o', str(out), '--unsafe'], capture_output=True)
    hello = timed([cc, str(hello_src), '-o', str(out), '--unsafe'])
    self_t = timed([cc, str(CORE), '-o', str(out), '--unsafe'])
    nbytes = CORE.stat().st_size
    mbps = nbytes / 1048576.0 / self_t
    bad = []
    if self_t > 0.400:
        bad.append(f'self-compile {self_t * 1000:.0f} ms past the 400 ms ceiling')
    if hello > 0.100:
        bad.append(f'hello {hello * 1000:.0f} ms past the 100 ms ceiling')
    tag = 'pass' if not bad else 'FAIL'
    txt = (f'{tag} self {self_t * 1000:.0f} ms ({mbps:.1f} MB/s, target '
           f'2.5-3.3 ms / 90-150 MB/s), hello {hello * 1000:.1f} ms '
           f'(target 0.6 ms), {nbytes // 1024} KB source')
    if bad:
        return '; '.join(bad)
    return txt


CASES = [
    ('N36/P4.1 image sizes', case_sizes),
    ('P4.2 image layout', case_layout),
    ('P4.2/§4A front end', case_speed),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-sizes-'))
    bad = 0
    try:
        for name, fn in CASES:
            try:
                res = fn(tmp)
            except SystemExit as e:
                res = str(e)
            ok = res.startswith('pass')
            print(f'{"ok  " if ok else "FAIL"} {name:<24} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(CASES) - bad}/{len(CASES)} size/layout/speed cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
