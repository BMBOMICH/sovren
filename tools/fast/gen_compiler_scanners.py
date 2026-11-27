#!/usr/bin/env python3
"""Regenerate/check bounded compiler leaf scanners from relocation-free assembly."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BEGIN = "# BEGIN generated compiler scanners\n"
END = "# END generated compiler scanners\n"

def run(*command):
    return subprocess.check_output(["timeout", "-k", "2s", "15s", *map(str, command)])

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sov-compiler-scanners-") as td:
        obj = Path(td) / "scanner.o"
        run("as", "--64", "-o", obj, ROOT / "kernels_compiler_scan.S")
        assert b"There are no relocations" in run("readelf", "-r", obj)
        blob = run("objcopy", "-O", "binary", "--only-section=.text", obj, "/dev/stdout")
        emitters = []
        for line in run("nm", "-S", "--defined-only", obj).decode().splitlines():
            offset, size, _, name = line.split()
            data = blob[int(offset, 16):int(offset, 16) + int(size, 16)]
            rows = [name.replace("k_compiler_", "emit_compiler_", 1) + ":"]
            for start in range(0, len(data), 8):
                chunk = data[start:start + 8]
                if len(chunk) == 8:
                    rows += [f"  poke_i64(code,clen,{int.from_bytes(chunk, 'little')})", "  clen: clen + 8"]
                else:
                    for byte in chunk:
                        rows += [f"  poke_byte(code,clen,{byte})", "  clen: clen + 1"]
            emitters.append("\n".join([*rows, "  return 0", ""]))
    core = ROOT / "native_core.sov"
    source = core.read_text()
    lo, hi = source.index(BEGIN), source.index(END) + len(END)
    generated = BEGIN + "".join(emitters) + END
    if args.write:
        core.write_text(source[:lo] + generated + source[hi:])
    else:
        assert generated == source[lo:hi], "stale generated compiler scanners"
    print(f"{len(blob)} relocation-free compiler scanner bytes match assembly")

if __name__ == "__main__":
    main()
