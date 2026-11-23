#!/usr/bin/env python3
"""Diagnostic quality gate (N08 / P2.4).

A compile that fails must say *what* was wrong and *where*.  These cases pin the
two diagnostics that C1 measured as broken or vague:

  undefined   an unknown name is named verbatim in the message ("unresolved
              symbol 'undefined_global_here'") and reported at the identifier
              itself, 2:8, not at the task header.  A call target reports the
              line of the call (the column lands inside the argument list,
              because call fixups record the end of the expression).
  duplicate   a second top-level definition names the identifier and the line
              of the first definition.

Everything is checked against the shipped compiler with a fresh process.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
TMP = ROOT / 'work' / 'tmp'

UNDEF = '''main:
    x: undefined_global_here + 1
    print x
'''

UNDEF_CALL = '''main:
    print 1
    y: 2
    print nosuch(y)
'''

DUP = '''f a:
    return a

g a:
    return a
'''


def compile_text(text, name):
    TMP.mkdir(parents=True, exist_ok=True)
    src = TMP / f'diag_{name}.sov'
    src.write_text(text)
    r = subprocess.run([str(CC), str(src), '-o', str(TMP / f'diag_{name}'),
                        '--unsafe'], capture_output=True)
    return r.returncode, (r.stdout + r.stderr).decode(errors='replace').strip()


def main():
    fails = []

    rc, msg = compile_text(UNDEF, 'undef')
    print(f'undefined name: rc={rc} {msg}')
    if rc != 2 or "unresolved symbol 'undefined_global_here'" not in msg:
        fails.append('undefined')
    if f'{TMP / "diag_undef.sov"}:2:8: error:' not in msg:
        fails.append('undefined:position')

    rc, msg = compile_text(UNDEF_CALL, 'undefcall')
    print(f'undefined call: rc={rc} {msg}')
    if rc != 2 or "unresolved symbol 'nosuch'" not in msg:
        fails.append('undefined-call')
    if f'{TMP / "diag_undefcall.sov"}:4:' not in msg:
        fails.append('undefined-call:line')

    # a duplicate definition is a different code path (56) and must name both
    rc, msg = compile_text(DUP + '\nf a:\n    return a + 1\n', 'dup')
    print(f'duplicate definition: rc={rc} {msg}')
    if rc != 2 or "duplicate top-level definition 'f'" not in msg:
        fails.append('duplicate')
    if 'first defined at line' not in msg:
        fails.append('duplicate:first-line')
    if f'{TMP / "diag_dup.sov"}:7:1: error:' not in msg:
        fails.append('duplicate:position')

    if fails:
        print(f'FAIL {len(fails)} diagnostic check(s): {", ".join(fails)}')
        return 1
    print('4/4 diagnostic checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
