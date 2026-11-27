#!/usr/bin/env python3
'''Exact live intervals against a deliberately simple per-loop reference.

The reference enumerates each loop span independently, rather than sharing
the compiler's reverse nesting stack or binary search. Private instrumentation
reports actual final intervals and argument-chain values; emitted bytes must
match the ordinary compiler. Children are serial, capped and ephemeral.
'''
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
DEFS = set(range(3, 25)) | {27, 29, 31, 32, 33, 36, 37, 38, 41, 45, 46} | set(range(48, 58))


def run(cmd):
    p = subprocess.run([str(x) for x in cmd], cwd=ROOT, capture_output=True, timeout=4)
    assert p.returncode == 0, (cmd, p.returncode, p.stdout[-200:], p.stderr[-200:])
    return p


def direct(op, u0, u1):
    if op in {1, 2, 27, 29, 30, 31, 32, 33, 34, 35, 41, 46, 47}:
        return []
    if op == 39:
        return [u1]
    if op in {25, 26, 28, 36, 37, 38, 59, 60}:
        return [u0]
    if op == 40:
        return []
    return [u0, u1]


TRACE = '''
  print 935
  print task_id
  print ir_fn_start
  print ir_body_n
  print ir_vn + 1
  lxt_i: ir_fn_start
  as long as lxt_i < ir_body_n
    lxt_p: ir_base + lxt_i * 16
    lxt_w0: peek_i64(lxt_p,0)
    lxt_w1: peek_i64(lxt_p,8)
    lxt_op: band(lxt_w0,255)
    print 936
    print lxt_i
    print lxt_op
    print band(bshr(lxt_w0,48),65535) + band(lxt_w1,255) * 65536
    print band(bshr(lxt_w1,8),16777215)
    print band(bshr(lxt_w1,32),16777215)
    if lxt_op is IROP_CALL or lxt_op is IROP_MEM_LD or lxt_op is IROP_MEM_ST
      lxt_pk: band(bshr(lxt_w1,32),16777215) - 1
      lxt_n: p3_argc(lxt_pk)
      lxt_k: bshr(lxt_pk,4)
      lxt_j: 0
      as long as lxt_j < lxt_n
        print 937
        print lxt_i
        print peek_i32(arena + IR_ARG_AT,lxt_k * 4) + 1
        lxt_k: peek_i32(arena + IR_ARG_PV,lxt_k * 4) - 1
        lxt_j: lxt_j + 1
    lxt_i: lxt_i + 1
  lxt_v: 1
  as long as lxt_v <= ir_vn + 1
    print 938
    print lxt_v
    print peek_i32(arena + IR_VDEF_AT,lxt_v * 4) - 1
    print peek_i32(arena + IR_VLU_AT,lxt_v * 4) - 1
    lxt_v: lxt_v + 1
  lxt_s: 0
  as long as lxt_s < loc_n
    lxt_h: lir_x_lhom(lxt_s)
    if lxt_h > 0
      if lxt_h < 16
        print 939
        print lxt_s
        print lxt_h
    lxt_s: lxt_s + 1
'''


def reference(task):
    top = task['top']
    defs = {v: -1 for v in range(1, top + 1)}
    last = dict(defs)
    labels = {}
    reads = []
    loops = []
    for i, op, d, u0, u1 in task['rows']:
        if op == 1:
            labels[u0] = i
        if op in DEFS and 0 < d <= top:
            defs[d] = i
        for v in direct(op, u0, u1) + task['args'].get(i, []):
            if 0 < v <= top:
                reads.append((i, v))
                last[v] = max(last[v], i)
    for i, op, d, u0, u1 in task['rows']:
        if op in {39, 40} and u0 in labels and labels[u0] < i:
            loops.append((labels[u0], i))
    for head, end in loops:
        for i, v in reads:
            if head <= i <= end and (defs[v] < head or defs[v] >= i):
                last[v] = max(last[v], end)
    for v, (actual_def, actual_last) in task['values'].items():
        assert actual_def == defs[v], ('definition', task['id'], v, actual_def, defs[v])
        assert actual_last == last[v], ('last use', task['id'], v, actual_last, last[v])
    return len(loops), len(reads)


