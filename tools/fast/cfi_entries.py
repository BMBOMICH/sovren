#!/usr/bin/env python3
"""Verify the resolved entry of every emitted task, not nearby pad bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile
import pack_compiler

ROOT = Path(__file__).resolve().parents[2]
PROBE = """  print 1936876912
  cfi_probe_i: 1
  as long as cfi_probe_i <= nsym
    if kind_of(cfi_probe_i) is 1
      print val_of(cfi_probe_i)
      print peek_i32(code,val_of(cfi_probe_i))
    cfi_probe_i: cfi_probe_i + 1
  print 1936876913
"""
FIXTURE = """bias: 1
calc x:
    return x + bias
main argc argv:
    print calc(argc)
"""
FALLBACK = """entry:
    print 42
"""
MARKED = """ordinary:
    print 99
#~
selected:
    print 42
"""


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def entry_file(data):
    entry, phoff = struct.unpack_from("<QQ", data, 24)
    phsize, phnum = struct.unpack_from("<HH", data, 54)
    for i in range(phnum):
        typ, flags, off, addr, _, size = struct.unpack_from("<IIQQQQ", data, phoff + i * phsize)
        if typ == 1 and addr <= entry < addr + size:
            return off + entry - addr
    raise AssertionError("ELF entry is not file backed")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-cfi-") as td:
        td = Path(td)
        for lane, prefix, binary, core_path, pack_path, pad in [
            ("x86-64", [], "compilers/linux/compiler", "tools/fast/native_core.sov", "compilers/drivers/sovren-backend-linux-x64.pack", bytes.fromhex("f30f1efa")),
            ("arm64-qemu", ["qemu-aarch64"], "compilers/linux/arm64/compiler.arm64", "tools/fast/native_core_arm64.sov", "compilers/drivers/sovren-backend-arm64.pack", bytes.fromhex("5f2403d5"))
        ]:
            cc, core_file = ROOT / binary, ROOT / core_path
            core = core_file.read_text()
            needle = "  compile_src(nlen)\n"
            assert core.count(needle) == 1
            source, compiler = td / f"{lane}-probe.sov", td / f"{lane}-probe"
            source.write_text(core.replace(needle, needle + PROBE))
            p = run([*prefix, cc, source, "-o", compiler, "--unsafe", "--allow-fs"])
            assert p.returncode == 0, (lane, p.stderr)
            # Self-build reaches both optimized hot replacements on x86 and
            # hundreds of parser/lowered task entries on each backend.
            image = td / f"{lane}-self"
            p = run([*prefix, compiler, core_file, "-o", image, "--unsafe", "--allow-fs"])
            assert p.returncode == 0 and not p.stderr, (lane, p.returncode, p.stderr)
            data = image.read_bytes()
            if lane == "x86-64":
                # Inspect the exact unchanged payload, then also reproduce the
                # complete shipped envelope. Neither comparison is a size-only
                # or build-ID exemption.
                pack = ROOT / pack_path
                assert data == pack_compiler.unpack(pack), (lane, "inspection changed the raw output")
                complete = td / "x86-64-complete"
                pack_compiler.pack(data, complete)
                assert complete.read_bytes() == pack.read_bytes(), (lane, "complete build changed")
            else:
                assert data == (ROOT / pack_path).read_bytes(), (lane, "inspection changed the output")
            values = list(map(int, p.stdout.split()))
            assert values[0] == 1936876912 and values[-1] == 1936876913, values[:5]
            pairs = list(zip(values[1:-1:2], values[2:-1:2]))
            assert len(pairs) > 100
            code_at = entry_file(data)
            for offset, word in pairs:
                assert word == int.from_bytes(pad, "little"), (lane, offset, hex(word))
                assert data[code_at+offset:code_at+offset+4] == pad, (lane, offset)
            assert data[code_at:code_at+4] == pad, (lane, "ELF entry")
            for label, source_text, expected in [("main", FIXTURE, b"2\n"),
                                                  ("fallback", FALLBACK, b"42\n"),
                                                  ("marked", MARKED, b"42\n")]:
                src, out = td / f"{lane}-{label}.sov", td / f"{lane}-{label}"
                src.write_text(source_text)
                p = run([*prefix, cc, src, "-o", out])
                assert p.returncode == 0, (lane, label, p.stderr)
                p = run([*prefix, out])
                assert (p.returncode, p.stdout, p.stderr) == (0, expected, b""), (lane, label, p)
            rows.append(dict(lane=lane, passed=True, task_entries=len(pairs),
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest()))
            print("ok", lane, len(pairs), "resolved task entries and three entry routes", flush=True)
    if a.output:
        a.output.write_text(json.dumps(dict(passed=True, lanes=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
