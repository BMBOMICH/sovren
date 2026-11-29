#!/usr/bin/env python3
"""Independent bounded decimal parser oracle, including wrap and guarded EOF."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import support, run
from compiler_passes import signature
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1


def answers(text):
    i, value = 0, 0
    while i < len(text) and 48 <= text[i] <= 57:
        value = (value * 10 + text[i] - 48) & MASK
        i += 1
    integer_end = i
    floating = False
    if i < len(text) and text[i] == 46:
        floating = True
        i += 1
        while i < len(text) and 48 <= text[i] <= 57:
            i += 1
    if i < len(text) and text[i] in (101, 69):
        floating = True
        j = i + 1
        if j < len(text) and text[j] in (43, 45):
            j += 1
        start = j
        while j < len(text) and 48 <= text[j] <= 57:
            j += 1
        if j > start:
            i = j
    signed = value - (1 << 64) if value >> 63 else value
    # A numeric mantissa starts with a digit; names and .qualified names
    # are handled by the identifier recognizer, including exponent-like names.
    return [signed, integer_end, i if floating and integer_end else 0, signed, 4096 - len(text) + integer_end]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = a.compiler
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    cases = {b'', b'0', b'1', b'18446744073709551615', b'18446744073709551616',
             b'9223372036854775807', b'9223372036854775808', b'9' * 1024}
    for base in (b'', b'0', b'123', b'0001', b'9' * 30):
        for tail in (b'', b'.', b'.0', b'.123e-45', b'e', b'e+', b'e-', b'e1',
                     b'e+123', b'E-123x', b'.e', b'.e+2', b'xyz', b' ', b'-'):
            cases.add(base + tail)
    for value in range(256):
        for at in range(8):
            text = bytearray(b'12345678')
            text[at] = value
            cases.add(bytes(text))
    rng = random.Random(0xdec1a1)
    for _ in range(256):
        cases.add(bytes(rng.choice(b'0123456789.eE+-a! ') for _ in range(rng.randrange(65))))
    cases = sorted(cases)
    payload = b''.join(struct.pack('<I', len(case)) + case for case in cases)
    expected = [value for case in cases for value in answers(case)]
    source = support(core) + 'ep: 0\n'
    source += ''.join(function(core, name) for name in ('num_at', 'num_len', 'fnum_len', 'num_scan'))
    source += """probe text n:
  q: 4096 - n
  i: 0
  as long as i < n
    poke_byte(src,q + i,peek_byte(text,i))
    i: i + 1
  print num_at(q,4096)
  print num_len(q,4096)
  print fnum_len(q,4096)
  ep: 0 - 1
  print num_scan(q,4096)
  print ep
  return 0
main:
  dummy: oracle_init()
  src: syscall(9,0,8192,3,34,0 - 1,0)
  if src < 0
    return 2
  if syscall(10,src + 4096,4096,0,0,0,0) is not 0
    return 3
"""
    source += f'  input: _sov_alloc({len(payload)})\n  got: 0\n'
    source += f'  as long as got < {len(payload)}\n'
    source += f'    part: syscall(0,0,input + got,{len(payload)} - got,0,0,0)\n'
    source += '    if part <= 0\n      return 4\n    got: got + part\n  offset: 0\n'
    source += f'  as long as offset < {len(payload)}\n'
    source += '    n: peek_i32(input,offset)\n    offset: offset + 4\n'
    source += '    dummy: probe(input + offset,n)\n    offset: offset + n\n  return 0\n'
    lanes = {}
    with tempfile.TemporaryDirectory(prefix='sov-compiler-numbers-') as td:
        tmp = Path(td)
        src, out = tmp / 'probe.sov', tmp / 'probe'
        for lane in ('source', 'native'):
            src.write_text(source if lane == 'native' else source.replace('compile_src', 'probe_compile'))
            run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            for name in ('numat', 'numlen', 'fnumlen', 'numscan'):
                assert (signature(core, name) in out.read_bytes()) == (lane == 'native'), (lane, name)
            result = run([out], payload)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ('length', len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, cases=len(cases), lanes=lanes,
                  source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  guard='final decimal byte at 4095; 4096 is PROT_NONE; no sentinel load')
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(len(cases), 'decimal cases match in source and native lanes')


if __name__ == '__main__':
    main()
