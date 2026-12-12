#!/usr/bin/env python3
"""Packed keyword IDs and exact boundaries at the last readable source byte."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STATEMENTS = ['if', 'as', 'forever', 'defer', 'leave', 'return', 'stop', 'scoped',
              'secret', 'unsafe', 'match', 'print', 'wipe', 'repeat']
INTRINSICS = ['cfunc', 'clz', 'lzcnt', 'ctz', 'tzcnt', 'bounds_i64', 'bounds_byte', 'bounds_poke', 'bounds_poke_byte', 'peek_byte', 'poke_i64', 'poke_i32', 'poke_byte', 'peek_i64', 'peek_i32', 'peek_ptr', 'popcnt', 'popcount', 'bor', 'bshl', 'band', 'bxor', 'bshr', 'bsar', 'bnot', 'bits_of_float', 'bits_to_f64', 'keep', 'arch_arm64', 'atomic_add', 'atomic_load', 'atomic_store', 'atomic_swap', 'atomic_cas', 'atomic_fence', 'dot_product_i64', 'dot_product_f64', 'dot_product', 'trap', 'wrap_add', 'wrap_sub', 'wrap_mul', 'array_sum_i64', 'array_sum_f64', 'array_sum', 'arena_alloc', 'sw_sha256', 'sqrt', 'sqrt_f64', 'syscall', 'simd_strlen', 'simd_copy', 'simd_find', 'simd_memmem', 'simd_set', 'simd_eq', 'hw_cycles', 'hw_have', 'hw_sha_have', 'hw_crc32', 'hw_sha256', 'hw_ecb_enc', 'hw_ecb_dec', 'hw_aesctr', 'hw_chacha20', 'hw_avx2_have', 'hw_fma_have', 'hw_matmul_f64', 'hw_sin_fma', 'hw_exp_fma', 'hw_fma', 'f64_add', 'f64_sub', 'f64_mul', 'f64_div', 'f64_sqrt', 'f64_cmp', 'f64_lt', 'f64_eq', 'f64_from_i64', 'f64_to_i64', 'f64_to_bits', 'float_of_bits']


def function(source, name):
    pattern = r'^' + re.escape(name) + r'(?: [A-Za-z_0-9 ]+)?:\n.*?(?=^[A-Za-z_]\w*(?: [A-Za-z_0-9 ]+)?:\n|\Z)'
    matches = re.findall(pattern, source, re.M | re.S)
    assert len(matches) == 1, name
    return matches[0]


def run(command):
    p = subprocess.run(['timeout', '-k', '2s', '15s', *map(str, command)],
                       cwd=ROOT, capture_output=True, timeout=18)
    assert p.returncode == 0, (command, p.returncode, p.stderr[-500:])
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = a.compiler.resolve()
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    words = set(STATEMENTS + INTRINSICS)
    cases = sorted({variant for word in words for variant in
                    (word, word + '_x', word + '0', 'x' + word, word[:-1], word + '!', word + ' ')}
                   | {'', 'a', 'abcdefghijklmnopq', 'not_a_builtin'})
    from compiler_rows import support
    from compiler_passes import signature
    source = support(core)
    source += ''.join(function(core, name) for name in ('kw_id', 'intrinsic_id'))
    source += 'probe text n:\n  q: 4095 - n\n  i: 0\n  as long as i < n\n'
    source += '    poke_byte(src,q + i,peek_byte(text,i))\n    i: i + 1\n'
    source += '  poke_byte(src,q + n,0)\n  print kw_id(q,n)\n  print intrinsic_id(q,n)\n  print word_len(q,4096)\n'
    for word in STATEMENTS:
        source += f'  print kw_is(q,"{word}",{len(word)})\n'
    source += '  return 0\nmain:\n  dummy: oracle_init()\n  src: syscall(9,0,8192,3,34,0 - 1,0)\n'
    source += '  if src < 0\n    return 2\n'
    source += '  rc: syscall(10,src + 4096,4096,0,0,0,0)\n  if rc is not 0\n    return 3\n'
    source += '  cls: _sov_alloc(256)\n  dummy: build_classes()\n'
    expected = []
    for word in cases:
        source += f'  dummy: probe("{word}",{len(word)})\n'
        expected += [STATEMENTS.index(word) + 1 if word in STATEMENTS else 0,
                     INTRINSICS.index(word) + 1 if word in INTRINSICS else 0,
                     len(re.match(r'[A-Za-z_0-9]*', word).group())]
        expected += [int(word.startswith(candidate) and
                         (len(word) == len(candidate) or
                          not re.match(r'[A-Za-z_0-9]', word[len(candidate)])))
                     for candidate in STATEMENTS]
    source += ('  byte_value: 0\n  as long as byte_value < 256\n'
               '    byte_pos: 0\n    as long as byte_pos < 8\n'
               '      byte_i: 0\n      as long as byte_i < 8\n'
               '        poke_byte(src,4087 + byte_i,97)\n'
               '        byte_i: byte_i + 1\n'
               '      poke_byte(src,4087 + byte_pos,byte_value)\n'
               '      poke_byte(src,4095,0)\n      print word_len(4087,4096)\n'
               '      byte_pos: byte_pos + 1\n    byte_value: byte_value + 1\n')
    for value in range(256):
        valid = value in b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789.'
        expected += [8 if valid else pos for pos in range(8)]
    source += '  return 0\n'
    with tempfile.TemporaryDirectory(prefix='sov-keyword-ids-') as td:
        tmp = Path(td)
        src, out = tmp / 'probe.sov', tmp / 'probe'
        lanes = {}
        for lane in ('source', 'native'):
            src.write_text(source if lane == 'native' else source.replace('compile_src', 'probe_compile'))
            run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            for kernel in ('stmtid', 'intrinsicid'):
                assert (signature(core, kernel) in out.read_bytes()) == (lane == 'native'), (lane, kernel, 'replacement')
            p = run([out])
            actual = list(map(int, p.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in
                                            enumerate(zip(actual, expected)) if x != y),
                                           ('length', len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(p.stdout).hexdigest())
    report = dict(passed=True, tokens=len(cases), answers=len(expected), lanes=lanes,
                  source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  guard='token plus NUL ends at byte 4095; byte 4096 is PROT_NONE')
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'{len(expected)} exact ID/boundary answers for {len(cases)} guarded tokens')


if __name__ == '__main__':
    main()
