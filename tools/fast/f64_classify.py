#!/usr/bin/env python3
"""IEEE bit classifiers against field oracle, retained bodies and no-inline lane."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
FUNCTIONS = ('f64_sign', 'f64_is_zero', 'f64_is_inf', 'f64_is_nan')
OLD = '''F64_INFB: 9218868437227405312
F64_MANL: 4503599627370495
f64_absbits x:
    return band(x, 9223372036854775807)
f64_sign x:
    if x < 0
        return 1
    return 0
f64_is_zero x:
    if band(f64_absbits(x), 9223372036854775807) is 0
        return 1
    return 0
f64_is_inf x:
    if band(f64_absbits(x), 9223372036854775807) is F64_INFB
        return 1
    return 0
f64_is_nan x:
    a: f64_absbits(x)
    if a <= F64_INFB
        return 0
    if band(a, F64_MANL) is 0
        return 0
    return 1
'''
IO = '''classify data out n:
    i: 0
    as long as i < n
        x: peek_i64(data,i * 8)
        poke_i64(out,i * 32,f64_sign(x))
        poke_i64(out,i * 32 + 8,f64_is_zero(x))
        poke_i64(out,i * 32 + 16,f64_is_inf(x))
        poke_i64(out,i * 32 + 24,f64_is_nan(x))
        i: i + 1
    return 0
main:
    n: CASE_COUNT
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
    classify(data,out,n)
    sent: 0
    as long as sent < n * 32
        at: out + sent
        left: n * 32 - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''


def run(command, data=None):
    return subprocess.run(list(map(str, command)), cwd=ROOT, input=data, capture_output=True, timeout=4)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--output'); args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lib = (ROOT / 'library/core/f64.sov').read_text(); core = (ROOT / 'tools/fast/native_core.sov').read_text()
    helpers = ''
    for name in FUNCTIONS:
        match = re.search(r'^' + name + r' x:\n.*?(?=^\w)', lib, re.M | re.S)
        assert match, name
        helpers += match.group()
    values = [(sign << 63) | (exponent << 52) | mantissa for exponent in range(2048)
              for sign in (0, 1) for mantissa in (0, 1, 1 << 51, (1 << 52) - 1)]
    rng = random.Random(0x643C1A55); values += [rng.getrandbits(64) for _ in range(4096)]
    data = struct.pack('<' + str(len(values)) + 'Q', *values); fields = []
    for value in values:
        sign = value >> 63; exponent = (value >> 52) & 2047; mantissa = value & ((1 << 52) - 1)
        fields += [sign, int(exponent == 0 and mantissa == 0), int(exponent == 2047 and mantissa == 0), int(exponent == 2047 and mantissa != 0)]
    expected = struct.pack('<' + str(len(fields)) + 'q', *fields)
    io = IO.replace('CASE_COUNT', str(len(values)))
    cc = ROOT / 'compilers/linux/compiler'; results = []; mutants = []
    with tempfile.TemporaryDirectory(prefix='sov-f64-classify-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        anchor = '  ir_n: ips_run(ir_fn_start,ir_body_n)\n'; assert core.count(anchor) == 1
        src = t / 'no-inline.sov'; src.write_text(core.replace(anchor, '  ir_n: ir_body_n\n')); off = t / 'no-inline'
        p = run([cc, src, '-o', off, '--unsafe', '--allow-fs']); assert p.returncode == 0, ('private compiler', p.returncode, p.stderr[-400:])
        for name, compiler, prefix in [('imported', cc, 'use f64\n'), ('no-inline', off, 'use f64\n'), ('retained-old-bodies', cc, OLD)]:
            src = t / (name + '.sov'); src.write_text(unsafe_tasks(prefix + io)); out = t / name
            p = run([compiler, src, '-o', out]); assert p.returncode == 0, (name, 'build', p.returncode, p.stderr[-400:])
            p = run([out], data)
            assert p.returncode == 0 and p.stdout == expected, (name, 'classifier mismatch', p.returncode, p.stderr[-200:])
            results.append(dict(lane=name, patterns=len(values), predicates=len(fields), image_sha256=hashlib.sha256(out.read_bytes()).hexdigest(), passed=True))
            print('ok', name, len(values), 'runtime-loaded patterns', flush=True)
        for name, old, new in [
            ('nan-lost-sign-mask', 'return band(x, 9223372036854775807) > 9218868437227405312', 'return x > 9218868437227405312'),
            ('nan-includes-infinity', '> 9218868437227405312', '>= 9218868437227405312'),
            ('zero-lost-sign-mask', 'return band(x, 9223372036854775807) is 0', 'return x is 0'),
            ('sign-includes-zero', 'return x < 0', 'return x <= 0')]:
            assert helpers.count(old) == 1, name
            src = t / (name + '.sov'); src.write_text(unsafe_tasks(helpers.replace(old, new) + io)); out = t / name
            p = run([cc, src, '-o', out]); assert p.returncode == 0, (name, 'mutant build', p.returncode, p.stderr[-300:])
            p = run([out], data); assert p.returncode == 0 and p.stdout != expected, ('mutant survived', name)
            mutants.append(dict(name=name, rejected=True)); print('rejected', name, flush=True)
    result = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(), library_sha256=hashlib.sha256(lib.encode()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(), output_sha256=hashlib.sha256(expected).hexdigest(), output_bytes=len(expected),
                  patterns=len(values), reference='independent sign/exponent/mantissa fields; every exponent, both signs, four mantissa boundaries and seeded random payloads',
                  retained_reference_sha256=hashlib.sha256(OLD.encode()).hexdigest(), lanes=results, mutants=mutants, passed=True)
    if args.output: (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print('3/3 classifier lanes;', len(values), 'patterns;', len(fields), 'predicates per lane')


if __name__ == '__main__': main()
