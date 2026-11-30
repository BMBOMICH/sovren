#!/usr/bin/env python3
"""Derive a PIC ELF shared-library writer from a maintained native frontend.

The exported entry is int64_t sovren_main(void). It calls the source main task
directly; process startup/exit is not invoked by the loader. Dynamic metadata
lives in the RW load and code remains in its independent RX load.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
from rehost_arm64 import rehost
from compiler_sources import read_source
ROOT = Path(__file__).resolve().parents[2]

def replace_task(text, name, change):
    pat = re.compile(r"^" + re.escape(name) + r"(?:[ \t]+[^:\n]+)?:[ \t]*\n(?:[ \t][^\n]*\n|[ \t]*\n|#[^\n]*\n)*", re.M)
    hits = list(pat.finditer(text))
    if len(hits) != 1:
        raise ValueError("expected one task: " + name)
    m = hits[0]
    return text[:m.start()] + change(m[0]) + text[m.end():]

DYNAMIC = """# ELF dynamic arrays contain load-relative addresses, resolved by the loader.
shared_dynamic dsz:
  base: DAT_AT + dsz
  co: band(DAT_AT + dsz + 4096 + 4095,0 - 4096)
  p: dbuf + dsz
  i: 0
  as long as i < 4096
    poke_byte(p,i,0)
    i: i + 1
  poke_i64(p,0,4)
  poke_i64(p,8,base + 160)
  poke_i64(p,16,5)
  poke_i64(p,24,base + 144)
  poke_i64(p,32,6)
  poke_i64(p,40,base + 96)
  poke_i64(p,48,10)
  poke_i64(p,56,13)
  poke_i64(p,64,11)
  poke_i64(p,72,24)
  # DT_NULL is the zero entry at 80; symbol 0 is the zero entry at 96.
  poke_i32(p,120,1)
  poke_byte(p,124,18)
  poke_byte(p,126,1)
  poke_i64(p,128,co + main_addr)
  dummy: copy_str("sovren_main",11,p + 145)
  # SysV hash: one bucket, two chains, first symbol is bucket 0's head.
  poke_i32(p,160,1)
  poke_i32(p,164,2)
  poke_i32(p,168,1)
  return 0
"""

ARM64_SHARED = r'''# Minimal ET_DYN exports for a PIC AArch64 Sovren entry. The load-time
# symbol is absolute within the image and the code has no text relocations.
shared_dynamic offset:
  dummy: ff_space(offset - dlen)
  dummy: ff_space(offset + 4096 - dlen)
  base: 4096 + offset
  co: band(base + 4096 + 4095,0 - 4096)
  poke_byte(dbuf,offset + 0,0)
  dummy: copy_str("sovren_main",11,dbuf + offset + 1)
  poke_byte(dbuf,offset + 12,0)
  # SysV dynamic symbol index zero is the all-zero undefined entry.
  symtab: offset + 16
  sym: offset + 40
  poke_i32(dbuf,sym,1)
  poke_byte(dbuf,sym + 4,18)
  poke_byte(dbuf,sym + 5,0)
  poke_byte(dbuf,sym + 6,1)
  poke_byte(dbuf,sym + 7,0)
  poke_i64(dbuf,sym + 8,co + main_addr)
  poke_i64(dbuf,sym + 16,0)
  hash: offset + 64
  poke_i32(dbuf,hash,1)
  poke_i32(dbuf,hash + 4,2)
  poke_i32(dbuf,hash + 8,1)
  dynamic: offset + 88
  poke_i64(dbuf,dynamic,4)
  poke_i64(dbuf,dynamic + 8,4096 + hash)
  poke_i64(dbuf,dynamic + 16,5)
  poke_i64(dbuf,dynamic + 24,4096 + offset)
  poke_i64(dbuf,dynamic + 32,6)
  poke_i64(dbuf,dynamic + 40,4096 + symtab)
  poke_i64(dbuf,dynamic + 48,10)
  poke_i64(dbuf,dynamic + 56,13)
  poke_i64(dbuf,dynamic + 64,11)
  poke_i64(dbuf,dynamic + 72,24)
  poke_i64(dbuf,dynamic + 80,0)
  poke_i64(dbuf,dynamic + 88,0)
  return 0

elf_header img csz dsz:
  co: band(4096 + dsz + 4095,0 - 4096)
  relro: dsz - 4096
  poke_i32(img,0,1179403647)
  poke_i32(img,4,65794)
  poke_i32(img,16,11993091)
  poke_i32(img,20,1)
  poke_i64(img,24,0)
  poke_i64(img,32,64)
  poke_i64(img,40,0)
  poke_i32(img,48,0)
  poke_i32(img,52,3670080)
  poke_i32(img,56,4194312)
  poke_i32(img,60,0)
  dummy: phdr(img,64,1,4,0,0,4096)
  dummy: phdr(img,120,1,6,4096,4096,dsz)
  dummy: phdr(img,176,1,5,co,co,csz)
  dummy: phdr(img,232,1685382481,6,0,0,0)
  poke_i64(img,280 + 40,4096)
  poke_i64(img,280 + 48,16)
  dummy: phdr(img,288,2,6,4096 + relro + 88,4096 + relro + 88,96)
  poke_i64(img,288 + 48,8)
  dummy: phdr(img,344,1685382482,4,4096 + relro,4096 + relro,4096)
  poke_i64(img,344 + 48,1)
  dummy: bid_note(img + 512)
  dummy: gpr_note(img + 512)
  dummy: phdr(img,400,4,4,1024,1024,80)
  poke_i64(img,400 + 48,4)
  dummy: phdr(img,456,1685382483,4,1072,1072,32)
  poke_i64(img,456 + 48,8)
  return 0
'''

def shared_source_arm64(core):
    dynamic, header = ARM64_SHARED.split("\n\n", 1)
    core = replace_task(core, "elf_header", lambda _: header + "\n")
    def writer(body):
        body = body.replace("write_image_fd fd csz dsz:\n", """write_image_fd fd csz dsz:
  if ff_used > 0 or p5_dynamic is 1
    return 1
  shared_offset: band(dlen + 4095,0 - 4096)
  dummy: shared_dynamic(shared_offset)
  dsz: dlen