def parse(data):
    nums = list(map(int, data.split()))
    tasks = []
    j = 0
    while j < len(nums):
        tag = nums[j]; j += 1
        if tag == 935:
            tid, first, end, top = nums[j:j+4]; j += 4
            task = dict(id=tid, first=first, end=end, top=top, rows=[], args={}, values={}, homes={})
            tasks.append(task)
        elif tag == 936:
            task['rows'].append(nums[j:j+5]); j += 5
        elif tag == 937:
            row, v = nums[j:j+2]; j += 2
            task['args'].setdefault(row, []).append(v)
        elif tag == 938:
            v, d, last = nums[j:j+3]; j += 3
            task['values'][v] = (d, last)
        elif tag == 939:
            slot, home = nums[j:j+2]; j += 2
            task['homes'][slot] = home
        else:
            raise AssertionError(('unexpected trace tag', tag, nums[j:j+8]))
    return tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    compiler = ROOT / a.compiler
    cases = [(p.stem, p.read_text(), None) for p in sorted((ROOT/'tools/fast/ircases').glob('*.sov'))]
    cases += [('goose-blur', (ROOT/'tests/goose/blur.sov').read_text(), None),
              ('goose-graph', (ROOT/'tests/goose/graph.sov').read_text(), None),
              ('float-constants', 'main:\n    a: 1.25\n    b: 2.5\n    c: a + b\n    print c\n', None)]
    for depth in (1, 2, 3, 8):
        lines = ['f n:', '    total: 0']
        for k in range(depth):
            pad = '    ' * (k + 1)
            lines += [pad + f'i{k}: 0', pad + f'as long as i{k} < 2']
        pad = '    ' * (depth + 1)
        lines += [pad + 'total: total + n + ' + ' + '.join(f'i{k}' for k in range(depth))]
        for k in range(depth - 1, -1, -1):
            lines += ['    ' * (k + 2) + f'i{k}: i{k} + 1']
        lines += ['    return total', 'main argc argv:', '    print f(argc)']
        cases.append((f'nested-{depth}', '\n'.join(lines) + '\n', str(2**depth + depth * 2**(depth-1)) + '\n'))
    cases.append(('seven-raw-params', '''mix a b c d e f g:
    total: 0
    i: 0
    as long as i < 7
        total: total + a + b + c + d + e + f + g + i
        i: i + 1
    return total
main argc argv:
    print mix(argc, 2, 3, 4, 5, 6, 7)
''', '217\n'))
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-intervals-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        core = (ROOT/'tools/fast/native_core.sov').read_text()
        anchor = '  dummy: lir_x_alloc(ir_fn_start,ir_body_n,ot_bits)\n'
        assert core.count(anchor) == 1
        ss = t/'trace.sov'; ss.write_text(core.replace(anchor, anchor + TRACE, 1))
        trace = t/'trace'
        run([compiler, ss, '-o', trace, '--unsafe', '--allow-fs'])
        for name, source, expected in cases:
            src = t/(name + '.sov'); src.write_text(unsafe_tasks(source))
            normal = t/name; diag = t/(name + '.trace')
            run([compiler, src, '-o', normal])
            got = run([trace, src, '-o', diag])
            assert diag.read_bytes() == normal.read_bytes(), (name, 'instrumentation changed image')
            tasks = parse(got.stdout)
            loops, uses, homes = 0, 0, 0
            for task in tasks:
                lp, rd = reference(task)
                loops += lp; uses += rd
                assert len(set(task['homes'].values())) == len(task['homes']), (name, 'shared persistent IV home')
                homes += len(task['homes'])
            if name == 'nested-3':
                assert homes >= 2, (name, 'multiple free IV homes unused', homes)
            p = run([normal])
            if expected is not None:
                assert p.stdout == expected.encode(), (name, p.stdout, expected)
            rows.append(dict(name=name, tasks=len(tasks), loops=loops, reads=uses, iv_homes=homes,
                             source_sha256=hashlib.sha256(source.encode()).hexdigest(), pass_=True))
            print('ok', name, len(tasks), 'tasks', loops, 'loops', uses, 'reads', homes, 'IV homes')
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(), rows=rows)
    if a.output:
        (ROOT/a.output).write_text(json.dumps(result, indent=2) + '\n')
    print(f'{len(rows)}/{len(rows)} interval fixtures match the per-loop reference')


if __name__ == '__main__':
    main()
