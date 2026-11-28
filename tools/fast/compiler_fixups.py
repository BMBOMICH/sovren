#!/usr/bin/env python3
"""Relaxed-offset native/source oracle versus an independent deletion sum."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile

from keyword_ids import function
from compiler_rows import CC, CORE, run, support, native_signature


def fixture(core):
    rng = random.Random(0xF1A0)
    records, expected = bytearray(), []
    for case in range(256):
        count, mono = case % 129, case % 2
        rows = []
        for i in range(count):
            kind = rng.choice((1, 2, 3, 5, 6, 7))
            start = i * 8 + rng.randrange(4)
            width = rng.randrange(1, 8)
            new = rng.randrange(width + 1)
            field = start + (1 if kind in (1, 3) else 2 if kind in (2, 7) else 0)
            rows.append((kind, field, width, new, start + width))
        if mono:
            rows.sort(key=lambda row: row[4])
        else:
            rng.shuffle(rows)
        queries = [-100, 0, 100000] + [e + d for *_, e in rows for d in (-1, 0, 1)]
        queries += [rng.randrange(-100, 1200) for _ in range(16)]
        records += struct.pack("<3Q", count, mono, len(queries))
        prefix = 0
        for kind, field, width, new, end in rows:
            prefix += width - new
            records += struct.pack("<6Q", kind, field, width, new, end, prefix)
        records += struct.pack("<" + str(len(queries)) + "q", *queries)
        expected += [x - sum(width - new for _, _, width, new, end in rows if end <= x) for x in queries]
    source = support(core) + """fx_n: 0
fx_mono: 0
fx_k: 0
fx_s: 0
fx_z: 0
fx_u: 0
fx_e: 0
fx_p: 0
""" + "".join(function(core, name) for name in ("fx_ist", "fmap_lin", "fmap"))
    source += """guarded:
  mapping: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,mapping + 4096,4096,0,0,0,0) is not 0
    syscall(60,5,0,0,0,0,0)
  return mapping + 4096
"""
    source += f"""main:
  dummy: oracle_init()
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  ends: _sov_alloc(48)
  index: 0
  as long as index < 6
    poke_i64(ends,index * 8,guarded())
    index: index + 1
  at: 0
  as long as at < {len(records)}
    fx_n: peek_i64(input,at)
    fx_mono: peek_i64(input,at + 8)
    count: peek_i64(input,at + 16)
    at: at + 24
    fx_k: peek_i64(ends,0) - fx_n * 8
    fx_s: peek_i64(ends,8) - fx_n * 8
    fx_z: peek_i64(ends,16) - fx_n * 8
    fx_u: peek_i64(ends,24) - fx_n * 8
    fx_e: peek_i64(ends,32) - fx_n * 8
    fx_p: peek_i64(ends,40) - fx_n * 8
    index: 0
    as long as index < fx_n
      record: input + at + index * 48
      poke_i64(fx_k,index * 8,peek_i64(record,0))
      poke_i64(fx_s,index * 8,peek_i64(record,8))
      poke_i64(fx_z,index * 8,peek_i64(record,16))
      poke_i64(fx_u,index * 8,peek_i64(record,24))
      poke_i64(fx_e,index * 8,peek_i64(record,32))
      poke_i64(fx_p,index * 8,peek_i64(record,40))
      index: index + 1
    at: at + fx_n * 48
    index: 0
    as long as index < count
      print fmap(peek_i64(input,at + index * 8))
      index: index + 1
    at: at + count * 8
  return 0
"""
    return source, records, expected


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    source, data, expected = fixture(core)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-fixups-") as td:
        t = Path(td)
        for lane in ("source", "redirected"):
            src, image = t / "probe.sov", t / "probe"
            src.write_text(source if lane == "redirected" else source.replace("compile_src", "probe_compile"))
            run([CC, src, "-o", image, "--unsafe", "--allow-fs"])
            assert (native_signature(core, "emit_compiler_fmap") in image.read_bytes()) == (lane == "redirected")
            result = run([image], data)
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, cases=256, lanes=lanes,
                  compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(), guarded_arrays=True,
                  monotone_and_nonmonotone=True, exact_end_boundaries=True)
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} exact relaxed-offset answers per source/native lane versus deletion sum")


if __name__ == "__main__":
    main()
