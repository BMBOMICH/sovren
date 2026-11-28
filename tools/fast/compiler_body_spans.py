#!/usr/bin/env python3
"""Independent guarded-body oracle: collisions, wrong requests, reset and EOF."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import tempfile

from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1
AT, SLOTS, WIDTH = 856064, 1024, 24

def fingerprint(data):
    h = 5381
    for i in range(0, len(data), 8):
        h = ((h ^ int.from_bytes(data[i:i+8], "little")) * 1099511628211) & MASK
    return h

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = (ROOT / "tools/fast/native_core.sov").read_text()
    payload, expected = bytearray(), bytearray()
    table = bytearray([165]) * (SLOTS * WIDTH)
    count = 0
    for view in range(2):
        data = bytearray(b"X" * 4096)
        spans = {0: b"  return " + bytes([49+view]) + b"\n",
                 1024: b"# comment\n\n  body\n",
                 2048: b"\r\n\tbody\n",
                 4090: b" #end\n",
                 100: b"", 4096: b""}
        for start, body in spans.items():
            data[start:start+len(body)] = body
        # The reset clears keys, leaving the initialized value lanes alone.
        for slot in range(SLOTS):
            struct.pack_into("<Q", table, slot * WIDTH, 0)
        queries = []
        for start, body in spans.items():
            n, h = len(body), fingerprint(body)
            queries += [(start, n, h ^ 1), (start, n+1, h),
                        (start, n, h), (start, n, h ^ 1),
                        (start, n+1, h), (start, n, h)]
        # Revisit all colliding starts after their slots have been evicted.
        for start in (0, 2048, 1024, 0, 100, 4096, 4090):
            body = spans[start]
            queries.append((start, len(body), fingerprint(body)))
        payload += data + struct.pack("<Q", len(queries))
        for start, n, h in queries:
            payload += struct.pack("<3Q", start, n, h)
            slot = ((start ^ (start >> 12)) & 1023) * WIDTH
            key, old_n, old_h = struct.unpack_from("<3Q", table, slot)
            verdict = 0
            if key == start + 1:
                verdict = int(old_n == n and old_h == h)
            else:
                end = start
                while end < len(data) and data[end] in (10, 13, 35, 32, 9):
                    lf = data.find(10, end)
                    end = len(data) + 1 if lf < 0 else lf + 1
                if end - start == n:
                    actual = fingerprint(data[start:end])
                    struct.pack_into("<3Q", table, slot, start+1, n, actual)
                    verdict = int(actual == h)
            expected += struct.pack("<Q", verdict) + table[slot:slot+WIDTH]
            count += 1
        expected += table
    text = support(core) + "arena: 0\n"
    text += "".join(function(core, name) for name in
                    ("source_lf", "line_end", "native_span_reset", "native_spanok"))
    text += f"""main:
  dummy: oracle_init()
  arena: syscall(9,0,1048576,3,34,0 - 1,0)
  if arena < 0
    return 2
  at: 0
  as long as at < 24576
    poke_i64(arena + 856064,at,11936128518282651045)
    at: at + 8
  area: syscall(9,0,12288,3,34,0 - 1,0)
  if syscall(10,area,4096,0,0,0,0) is not 0
    return 3
  if syscall(10,area + 8192,4096,0,0,0,0) is not 0
    return 4
  src: area + 4096
  slen: 4096
  input: _sov_alloc({len(payload)})
  got: 0
  as long as got < {len(payload)}
    part: syscall(0,0,input + got,{len(payload)} - got,0,0,0)
    if part <= 0
      return 5
    got: got + part
  output: _sov_alloc(32)
  at: 0
  view: 0
  as long as view < 2
    dummy: native_span_reset()
    dummy: simd_copy(src,input + at,4096)
    at: at + 4096
    queries: peek_i64(input,at)
    at: at + 8
    qi: 0
    as long as qi < queries
      start: peek_i64(input,at)
      size: peek_i64(input,at + 8)
      hash: peek_i64(input,at + 16)
      verdict: native_spanok(start,size,hash)
      slot: arena + 856064 + band(bxor(start,bshr(start,12)),1023) * 24
      poke_i64(output,0,verdict)
      dummy: simd_copy(output + 8,slot,24)
      dummy: syscall(1,1,output,32,0,0,0)
      at: at + 24
      qi: qi + 1
    dummy: syscall(1,1,arena + 856064,24576,0,0,0)
    view: view + 1
  return 0
"""
    data, relocs = compile_kernels()["auto_native_spanok"]
    signature = longest_signature(data, relocs)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-body-") as td:
        t = Path(td)
        for lane in ("source", "native", "line-mutant"):
            probe = text
            if lane == "source":
                probe = probe.replace("compile_src", "probe_compile")
            elif lane == "line-mutant":
                old = function(probe, "line_end")
                probe = probe.replace(old, old.replace("\n", "\n  # body dependency mutation\n", 1), 1)
            src, out = t / "probe.sov", t / "probe"
            src.write_text(probe)
            run([ROOT / "compilers/linux/compiler", src, "-o", out, "--unsafe", "--allow-fs"])
            assert (signature in out.read_bytes()) == (lane == "native"), (lane, "span kernel selection")
            got = run([out], bytes(payload)).stdout
            assert got == expected, (lane, len(got), len(expected),
                next((i for i, (x, y) in enumerate(zip(got, expected)) if x != y), None))
            lanes[lane] = dict(queries=count, state_bytes=len(got),
                               sha256=hashlib.sha256(got).hexdigest())
    report = dict(passed=True, lanes=lanes, source_views=2,
                  collision_starts=[0, 1024, 2048],
                  guarded_eof=True, reset="actual native_span_reset; full table compared",
                  compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/compiler").read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(count, "guarded span queries agree in source/native/mutant lanes; full table and reset match")

if __name__ == "__main__":
    main()
