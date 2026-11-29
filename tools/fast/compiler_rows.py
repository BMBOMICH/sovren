#!/usr/bin/env python3
"""Independent packed IR row/state oracle including source growth fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import resource
import struct
import subprocess
import tempfile

from keyword_ids import function
from compact_emitters import instruction_bytes

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"
SENTINEL = 1431655765
MASK = (1 << 64) - 1


def run(command, data=None):
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                       cwd=ROOT, input=data, capture_output=True, timeout=18)
    assert p.returncode == 0, (command, p.returncode, p.stderr[-1000:])
    return p


def native_signature(core, emitter):
    data = instruction_bytes(function(core, emitter))
    # RF globals and the retained-source jump are the only mutable words.
    sites = [m.start() for m in re.finditer(b"[\x00-\xff]{3}\x7f", data)
             if 0x7f010000 <= int.from_bytes(m.group(), "little") <= 0x7f05ffff]
    return max([data[a:b] for a, b in zip([0] + [i + 4 for i in sites], sites + [len(data)])], key=len)


def support(core):
    text = """src: 0
slen: 4096
cls: 0
source_avx: 0
lmsk: 63
p3_localops: 0
p3_region old bytes need:
  return _sov_alloc(need)
p3_initial need:
  return _sov_alloc(need)
core_init:
  return 0
compile_src n:
  return n
"""
    for name in ("build_classes", "is_wordc", "skip_space", "word_len", "kw_is"):
        text += function(core, name)
    return text + """oracle_init:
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
  return 0
"""


def fixture(core):
    rng = random.Random(0x1F20A)
    records, expected = bytearray(), []
    for _ in range(768):
        task, maximum = rng.choice((0, 1, 7)), rng.randrange(1,9)
        n = rng.randrange(maximum + 1)
        vn = rng.choice((rng.randrange(120), 16777212, 16777213))
        cap, cur, over, fail = rng.randrange(128), rng.randrange(1000), rng.randrange(2), rng.randrange(2)
        op, tw, flags = [rng.randrange(-1000, 1000) for _ in range(3)]
        dest = rng.choice((-3, -2, -1, 0, 1, 16777213, 16777214, 16777215, 16777216))
        u0, u1, block = [rng.randrange(-1000, 33554432) for _ in range(3)]
        if dest == -2 and vn == 16777212:
            fail = 1
        fields = [task, n, maximum, vn, cap, cur, over, fail, op, tw, flags, dest, u0, u1, block]
        records += struct.pack("<15Q", *(x & MASK for x in fields))
        rows, known, growth, result = [SENTINEL] * 48, [SENTINEL] * 256, 0, 0
        if task:
            if n >= maximum:
                maximum *= 2
            if True:
                ready = True
                if dest == -2:
                    vn += 1
                    if vn >= 16777214:
                        over, ready = 1, False
                    else:
                        dest, cur = vn, vn
                        if dest + 1 > cap:
                            growth = 1
                            if fail:
                                over, ready = 1, False
                            else:
                                cap = (dest + 1) * 2
                        if ready:
                            known[dest + 1] = -1
                if ready:
                    d = (dest + 1) & 0xffffff
                    word0 = (op & 255) | ((tw & 255) << 8) | ((flags & 255) << 16) | ((block & 0xffffff) << 24) | ((d & 65535) << 48)
                    word1 = (d >> 16) | (((u0 + 1) & 0xffffff) << 8) | (((u1 + 1) & 0xffffff) << 32)
                    rows[n * 3:n * 3 + 3] = [word0, word1, 0]
                    n += 1
                    result = dest
        expected += [result, n, vn, cur, over, cap, growth] + rows + known
    source = support(core).replace("p3_region old bytes need:\n  return _sov_alloc(need)",
        "p3_region old bytes need:\n  if old is 0\n    return _sov_alloc(need)\n  return old") + """task_id: 0
ir_n: 0
IR_MAX: 8
IR_ROW_BYTES: 24
IR_MAX_LIMIT: 2600000
IPS_TMP: 0
P3_IPSBYTES: 1048576
ir_vn: 0
IR_VMAX: 0
ir_cur: 0
arena: 0
IR_KNOWN_AT: 0
ir_base: 0
ir_over: 0
growth: 0
grow_fail: 0
p3_oom n:
  return 3
ir_meta_grow need:
  growth: growth + 1
  if grow_fail is 1
    ir_over: 1
    return 0
  IR_VMAX: need * 2
  return 1
""" + function(core, "p3_ir_room") + function(core, "p3_ir_row24")
    source += f"""main:
  dummy: oracle_init()
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  mapping: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,mapping + 4096,4096,0,0,0,0) is not 0
    return 5
  ir_base: mapping + 4096 - 384
  arena: _sov_alloc(4096)
  IR_KNOWN_AT: 128
  at: 0
  as long as at < {len(records)}
    record: input + at
    task_id: peek_i64(record,0)
    ir_n: peek_i64(record,8)
    IR_MAX: peek_i64(record,16)
    ir_vn: peek_i64(record,24)
    IR_VMAX: peek_i64(record,32)
    ir_cur: peek_i64(record,40)
    ir_over: peek_i64(record,48)
    grow_fail: peek_i64(record,56)
    growth: 0
    index: 0
    as long as index < 48
      poke_i64(ir_base,index * 8,1431655765)
      index: index + 1
    index: 0
    as long as index < 256
      poke_i64(arena + IR_KNOWN_AT,index * 8,1431655765)
      index: index + 1
    print p3_ir_row24(peek_i64(record,64),peek_i64(record,72),peek_i64(record,80),peek_i64(record,88),peek_i64(record,96),peek_i64(record,104),peek_i64(record,112))
    print ir_n
    print ir_vn
    print ir_cur
    print ir_over
    print IR_VMAX
    print growth
    index: 0
    as long as index < 48
      print peek_i64(ir_base,index * 8)
      index: index + 1
    index: 0
    as long as index < 256
      print peek_i64(arena + IR_KNOWN_AT,index * 8)
      index: index + 1
    at: at + 120
  return 0
"""
    signed = [x if x < 1 << 63 else x - (1 << 64) for x in expected]
    return source, records, signed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--compiler", type=Path, default=CC)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    source, data, expected = fixture(core)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-rows-") as td:
        t = Path(td)
        for lane in ("source", "redirected"):
            src, image = t / "probe.sov", t / "probe"
            src.write_text(source if lane == "redirected" else source.replace("compile_src", "probe_compile"))
            run([a.compiler.resolve(), src, "-o", image, "--unsafe", "--allow-fs"])
            assert (native_signature(core, "emit_compiler_irrow") in image.read_bytes()) == (lane == "redirected")
            result = run([image], data)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, cases=768, lanes=lanes,
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(), guarded_rows=True,
                  growth_success_and_failure=True, value_and_row_overflow=True,
                  row_bytes=24, metadata_word_verified=True,
                  core_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} independent packed-row and diagnostic answers in each source/native lane")


if __name__ == "__main__":
    main()
