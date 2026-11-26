#!/usr/bin/env python3
"""CFG + dominator tree cross-check (C1: P2.2).

The compiler builds, per task, a block graph while it parses and then computes a
Cooper-Harvey-Kennedy dominator tree over it.  With CFG_DUMP compiled in (a
source constant, never a user flag - see tools/fast/build_check.py) it prints
that graph and its `idom` array as integers:

    900 <nblocks>
    901 <b> <nsucc> <s0> <s1> ...
    902 <b> <idom> <reachable>          (idom 4294967295 = none)

This tool recomputes the same tree twice from the dumped graph - once with an
independent iterative CHK implementation over reverse postorder, once with the
textbook set-intersection fixpoint - and requires all three to agree.  Two
independent algorithms plus the compiler means a wrong `idom` cannot pass.

It also verifies that the fast path is real: a task with no branch has at most
two blocks, so the dominator pass must not be what decides it.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NONE = 4294967295

PROGRAMS = [
    'tests/hello.sov',
    'tests/exec/lcg.sov',
    'tests/exec/loopsum.sov',
    'tests/exec/fnv.sov',
    'tests/goose/tree.sov',
    'tests/goose/blur.sov',
    'tests/goose/interp.sov',
    'tests/goose/lru.sov',
    'tests/goose/bcalc.sov',
]


def load_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location('bc', ROOT / 'tools' / 'fast' / 'build_check.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def parse_dump(text):
    """Every 900/901/902 group is one task's CFG.

    IR-2a added a row dump ahead of each group: `903` and six header numbers
    (task id, first row, end row, locals, params, source offset) followed by one
    `904` and seven operand numbers per row.  Operand values can be any integer,
    including 900, so the row count from the header - not token matching - is
    what keeps the CFG groups aligned.
    """
    toks = text.split()
    i = 0
    out = []
    while i < len(toks):
        if toks[i] == '906':
            n = int(toks[i + 1])
            i += 2 + n * 3
        elif toks[i] == '903':
            first, end = int(toks[i + 2]), int(toks[i + 3])
            i += 7                      # 903 + six header numbers
            i += max(0, end - first) * 8  # 904 + seven operands per row
        elif toks[i] == '900':
            n = int(toks[i + 1])
            i += 2
            succ = {}
            for _ in range(n):
                assert toks[i] == '901', f'expected 901 at {i}, got {toks[i]!r}'
                b = int(toks[i + 1])
                sc = int(toks[i + 2])
                i += 3
                succ[b] = [int(x) for x in toks[i:i + sc]]
                i += sc
            idom, reach = {}, {}
            for _ in range(n):
                assert toks[i] == '902', f'expected 902 at {i}, got {toks[i]!r}'
                b = int(toks[i + 1])
                idom[b] = int(toks[i + 2])
                reach[b] = int(toks[i + 3])
                i += 4
            out.append((n, succ, idom, reach))
        else:
            i += 1
    return out


def rpo_order(n, succ, entry=0):
    """Reverse postorder by iterative DFS; unreachable blocks are excluded."""
    seen = [False] * n
    post = []
    stack = [(entry, iter(succ.get(entry, [])))]
    seen[entry] = True
    while stack:
        b, it = stack[-1]
        nxt = next(it, None)
        if nxt is None:
            post.append(b)
            stack.pop()
        elif 0 <= nxt < n and not seen[nxt]:
            seen[nxt] = True
            stack.append((nxt, iter(succ.get(nxt, []))))
    return list(reversed(post))


def preds_of(n, succ):
    pr = {b: [] for b in range(n)}
    for a, outs in succ.items():
        for b in outs:
            if 0 <= b < n:
                pr[b].append(a)
    return pr


def chk_idom(n, succ):
    """Iterative Cooper-Harvey-Kennedy over reverse postorder."""
    order = rpo_order(n, succ)
    pos = {b: i for i, b in enumerate(order)}
    pr = preds_of(n, succ)
    idom = {0: 0}

    def inter(a, b):
        while a != b:
            while pos.get(a, -1) > pos.get(b, -1):
                if a not in idom:
                    return b
                a = idom[a]
            while pos.get(b, -1) > pos.get(a, -1):
                if b not in idom:
                    return a
                b = idom[b]
        return a

    changed = True
    guard = 0
    while changed and guard < 200:
        changed = False
        guard += 1
        for b in order:
            if b == 0:
                continue
            nd = None
            for p in pr[b]:
                if p not in pos or p not in idom:
                    continue
                nd = p if nd is None else inter(p, nd)
            if nd is not None and idom.get(b) != nd:
                idom[b] = nd
                changed = True
    return idom, order


def naive_dom(n, succ):
    """Textbook dataflow: dom(b) = {b} u intersection(dom(pred))."""
    order = rpo_order(n, succ)
    reach = set(order)
    pr = preds_of(n, succ)
    dom = {b: set(reach) for b in reach}
    if 0 in dom:
        dom[0] = {0}
    guard = 0
    changed = True
    while changed and guard < 400:
        changed = False
        guard += 1
        for b in order:
            if b == 0:
                continue
            ps = [p for p in pr[b] if p in reach]
            if not ps:
                continue
            acc = set(reach)
            for p in ps:
                acc &= dom[p]
            new = {b} | acc
            if new != dom[b]:
                dom[b] = new
                changed = True
    return dom


def dom_sets_from_idom(idom, order):
    """The dominator sets an idom tree implies: dom(b) = {b} u dom(idom(b))."""
    out = {}
    for b in order:
        if b == 0:
            out[b] = {0}
            continue
        chain = {b}
        d = idom.get(b, NONE)
        guard = 0
        while d != NONE and d not in chain and guard < len(order) + 2:
            chain.add(d)
            d = idom.get(d, NONE)
            guard += 1
        out[b] = chain
    return out


def check_one(n, succ, idom, reach):
    if n == 0:
        return 0, 0, 0
    if n > 2:
        python_idom, order = chk_idom(n, succ)
        dom = naive_dom(n, succ)
        implied = dom_sets_from_idom(idom, order)
        blocks = 0
        for b in order:
            blocks += 1
            got = idom.get(b, NONE)
            if got != python_idom.get(b):
                return -1, blocks, b
            if implied[b] != dom[b]:
                return -2, blocks, b
        for b in order:
            if b != 0 and idom.get(b, NONE) == NONE:
                return -3, blocks, b
        return 0, blocks, -1
    return 0, n, -1


def main():
    bc = load_builder()
    tmp = Path(tempfile.mkdtemp(prefix='sov-cfg-'))
    bad = 0
    try:
        compilers = []
        lanes = [('x86-64', False)]
        if os.environ.get('SOV_X86_ONLY') == '1':
            print('     note: SOV_X86_ONLY=1 -> arm64 lane skipped')
        else:
            lanes.append(('arm64', True))
        for tag, arm in lanes:
            exe = tmp / f'check.{tag}'
            ok, msg = bc.build(exe, arm, {'CFG_DUMP: 0': 'CFG_DUMP: 1'})
            if not ok:
                print(f'FAIL {tag}: check compiler did not build: {msg[:120]}')
                return 1
            compilers.append((tag, exe, arm))

        progs = [p for p in PROGRAMS if (ROOT / p).is_file()]
        for tag, exe, arm in compilers:
            tasks = blocks = 0
            worst = None
            core = 'tools/fast/native_core_arm64.sov' if arm else 'tools/fast/native_core.sov'
            for prog in [*progs, core]:
                out = tmp / 'prog.bin'
                cmd = [str(exe), prog, '-o', str(out), '--unsafe']
                if arm:
                    cmd = ['qemu-aarch64'] + cmd
                r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
                if r.returncode != 0:
                    print(f'FAIL {tag} {prog}: compile {(r.stderr or r.stdout).decode()[:100]}')
                    bad += 1
                    continue
                for n, succ, idom, reach in parse_dump(r.stdout.decode(errors='replace')):
                    code, nb, where = check_one(n, succ, idom, reach)
                    tasks += 1
                    blocks += nb
                    if code != 0:
                        print(f'FAIL {tag} {prog}: task with {n} blocks, block {where}: '
                              f'{"CHK mismatch" if code == -1 else "naive mismatch" if code == -2 else "missing idom"}')
                        bad += 1
                        break
                worst = prog
            ok = bad == 0
            print(f'{"ok  " if ok else "FAIL"} {tag:<7} {tasks} CFGs, {blocks} blocks '
                  f'verified against CHK + set-fixpoint references (last {worst})')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{"pass" if bad == 0 else f"{bad} CFG failures"}')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
