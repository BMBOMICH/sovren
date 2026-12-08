#!/usr/bin/env python3
"""Actual native emitter literals versus independent bytes and mutated decoder."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import struct
import tempfile
from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function
from compact_emitters import instruction_bytes
ROOT = Path(__file__).resolve().parents[2]

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = (ROOT / "tools/fast/native_core.sov").read_text()
    cases = [("emit_copy", "vcp_addr"), ("emit_vset", "vset_addr"), ("emit_strlen", "vsl_addr")]
    globals_text = "\n".join(re.findall(r"^[A-Za-z_]\w*: [^\n]*$", core, re.M)) + "\n"
    source = globals_text + re.sub(r"^[A-Za-z_]\w*: [^\n]*\n", "", support(core), flags=re.M)
    source += function(core, "emit_hex")
    for name, _ in cases:
        source += function(core, name)
    source += """main:
  dummy: oracle_init()
  lb_map: syscall(9,0,8192,3,34,0 - 1,0)
  if lb_map < 0
    return 3
  if syscall(10,lb_map + 4096,4096,0,0,0,0) is not 0
    return 4
  lb_out: _sov_alloc(16)
"""
    expected, changed = bytearray(), bytearray()
    for name, address in cases:
        data = instruction_bytes(function(core, name))
        for offset in (0, 1, 3, 7, 15):
            size = len(data) + offset + 16
            source += f"""  code: lb_map + 4096 - {len(data) + offset}
  lb_i: 0
  as long as lb_i < {size}
    poke_byte(code - 16,lb_i,165)
    lb_i: lb_i + 1
  clen: {offset}
  dummy: {name}()
  poke_i64(lb_out,0,clen)
  poke_i64(lb_out,8,{address})
  dummy: syscall(1,1,lb_out,16,0,0,0)
  dummy: syscall(1,1,code - 16,{size},0,0,0)
"""
            expected += struct.pack("<2Q", len(data) + offset, offset) + bytes([165]) * (16 + offset) + data
            changed += struct.pack("<2Q", offset, offset) + bytes([165]) * size
    source += "  return 0\n"
    kernels = compile_kernels()
    signatures = [longest_signature(*kernels["auto_" + name]) for name, _ in cases]
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-literal-bytes-") as td:
        t = Path(td)
        for lane in ("source", "native", "decoder-mutant"):
            text = source
            if lane == "source":
                text = text.replace("compile_src", "probe_compile")
            if lane == "decoder-mutant":
                text = text.replace(function(text, "emit_hex"), "emit_hex p n:\n  return 0\n")
            path, out = t / "probe.sov", t / "probe"
            path.write_text(text)
            run([a.compiler.resolve(), path, "-o", out, "--unsafe", "--allow-fs"])
            for signature in signatures:
                assert (signature in out.read_bytes()) == (lane == "native"), (lane, "native literal selection")
            got = run([out]).stdout
            want = changed if lane == "decoder-mutant" else expected
            assert got == want, (lane, len(got), len(want),
                next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), None))
            lanes[lane] = dict(emitters=len(cases), offsets=5, state_sha256=hashlib.sha256(got).hexdigest())
    report = dict(passed=True, lanes=lanes,
                  guard="each actual emitter output ends exactly at PROT_NONE; prefix and pre-offset bytes preserved",
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print("15 exact native literal emissions, source comparison, decoder mutation and output guard pages")
if __name__ == "__main__":
    main()
