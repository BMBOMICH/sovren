#!/usr/bin/env python3
"""Pure float summaries: IEEE outputs, exact cloned rows, effects and traps."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import resource
import signal
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
FLOAT_CLONE = '''      out: ips_put(arena + IPS_TMP,out,ipse_c0,ipse_c1)
      poke_i64(arena + IR_KNOWN_AT,ipse_v * 8,0 - 1)
'''
TRACE = '''      print 971
      print ipse_w0
      print ipse_w1
      print ipse_c0
      print ipse_c1
      print ipse_x
      print ipse_y
      print block
      print ipse_v
      print ipse_fr
'''
MASK = (1 << 64) - 1


def run(command, data=None):
    return subprocess.run(list(map(str, command)), cwd=ROOT, input=data, capture_output=True, timeout=4)


def check_trace(output):
    tokens = list(map(int, output.split())); ops = set(); count = 0
    assert len(tokens) % 10 == 0
    for i in range(0, len(tokens), 10):
        tag, old0, old1, new0, new1, x, y, block, v, reads = tokens[i:i+10]
        old0 &= MASK; old1 &= MASK; new0 &= MASK; new1 &= MASK
        assert tag == 971
        op = old0 & 255
        assert op in (48, 49, 50, 51, 53, 54, 55, 56, 57)
        assert reads == (1 if op in (53, 54, 55) else 3)
        assert new0 & 0xffffff == old0 & 0xffffff, 'opcode/type/flags changed'
        assert (new0 >> 24) & 0xffffff == block
        assert (new0 >> 48) | ((new1 & 255) << 16) == v
        assert (new1 >> 8) & 0xffffff == x and x > 0
        assert (new1 >> 32) & 0xffffff == y
        if reads == 3: assert y > 0
        else: assert y == ((old1 >> 32) & 0xffffff), 'unary metadata changed'
        assert new1 >> 56 == old1 >> 56, 'spare byte changed'
        ops.add(op); count += 1
    return count, ops


WRAPPERS = '''use f64
addwrap x y:
    return f64_add(x,y)
subwrap x y:
    return f64_sub(x,y)
mulwrap x y:
    return f64_mul(x,y)
divwrap x y:
    return f64_div(x,y)
sqrtwrap x:
    return f64_sqrt(x)
intwrap x:
    return f64_to_i64(x)
floatwrap x:
    return f64_from_i64(x)
ltwrap x y:
    return f64_lt(x,y)
eqwrap x y:
    return f64_eq(x,y)
mixwrap x y:
    return f64_add(f64_mul(x,y),f64_from_i64(1))
literalwrap x:
    return bits_of_float(bits_to_f64(x) + 1.5)
constantwrap x:
    return bits_of_float(2.5)
'''


def fixtures():
    spec = importlib.util.spec_from_file_location('f64_reference', ROOT / 'tools/fast/f64.py')
    f64 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f64)
    rng = random.Random(0xF10A71)
    pairs = list(__import__('itertools').product(f64.VALUES, repeat=2))
    pairs += [(rng.getrandbits(64), rng.getrandbits(64)) for _ in range(1024)]
    payload = struct.pack('<' + str(2 * len(pairs)) + 'Q', *(v for pair in pairs for v in pair))
    source = WRAPPERS + '''matrix data out n:
    i: 0
    as long as i < n
        x: peek_i64(data,i * 16)
        y: peek_i64(data,i * 16 + 8)
        off: i * 96
'''
    calls = ['addwrap(x,y)', 'subwrap(x,y)', 'mulwrap(x,y)', 'divwrap(x,y)',
             'sqrtwrap(x)', 'intwrap(x)', 'floatwrap(x)', 'ltwrap(x,y)', 'eqwrap(x,y)',
             'mixwrap(x,y)', 'literalwrap(x)', 'constantwrap(x)']
    for i, call in enumerate(calls): source += f'        poke_i64(out,off + {i*8},{call})\n'
    source += f'''        i: i + 1
    return 0
main:
    n: {len(pairs)}
    data: _sov_alloc(n * 16)
    out: _sov_alloc(n * 96)
    have: 0
    as long as have < n * 16
        at: data + have
        left: n * 16 - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    matrix(data,out,n)
    sent: 0
    as long as sent < n * 96
        at: out + sent
        left: n * 96 - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''
    expected = []
    def ieee(value):
        return ('nan', 0) if math.isnan(value) else ('bits', f64.bits(value))
    for a, b in pairs:
        x, y = f64.from_bits(a), f64.from_bits(b)
        for op in ('add', 'sub', 'mul', 'div'): expected.append(f64.py_op(op, a, b))
        expected.append(ieee(math.sqrt(x) if x >= 0 else math.nan))
        value = 0 if math.isnan(x) else max(-(1 << 63), min((1 << 63) - 1, int(x))) if math.isfinite(x) else ((1 << 63) - 1 if x > 0 else -(1 << 63))
        expected += [('int', value), ieee(float(f64.as_signed(a))), ('int', int(x < y)), ('int', int(x == y))]
        expected += [ieee(x * y + 1.0), ieee(x + 1.5), ieee(2.5)]
    return source, payload, expected, f64


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--source', default='tools/fast/native_core.sov'); ap.add_argument('--output'); args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = ROOT / args.compiler; core = (ROOT / args.source).read_text()
    assert core.count(FLOAT_CLONE) == 1
    assert core.count('    ipse_fr: ips_freads(ipse_op)\n') == 1
    source, inp, expected, f64 = fixtures()
    def verify(output):
        assert len(output) == len(expected) * 8, (len(output), len(expected) * 8)
        for i, ((kind, want), (got,)) in enumerate(zip(expected, struct.iter_unpack('<Q', output))):
            assert (f64.is_nan_bits(got) if kind == 'nan' else got == want & MASK), (i // 12, i % 12, kind, hex(got), hex(want & MASK))
    results = []; all_ops = set(); clones = 0
    with tempfile.TemporaryDirectory(prefix='sov-float-inline-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td); compilers = {'normal': cc}
        for lane, text in [
            ('trace', core.replace(FLOAT_CLONE, FLOAT_CLONE + TRACE, 1)),
            ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)),
            ('disabled', core.replace('ips_run f n:\n', 'ips_run f n:\n  return n\n', 1)),
        ]:
            src = t / (lane + '.sov'); src.write_text(text); out = t / lane
            p = run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, 'compiler build', p.returncode, p.stderr[-400:])
            compilers[lane] = out
        outputs = {}; images = {}
        for lane, compiler in compilers.items():
            src = t / 'matrix.sov'; src.write_text(unsafe_tasks(source)); out = t / ('matrix.' + lane)
            p = run([compiler, src, '-o', out]); assert p.returncode == 0, (lane, 'compile', p.returncode, p.stderr[-400:])
            if lane == 'trace':
                count, ops = check_trace(p.stdout); clones += count; all_ops |= ops
                assert set((48,49,50,51,53,54,55,56,57)) <= ops, ('missing op clones', ops)
            images[lane] = out.read_bytes(); p = run([out], inp)
            assert p.returncode == 0, (lane, 'run', p.returncode, p.stderr[-400:])
            verify(p.stdout); outputs[lane] = p.stdout
            results.append(dict(lane=lane, results=len(expected), output_sha256=hashlib.sha256(p.stdout).hexdigest()))
            print('ok', lane, len(expected), 'IEEE/reference results', flush=True)
        assert images['normal'] == images['trace'] == images['SSA'], 'instrumentation changed code'
        for lane, output in outputs.items():
            # The matrix also checks exact NaN bits against the unchanged emitter.
            assert output == outputs['disabled'], (lane, 'disabled lane mismatch')

        extra = WRAPPERS + '''marks: 0
mark x:
    marks: marks * 10 + x
    return f64_from_i64(x)
globalwrap x:
    marks: marks + 100
    return f64_add(x,f64_from_i64(marks))
memorywrap p:
    poke_i64(p,0,f64_from_i64(9))
    return peek_i64(p,0)
main:
    print floatwrap(5)
    print intwrap(1)
    print addwrap(1,2)
    print mixwrap(mark(3),mark(4))
    print marks
    print globalwrap(f64_from_i64(1))
    print marks
    p: _sov_alloc(8)
    print memorywrap(p)
    print peek_i64(p,0)
    print literalwrap(0)
    print constantwrap(0)
'''
        extra_want = b''.join(f'{x}\n'.encode() for x in [f64.bits(5.),0,3,f64.bits(13.),34,f64.bits(135.),134,f64.bits(9.),f64.bits(9.),f64.bits(1.5),f64.bits(2.5)])
        for lane, compiler in compilers.items():
            src = t / 'effects.sov'; src.write_text(unsafe_tasks(extra)); out = t / ('effects.' + lane)
            p = run([compiler, src, '-o', out]); assert p.returncode == 0, (lane, 'effects compile', p.returncode, p.stderr[-400:])
            if lane == 'trace':
                count, ops = check_trace(p.stdout); clones += count; all_ops |= ops
            p = run([out]); assert p.returncode == 0 and p.stdout == extra_want, (lane, 'effects', p.returncode, p.stdout, extra_want)
        print('ok constant arguments, evaluation order, global/memory effect bailouts', flush=True)

        trap = '''use f64
checked x:
    v: x + 9223372036854775807
    return f64_from_i64(v)
main:
    print checked(1)
'''
        for lane, compiler in compilers.items():
            src = t / 'trap.sov'; src.write_text(unsafe_tasks(trap)); out = t / ('trap.' + lane)
            p = run([compiler, src, '-o', out]); assert p.returncode == 0, (lane, 'trap compile', p.returncode, p.stderr[-400:])
            p = run([out]); assert p.returncode == -signal.SIGILL, (lane, 'checked overflow lost', p.returncode)
        print('ok checked overflow retained', flush=True)
        marker = '    ipse_fr: ips_freads(ipse_op)\n'
        start = core.index(marker); end = core.index('    if ipse_op is IROP_RET\n', start)
        chunk = core[start:end]
        mutants = [
            ('wrong-rhs', core[:start] + chunk.replace('        ipse_y: peek_i64(arena + IPS_MAP,ipse_b * 8)\n', '        ipse_y: ipse_x\n', 1) + core[end:], 'matrix'),
            ('lost-row-type', core[:start] + chunk.replace('band(ipse_w0,16777215)', 'band(ipse_w0,255)', 1) + core[end:], 'trace'),
            ('integer-evaluates-float', core.replace('    if ice_op is IROP_CALL\n', '    if ips_freads(ice_op) > 0\n      ice_value: peek_i64(ice_frame,ice_a * 8)\n    if ice_op is IROP_CALL\n', 1), 'effects'),
        ]
        for name, changed, target in mutants:
            assert changed != core
            src = t / (name + '.sov'); text = changed
            if target == 'trace': text = text.replace(FLOAT_CLONE, FLOAT_CLONE + TRACE, 1)
            src.write_text(text); compiler = t / name
            p = run([cc, src, '-o', compiler, '--unsafe', '--allow-fs']); assert p.returncode == 0, (name, 'mutant build', p.returncode, p.stderr[-400:])
            src = t / 'mutant.sov'; src.write_text(unsafe_tasks(extra if target == 'effects' else source)); out = t / 'mutant'
            p = run([compiler, src, '-o', out]); rejected = p.returncode != 0
            if not rejected:
                if target == 'trace':
                    try: check_trace(p.stdout)
                    except AssertionError: rejected = True
                else:
                    p = run([out], None if target == 'effects' else inp)
                    try:
                        assert p.returncode == 0
                        if target == 'effects': assert p.stdout == extra_want
                        else: verify(p.stdout)
                    except AssertionError: rejected = True
            assert rejected, (name, 'mutant survived')
            print('rejected', name, flush=True)
    data = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(), source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                fixture_sha256=hashlib.sha256(source.encode()).hexdigest(), input_sha256=hashlib.sha256(inp).hexdigest(),
                matrix_lanes=results, clone_rows_checked=clones, float_opcodes_cloned=sorted(all_ops),
                effects=True, checked_traps=True, mutants_rejected=[x[0] for x in mutants])
    if args.output: (ROOT / args.output).write_text(json.dumps(data, indent=2) + '\n')
    print('4/4 float-inline lanes, exact clone metadata, effects/traps; three mutants rejected')


if __name__ == '__main__': main()
