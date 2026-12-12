#!/usr/bin/env python3
"""Independent local/parameter-home oracle for retained and native passes."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import struct
import subprocess
import tempfile
from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
SIZE, OUTPUT, ROWS, FLAGS, SCRATCH = 196608, 131072, 40000, 65536, 131072
LHOM, VLOC, ROCC, OBSERVED = 0, 16384, 32768, 39000
MASK = (1 << 64) - 1


def fixture():
    rng = random.Random(0x50524F4D)
    payload, expected = bytearray(), bytearray()
    for case in range(192):
        locals = (0, 1, 7, 31, 4096, 4097)[case % 6]
        state = bytearray(SIZE)
        homes, values, owners = [0] * 4096, [0] * 1024, [0] * 14
        for slot in range(min(locals, 4096)):
            homes[slot] = rng.choice((0, 0, 0, 0, 9, 11))
            struct.pack_into('<I', state, slot * 4, homes[slot])
            state[FLAGS + slot] = rng.choice((0, 0, 0, 2, 8, 10))
        for value in range(1024):
            values[value] = rng.randrange(15)
            struct.pack_into('<I', state, VLOC + value * 4, values[value])
        for reg in range(14):
            owners[reg] = rng.randrange(64)
            struct.pack_into('<Q', state, ROCC + reg * 8, owners[reg])
        mask = rng.randrange(32)
        focus = list(range(min(locals, 8)))
        if locals >= 4096:
            focus += [4094, 4095, 4096]
        rows = [(30, slot + 1, 0) for slot in focus]
        for index in range(128):
            slot = rng.choice(focus + [-1, locals, locals + 1])
            op = rng.choice((27, 27, 27, 26, 36))
            rows.append((op, index + 1 if op != 26 else slot + 1, slot + 1))
        # Retain a lane with many immutable reads and one with address escape.
        for slot in focus:
            rows.extend([(27, 700 + slot % 200, slot + 1)] * 3)
        if case % 13 == 0:
            rows.append((34, 1000, 1))
        for index, (op, dest, use) in enumerate(rows):
            struct.pack_into('<QQ', state, ROWS + index * 16,
                             op | ((dest & 65535) << 48),
                             ((dest >> 16) & 255) | ((use & 16777215) << 8))
        payload += struct.pack('<3Q', locals, len(rows), mask) + state
        selected = []
        if not any(op == 34 for op, _, _ in rows):
            for op, dest, _ in rows:
                slot = dest - 1
                if (op != 30 or not 0 <= slot < min(locals, 4096)
                        or state[FLAGS + slot] & 10 or homes[slot]):
                    continue
                reads = sum(op == 27 and use == slot + 1 for op, _, use in rows)
                mutable = any(op == 26 and dest == slot + 1 for op, dest, _ in rows)
                if mutable or reads < 2:
                    continue
                home = 5 + len(selected)
                homes[slot], owners[home - 1] = home, MASK
                mask |= 1 << (home - 5)
                selected.append((slot, home))
                for op, dest, use in rows:
                    if op == 27 and use == slot + 1 and 0 < dest <= 1023:
                        values[dest] = home
                if len(selected) == 3:
                    break
        for slot, home in enumerate(homes):
            struct.pack_into('<I', state, slot * 4, home)
        for value, home in enumerate(values):
            struct.pack_into('<I', state, VLOC + value * 4, home)
        for reg, owner in enumerate(owners):
            struct.pack_into('<Q', state, ROCC + reg * 8, owner)
        struct.pack_into('<QQ', state, OBSERVED, len(selected), mask)
        expected += state[:OUTPUT]
    return payload, expected


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    source = support(core) + f'''arena: 0
ir_base: 0
loc_t: 0
loc_n: 0
lcr_mask: 0
IR_LHOM_AT: {LHOM}
IR_VLOC_AT: {VLOC}
IR_ROCC_AT: {ROCC}
IPS_TMP: {SCRATCH}
IR_VMAX: 1023
IROP_LEA_LOC: 34
IROP_ST_LOC: 26
IROP_LD_LOC: 27
IROP_PARAM: 30
'''
    source += function(core, 'lir_x_lhom') + function(core, 'lir_x_pprom')
    source += f'''read_exact p n:
  at: 0
  as long as at < n
    got: syscall(0,0,p + at,n - at,0,0,0)
    if got <= 0
      return 1
    at: at + got
  return 0
main:
  dummy: oracle_init()
  arena: _sov_alloc({SIZE})
  header: _sov_alloc(24)
  ir_base: arena + {ROWS}
  loc_t: arena + {FLAGS}
  as long as read_exact(header,24) is 0
    loc_n: peek_i64(header,0)
    n: peek_i64(header,8)
    lcr_mask: peek_i64(header,16)
    if read_exact(arena,{SIZE}) is not 0
      return 2
    result: lir_x_pprom(0,n)
    poke_i64(arena,{OBSERVED},result)
    poke_i64(arena,{OBSERVED + 8},lcr_mask)
    if syscall(1,1,arena,{OUTPUT},0,0,0) is not {OUTPUT}
      return 3
  return 0
'''
    payload, expected = fixture()
    kernel, relocs = compile_kernels()['auto_lir_x_pprom']
    signature = longest_signature(kernel, relocs)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix='sov-param-homes-') as td:
        t = Path(td)
        for lane in ('source', 'native'):
            src, image = t / (lane + '.sov'), t / lane
            src.write_text(source if lane == 'native' else source.replace('compile_src', 'probe_compile'))
            run([a.compiler.resolve(), src, '-o', image, '--unsafe', '--allow-fs'])
            assert (signature in image.read_bytes()) == (lane == 'native'), (lane, 'native selection')
            actual = run([image], payload).stdout
            assert actual == expected, (lane, next(((i // OUTPUT, i % OUTPUT, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ('length', len(actual), len(expected))))
            lanes[lane] = dict(bytes=len(actual), sha256=hashlib.sha256(actual).hexdigest())
    receipt = dict(passed=True, cases=192, lanes=lanes,
                   controls='immutable/mutable/secret/address-taken/occupied homes; slots 4095/4096; three-home limit; exact owner/value/local state',
                   compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                   source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(receipt, indent=2) + '\n')
    print('192 independent parameter-home cases passed in retained and native lanes')


if __name__ == '__main__':
    main()
