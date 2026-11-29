#!/usr/bin/env python3
"""Independent dense interval-forward oracle on the actually redirected code.

Every descriptor is moved for each query. Arrays end at PROT_NONE, and their
leading sentinels plus untouched suffixes are compared independently. This
checks all byte opcodes, packed operands, definition traits and loop verdicts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import subprocess
import tempfile

from keyword_ids import function
from compact_emitters import instruction_bytes
from intervals import DEFS, direct

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"
SENTINEL = 1431655765


def run(command, data=None):
    result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                            cwd=ROOT, input=data, capture_output=True, timeout=18)
    assert result.returncode == 0, (command, result.returncode, result.stderr[-1200:])
    return result


def fixture(core):
    rng = random.Random(0x1A17A1)
    records, expected = [], []
    for case in range(512):
        vmax = rng.choice((1, 2, 7, 63, 64, 127, 255, 256))
        top = rng.randrange(vmax + 1)
        cfg = rng.randrange(1, 32)
        base = rng.randrange(0, 10000)
        first = rng.randrange(0, 32)
        count = rng.randrange(1, 257)
        av = [rng.randrange(vmax + 32) for _ in range(64)]
        counts = [rng.randrange(min(i,32) + 1) for i in range(64)]
        pv = list(range(64))  # stored previous node +1; node zero terminates
        rows, labels, back = [], [0] * (cfg + 1), 0
        defs, uses = [-1] * (top + 1) + [SENTINEL] * (vmax - top), [-1] * (top + 1) + [SENTINEL] * (vmax - top)
        label_next = 1
        for row in range(first, first + count):
            op = (case + row - first) % 256
            if rng.randrange(3) == 0:
                op = rng.choice((1, 3, 25, 30, 31, 39, 40, 41, 46, 47, 63, 64, 255))
            dest, u0, u1 = [rng.randrange(vmax + 32) for _ in range(3)]
            if op == 1:
                u0 = base + label_next
                label_next += 1
                if label_next > cfg:
                    label_next = 1
            if op in (39, 40):
                u0 = base + rng.randrange(cfg + 3)
            args = []
            if op in (41, 46, 47):
                head = rng.randrange(1,64)
                length = counts[head]
                u1 = ((head << 4) | min(length,15)) + 1
                args = [av[head - i] + 1 for i in range(length)]
            rows.append((op | ((dest & 65535) << 48), ((dest >> 16) & 255) | (u0 << 8) | (u1 << 32)))
            if op == 1 and 1 <= u0 - base <= cfg:
                labels[u0 - base] = row
            if op in (39, 40) and 1 <= u0 - base <= cfg:
                if 0 < labels[u0 - base] < row:
                    back = 1
            if op in DEFS and 0 < dest <= top:
                defs[dest] = row
            for value in direct(op, u0, u1):
                if 0 < value <= top:
                    uses[value] = row
            for value in args:
                if 0 < value <= vmax:
                    uses[value] = max(uses[value], row)
        data = struct.pack("<7Q", first, first + count, top, vmax, cfg, base, count)
        data += struct.pack("<192I", *av, *pv, *counts)
        data += b"".join(struct.pack("<QQQ", *row, 0) for row in rows)
        records.append(data)
        expected += [back, SENTINEL, SENTINEL, SENTINEL] + defs + uses + labels
    source = """src: 0
slen: 4096
cls: 0
source_avx: 0
lmsk: 63
p3_localops: 0
p3_region old bytes need:
  return _sov_alloc(need)
p3_initial need:
  return _sov_alloc(need)
arena: 0
ir_base: 0
IR_ROW_BYTES: 24
IR_VDEF_AT: 0
IR_VLU_AT: 0
IR_LROW_AT: 0
ir_lab_base: 0
cfg_n: 0
IR_VMAX: 0
IR_ARG_AT: 0
IR_ARG_PV: 0
p3_argcounts: 0
IROP_LABEL: 1
IROP_PARAM: 30
IROP_BR: 39
IROP_JMP: 40
IROP_CALL: 41
IROP_MEM_LD: 46
IROP_MEM_ST: 47
core_init:
  return 0
compile_src n:
  return n
