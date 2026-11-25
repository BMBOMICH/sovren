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
    "k_crc32": ("emit_hwcrc", "hw_crc_addr"),
    "k_pw_append": ("emit_pwbuf", "pw_addr"),
    "k_pi": ("emit_pi", "pi_addr"),
    "k_chacha20": ("emit_cha", "hw_cha_addr"),
}
# The print blob carries a second entry point at k_pw_flush; the emitter needs
# its distance from k_pw_append and the positions of the placeholder
# displacements (all three name the same state cell).
# The flush entry is a local label so the assembler resolves the call to it
# inside the blob; a global symbol would leave a relocation and objcopy would
# hand back a zero displacement.
ENTRY = {"k_pw_append": ("pw_flush_local", [0x7F000001, 0x7F000002, 0x7F000003])}
FOLDED = {"pw_flush_local"}


def main():
    with tempfile.TemporaryDirectory(prefix="sov-c3-") as td:
        obj = Path(td) / "kernels_c3.o"
        subprocess.run(["as", "--64", "-o", str(obj), str(SRC)], check=True)
        syms = {}
        all_syms = {}
        out = subprocess.run(["nm", "-S", "--defined-only", str(obj)],
                             capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            p = line.split()
            if len(p) == 4:
                all_syms[p[3]] = (int(p[0], 16), int(p[1], 16))
                if p[3] in MAP:
                    syms[p[3]] = all_syms[p[3]]
        text = subprocess.run(["objcopy", "-O", "binary", "--only-section=.text",
                               str(obj), "/dev/stdout"],
                              capture_output=True, check=True).stdout
    missing = set(MAP) - set(syms)
    if missing:
        sys.exit(f"missing kernels: {sorted(missing)}")
    lines = []
    for sym, (off, size) in sorted(syms.items(), key=lambda kv: kv[1][0]):
        if sym in FOLDED:
            continue
        fn, field = MAP[sym]
        lines += [fn + ":", f"  {field}: clen"]
        if sym in ENTRY:
            # the blob carries its second entry point inside the same bytes
            other = ENTRY[sym][0]
            size = all_syms[other][0] + all_syms[other][1] - off
        chunk = text[off:off + size]
        i = 0
        while i + 4 <= len(chunk):
            d = chunk[i] | (chunk[i + 1] << 8) | (chunk[i + 2] << 16) | (chunk[i + 3] << 24)
            lines += [f"  poke_i32(code,clen,{d})", "  clen: clen+4"]
            i += 4
        while i < len(chunk):
            lines += [f"  poke_byte(code,clen,{chunk[i]})", "  clen: clen+1"]
            i += 1
        if sym in ENTRY:
            other, magics = ENTRY[sym]
            delta = all_syms[other][0] - off
            lines += [f"  # {other} is {delta} bytes into this blob",
                      f"  # pf_addr: pw_addr + {delta}"]
            for m in magics:
                pat = bytes([m & 255, (m >> 8) & 255, (m >> 16) & 255, (m >> 24) & 255])
                at = chunk.find(pat)
                if at < 0:
                    sys.exit(f"missing placeholder {m:#x} in {sym}")
                while at >= 0:
                    lines += [f"  # disp {at} -> rf_at(pw_addr + {at}, pbuf_off)"]
                    at = chunk.find(pat, at + 1)
        lines += ["  return 0", ""]
    sys.stdout.write("\n".join(lines))


if __name__ == "__main__":
    main()
