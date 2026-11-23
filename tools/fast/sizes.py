#!/usr/bin/env python3
"""Binary size and front-end throughput (batch B: N36, P4.1, P4.2, §4A).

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
"""
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
CORE = ROOT / 'tools' / 'fast' / 'native_core.sov'

STRING_PROG = """use string
main:
    s: str_cut('hello world', 0, 5)
    print s
"""
F64_PROG = """use f64
main:
    print f64_div(1.0, 4.0)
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


def case_sizes(tmp):
    """Binary sizes for the three reference programs."""
    hello = build(tmp, 'hello', (ROOT / 'tests' / 'hello.sov').read_text())
    string = build(tmp, 's_string', STRING_PROG)
    f64 = build(tmp, 's_f64', F64_PROG)
    # Ceilings are the measured post-DCE values plus a small margin, so a
    # regression that re-links the runtime fails here instead of shipping.
    rows = [('hello', hello, 4.3, 22), ('use string', string, 2.0, 22),
            ('use f64', f64, 1.5, 26)]
    bad = []
    parts = []
    for name, path, target, ceiling in rows:
        n = path.stat().st_size
        ok = n <= ceiling * 1024
        met = n <= target * 1024
        parts.append(f'{name} {kb(n):.1f} KB / {target} KB'
                     + (' target met' if met else ''))
        if not ok:
            bad.append(f'{name} {kb(n):.1f} KB past the {ceiling} KB ceiling')
    if bad:
        return '; '.join(bad)
    return 'pass (' + ', '.join(parts) + '; prelude DCE target not met)'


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
    print(f'\n{len(CASES) - bad}/{len(CASES)} size/speed cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
