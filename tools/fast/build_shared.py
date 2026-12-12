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
  co: band(DAT_AT + dsz + 256 + 4095,0 - 4096)
  p: dbuf + dsz
  i: 0
  as long as i < 256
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

def shared_source(core):
    compact = "# Compact W^X layout:" in core
    # dlopen callers enter sovren_main directly. The generated process
    # startup cannot initialize a cached SIMD verdict for these images.
    simd_cache = "\nSIMD_AVX_CACHE: 1\n"
    if simd_cache in core:
        if core.count(simd_cache) != 1:
            raise ValueError("shared SIMD dispatch cache seam changed")
        core = core.replace(simd_cache, "\nSIMD_AVX_CACHE: 0\n", 1)
    # The Linux process-exit stub is not a target ABI or a shared object.
    # The canonical ARM64 source predates the Linux exit stub and
    # therefore has no such task to neutralise.
    if re.search(r"^z1_zero_return(?:[ \t]+[^:\n]+)?:", core, re.M):
        core = replace_task(core, "z1_zero_return", lambda _: "z1_zero_return csz dsz:\n  return 0\n")
    def header(body):
        body = re.sub(r"(?m)^([ \t]*)n: (\d+)$",
                      lambda m: m[1] + "n: " + str(int(m[2]) + 1), body)
        # Append after the actual final header, including optional RELRO.
        # Current x64 places code before data; ARM64 retains data first.
        dynamic = "DAT_AT + dsz - 256"
        if compact:
            dynamic = "db + dsz - rp - 256"
        needle = "  return 0\n"
        if needle not in body:
            raise ValueError("ELF final program-header seam changed")
        prefix, suffix = body.rsplit(needle, 1)
        if any(line.strip() and not line.startswith("#") for line in suffix.splitlines()):
            raise ValueError("ELF final return has executable trailing text")
        return prefix + f"""  ph: ph + 56
  phdr(img,ph,2,6,{dynamic},{dynamic},96)
  poke_i64(img,ph + 48,8)
  poke_i64(img,24,0)
  return 0
""" + suffix
    core = replace_task(core, "elf_header", header)
    def writer(body):
        setup = """write_image_fd fd csz dsz:
  if dsz > DATA_CAP - 256
    return 1
  dummy: shared_dynamic(dsz)
  dsz: dsz + 256
"""
        if compact:
            setup = setup.replace("  dummy: shared_dynamic(dsz)\n",
                "  dat_mut: 1\n  dummy: shared_dynamic(dsz,csz)\n")
        body = body.replace("write_image_fd fd csz dsz:\n", setup, 1)
        body = body.replace("  if rf_n is 0\n    dd: 0\n", "")
        body = body.replace("  if dd > 0\n    if dat_mut is 0\n      ro: 1\n", "")
        return body
    core = replace_task(core, "write_image_fd", writer)
    dynamic = DYNAMIC
    if compact:
        dynamic = dynamic.replace("shared_dynamic dsz:\n  base: DAT_AT + dsz\n  co: band(DAT_AT + dsz + 256 + 4095,0 - 4096)\n",
            "shared_dynamic dsz csz:\n  rp: elf_ro_prefix()\n"
            "  base: band(DAT_AT + csz + rp + 4095,0 - 4096) + dsz - rp\n  co: DAT_AT\n")
    return core + "\n" + dynamic

def build(arch, output):
    if arch == "arm64":
        core = rehost((ROOT / "tools/fast/native_core_arm64.sov").read_text())
    else:
        core = read_source()
    source = shared_source(core)
    with tempfile.TemporaryDirectory(prefix="sov-shared-") as td:
        src = Path(td) / "shared.sov"
        src.write_text(source)
        p = subprocess.run(["timeout", "-k", "2s", "15s",
                            ROOT / "compilers/linux/compiler", src, "-o", output, "--unsafe", "--allow-fs"], cwd=ROOT)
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
