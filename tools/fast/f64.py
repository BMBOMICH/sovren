#!/usr/bin/env python3
"""IEEE-754 binary64 differential KAT (Sub-batch A / P0.4, M2).

The compiler and `library/core/f64.sov` are checked against Python's own
binary64 arithmetic, which is the same IEEE-754 format: for a curated matrix of
bit patterns covering zero, subnormals, normal boundaries, huge values, inf and
NaN, every add/sub/mul/div/cmp result must match bit for bit (NaN results must
be NaN, their payload is not part of the contract).

This is the test that catches the two defects fixed here: `f64_mul` with a
subnormal operand never returned (f64_top(0) looped forever) and
`f64_div(1.0, denormal)` produced neither inf nor the correct subnormal.

Also asserted: `tests/gates/fixtures/f64_hang.sov` and
`tests/exec/fpbattery.sov` both run to completion inside the timeout.
"""
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'


def bits(x):
    return struct.unpack('<Q', struct.pack('<d', x))[0]


def as_signed(u):
    return struct.unpack('<q', struct.pack('<Q', u))[0]


def from_bits(u):
    return struct.unpack('<d', struct.pack('<Q', u))[0]


def is_nan_bits(u):
    return (u >> 52) & 0x7FF == 0x7FF and (u & ((1 << 52) - 1)) != 0


VALUES = [
    0x0000000000000000,  # +0
    0x8000000000000000,  # -0
    0x0000000000000001,  # smallest subnormal
    0x0000000000000002,  # 2 x smallest subnormal
    0x000FFFFFFFFFFFFF,  # largest subnormal
    0x0010000000000000,  # smallest normal
    0x0010000000000001,  # smallest normal + 1 ulp
    0x3FE0000000000000,  # 0.5
    0x3FF0000000000000,  # 1.0
    0xBFF0000000000000,  # -1.0
    0x3FF0000000000001,  # 1.0 + 1 ulp
    0x4000000000000000,  # 2.0
    0x4008000000000000,  # 3.0
    0x7FEFFFFFFFFFFFFF,  # largest finite
    0xFFEFFFFFFFFFFFFF,  # -largest finite
    0x7FF0000000000000,  # +inf
    0xFFF0000000000000,  # -inf
    0x7FF8000000000000,  # quiet NaN
    0x7FF0000000000001,  # signalling-ish NaN payload
]

OPS = ['add', 'sub', 'mul', 'div', 'cmp']


def py_op(op, a, b):
    """Return (kind, value) where kind is 'bits' or 'int'."""
    fa, fb = from_bits(a), from_bits(b)
    if op == 'cmp':
        na = is_nan_bits(a)
        nb = is_nan_bits(b)
        if na or nb:
            return ('int', 2)
        if fa == fb:
            return ('int', 0)
        return ('int', 1 if fa > fb else -1)
    try:
        if op == 'add':
            r = fa + fb
        elif op == 'sub':
            r = fa - fb
        elif op == 'mul':
            r = fa * fb
        else:
            if fb == 0.0:
                if fa == 0.0 or (fa != fa):
                    return ('nan', 0)
                r = float('inf') if (fa > 0) == (str(fb)[0] != '-') else float('-inf')
                # sign: +/ +0 -> inf, +/- -0 -> -inf
                r = float('inf') if (fa > 0) == (struct.pack('<d', fb)[7] >> 7 == 0) else float('-inf')
            else:
                r = fa / fb
        if r != r:
            return ('nan', 0)
        return ('bits', bits(r))
    except OverflowError:
        return ('bits', bits(float('inf') if fa > 0 else float('-inf')))


def build(tmp, name, body, timeout=120):
    src = tmp / f'{name}.sov'
    src.write_text(body)
    out = tmp / name
    r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return None, f'compile failed: {(r.stderr or r.stdout).decode()[:200]}'
    return subprocess.run([str(out)], capture_output=True, timeout=timeout), None


def case_matrix(tmp):
    lines = ['use f64', 'use num', 'main:']
    expect = []
    for op in OPS:
        for a in VALUES:
            for b in VALUES:
                lines.append(f'    print num_text(f64_{op}({as_signed(a)}, {as_signed(b)}))')
                expect.append((op, a, b))
    t, err = build(tmp, 'f64matrix', '\n'.join(lines) + '\n')
    if err:
        return err
    if t.returncode != 0:
        return f'exit {t.returncode} (signal {t.returncode < 0})'
    got = t.stdout.split()
    if len(got) != len(expect):
        return f'printed {len(got)} lines, wanted {len(expect)}'
    bad = []
    for (op, a, b), g in zip(expect, got):
        kind, want = py_op(op, a, b)
        gi = int(g)
        if kind == 'nan':
            ok = is_nan_bits(gi & 0xFFFFFFFFFFFFFFFF)
        elif kind == 'int':
            ok = gi == want
        else:
            ok = (gi & 0xFFFFFFFFFFFFFFFF) == want
        if not ok:
            bad.append((op, hex(a), hex(b), hex(gi & 0xFFFFFFFFFFFFFFFF),
                        'nan' if kind == 'nan' else hex(want)))
            if len(bad) >= 8:
                break
    if bad:
        for row in bad:
            print(f'     | f64_{row[0]}({row[1]}, {row[2]}) = {row[3]}, want {row[4]}')
        return f'{len(bad)}+ wrong results'
    return f'pass ({len(expect)} op results bit-exact)'


def case_fixtures(tmp):
    results = []
    for rel, name in (('tests/gates/fixtures/f64_hang.sov', 'hangex'),
                      ('tests/exec/fpbattery.sov', 'fpbattery')):
        src = ROOT / rel
        out = tmp / name
        r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
        if r.returncode != 0:
            return f'{rel}: compile failed: {(r.stderr or r.stdout).decode()[:160]}'
        try:
            t = subprocess.run([str(out)], capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            return f'{rel}: still hangs'
        if t.returncode != 0:
            return f'{rel}: exit {t.returncode} (signal {t.returncode < 0})'
        if not t.stdout.strip():
            return f'{rel}: no output'
        results.append(f'{name} {len(t.stdout.splitlines())} lines')
    return 'pass (' + ', '.join(results) + ')'


CASES = [
    ('P0.4  binary64 matrix', case_matrix),
    ('P0.4  hang + battery', case_fixtures),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-f64-'))
    bad = 0
    try:
        for name, fn in CASES:
            try:
                res = fn(tmp)
            except subprocess.TimeoutExpired:
                res = 'timeout'
            ok = res.startswith('pass')
            print(f'{"ok  " if ok else "FAIL"} {name:<22} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{len(CASES) - bad}/{len(CASES)} f64 cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
