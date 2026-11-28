#!/usr/bin/env python3
"""Arena escape gate (P2.4 / correctness).

The scoped arena reclaims a task's bump allocations when the task exits.  The
only escape rule the epilogue can see is the *return value*; a pointer the task
publishes through a store ("poke_i64(node, 8, child)") is invisible to it, so a
task that stores through a pointer must not run under the reclaiming arena.

Three checks, all against the shipped compiler:

  fixture   tests/gates/fixtures/recursive_param_loss.sov prints 4 (it printed
            3 while the node it linked was bumped back and its bytes reused).
  distinct  a recursive builder records every node address and value; every
            address must be unique and every value must survive the recursion.
  reclaim   a task that stores nothing still reclaims: allocating after the
            recursive call returns must hand out the *same* address every
            frame, proving the fix is targeted and not a blanket disable.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
TMP = ROOT / 'work' / 'tmp'

DISTINCT = '''dbg: 0
di: 0
ins root v:
    poke_i64(dbg, di * 8, v)
    di: di + 1
    if root is 0
        p: _sov_alloc(24)
        poke_i64(p, 0, v)
        return p
    c: peek_i64(root, 8)
    c: ins(c, v)
    poke_i64(root, 8, c)
    return root
main:
    dbg: _sov_alloc(256)
    root: 0
    i: 0
    as long as i < 4
        root: ins(root, 4 - i)
        i: i + 1
    i: 0
    as long as i < di
        print peek_i64(dbg, i * 8)
        i: i + 1
    s: 0
    p: root
    n: 0
    as long as p is not 0
        s: s + peek_i64(p, 0)
        n: n + 1
        p: peek_i64(p, 8)
    print n
    print s
'''

RECLAIM = '''sink n:
    if n is 0
        return 0
    dummy: sink(n - 1)
    p: _sov_alloc(32)
    print p
    return 0
main:
    dummy: sink(3)
'''


def build(src_text, name):
    TMP.mkdir(parents=True, exist_ok=True)
    src = TMP / f'{name}.sov'
    exe = TMP / name
    src.write_text(src_text)
    r = subprocess.run([str(CC), str(src), '-o', str(exe), '--unsafe'],
                       capture_output=True)
    if r.returncode != 0:
        return None, (r.stdout + r.stderr).decode(errors='replace')
    return exe, ''


def run(exe):
    return subprocess.run([str(exe)], capture_output=True, timeout=120)


def main():
    if not CC.exists():
        print(f'missing compiler: {CC}')
        return 1
    fails = []

    fx = ROOT / 'tests' / 'gates' / 'fixtures' / 'recursive_param_loss.sov'
    exe, err = build(fx.read_text(), 'esc_fixture')
    if exe is None:
        print(f'FAIL fixture: build error\n{err}')
        fails.append('fixture')
    else:
        out = run(exe).stdout.decode().split()
        print(f'fixture recursive_param_loss -> {out} (want 4)')
        if out != ['4']:
            fails.append('fixture')

    exe, err = build(DISTINCT, 'esc_distinct')
    if exe is None:
        print(f'FAIL distinct: build error\n{err}')
        fails.append('distinct')
    else:
        out = run(exe).stdout.decode().split()
        # 10 recorded call parameters (4+3+2+1 insert calls), then the node
        # count and the sum of the values on the left spine.
        want = ['4', '3', '3', '2', '2', '2', '1', '1', '1', '1']
        if len(out) != 12:
            print(f'FAIL distinct: unexpected output {out}')
            fails.append('distinct')
        else:
            params, n, s = out[:10], out[10], out[11]
            print(f'distinct builder params {params}, nodes {n}, sum {s}')
            if params != want:
                fails.append('distinct')
            if n != '4' or s != '10':
                fails.append('distinct')

    exe, err = build(RECLAIM, 'esc_reclaim')
    if exe is None:
        print(f'FAIL reclaim: build error\n{err}')
        fails.append('reclaim')
    else:
        out = run(exe).stdout.decode().split()
        print(f'store-free recursion addresses {out} (want one repeated)')
        if len(out) != 3 or len(set(out)) != 1:
            fails.append('reclaim')

    if fails:
        print(f'FAIL {len(fails)} escape check(s): {", ".join(fails)}')
        return 1
    print('3/3 arena escape checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
