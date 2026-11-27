#!/usr/bin/env python3
"""Independent symbol interning oracle for source and native compiler leaves."""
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
CORE = ROOT / "tools/fast/native_core.sov"
CC = ROOT / "compilers/linux/compiler"


def run(command, data=None):
    result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                            cwd=ROOT, input=data, capture_output=True, timeout=18)
    assert result.returncode == 0, (command, result.returncode, result.stderr[-1000:])
    return result


def fixture(core):
    rng = random.Random(0x51A80)
    # Eight-byte hashing creates many exact bucket collisions among these
    # equal prefixes; the dictionary oracle depends on name equality only.
    names = [b"_sov_", b"_sov_a", b"_sov", b"a", b"abcdefgh", b"abcdefghi"]
    names += [b"collision_prefix_" + str(i).encode() for i in range(2048)]
    while len(names) < 4095:
        name = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 41)))
        if name not in names:
            names.append(name)
    cases = [(0, b"missing_" + str(i).encode()) for i in range(65)]
    cases += [(1, name) for name in names]
    cases += [(0, name) for name in reversed(names)]
    cases += [(1, b"over_capacity_" + str(i).encode()) for i in range(64)]
    cases += [(1, names[i]) for i in range(0, len(names), 17)]
    # Empty queries never insert and never alter error positions.
    cases += [(0, b""), (1, b"")]
    entries = {}
    expected, records = [], []
    bad, bad_at = 0, 0
    for index, (insert, name) in enumerate(cases):
        position = 100000 + index
        ident = entries.get(name, 0)
        if name and not ident and insert:
            if len(entries) == 4095:
                bad, bad_at = 65, position
            else:
                ident = len(entries) + 1
                entries[name] = ident
        expected += [ident, len(entries), bad, bad_at,
                     int(ident > 0 and name.startswith(b"_sov_"))]
        records.append(struct.pack("<QQQ", insert, len(name), position) + name.ljust(40, b"\0"))
    source = """src: 0
slen: 4096
cls: 0
source_avx: 0
lmsk: 63
TAB_MASK: 16383
syms: 0
nsym: 0
id_sov: 0
bad: 0
bad_at: 0
epos: 0
core_init:
  return 0
compile_src n:
  return n
"""
    for name in ("build_classes", "is_wordc", "skip_space", "word_len", "kw_is",
                 "id_hash", "str_eq", "is_sov", "sym_probe"):
        source += function(core, name)
    source += f"""main:
  dummy: core_init()
  dummy: compile_src(0)
  source_avx: hw_avx2_have()
  cls: _sov_alloc(256)
  dummy: build_classes()
  src: _sov_alloc(4096)
  dummy: is_wordc(65)
  dummy: skip_space(0,0)
  dummy: word_len(0,0)
  dummy: kw_is(0,"if",2)
  syms: syscall(9,0,262144,3,34,0 - 1,0)
  id_sov: _sov_alloc(8192)
  bytes_in: {len(cases) * 64}
  input: _sov_alloc(bytes_in)
  got: 0
  as long as got < bytes_in
    part: syscall(0,0,input + got,bytes_in - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  index: 0
  as long as index < {len(cases)}
    record: input + index * 64
    epos: peek_i64(record,16)
    ident: sym_probe(record + 24,peek_i64(record,8),peek_i64(record,0))
    print ident
    print nsym
    print bad
    print bad_at
    print peek_byte(id_sov,ident)
    index: index + 1
  # Saturate every hash bucket with a different one-byte name. Exhausting
  # the exact 16384-probe bound must terminate and return absent.
  index: 0
  fill_name: "x"
  as long as index < 16384
    poke_i64(syms,index * 16,fill_name)
    poke_i32(syms,index * 16 + 8,1)
    poke_i32(syms,index * 16 + 12,23)
    index: index + 1
  print sym_probe("y",1,0)
  # Input immediately precedes PROT_NONE. These are lookups, so the table
  # owns only stable input pointers, never the reusable guard buffer.
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  length: 0
  as long as length <= 40
    index: 0
    as long as index < length
      poke_byte(guard + 4096 - length,index,121)
      index: index + 1
    print sym_probe(guard + 4096 - length,length,0)
    length: length + 1
  return 0
"""
    expected += [0] * 42
    return source, b"".join(records), expected, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    source, data, expected, cases = fixture(CORE.read_text())
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-symbols-") as td:
        tmp = Path(td)
        for lane in ("source", "redirected"):
            src, out = tmp / "probe.sov", tmp / "probe"
            src.write_text(source.replace("compile_src", "probe_compile") if lane == "source" else source)
            run([CC, src, "-o", out, "--unsafe", "--allow-fs"])
            native_prefix = instruction_bytes(function(CORE.read_text(), "emit_compiler_symprobe"))[:32]
            present = native_prefix in out.read_bytes()
            assert present == (lane == "redirected"), (lane, "native replacement not exercised")
            result = run([out], data)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, queries=len(cases), lanes=lanes,
                  compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(),
                  full_table_probe_bound=16384, symbol_capacity=4095,
                  guarded_lengths=list(range(41)))
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} independent symbol answers in both source and redirected lanes")


if __name__ == "__main__":
    main()
