#!/usr/bin/env python3
"""Serial IR constant div/mod differential and emission regression gate.

Dynamic memory dividends defeat call-site constant evaluation. A private
diagnostic compiler proves each immediate operator lowers and emits the same
image as the tested compiler. No public mode or persisted cache is added.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import signal
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
LIMIT = (1 << 63) - 1


def run(command):
    return subprocess.run([str(x) for x in command], cwd=ROOT,
                          capture_output=True, timeout=4)


def quotient(x, d):
    q = abs(x) // abs(d)
    return -q if (x < 0) != (d < 0) else q


def literal(x):
    return str(x) if x >= 0 else '(0 - ' + str(-x) + ')'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    compiler = ROOT / a.compiler
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    divisors = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17,
                19, 21, 23, 27, 31, 33, 37, 41, 63, 65, 67, 97, 127,
                251, 256, 1000, 4095, 4096, 65535, 65536, 8388608,
                16777213, 16777214, 16777215, 2147483647, 4294967295,
                -1, -3, -8, -251]
    rng = random.Random(0xC3B2B2)
    values = {-(1 << 63), -LIMIT, -1000000000, -1, 0, 1, LIMIT}
    for d in divisors:
        for k in [1, 2, 3, 17, LIMIT // abs(d)]:
            for off in [-1, 0, 1]:
                n = abs(d) * k + off
                if 0 <= n <= LIMIT:
                    values.update([n, -n])
    values.update(rng.randrange(-(1 << 63), 1 << 63) for _ in range(256))
    values = sorted(values)
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-ir-div-', dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td)
        core = (ROOT / 'tools/fast/native_core.sov').read_text()
        anchor = '  if op is 19 or op is 20\n    dummy: lir_x_getr(0,u0)'
        assert core.count(anchor) == 1, 'missing unique constant-div lowering'
        # Test-only output before emission; these writes do not change image bytes.
        core = core.replace(anchor, '  if op is 19 or op is 20\n    print 914\n    print op\n    print v\n    dummy: lir_x_getr(0,u0)', 1)
        # The direct power-of-two remainder case runs before lir_x_dimm.
        # Record actual completion of that path with the same operator marker.
        power = '                          dummy: srem_pow2(pow2_k(lxe_divisor))'
        mask = '                          lxe_dr: lir_x_dimm(13,lxe_d,lxe_u0,lxe_divisor - 1)'
        assert core.count(power) == core.count(mask) == 1
        for site in (power, mask):
            indent = ' ' * 26
            if site == mask:
                extra = '\n' + indent + 'if lxe_dr is 1'
                indent += '  '
            else:
                extra = ''
            core = core.replace(site, site + extra + ''.join('\n' + indent + 'print ' + v
                                for v in ('914', 'lxe_op', 'lxe_divisor')), 1)
        diag_src = tmp / 'diag.sov'; diag_src.write_text(core)
        diag = tmp / 'diag'
        built = run([compiler, diag_src, '-o', diag, '--unsafe', '--allow-fs'])
        assert built.returncode == 0, ('diagnostic build', built.returncode, built.stderr)

        def check(name, source, expected=b'', *, flags=(), trap=False, markers=(), machine=False):
            src = tmp / (name + '.sov'); src.write_text(unsafe_tasks(source))
            out = tmp / name
            p = run([compiler, src, '-o', out, *flags])
            assert p.returncode == 0, (name, 'compile', p.returncode, p.stdout, p.stderr)
            if machine:
                data = out.read_bytes()
                assert bytes.fromhex('49 f7 eb') in data, (name, 'missing signed multiply-high')
                assert bytes.fromhex('48 f7 f9') not in data, (name, 'constant division retained idiv rcx')
            if markers:
                other = tmp / (name + '.diag')
                p = run([diag, src, '-o', other, *flags])
                assert p.returncode == 0, (name, 'diagnostic', p.returncode, p.stderr)
                nums = [int(x) for x in p.stdout.split()]
                got = {(nums[i+1], nums[i+2]) for i in range(len(nums)-2) if nums[i] == 914}
                assert set(markers) <= got, (name, 'immediate path absent', set(markers) - got)
                assert other.read_bytes() == out.read_bytes(), (name, 'diagnostics changed image')
            p = run([out])
            if trap:
                assert p.returncode in [-signal.SIGILL, -signal.SIGFPE] and not p.stdout and not p.stderr, (name, 'missing trap', p.returncode, p.stdout)
            else:
                assert p.returncode == 0 and p.stdout == expected and not p.stderr, (name, p.returncode, p.stdout[:300], expected[:300], p.stderr)
            rows.append({'name': name, 'source_sha256': hashlib.sha256(source.encode()).hexdigest(),
                         'image_sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'pass': True})
            print('ok', name)

        defs = []
        for i, d in enumerate(divisors):
            for op, sym in [('q', '/'), ('r', '%')]:
                defs += [f'{op}{i} p:', '    x: peek_i64(p, 0)', f'    return x {sym} {literal(d)}']
        init = ['main:', f'    p: _sov_alloc({8 * len(values)})']
        # INT64_MIN is loaded as its raw bits to avoid a literal-conversion test.
        for i, x in enumerate(values):
            lit = 'bshl(1, 63)' if x == -(1 << 63) else literal(x)
            init.append(f'    poke_i64(p, {i * 8}, {lit})')
        expected = []
        body = defs + init
        for i, d in enumerate(divisors):
            # Only -1 over INT64_MIN traps; cover that in its own fixture below.
            start = 1 if d == -1 else 0
            body += [f'    j: {start}', f'    as long as j < {len(values)}',
                     '        ptr: p + j * 8', f'        print q{i}(ptr)', f'        print r{i}(ptr)', '        j: j + 1']
            for x in values[start:]:
                q = quotient(x, d)
                expected += [str(q), str(x - q * d)]
        body += ['    _sov_free(p)']
        source = '\n'.join(body) + '\n'
        want = ('\n'.join(expected) + '\n').encode()
        markers = [(op, d) for d in divisors if 1 < d < 16777214 for op in (19, 20)]
        check('signed-magic-checked', source, want, markers=markers)
        check('signed-magic-wrapping', source, want, flags=('--unsafe',), markers=markers)
        # Keep several independently loaded values live over each new emitter.
        pressure = ['pressure p:', '    x: peek_i64(p, 0)']
        pressure += [f'    v{i}: peek_i64(p, {8 * i})' for i in range(1, 9)]
        pressure += ['    q: x / 7', '    r: x % 14', '    print q', '    print r']
        pressure += [f'    print v{i}' for i in range(1, 9)]
        pressure += ['    return 0', 'main:', '    p: _sov_alloc(72)', '    poke_i64(p, 0, 0 - 123456789)']
        pressure += [f'    poke_i64(p, {8 * i}, {i * 111111})' for i in range(1, 9)]
        pressure += ['    pressure(p)', '    _sov_free(p)']
        x = -123456789
        want = [quotient(x, 7), x - quotient(x, 14) * 14] + [i * 111111 for i in range(1, 9)]
        check('allocated-values-live', '\n'.join(pressure) + '\n',
              ''.join(str(x) + '\n' for x in want).encode(), markers=((19, 7), (20, 14)))
        check('multiply-high-no-idiv', 'main argc argv:\n    q: argc / 7\n    r: argc % 14\n    return q + r - 1\n',
              markers=((19, 7), (20, 14)), machine=True)
        for sym, op in [('/', 19), ('%', 20)]:
            for dead in [False, True]:
                expression = '    unused: argc ' + sym + ' 0\n'
                tail = '    print 42\n' if dead else '    print unused\n'
                check(f'zero-{op}-dead{int(dead)}', 'main argc argv:\n' + expression + tail,
                      trap=True, markers=((op, 0),))
            trap_source = 'f p:\n    x: peek_i64(p, 0)\n    return x ' + sym + ' (0 - 1)\nmain:\n    p: _sov_alloc(8)\n    poke_i64(p, 0, bshl(1, 63))\n    print f(p)\n'
            check(f'minimum-overflow-{op}', trap_source, trap=True)
        # A zero-trip loop must not acquire a hoisted divide-by-zero trap.
        check('zero-trip-trap-order', 'main argc argv:\n    i: 0\n    as long as i < argc - 1\n        print i / 0\n        i: i + 1\n    print 42\n', b'42\n')
    result = {'compiler_sha256': hashlib.sha256(compiler.read_bytes()).hexdigest(),
              'dynamic_dividends': len(values), 'divisors': divisors,
              'exact_results_per_lane': len(expected), 'rows': rows, 'pass': True}
    if a.output:
        (ROOT / a.output).write_text(json.dumps(result, indent=2) + '\n')
    print(f'{len(rows)}/{len(rows)} IR div/mod cases; {len(expected)} exact results per checked/wrapping lane')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
