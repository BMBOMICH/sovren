#!/usr/bin/env python3
"""Unread local stores: exact row reference, aliases, secrets and checked traps."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name == 'fast' else Path('/root/sovren_fast')
from frontend_schedule import eager_features
from fixture_source import unsafe_tasks

MASK = (1 << 64) - 1
CALL = '  if band(ot_bits,17179869184) is 0\n    ir_body_n: lir_x_deadstores(ir_fn_start,ir_body_n)\n  ir_n: ir_body_n\n'
BEFORE = '''  print 961
  print task_id
  print ir_fn_start
  print ir_body_n
  print loc_n
  print lir_iv_ok
  ldt_s: 0
  as long as ldt_s < loc_n
    print 962
    print ldt_s
    print peek_byte(loc_t,ldt_s)
    ldt_s: ldt_s + 1
  ldt_i: ir_fn_start
  as long as ldt_i < ir_body_n
    print 963
    print peek_i64(ir_base + ldt_i * 16,0)
    print peek_i64(ir_base + ldt_i * 16,8)
    ldt_i: ldt_i + 1
'''
AFTER = '''  print 964
  print ir_body_n
  print lir_iv_ok
  ldt_i: ir_fn_start
  as long as ldt_i < ir_body_n
    print 965
    print peek_i64(ir_base + ldt_i * 16,0)
    print peek_i64(ir_base + ldt_i * 16,8)
    ldt_i: ldt_i + 1
'''


def run(command):
    return subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=4)


def reference(rows, flags, first, local_count):
    if any(w0 & 255 == 34 for w0, _ in rows):
        return rows[:], []
    reads = {((w1 >> 8) & 0xffffff) - 1 for w0, w1 in rows if w0 & 255 == 27}
    kept, removed = [], []
    for offset, (w0, w1) in enumerate(rows):
        slot = ((w0 >> 48) | ((w1 & 255) << 16)) - 1
        dead = (w0 & 255 == 26 and 0 <= slot < min(local_count, 4096)
                and slot not in reads and flags[slot] & 8 == 0)
        if dead:
            removed.append(dict(row=first + offset, slot=slot))
        else:
            kept.append((w0, w1))
    return kept, removed


def reference_trace(output):
    nums = iter(map(int, output.split()))
    tasks = []
    task = None
    while (tag := next(nums, None)) is not None:
        if tag == 961:
            tid, first, end, count, valid = [next(nums) for _ in range(5)]
            task = dict(task=tid, first=first, end=end, locals=count, before_valid=valid,
                        flags={}, before=[], after=[])
            tasks.append(task)
        elif tag == 962:
            slot, flags = next(nums), next(nums)
            task['flags'][slot] = flags
        elif tag in (963, 965):
            task['before' if tag == 963 else 'after'].append((next(nums) & MASK, next(nums) & MASK))
        elif tag == 964:
            task['after_end'], task['after_valid'] = next(nums), next(nums)
        else:
            raise AssertionError(('trace tag', tag))
    details = []
    for t in tasks:
        assert len(t['before']) == t['end'] - t['first']
        want, removed = reference(t['before'], t['flags'], t['first'], t['locals'])
        assert t['after'] == want, ('row classification/compaction', t['task'], removed)
        assert len(want) == t['after_end'] - t['first']
        assert t['after_valid'] == (0 if removed else t['before_valid']), 'interval invalidation'
        details.append(dict(task=t['task'], rows=len(want), removed=removed,
                            address_taken=any(w0 & 255 == 34 for w0, _ in t['before'])))
    return dict(removed=sum(len(t['removed']) for t in details), tasks=details)


def signed(value):
    value &= MASK
    return str(value) if value < 1 << 63 else '(0 - ' + str((1 << 64) - value) + ')'


def helper_probe(compiler, directory, core):
    helper = re.search(r'^lir_x_deadstores f n:\n.*?(?=^close_task:)', core, re.M | re.S)
    assert helper
    source = '''arena: 0
ir_base: 0
loc_t: 0
loc_n: 0
lir_iv_ok: 0
IR_LHOT_AT: 0
IROP_LEA_LOC: 34
IROP_LD_LOC: 27
IROP_ST_LOC: 26
''' + helper.group() + '''main:
    arena: _sov_alloc(131072)
    loc_t: arena + 8192
    ir_base: arena + 24576
'''
    # Encode raw row fields explicitly: PARAM destinations and local slots
    # must never be interpreted as SSA operands by the elimination pass.
    def row(op, d=0, a=0, b=0):
        return (op | ((d & 65535) << 48) | (7 << 24),
                (d >> 16) | (a << 8) | (b << 32))
    cases = []
    for secret in (0, 2, 8, 10):
        for read in (False, True):
            for address in (False, True):
                rows = [row(30, 2, 1), row(26, 1, 19), row(26, 2, 20)]
                if read: rows += [row(27, 21, 1)]
                if address: rows += [row(34, 22, 1)]
                rows += [row(26, 1, 23), row(28, 0, 21)]
                cases.append((2, [secret, 0], rows))
    for count in (0, 1, 4096, 4097):
        rows = [row(26, 0, 31), row(26, 1, 32), row(26, 4096, 33),
                row(26, 4097, 34), row(26, 65537, 35), row(30, 1, 1), row(1, 0, 3)]
        cases.append((count, [0] * count, rows))
    expected = []
    for count, flags, rows in cases:
        first = 2  # sentinel prefix must survive compaction.
        sentinel = [(1234567, 9876543), (7654321, 3456789)]
        source += f'    loc_n: {count}\n    lir_iv_ok: 1\n'
        for i, flag in enumerate(flags):
            if i < 2 or flag: source += f'    poke_byte(loc_t,{i},{flag})\n'
        for i, (w0, w1) in enumerate(sentinel + rows):
            source += f'    poke_i64(ir_base,{i * 16},{signed(w0)})\n    poke_i64(ir_base,{i * 16 + 8},{signed(w1)})\n'
        source += f'    result: lir_x_deadstores({first},{len(rows) + first})\n    print result\n    print lir_iv_ok\n'
        want, removed = reference(rows, flags, first, count)
        expected += [len(want) + first, int(not removed)]
        for i in range(len(want) + first):
            source += f'    print peek_i64(ir_base,{i * 16})\n    print peek_i64(ir_base,{i * 16 + 8})\n'
        expected += [v if v < 1 << 63 else v - (1 << 64) for pair in sentinel + want for v in pair]
    src = directory / 'helper.sov'; src.write_text(source); out = directory / 'helper'
    p = run([compiler, src, '-o', out, '--unsafe'])
    assert p.returncode == 0, ('helper compile', p.returncode, p.stderr[-400:])
    p = run([out])
    assert p.returncode == 0, ('helper run', p.returncode)
    assert list(map(int, p.stdout.split())) == expected, 'helper row classification/compaction'
    return dict(cases=len(cases), passed=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--source', default='tools/fast/native_core.sov')
    ap.add_argument('--output')
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = ROOT / args.compiler; core = (ROOT / args.source).read_text(); results = []
    assert core.count(CALL) == 1
    with tempfile.TemporaryDirectory(prefix='sov-dead-stores-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        compilers = {'normal': cc}
        for lane, source in [('trace', eager_features(core).replace(CALL, BEFORE + CALL + AFTER)),
                             ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)),
                             ('off', core.replace(CALL, '  ir_n: ir_body_n\n'))]:
            src = t / (lane + '.sov'); src.write_text(source); out = t / lane
            p = run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, 'compiler build', p.returncode, p.stderr[-400:])
            compilers[lane] = out

        def case(name, source, expected=b'', argv=(), trap=False, minimum=0):
            src = t / (name + '.sov'); src.write_text(unsafe_tasks(source)); images = {}; proof = None
            for lane, compiler in compilers.items():
                out = t / (name + '.' + lane)
                p = run([compiler, src, '-o', out])
                assert p.returncode == 0, (name, lane, 'compile', p.returncode, p.stderr[-400:])
                images[lane] = out.read_bytes()
                if lane == 'trace': proof = reference_trace(p.stdout)
                if lane not in ('normal', 'off'): continue
                p = run([out, *argv])
                if trap:
                    assert p.returncode in (-signal.SIGILL, -signal.SIGFPE), (name, lane, p.returncode, p.stdout)
                else:
                    assert p.returncode == 0 and p.stdout == expected, (name, lane, p.returncode, p.stdout[:300], expected[:300])
            assert images['normal'] == images['trace'] == images['SSA'], (name, 'image mismatch')
            assert proof['removed'] >= minimum, (name, 'no dead stores removed', proof)
            results.append(dict(name=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                                image_sha256=hashlib.sha256(images['normal']).hexdigest(),
                                disabled_image_sha256=hashlib.sha256(images['off']).hexdigest(), proof=proof, passed=True))
            print('ok', name, proof['removed'], 'reference-checked dead stores', flush=True)

        case('unread-stores', 'main argc argv:\n    x: argc + 3\n    x: argc + 7\n    print 42\n', b'42\n', minimum=1)
        case('snapshot', 'main argc argv:\n    x: argc\n    old: x\n    x: x + 8\n    print old\n    print x\n', b'1\n9\n', minimum=1)
        branch = 'main argc argv:\n    x: argc\n    if argc is 1\n        x: 71\n    if not\n        x: 83\n    print x\n    unused: argc + 9\n'
        case('join-true', branch, b'71\n', minimum=1)
        case('join-false', branch, b'83\n', argv=('extra',), minimum=1)
        loop = 'main argc argv:\n    i: 0\n    s: argc\n    as long as i < 9\n        old: s\n        s: s + i\n        print old\n        i: i + 1\n    print s\n'
        case('loop-snapshots', loop, b'1\n1\n2\n4\n7\n11\n16\n22\n29\n37\n')
        case('zero-loop', loop.replace('i < 9', 'i < 0'), b'1\n')
        case('raw-param', 'f x y:\n    unused: x + 9\n    print x\n    print y\nmain argc argv:\n    f(argc,17)\n', b'1\n17\n', minimum=1)
        case('alias-store', 'main argc argv:\n    x: argc\n    p: addr_of x\n    x: x + 7\n    print peek_i64(p,0)\n    poke_i64(p,0,19)\n    print x\n', b'8\n19\n')
        case('call-alias', 'sink p:\n    print peek_i64(p,0)\n    poke_i64(p,0,99)\n    return 0\nmain argc argv:\n    x: argc\n    p: addr_of x\n    x: x + 5\n    sink(p)\n    print x\n', b'6\n99\n')
        case('dead-call-result', 'side x:\n    print x\n    return x + 1\nmain argc argv:\n    unused: side(argc)\n    print 42\n', b'1\n42\n', minimum=1)
        for op in ('+', '-', '*'):
            expression = {'+': 'x + 9223372036854775807', '-': '(0 - 9223372036854775807) - x - 1', '*': 'x * 9223372036854775807'}[op]
            source = 'f x:\n    unused: ' + expression + '\n    print 42\nmain argc argv:\n    f(argc + 1)\n'
            case('checked-trap-' + str(ord(op)), source, trap=True, minimum=1)
        bounds = 'main argc argv:\n    p: _sov_slice_new(8)\n    bounds_poke(p,0,1,37)\n    unused: bounds_i64(p,argc,1)\n    print 42\n'
        case('dead-bounds-still-traps', bounds, trap=True, minimum=1)
        case('floating', 'use f64\nmain argc argv:\n    unused: f64_from_i64(argc + 8)\n    x: f64_from_i64(argc + 3)\n    print f64_to_i64(f64_sqrt(x))\n', b'2\n', minimum=1)
        case('goose-blur', (ROOT / 'tests/goose/blur.sov').read_text(), b'8140433\n', minimum=1)
        probe = helper_probe(cc, t, core)
        mutants = []
        for name, old, new in [
            ('lost-read-mark', 'poke_byte(arena + IR_LHOT_AT,lds_s,1)', 'poke_byte(arena + IR_LHOT_AT,lds_s,0)'),
            ('lost-alias-bailout', 'if band(lds_w0,255) is IROP_LEA_LOC', 'if 0 is 1'),
            ('lost-secret-guard', 'if band(peek_byte(loc_t,lds_s),8) is 0', 'if 1 is 1')]:
            assert core.count(old) == 1
            try: helper_probe(cc, t, core.replace(old, new))
            except AssertionError as exc:
                assert 'helper row classification' in str(exc), (name, str(exc))
                mutants.append(dict(name=name, rejected=True, reason=str(exc)))
            else: raise AssertionError(('mutant survived', name))
            print('rejected', name, flush=True)
    result = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(), cases=results,
                  helper_probe=probe, mutants=mutants, passed=True)
    if args.output: (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print(f'{len(results)}/{len(results)} unread-store fixtures; exact stable compaction and checked traps')


if __name__ == '__main__': main()