"""
    for name in ("build_classes", "is_wordc", "skip_space", "word_len", "kw_is",
                 "lir_x_defs", "lir_x_reads", "p3_argc", "p3_ivforward24"):
        source += function(core, name)
    source += """guarded bytes:
  size: (bytes + 4095) / 4096 * 4096
  mapping: syscall(9,0,size + 8192,0,34,0 - 1,0)
  if syscall(10,mapping + 4096,size,3,0,0,0) is not 0
    syscall(60,5,0,0,0,0,0)
  return mapping + 4096 + size - bytes
main:
  dummy: core_init()
  dummy: compile_src(0)
  source_avx: hw_avx2_have()
  cls: _sov_alloc(256)
  src: _sov_alloc(4096)
  dummy: build_classes()
  dummy: is_wordc(65)
  dummy: skip_space(0,0)
  dummy: word_len(0,0)
  dummy: kw_is(0,"if",2)
"""
    source += f"  size: {sum(map(len, records))}\n  input: _sov_alloc(size)\n"
    source += """  got: 0
  as long as got < size
    part: syscall(0,0,input + got,size - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  at: 0
  as long as at < size
    record: input + at
    first: peek_i64(record,0)
    finish: peek_i64(record,8)
    top: peek_i64(record,16)
    IR_VMAX: peek_i64(record,24)
    cfg_n: peek_i64(record,32)
    ir_lab_base: peek_i64(record,40)
    count: peek_i64(record,48)
    definitions: guarded((IR_VMAX + 1) * 4)
    last: guarded((IR_VMAX + 1) * 4)
    labels: guarded((cfg_n + 1) * 8)
    args: guarded(256)
    previous: guarded(256)
    rows: guarded(count * 24)
    arena: definitions
    IR_VDEF_AT: 0
    IR_VLU_AT: last - arena
    p3_argcounts: _sov_alloc(256)
    IR_LROW_AT: labels - arena
    IR_ARG_AT: args - arena
    IR_ARG_PV: previous - arena
    ir_base: rows - first * 24
    index: 0
    as long as index <= IR_VMAX
      poke_i32(definitions,index * 4,1431655766)
      poke_i32(last,index * 4,1431655766)
      index: index + 1
    poke_i64(definitions,0 - 8,1431655765)
    poke_i64(last,0 - 8,1431655765)
    poke_i64(labels,0 - 8,1431655765)
    index: 0
    as long as index < 64
      poke_i32(args,index * 4,peek_i32(record,56 + index * 4))
      poke_i32(previous,index * 4,peek_i32(record,312 + index * 4))
      poke_i32(p3_argcounts,index * 4,peek_i32(record,568 + index * 4))
      index: index + 1
    index: 0
    as long as index < count * 3
      poke_i64(rows,index * 8,peek_i64(record,824 + index * 8))
      index: index + 1
    print p3_ivforward24(first,finish,top)
    print peek_i64(definitions,0 - 8)
    print peek_i64(last,0 - 8)
    print peek_i64(labels,0 - 8)
    index: 0
    as long as index <= IR_VMAX
      print peek_i32(definitions,index * 4) - 1
      index: index + 1
    index: 0
    as long as index <= IR_VMAX
      print peek_i32(last,index * 4) - 1
      index: index + 1
    index: 0
    as long as index <= cfg_n
      print peek_i64(labels,index * 8)
      index: index + 1
    at: at + 824 + count * 24
  return 0
"""
    return source, b"".join(records), expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compiler", type=Path, default=CC)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    source, data, expected = fixture(core)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-intervals-") as td:
        tmp = Path(td)
        for lane in ("source", "redirected"):
            src, out = tmp / "probe.sov", tmp / "probe"
            src.write_text(source.replace("compile_src", "probe_compile") if lane == "source" else source)
            run([args.compiler.resolve(), src, "-o", out, "--unsafe", "--allow-fs"])
            native_prefix = instruction_bytes(function(core, "emit_compiler_ivforward"))[:23]
            assert (native_prefix in out.read_bytes()) == (lane == "redirected"), (lane, "native replacement not exercised")
            result = run([out], data)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, cases=512, lanes=lanes,
                  compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(),
                  all_byte_opcodes=True, guarded_arrays=True, moving_descriptors=True)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} independent dense interval answers in both source and redirected lanes")


if __name__ == "__main__":
    main()
