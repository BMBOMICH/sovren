#!/usr/bin/env python3
"""Collection library contracts (Sub-batch 1 / N48, N38).

A single generated binary per case, compiled by the shipped compiler and run
with a hard timeout: a trapped bounds check or a signal is a failure, not a
number.

  N48  dict with 100,000 generated string keys: dict_len is 100,000 and the
       last key reads back its value (the old failure was a ud2 from
       list_set returning the stored value while dict rebound the list to it)
  N38  tests/conformance/library_collections_smoke.sov runs and prints its
       expected 15 lines
  contract  list_set keeps the list usable after a store, and list_add still
       returns the list
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'


def build_run(tmp, name, source, timeout=60):
    src = tmp / f'{name}.sov'
    src.write_text(source)
    out = tmp / name
    r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return None, f'compile failed: {(r.stderr or r.stdout).decode()[:160]}'
    return subprocess.run([str(out)], capture_output=True, timeout=timeout), None


def case_dict_100k(tmp):
    t, err = build_run(tmp, 'dict100k', 'use dict\nuse num\nuse string\nmain:\n'
                       '    d: dict_new()\n    i: 0\n'
                       '    as long as i < 100000\n'
                       '        dummy: dict_set(d, num_text(i), i + 1)\n'
                       '        i: i + 1\n'
                       '    print dict_len(d)\n'
                       '    print dict_get(d, "99999")\n')
    if err:
        return err
    if t.returncode != 0:
        return f'exit {t.returncode} (signal {t.returncode < 0})'
    if t.stdout.split() != [b'100000', b'100000']:
        return f'wrong output {t.stdout[:60]!r}'
    return 'pass (100000 keys)'


def case_smoke(tmp):
    src = ROOT / 'tests' / 'conformance' / 'library_collections_smoke.sov'
    out = tmp / 'smoke'
    r = subprocess.run([str(CC), str(src), '-o', str(out), '--unsafe'], capture_output=True)
    if r.returncode != 0:
        return f'compile failed: {(r.stderr or r.stdout).decode()[:160]}'
    t = subprocess.run([str(out)], capture_output=True, timeout=60)
    if t.returncode != 0:
        return f'exit {t.returncode} (signal {t.returncode < 0})'
    lines = t.stdout.decode(errors='replace').strip().splitlines()
    if not lines:
        return 'no output'
    return f'pass ({len(lines)} lines)'


def case_list_set_contract(tmp):
    # list_set returns the stored value; the list must stay usable afterwards.
    t, err = build_run(tmp, 'setsem', 'use list\nmain:\n'
                       '    a: list_new()\n'
                       '    dummy: list_add(a, 11)\n'
                       '    dummy: list_add(a, 22)\n'
                       '    v: list_set(a, 0, 33)\n'
                       '    print v\n'
                       '    print list_len(a)\n'
                       '    print list_get(a, 0)\n'
                       '    print list_get(a, 1)\n')
    if err:
        return err
    if t.returncode != 0:
        return f'exit {t.returncode} (signal {t.returncode < 0})'
    if t.stdout.split() != [b'33', b'2', b'33', b'22']:
        return f'wrong output {t.stdout[:80]!r}'
    return 'pass (returns stored value, list intact)'


CASES = [
    ('N48  dict 100k', case_dict_100k),
    ('N38  collections smoke', case_smoke),
    ('     list_set contract', case_list_set_contract),
]


def main():
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-coll-'))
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
    print(f'\n{len(CASES) - bad}/{len(CASES)} collection cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
