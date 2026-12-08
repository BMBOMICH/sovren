#!/usr/bin/env python3
"""IR-2a: execute the recorded row stream and require it to reproduce the
compiled program (an independent executor over the IR).

The row stream is the compiler's record of what a task means.  IR-2 turns that
record into the authoritative input of code generation, which is only possible if
the rows *are* the program: nothing may be implied by parse-time state a lowering
driver cannot see.  This tool is the check for that claim.  It

  1. builds the same source with CFG_DUMP on (a test-only source constant) so the
     compiler prints, per task, the task header and every 16-byte row
     (`903` + 6 numbers, then one `904` + 7 numbers per row);
  2. finds the fixture's call-free task (the first task with one parameter);
  3. executes those rows with its own machine (slots, value ids, label ids) for a
     fixed argument list;
  4. compiles the same fixture with the same compiler, runs the produced binary
     and compares its output with the interpreter's results.

So the check is semantic, not textual: same inputs, same answer, from two
implementations that share nothing but the rows.

Fixtures live in `tools/fast/ircases`.  A fixture declares `f x:` before `main:`
and prints `f(1)` .. `f(8)`, so the argument list is known to this tool and no
symbol table is needed.  A task that uses an op the executor does not model is
reported, never skipped.

Cases the row stream does not represent yet are listed in KNOWN_GAPS with the
reason.  Such a case must still fail: if it ever starts executing, the entry is
stale and this tool fails until it is removed or promoted.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / 'tools' / 'fast' / 'ircases'
M64 = (1 << 64) - 1

KNOWN_GAPS = {}

# IROP ids (tools/fast/native_core.sov)
IROP_LABEL, IROP_ENTER, IROP_RET, IROP_ST_LOC, IROP_LD_LOC = 1, 2, 25, 26, 27
IROP_PARAM, IROP_CONST_I, IROP_CONST_F = 30, 31, 32
IROP_MOV, IROP_NEG, IROP_NOT = 36, 37, 38
IROP_BR, IROP_JMP, IROP_PHI = 39, 40, 45
F_SIDE, F_IFZ, F_IFNZ, F_EXPR = 1, 2, 4, 32


def s64(v):
    v &= M64
    return v - (1 << 64) if v >> 63 else v


def trunc_div(a, b):
    if b == 0:
        raise ZeroDivisionError('integer division by zero')
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def trunc_mod(a, b):
    return a - trunc_div(a, b) * b


BIN = {
    3: lambda a, b: int(a != b),                   # is not
    4: lambda a, b: int(a == b),                   # is
    5: lambda a, b: int(a != b),                   # !=
    6: lambda a, b: int(a == b),                   # ==
    7: lambda a, b: int(a <= b),
    8: lambda a, b: int(a >= b),
    9: lambda a, b: int(a < b),
    10: lambda a, b: int(a > b),
    11: lambda a, b: s64(a | b),
    12: lambda a, b: s64(a ^ b),
    13: lambda a, b: s64(a & b),
    14: lambda a, b: s64(a << (b & 63)),
    15: lambda a, b: s64(a >> (b & 63)),           # >> / bsar: arithmetic
    21: lambda a, b: s64((a & M64) >> (b & 63)),   # bshr: logical
    16: lambda a, b: s64(a + b),
    17: lambda a, b: s64(a - b),
    18: lambda a, b: s64(a * b),
    19: trunc_div,
    20: trunc_mod,
    22: lambda a, b: s64(a + b),                 # wrap_add / proved add
    23: lambda a, b: s64(a - b),                 # wrap_sub
    24: lambda a, b: s64(a * b),                 # wrap_mul / proved multiply
}


class Unsupported(Exception):
    pass


def execute(rows, args, sides=None, steps_max=5_000_000):
    """Run one task's rows; rows are (op, tw, fl, blk, def+1, u0+1, u1+1).

    `sides` maps a side-table index to the 64-bit constant it holds, which is how
    a value too wide for the 24-bit operand field reaches the row.
    """
    sides = sides or {}
    labels = {}
    for i, r in enumerate(rows):
        if r[0] == IROP_LABEL:
            labels[r[5] - 1] = i
    vals, slots = {}, {}
    params = 0
    pc = 0
    steps = 0
    edge_pick = -1
    while pc < len(rows):
        steps += 1
        if steps > steps_max:
            raise Unsupported('step limit (the rows do not terminate)')
        op, tw, fl, blk, d, u0, u1 = rows[pc]
        d -= 1
        u0 -= 1
        u1 -= 1
        pc += 1
        if op in (IROP_ENTER, IROP_LABEL):
            continue
        if op == IROP_PHI:
            if fl & F_EXPR:
                pick = u0 if edge_pick == 0 else u1
                if pick not in vals:
                    raise Unsupported(f'phi operand {pick} was never defined')
                vals[d] = vals[pick]
                edge_pick = -1
            continue
        if op == IROP_PARAM:
            slots[d] = s64(args[params]) if params < len(args) else 0
            params += 1
            continue
        if op == IROP_CONST_I:
            if fl & F_SIDE:
                if u1 not in sides:
                    raise Unsupported(f'side-table entry {u1} was not dumped')
                vals[d] = s64(sides[u1])
            else:
                vals[d] = s64(u0)
            continue
        if op == IROP_CONST_F:
            raise Unsupported('f64 constant')
        if op == IROP_LD_LOC:
            vals[d] = slots.get(u0, 0)
            continue
        if op == IROP_ST_LOC:
            if u0 not in vals:
                raise Unsupported(f'store of an undefined value {u0}')
            slots[d] = vals[u0]
            continue
        if op == IROP_MOV:
            vals[d] = vals[u0]
            continue
        if op == IROP_NEG:
            vals[d] = s64(-vals[u0])
            continue
        if op == IROP_NOT:
            vals[d] = s64(~vals[u0])
            continue
        if op == IROP_BR:
            take = 0
            if fl & F_IFZ:
                take = vals[u1] == 0
            if fl & F_IFNZ:
                take = vals[u1] != 0
            if take:
                edge_pick = 0
                pc = labels[u0]
            continue
        if op == IROP_JMP:
            edge_pick = 1
            pc = labels[u0]
            continue
        if op == IROP_RET:
            return vals.get(u0, 0) if u0 >= 0 else 0
        if op in BIN:
            if u0 not in vals or u1 not in vals:
                raise Unsupported(f'operand of op {op} was never defined')
            vals[d] = s64(BIN[op](vals[u0], vals[u1]))
            continue
        raise Unsupported(f'op {op}')
    raise Unsupported('fell off the end without a return')


def load_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location('bc', ROOT / 'tools' / 'fast' / 'build_check.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def parse_sides(text):
    """Side-table entries as {index: value}."""
    toks = text.split()
    out = {}
    for i in range(len(toks) - 2):
        if toks[i] == '905':
            out[int(toks[i + 1])] = int(toks[i + 2])
    return out


def parse_dump(text):
    """Tasks in stream order: (task_id, first_row, end_row, locals, params, rows)."""
    toks = text.split()
    i = 0
    out = []
    while i < len(toks):
        if toks[i] == '903':
            tid, fn, irn, locn, np = (int(x) for x in toks[i + 1:i + 6])
            i += 7
            rows = []
            while len(rows) < irn - fn and i < len(toks) and toks[i] == '904':
                rows.append(tuple(int(x) for x in toks[i + 1:i + 8]))
                i += 8
            out.append((tid, fn, irn, locn, np, rows))
        elif toks[i] == '905':
            i += 3
        else:
            i += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--case', action='append', default=[])
    ap.add_argument('--arm64', action='store_true')
    ap.add_argument('--verbose', '-v', action='store_true')
    a = ap.parse_args()

    bc = load_builder()
    tmp = Path(tempfile.mkdtemp(prefix='sov-irexec-'))
    exe = tmp / 'compiler.dump'
    ok, msg = bc.build(exe, a.arm64, {'CFG_DUMP: 0': 'CFG_DUMP: 1'})
    if not ok:
        print(f'FAIL dump build: {msg[:200]}')
        return 1
    runner = ['qemu-aarch64'] if a.arm64 else []

    cases = [CASES / c for c in a.case] if a.case else sorted(CASES.glob('*.sov'))
    if not cases:
        print('FAIL no cases')
        return 1

    bad = 0
    gaps = 0
    total_ops = set()
    total_rows = 0
    for case in cases:
        out = tmp / (case.stem + '.bin')
        r = subprocess.run([*runner, str(exe), str(case), '-o', str(out), '--unsafe'],
                           cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            print(f'FAIL {case.name}: compile {(r.stderr or r.stdout).decode()[:160]}')
            bad += 1
            continue
        dump_text = r.stdout.decode(errors='replace')
        tasks = parse_dump(dump_text)
        sides = parse_sides(dump_text)
        cand = [t for t in tasks if t[4] == 1]
        if not cand:
            print(f'FAIL {case.name}: no one-parameter task in the dump')
            bad += 1
            continue
        tid, fn, irn, locn, np, rows = cand[0]
        if not rows:
            print(f'FAIL {case.name}: task {tid} recorded no rows')
            bad += 1
            continue
        run = subprocess.run(runner + [str(out)], cwd=ROOT, capture_output=True)
        if run.returncode != 0:
            print(f'FAIL {case.name}: the compiled program exited {run.returncode}')
            bad += 1
            continue
        want = [int(x) for x in run.stdout.split()]
        got, why = [], ''
        try:
            for k in range(1, len(want) + 1):
                got.append(execute(rows, [k], sides))
        except Unsupported as e:
            why = str(e)
        passed = (not why) and got == want
        gap = KNOWN_GAPS.get(case.name)
        if gap is not None:
            if passed:
                print(f'FAIL {case.name}: listed as a known gap but now executes - '
                      f'remove it from KNOWN_GAPS')
                bad += 1
            else:
                gaps += 1
                print(f'gap  {case.name}: {why or "wrong result"} - {gap}')
            continue
        if why:
            print(f'FAIL {case.name}: row stream not executable: {why}')
            bad += 1
            continue
        total_rows += len(rows)
        total_ops.update(r[0] for r in rows)
        if got != want:
            for k, (g, w) in enumerate(zip(got, want), 1):
                if g != w:
                    print(f'FAIL {case.name}: f({k}) rows say {g}, binary says {w}')
                    break
            bad += 1
        elif a.verbose:
            print(f'ok   {case.name}: {len(rows)} rows, {len(want)} results agree')

    if bad:
        print(f'FAIL {bad}/{len(cases)} IR cases')
        return 1
    ops = ','.join(str(o) for o in sorted(total_ops))
    tag = 'arm64' if a.arm64 else 'x86-64'
    print(f'pass {tag}: {len(cases) - gaps} fixtures, {total_rows} rows executed, '
          f'{gaps} documented gap(s), ops {{{ops}}}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
