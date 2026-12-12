#!/usr/bin/env python3
"""Fresh full-input build IDs versus hashlib, with guard-page tails."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile

from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"


def run(command, data=None):
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                       cwd=ROOT, input=data, capture_output=True, timeout=18)
    assert p.returncode == 0, (command, p.returncode, p.stderr[-1200:])
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lengths = [*range(130), 255, 256, 257, 4095, 4096, 4097, 65535, 65536, 65537, 1048576]
    data, expected = bytearray(), bytearray()
    for n in lengths:
        row = bytes((i * 37 + n) & 255 for i in range(n))
        data += struct.pack("<Q", n) + row
        digest = hashlib.sha256(row).digest()
        expected += digest + hashlib.sha256(digest + b"\x3e\x00").digest()
    core = CORE.read_text()
    source = "arena: 0\nsrc: 0\np3_source_at: 0\np3_source_n: 0\np3_source_maps: 0\np3_initial need:\n  return _sov_alloc(need)\n" + "".join(function(core, name) for name in ("p3_source_discard", "bid_k", "bid_kinit", "bid_bytes", "bid_of"))
    source += f"""main:
  arena: syscall(9,0,1048576,3,34,0 - 1,0)
  if arena < 0
    return 3
  dummy: syscall(28,arena,1048576,15,0,0,0)
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  at: 0
  as long as at < {len(data)}
    length: peek_i64(input,at)
    span: (length + 4095) / 4096 * 4096
    if span is 0
      span: 4096
    mapping: syscall(9,0,span + 4096,3,34,0 - 1,0)
    if syscall(10,mapping + span,4096,0,0,0,0) is not 0
      return 5
    guarded: mapping + span - length
    dummy: simd_copy(guarded,input + at + 8,length)
    output: arena + 802784
    dummy: bid_bytes(guarded,length,output)
    dummy: syscall(1,1,output,32,0,0,0)
    tagged: bid_of(guarded,length,62)
    dummy: syscall(1,1,tagged,32,0,0,0)
    dummy: syscall(11,mapping,span + 4096,0,0,0,0)
    at: at + 8 + length
  return 0
"""
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-buildid-") as td:
        t = Path(td)
        for lane in ("automatic", "portable"):
            src, image = t / "probe.sov", t / "probe"
            text = source if lane == "automatic" else source.replace("hw_sha_have()", "0")
            src.write_text(text)
            run([CC, src, "-o", image, "--unsafe", "--allow-fs"])
            result = run([image], data)
            assert result.stdout == expected, (lane, len(result.stdout), len(expected), next((i for i, (x, y) in enumerate(zip(result.stdout, expected)) if x != y), None))
            lanes[lane] = dict(digests=len(lengths) * 2, stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
        integration = []
        for length in (32, 55, 56, 63, 64, 65, 127, 128, 129, 4095, 4096, 4097, 65536):
            # A print keeps this in the general ELF lane; Z1 intentionally
            # emits its 282-byte exit-only image without a build-ID note.
            base = b"main:\n    print 42\n#"
            raw = base + b"a" * (length - len(base) - 1) + b"\n"
            src, image = t / "program.sov", t / "program"
            src.write_bytes(raw)
            run([CC, src, "-o", image])
            binary = image.read_bytes()
            wanted = hashlib.sha256(hashlib.sha256(raw + b"\n").digest() + b"\x3e\x00").digest()
            assert binary[528:560] == wanted, (length, "actual ELF build ID")
            integration.append(dict(source_bytes=len(raw), digest=wanted.hex()))
    report = dict(passed=True, lengths=lengths, guard="every input ends at PROT_NONE", lanes=lanes, actual_elf=integration,
                  compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  core_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(lengths) * 2} guarded full-input digests in each lane; {len(integration)} actual ELF build IDs match hashlib")


if __name__ == "__main__":
    main()
