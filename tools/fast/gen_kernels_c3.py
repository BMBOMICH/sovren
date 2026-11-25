#!/usr/bin/env python3
"""Regenerate the poke_i32 blocks for the C3a AVX2 kernels.

The compiler cannot read files while it builds, so the kernel bytes live in
native_core.sov as decimal dwords.  This tool is the source of truth for those
numbers: it assembles tools/fast/kernels_c3.S and prints one emit_* function
per kernel, ready to paste in place of the previous blocks.

    python3 tools/fast/gen_kernels_c3.py > /tmp/blocks.sov

Requires binutils (as, objcopy, nm).  Nothing here runs during a build.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tools" / "fast" / "kernels_c3.S"
# assembly symbol -> (sov function, address field)
MAP = {
    "k_find": ("emit_find", "vfd_addr"),
    "k_mcopy": ("emit_copy", "vcp_addr"),
    "k_mset": ("emit_vset", "vset_addr"),
    "k_str_eq": ("emit_veq", "veq_addr"),
}


def main():
    with tempfile.TemporaryDirectory(prefix="sov-c3-") as td:
        obj = Path(td) / "kernels_c3.o"
        subprocess.run(["as", "--64", "-o", str(obj), str(SRC)], check=True)
        syms = {}
        out = subprocess.run(["nm", "-S", "--defined-only", str(obj)],
                             capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            p = line.split()
            if len(p) == 4 and p[3] in MAP:
                syms[p[3]] = (int(p[0], 16), int(p[1], 16))
        text = subprocess.run(["objcopy", "-O", "binary", "--only-section=.text",
                               str(obj), "/dev/stdout"],
                              capture_output=True, check=True).stdout
    missing = set(MAP) - set(syms)
    if missing:
        sys.exit(f"missing kernels: {sorted(missing)}")
    lines = []
    for sym, (off, size) in sorted(syms.items(), key=lambda kv: kv[1][0]):
        fn, field = MAP[sym]
        lines += [fn + ":", f"  {field}: clen"]
        chunk = text[off:off + size]
        i = 0
        while i + 4 <= len(chunk):
            d = chunk[i] | (chunk[i + 1] << 8) | (chunk[i + 2] << 16) | (chunk[i + 3] << 24)
            lines += [f"  poke_i32(code,clen,{d})", "  clen: clen+4"]
            i += 4
        while i < len(chunk):
            lines += [f"  poke_byte(code,clen,{chunk[i]})", "  clen: clen+1"]
            i += 1
        lines += ["  return 0", ""]
    sys.stdout.write("\n".join(lines))


if __name__ == "__main__":
    main()
