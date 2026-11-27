#!/usr/bin/env python3
"""Instruction-template packing and bounded decoder versus exact byte oracles."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import subprocess
import tempfile

from compact_emitters import compact, instruction_bytes
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rng = random.Random(0xE117)
    lengths = [*range(81), 127, 128, 129, 255, 256, 257, 511, 512, 513,
               1023, 1024, 1025, 4095, 4096, 4097]
    source = "code: 0\nclen: 0\n"
    source += function((ROOT / "tools/fast/native_core.sov").read_text(), "emit_hex")
    source += """probe text n:
  pages: (n * 2 + 4095) / 4096
  if pages is 0
    pages: 1
  span: pages * 4096
  memory: syscall(9,0,span + 4096,3,34,0 - 1,0)
  if syscall(10,memory + span,4096,0,0,0,0) is not 0
    return 7
  input: memory + span - n * 2
  i: 0
  as long as i < n * 2
    poke_byte(input,i,peek_byte(text,i))
    i: i + 1
  output: _sov_alloc(n + 32)
  i: 0
  as long as i < n + 32
    poke_byte(output,i,165)
    i: i + 1
  code: output + 16
  clen: 0
  dummy: emit_hex(input,n)
  header: _sov_alloc(8)
  poke_i64(header,0,clen)
  dummy: syscall(1,1,header,8,0,0,0)
  dummy: syscall(1,1,output,n + 32,0,0,0)
  dummy: syscall(11,memory,span + 4096,0,0,0,0)
  return 0
main:
"""
    expected = bytearray()
    for n in lengths:
        data = bytes((i * 37 + n) & 255 for i in range(n))
        source += f'  if probe("{data.hex()}",{n}) is not 0\n    return 1\n'
        expected += struct.pack("<Q", n) + bytes([165]) * 16 + data + bytes([165]) * 16
        rows = []
        cursor = 0
        while cursor < n:
            width = rng.choice([1, 4, 8])
            if cursor + width > n:
                width = 1
            kind = {1: "byte", 4: "i32", 8: "i64"}[width]
            value = int.from_bytes(data[cursor:cursor + width], "little")
            rows += [f"  poke_{kind}(code,clen,{value})", f"  clen: clen + {width}"]
            cursor += width
        original = "\n".join(rows) + "\n"
        packed = compact(original)
        assert instruction_bytes(original) == instruction_bytes(packed) == data, n
        assert compact(packed) == packed, "packing is not idempotent"
    # Overlapping stores and deliberate gaps stay exact between packed runs.
    prefix = "  poke_i64(code,clen,123456789)\n  clen: clen + 8\n" * 8
    for kind, advance, value in (("i64", 4, 1234567890123), ("byte", 8, 37), ("i32", 1, 65535)):
        middle = f"  poke_{kind}(code,clen,{value})\n  clen: clen + {advance}\n"
        original = prefix + middle + prefix
        packed = compact(original)
        assert middle in packed and packed.count("emit_hex(") == 2
        assert instruction_bytes(original) == instruction_bytes(packed)
        assert compact(packed) == packed
    source += "  return 0\n"
    with tempfile.TemporaryDirectory(prefix="sov-compiler-emitters-") as td:
        tmp = Path(td)
        src, out = tmp / "guard.sov", tmp / "guard"
        src.write_text(source)
        for command, stdin in (([CC, src, "-o", out, "--unsafe", "--allow-fs"], None), ([out], None)):
            result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                                    cwd=ROOT, input=stdin, capture_output=True, timeout=18)
            assert result.returncode == 0, (command, result.returncode, result.stderr[-1000:])
        assert result.stdout == expected, (len(result.stdout), len(expected))
    report = dict(passed=True, cases=len(lengths), lengths=lengths,
                  compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  expected_sha256=hashlib.sha256(expected).hexdigest(),
                  guard="every encoded string ends at PROT_NONE; 16-byte output sentinels intact")
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(lengths)} exact instruction templates, idempotence checks and guarded decoder lengths passed")


if __name__ == "__main__":
    main()