""", 1)
        body = body.replace("  if rf_n is 0\n    dd: 0\n", "")
        return body
    core = replace_task(core, "write_image_fd", writer)
    return core + "\n" + dynamic + "\n"

def shared_source(core):
    # The Linux process-exit stub is not a target ABI or a shared object.
    core = replace_task(core, "z1_zero_return", lambda _: "z1_zero_return csz dsz:\n  return 0\n")
    def header(body):
        body = re.sub(r"(?m)^([ \t]*)n: (\d+)$",
                      lambda m: m[1] + "n: " + str(int(m[2]) + 2), body)
        needle = "  poke_i64(img,ph + 48,8)\n  return 0\n"
        # The final GNU-property phdr uses 8-byte alignment.
        if needle not in body:
            raise ValueError("ELF final program-header seam changed")
        body = body.replace(needle, """  poke_i64(img,ph + 48,8)
  ph: ph + 56
  phdr(img,ph,2,6,DAT_AT + dsz - 4096,DAT_AT + dsz - 4096,96)
  poke_i64(img,ph + 48,8)
  ph: ph + 56
  phdr(img,ph,1685382482,4,DAT_AT + dsz - 4096,DAT_AT + dsz - 4096,4096)
  poke_i64(img,ph + 48,1)
  poke_i64(img,24,0)
  return 0
""", 1)
        return body
    core = replace_task(core, "elf_header", header)
    def writer(body):
        body = body.replace("write_image_fd fd csz dsz:\n", """write_image_fd fd csz dsz:
  if dsz > DATA_CAP - 4096
    return 1
  shared_offset: band(DAT_AT + dsz + 4095,0 - 4096) - DAT_AT
  dummy: shared_dynamic(shared_offset)
  dsz: shared_offset + 4096
""", 1)
        body = body.replace("  if rf_n is 0\n    dd: 0\n", "")
        body = body.replace("  if dd > 0\n    if dat_mut is 0\n      ro: 1\n", "")
        return body
    core = replace_task(core, "write_image_fd", writer)
    return core + "\n" + DYNAMIC

def build(arch, output):
    if arch == "arm64":
        core = rehost((ROOT / "tools/fast/native_core_arm64.sov").read_text())
        source = shared_source_arm64(core)
    else:
        core = read_source()
        source = shared_source(core)
    with tempfile.TemporaryDirectory(prefix="sov-shared-") as td:
        src = Path(td) / "shared.sov"
        src.write_text(source)
        p = subprocess.run(["timeout", "-k", "2s", "15s",
                            ROOT / "compilers/linux/compiler", src, "-o", output, "--unsafe"], cwd=ROOT)
        if p.returncode:
            raise SystemExit(p.returncode)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arch", choices=("x64", "arm64"), default="arm64")
    ap.add_argument("-o", "--output", type=Path, required=True)
    a = ap.parse_args()
    build(a.arch, a.output)
if __name__ == "__main__":
    main()
