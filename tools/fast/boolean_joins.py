#!/usr/bin/env python3
"""Short-circuit joins must remain before an if/loop condition's test."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import tempfile

ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
GUARD = '''  # Short-circuit predecessors already jump to the current code end.
  # Rewinding the final materialisation would put the new branch before
  # that join and let those predecessors bypass the condition test.
  if ir_n > ir_fn_start
    if band(peek_i64(ir_base + (ir_n - 1) * 16,0),255) is IROP_PHI
      return 0 - 1
'''


def run(command, **kwargs):
    return subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=4, **kwargs)


def fixture():
    expressions = [
        ('x and y', lambda x, y, z: bool(x and y)),
        ('x or y', lambda x, y, z: bool(x or y)),
        ('x and y and z', lambda x, y, z: bool(x and y and z)),
        ('x or y or z', lambda x, y, z: bool(x or y or z)),
        ('x or y and z', lambda x, y, z: bool(x or y and z)),
        ('x and y or z', lambda x, y, z: bool(x and y or z)),
        ('x and (y or z)', lambda x, y, z: bool(x and (y or z))),
        ('(x or y) and z', lambda x, y, z: bool((x or y) and z)),
        ('x >= 0 and x <= 2', lambda x, y, z: 0 <= x <= 2),
        ('x is not 2 and x is not 1 and x is not 30', lambda x, y, z: x not in (2, 1, 30)),
        ('x < y or y >= z and x is not z', lambda x, y, z: x < y or y >= z and x != z),
        ('(x < y and y < z) is 0', lambda x, y, z: not (x < y and y < z)),
    ]
    source = ''
    for i, (expr, _) in enumerate(expressions):
        source += f'''value{i} x y z:
    return {expr}
branch{i} x y z:
    if {expr}
        return 1
    return 0
loop{i} x y z:
    as long as {expr}
        return 1
    return 0
'''
    values = (-3, -1, 0, 1, 2, 30, 51)
    triples = list(itertools.product(values, repeat=3))
    payload = b''.join(v.to_bytes(8, 'little', signed=True) for row in triples for v in row)
    source += f'''main:
    data: _sov_alloc({len(payload)})
    n: 0
    as long as n < {len(payload)}
        r: syscall(0,0,data + n,{len(payload)} - n,0,0,0)
        if r <= 0
            return 9
        n: n + r
    i: 0
    as long as i < {len(triples)}
        off: i * 24
        x: peek_i64(data,off)
        y: peek_i64(data,off + 8)
        z: peek_i64(data,off + 16)
'''
    for i in range(len(expressions)):
        for kind in ('value', 'branch', 'loop'):
            source += f'        print {kind}{i}(x,y,z)\n'
    source += '        i: i + 1\n'
    expected = b''.join(f'{int(fn(*triple))}\n'.encode() for triple in triples for _, fn in expressions for _ in range(3))
    # Raw byte transport is outside the checked expression functions.
    prefix,transport=source.split('main:\n',1)
    source=prefix+'main:\n    unsafe:\n'+''.join('    '+line+'\n' for line in transport.splitlines())
    return source, payload, expected, len(triples) * len(expressions) * 3


def effects_fixture():
    expressions = [
        'touch(x,1) and touch(y,2) and touch(z,3)',
        'touch(x,1) or touch(y,2) or touch(z,3)',
        'touch(x,1) or touch(y,2) and touch(z,3)',
        '(touch(x,1) or touch(y,2)) and touch(z,3)',
        'touch(x,1) and (touch(y,2) or touch(z,3))',
    ]
    source = '''trace: 0
touch x digit:
    trace: trace * 10 + digit
    return x
'''
    for i, expr in enumerate(expressions):
        source += f'''effect{i} x y z:
    if {expr}
        return 1
    return 0
'''
    source += 'main:\n'
    expected = []
    for triple in itertools.product((-2, 0, 7), repeat=3):
        for i, expr in enumerate(expressions):
            marks = []
            def touch(v, d):
                marks.append(d)
                return v
            x, y, z = triple
            got = eval(expr, {'touch': touch, 'x': x, 'y': y, 'z': z})
            expected += [int(bool(got)), int(''.join(map(str, marks)))]
            source += f'    trace: 0\n    print effect{i}({x},{y},{z})\n    print trace\n'
    return source, b''.join(f'{v}\n'.encode() for v in expected)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--source', default='tools/fast/native_core.sov')
    ap.add_argument('--output')
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = ROOT / args.compiler
    core = (ROOT / args.source).read_text()
    assert core.count(GUARD) == 1, 'join guard must be present exactly once'
    cases = []
    src, payload, want, count = fixture()
    cases.append(('truth-tables', src, payload, want, False))
    effects, expected = effects_fixture()
    cases.append(('left-to-right-effects', effects, b'', expected, False))
    cases.append(('loop-join', '''calls: 0
tick x:
    calls: calls + 1
    return x < 3
main:
    i: 0
    as long as i < 10 and tick(i)
        i: i + 1
    print i
    print calls
    i: 0
    as long as i < 5 and i is not 2
        i: i + 1
    print i
    j: 0
    as long as (j < 2 or j is 3) and j < 10
        j: j + 1
    print j
''', b'', b'3\n4\n2\n2\n', False))
    cases.append(('skipped-traps', '''and_div x:
    if x is not 0 and 12 / x > 1
        return 1
    return 0
or_div x:
    if x is 0 or 12 / x > 1
        return 1
    return 0
overflow x:
    if x and x + 9223372036854775807 > 0
        return 1
    return 0
main:
    print and_div(0)
    print and_div(2)
    print or_div(0)
    print or_div(2)
    print overflow(0)
''', b'', b'0\n1\n1\n1\n0\n', False))
    cases.append(('required-trap', '''fail x:
    if x and x + 9223372036854775807 > 0
        return 1
    return 0
main:
    print fail(1)
''', b'', b'', True))
    results = []
    with tempfile.TemporaryDirectory(prefix='sov-bool-joins-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        compilers = {'normal': cc}
        variants = {
            'parser': core.replace('lower_ir_x64:\n', 'lower_ir_x64:\n  return 0\n', 1),
            'SSA': core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1),
            'no-peephole': core.replace('cmp_branch:\n', 'cmp_branch:\n  return 0 - 1\n', 1),
        }
        for lane, text in variants.items():
            src = t / (lane + '.sov'); src.write_text(text); out = t / lane
            p = run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, 'build', p.returncode, p.stderr[-400:])
            compilers[lane] = out
        for name, text, inp, expected, trap in cases:
            images = {}
            for lane, compiler in compilers.items():
                src = t / (name + '.sov'); src.write_text(text); out = t / (name + lane)
                p = run([compiler, src, '-o', out])
                assert p.returncode == 0, (name, lane, 'compile', p.returncode, p.stderr[-400:])
                images[lane] = out.read_bytes()
                p = run([out], input=inp)
                if trap:
                    assert p.returncode == -signal.SIGILL, (name, lane, 'missing checked trap', p.returncode)
                else:
                    assert p.returncode == 0 and p.stdout == expected, (name, lane, p.returncode, p.stdout[:160], expected[:160])
            assert images['normal'] == images['SSA'], (name, 'SSA changed image')
            results.append(dict(name=name, source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                                output_sha256=hashlib.sha256(expected).hexdigest(), trap=trap))
            print('ok', name, '4 lanes', flush=True)
        for name, mutant in [
            ('original-rewind', core.replace(GUARD, '')),
            ('inverted-and-jump', core.replace('    skip2: jz_f()\n', '    skip2: jnz_f()\n', 1)),
        ]:
            src = t / (name + '.sov'); src.write_text(mutant); out = t / name
            p = run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (name, 'mutant build', p.returncode, p.stderr[-400:])
            text, inp, expected = cases[0][1:4]
            src = t / 'mutant-case.sov'; src.write_text(text); binary = t / 'mutant-case'
            p = run([out, src, '-o', binary])
            assert p.returncode == 0, (name, 'mutant fixture compile', p.returncode, p.stderr[-400:])
            p = run([binary], input=inp)
            assert p.returncode != 0 or p.stdout != expected, (name, 'survived')
            print('rejected', name, flush=True)
    data = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                truth_results_per_lane=count, lanes=4, cases=results,
                mutants_rejected=['original-rewind', 'inverted-and-jump'])
    if args.output: (ROOT / args.output).write_text(json.dumps(data, indent=2) + '\n')
    print(f'{len(cases)}/{len(cases)} boolean cases, {count} truth results per lane; two mutants rejected')


if __name__ == '__main__':
    main()
