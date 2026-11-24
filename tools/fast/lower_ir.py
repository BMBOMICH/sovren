#!/usr/bin/env python3
"""Require the authoritative IR lowering slice on both native ISAs."""
import importlib.util
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Arithmetic that the row stream describes completely.  The bit builtins
# (bxor/band/bshl ...) pick operand forms the rows do not name yet, so they are
# outside this slice and a task that uses one keeps the parser's emission.
ARITH = '''f x:
    a: x * 1099511628211
    b: a + 4294967311
    c: b - 65537
    d: c * 3
main:
    print f(1)
    print f(2)
    print f(3)
'''

# The seventh argument is the one that leaves the register file: on x86-64 it
# is a stack slot at [rbp+16] with padding under it, on ARM64 a 16-byte slot in
# the caller's frame.  A task that names seven parameters, and its caller, both
# have to be described by their rows.
SEVENTH = '''sum7 a b c d e f g:
    return a + b + c + d + e + f + g
taker n:
    x: sum7(1, 2, 3, 4, 5, 6, n)
    return x
main:
    print taker(7)
    print sum7(10, 20, 30, 40, 50, 60, 70)
'''

# peek/poke rows: a width in the row, base+offset addressing, and no length
# operand, so no bounds check is owed.
MEMORY = '''mem n:
    b: _sov_alloc(32)
    poke_i64(b, 0, n)
    poke_i64(b, 8, n + 1)
    a: peek_i64(b, 0)
    c: peek_i64(b, 8)
    return a + c
main:
    print mem(5)
    print mem(20)
'''

CASES = [
    ('arith', ARITH, b'0\n0\n0\n'),
    ('seventh', SEVENTH, b'28\n280\n'),
    ('memory', MEMORY, b'11\n41\n'),
]


def builder():
    path = ROOT / 'tools' / 'fast' / 'build_check.py'
    spec = importlib.util.spec_from_file_location('build_check', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lane(arm64, tmp):
    tag = 'arm64' if arm64 else 'x86-64'
    runner = ['qemu-aarch64'] if arm64 else []
    core = ROOT / 'tools' / 'fast' / ('native_core_arm64.sov' if arm64 else 'native_core.sov')
    compiler = tmp / ('compiler.arm64' if arm64 else 'compiler')
    ok, msg = builder().build(compiler, arm64, {'LOWER_DUMP: 0': 'LOWER_DUMP: 1'})
    if not ok:
        return False, f'{tag}: dump compiler build failed: {msg[:160]}'
    marks_all = 0
    for name, source, want in CASES:
        src = tmp / f'{name}.sov'
        out = tmp / f'{name}.bin'
        src.write_text(source)
        built = subprocess.run(runner + [str(compiler), str(src), '-o', str(out), '--unsafe'],
                               cwd=ROOT, capture_output=True)
        if built.returncode != 0 or not out.is_file():
            text = (built.stdout + built.stderr).decode(errors='replace')
            return False, f'{tag}/{name}: slice compile failed: {text[-160:]}'
        toks = built.stdout.decode(errors='replace').split()
        marks = []
        for i, tok in enumerate(toks[:-3]):
            if tok == '907':
                marks.append(tuple(map(int, toks[i + 1:i + 4])))
        if not marks or not all(old > 0 and new > 0 for _, old, new in marks):
            return False, f'{tag}/{name}: no valid lower_ir marker: {marks}'
        marks_all += len(marks)
        ran = subprocess.run(runner + [str(out)], cwd=ROOT, capture_output=True)
        if ran.returncode != 0 or ran.stdout != want:
            return False, f'{tag}/{name}: lowered binary rc={ran.returncode} out={ran.stdout!r}'
    return True, f'{tag}: {marks_all} task(s) lowered across {len(CASES)} cases'


def main():
    bad = 0
    with tempfile.TemporaryDirectory(prefix='sov-lower-ir-') as tmp_name:
        tmp = Path(tmp_name)
        lanes = [False]
        if os.environ.get('SOV_X86_ONLY') == '1':
            print('     note: SOV_X86_ONLY=1 -> arm64 lane skipped')
        else:
            lanes.append(True)
        for arm64 in lanes:
            ok, msg = lane(arm64, tmp)
            print(('ok   ' if ok else 'FAIL ') + msg)
            bad += not ok
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
