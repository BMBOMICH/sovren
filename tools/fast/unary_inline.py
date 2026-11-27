#!/usr/bin/env python3
"""Unary summary cloning: exact IR rows and differential raw-byte outputs.

All child processes run serially under a 1 GiB address-space limit. Fixture
executables have an external 15-second timeout and no core dumps. Temporary
sources and executables are removed on exit; this gate keeps no build cache.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import signal
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1
UNARY_CLONE = """      ipse_c1: bor(ipse_c1,bshl(bshr(ipse_w1,32),32))
      out: ips_put(arena + IPS_TMP,out,ipse_c0,ipse_c1)
      # Do not attach an integer constant fact to the cloned unary result.
      poke_i64(arena + IR_KNOWN_AT,ipse_v * 8,0 - 1)
"""
TRACE = """      print 973
      print ipse_w0
      print ipse_w1
      print ipse_c0
      print ipse_c1
      print ipse_x
      print block
      print ipse_v
"""

def run(command, payload=None, *, executable=False):
    command = list(map(str, command))
    if executable:
        command = ['timeout', '-k', '2s', '15s', *command]
    return subprocess.run(command, cwd=ROOT, input=payload,
                          capture_output=True, timeout=20)

def check_trace(output):
    values = list(map(int, output.split()))
    assert len(values) % 8 == 0, ('bad trace length', values)
    ops = set()
    for i in range(0, len(values), 8):
        tag, old0, old1, new0, new1, operand, block, result = values[i:i+8]
        old0 &= MASK; old1 &= MASK; new0 &= MASK; new1 &= MASK
        assert tag == 973 and old0 & 255 in (37, 38)
        assert new0 & 0xffffff == old0 & 0xffffff, 'opcode/type/flags changed'
        assert (new0 >> 24) & 0xffffff == block, 'caller block not mapped'
        assert (new0 >> 48) | ((new1 & 255) << 16) == result
        assert (new1 >> 8) & 0xffffff == operand and operand > 0
        assert new1 >> 32 == old1 >> 32, 'unused operand/spare metadata changed'
        ops.add(old0 & 255)
    return len(values) // 8, ops

WRAPPERS = """negate x:
    return -x
complement x:
    return bnot(x)
twice x:
    return -(-x)
combine a b:
    return bxor(-a,bnot(b))
"""

def matrix_fixture():
    rng = random.Random(0x51A6ED)
    samples = [0, 1, 2, 7, (1 << 31) - 1, 1 << 31, (1 << 63) - 1,
               1 << 63, (1 << 63) + 1, MASK - 1, MASK]
    samples += [rng.getrandbits(64) for _ in range(512)]
    payload = b''.join(struct.pack('<Q', x) for x in samples)
    expected = b''.join(struct.pack('<QQQQ', (-x) & MASK, (~x) & MASK,
                                    x, ((-x) ^ (~x)) & MASK) for x in samples)
    source = WRAPPERS + """matrix data out n:
    i: 0
    as long as i < n
        x: peek_i64(data,i * 8)
        off: i * 32
        poke_i64(out,off,negate(x))
        poke_i64(out,off + 8,complement(x))
        poke_i64(out,off + 16,twice(x))
        poke_i64(out,off + 24,combine(x,x))
        i: i + 1
    return 0
main:
""" + f"""    n: {len(samples)}
    data: _sov_alloc(n * 8)
    out: _sov_alloc(n * 32)
    have: 0
    as long as have < n * 8
        at: data + have
        left: n * 8 - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    matrix(data,out,n)
    sent: 0
    as long as sent < n * 32
        at: out + sent
        left: n * 32 - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
"""
    return source, payload, expected, len(samples)

EFFECTS = WRAPPERS + """marks: 0
mark x:
    marks: marks * 10 + x
    print x
    return x
main:
    print combine(mark(3),mark(4))
    print marks
    print negate(mark(5))
    print marks
    print complement(mark(6))
    print marks
"""
EFFECTS_WANT = b'3\n4\n6\n34\n5\n-5\n345\n6\n-7\n3456\n'

# Integer NEG currently wraps in both emitters. This fixture explicitly tests
# checked binary subtraction, retaining its INT64_MIN overflow trap after
# inlining a body that also contains unary rows.
CHECKED_SUBTRACTION = """checked_subtract x:
    value: bnot(bnot(x))
    return 0 - value
main:
    p: _sov_alloc(8)
    poke_i64(p,0,0 - 9223372036854775807 - 1)
    print checked_subtract(peek_i64(p,0))
"""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--source', default='tools/fast/native_core.sov')
    ap.add_argument('--output')
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = (ROOT / args.compiler).resolve()
    core = (ROOT / args.source).read_text()
    assert core.count(UNARY_CLONE) == 1, 'unary clone anchor is not unique'
    assert core.count('ips_run f n:\n') == 1
    matrix, payload, want, count = matrix_fixture()
    rows = []; all_ops = set(); clones = 0
    with tempfile.TemporaryDirectory(prefix='sov-unary-inline-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td); compilers = {'normal': cc}
        variants = [
            ('trace', core.replace(UNARY_CLONE, UNARY_CLONE + TRACE, 1)),
            ('disabled', core.replace('ips_run f n:\n', 'ips_run f n:\n  return n\n', 1)),
        ]
        for lane, source in variants:
            src = t / (lane + '.sov'); src.write_text(source); out = t / lane
            p = run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, 'compiler build', p.returncode, p.stderr[-500:])
            compilers[lane] = out
        for name, source, data, expected, trap in [
            ('matrix', matrix, payload, want, False),
            ('effects', EFFECTS, None, EFFECTS_WANT, False),
            ('checked-subtraction', CHECKED_SUBTRACTION, None, b'', True),
        ]:
            src = t / (name + '.sov'); src.write_text(unsafe_tasks(source))
            images = {}; outputs = {}; codes = {}
            for lane, compiler in compilers.items():
                out = t / (name + '.' + lane)
                p = run([compiler, src, '-o', out])
                assert p.returncode == 0, (name, lane, 'compile', p.returncode, p.stderr[-500:])
                if lane == 'trace':
                    n, ops = check_trace(p.stdout); clones += n; all_ops |= ops
                    assert n > 0, (name, 'unary cloning did not run')
                    if name == 'matrix':
                        assert ops == {37, 38}, ('missing unary clones', ops)
                images[lane] = out.read_bytes()
                p = run([out], data, executable=True)
                if trap:
                    assert p.returncode == -signal.SIGILL, (name, lane, 'checked subtraction trap lost', p.returncode, p.stdout)
                else:
                    assert p.returncode == 0 and p.stdout == expected, (name, lane, p.returncode, p.stdout[:160], p.stderr[-500:])
                outputs[lane] = p.stdout; codes[lane] = p.returncode
            # Tracing is implemented in the compiler itself, so its own image
            # need not match the seed; the generated program's raw output does.
            assert outputs['normal'] == outputs['trace'] == outputs['disabled'], (name, 'disabled-baseline raw-byte mismatch')
            assert codes['normal'] == codes['trace'] == codes['disabled']
            row = dict(name=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                       output_sha256=hashlib.sha256(outputs['normal']).hexdigest(),
                       bytes=len(outputs['normal']), returncode=codes['normal'],
                       output_byte_equal_all_lanes=True)
            if name == 'matrix':
                row.update(samples=count, results=count * 4,
                           semantics='wrapping integer negation and bitwise complement, including INT64_MIN')
            rows.append(row)
            print('ok', name, flush=True)
        result = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                      source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                      unary_clones=clones, cloned_opcodes=sorted(all_ops), cases=rows)
        if args.output:
            (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
