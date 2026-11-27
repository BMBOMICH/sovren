#!/usr/bin/env python3
"""Regenerate/check bounded compiler leaf scanners from relocation-free assembly."""
from compact_emitters import compact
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
            relocations = {
                "k_compiler_irrow": (0x7f040000, ("task_id", "ir_n", "IR_MAX", "ir_vn", "IR_VMAX", "ir_cur", "arena", "IR_KNOWN_AT", "ir_base", "ir_over")),
                "k_compiler_fmap": (0x7f050000, ("fx_n", "fx_mono", "fx_e", "fx_p", "fx_k", "fx_s", "fx_z", "fx_u")),
                "k_compiler_locfind": (0x7f030000, ("loc_n", "lmsk", "loc_gen", "lhash")),
                "k_compiler_symprobe": (0x7f010000, ("syms", "nsym", "id_sov", "bad", "epos", "bad_at")),
                "k_compiler_ivforward": (0x7f020000, ("arena", "ir_base", "IR_VDEF_AT", "IR_VLU_AT", "IR_LROW_AT", "ir_lab_base", "cfg_n", "IR_VMAX", "IR_ARG_AT", "IR_ARG_PV")),
            }
            if name in relocations:
                rows.insert(1, "  ecs_at: clen")
                base, fields = relocations[name]
                for marker, field in enumerate(fields, 1):
                    magic = (base + marker).to_bytes(4, "little")
                    start = 0
                    while (site := data.find(magic, start)) >= 0:
                        rows.append(f'  dummy: rf_at(ecs_at + {site},hot_data("{field}",{len(field)}))')
                        start = site + 4
            if name == "k_compiler_irrow":
                rows[0] = "emit_compiler_irrow old:"
                magic = (0x7f04ffff).to_bytes(4, "little")
                assert data.count(magic) == 1
                site = data.index(magic)
                rows.append(f"  poke_i32(code,ecs_at + {site},old - ecs_at - {site + 4})")
            emitters.append("\n".join([*rows, "  return 0", ""]))
    core = ROOT / "native_core.sov"
    source = core.read_text()
    lo, hi = source.index(BEGIN), source.index(END) + len(END)
    generated = compact(BEGIN + "".join(emitters) + END)
    if args.write:
        core.write_text(source[:lo] + generated + source[hi:])
    else:
        assert generated == source[lo:hi], "stale generated compiler scanners"
    print(f"{len(blob)} relocation-free compiler scanner bytes match assembly")

if __name__ == "__main__":
    main()
