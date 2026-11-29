#!/usr/bin/env python3
"""Exact native local lookup versus dictionary answers, at guard pages."""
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

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"


def run(command, data=None):
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                       cwd=ROOT, input=data, capture_output=True, timeout=18)
    assert p.returncode == 0, (command, p.returncode, p.stderr[-1000:])
    return p


def fixture(core):
    rng = random.Random(0x10CA15)
    data, expected = bytearray(), []
    for bits in range(6, 17):
        mask = (1 << bits) - 1
        generation = (1 << 40) + bits * 17
        names = [b"same_prefix_" + str(i).encode() for i in range(min((mask + 1) // 2, 1024))]
        entries = {name: i * 17 + (1 << 32) for i, name in enumerate(names)}
        queries = list(entries)
        rng.shuffle(queries)
        queries += [name[:-1] + b"!" for name in names]
        queries += [bytes(rng.randrange(256) for _ in range(rng.randrange(41))) for _ in range(128)]
        data += struct.pack("<3Q", mask, generation, len(entries))
        for name, slot in entries.items():
            data += struct.pack("<2Q", len(name), slot) + name.ljust(40, b"\0")
        data += struct.pack("<Q", len(queries))
        for name in queries:
            data += struct.pack("<Q", len(name)) + name.ljust(40, b"\0")
        expected += [entries.get(name, -1) for name in queries]
        expected += [-1] * len(queries)  # every entry is stale in next generation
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
lhash: 0
loc_n: 0
loc_gen: 0
loc_op: 0
core_init:
  return 0
compile_src n:
  return n
"""
    for name in ("build_classes", "is_wordc", "skip_space", "word_len", "kw_is", "str_eq", "loc_hash", "loc_bind", "p3_loc_find"):
        source += function(core, name)
    source += f"""main:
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
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  at: 0
  as long as at < {len(data)}
    lmsk: peek_i64(input,at)
    loc_gen: peek_i64(input,at + 8)
    count: peek_i64(input,at + 16)
    at: at + 24
    lhash: _sov_alloc((lmsk + 1) * 32)
    loc_n: 0
    index: 0
    as long as index < count
      length: peek_i64(input,at)
      slot: peek_i64(input,at + 8)
      if loc_bind(input + at + 16,length,slot) is not 1
        return 6
      loc_n: loc_n + 1
      at: at + 56
      index: index + 1
    queries: peek_i64(input,at)
    at: at + 8
    mode: 0
    as long as mode < 2
      index: 0
      as long as index < queries
        query: at + index * 48
        length: peek_i64(input,query)
        pointer: guard + 4096 - length
        dummy: simd_copy(pointer,input + query + 8,length)
        print p3_loc_find(pointer,length)
        index: index + 1
      loc_gen: loc_gen + 1
      mode: mode + 1
    at: at + queries * 48
  # Exhaust every probe, including wraparound, without an empty-generation slot.
  lmsk: 63
  loc_gen: 91
  loc_n: 1
  index: 0
  as long as index < 64
    entry: lhash + index * 32
    poke_i64(entry,0,loc_gen)
    poke_i64(entry,8,"x")
    poke_i64(entry,16,1)
    poke_i64(entry,24,7)
    index: index + 1
  print p3_loc_find("y",1)
  loc_n: 0
  lhash: 0
  print p3_loc_find(0,0)
  return 0
"""
    return source, data, expected + [-1, -1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    source, data, expected = fixture(core)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-locals-") as td:
        t = Path(td)
        for lane in ("source", "redirected"):
            src, image = t / "probe.sov", t / "probe"
            src.write_text(source if lane == "redirected" else source.replace("compile_src", "probe_compile"))
            run([CC, src, "-o", image, "--unsafe", "--allow-fs"])
            prefix = instruction_bytes(function(core, "emit_compiler_locfind"))[:3]
            # First instruction carries a patched RIP displacement. The body
            # after the four cell loads is position independent and distinctive.
            body = instruction_bytes(function(core, "emit_compiler_locfind"))[40:70]
            assert (body in image.read_bytes()) == (lane == "redirected"), (lane, "native lookup not exercised")
            result = run([image], data)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, lanes=lanes, compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(), guarded_queries=True,
                  bucket_capacities=[1 << n for n in range(6, 17)], probe_bound="lmsk + 1")
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} independent local lookup answers per source/native lane, all table capacities and guarded names")


if __name__ == "__main__":
    main()
