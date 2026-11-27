#!/usr/bin/env python3
"""Build foreign ELF drivers with the maintained, explicit syscall ABI bridges.

The host compiler process uses Linux syscalls. Every syscall instruction in a
generated program instead calls the target bridge, including startup and print.
Foreign loaders and kernels must still be tested on their own operating systems.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from build_shared import replace_task
ROOT = Path(__file__).resolve().parents[2]
OSABI = {"freebsd": 9, "openbsd": 12, "netbsd": 2, "dragonfly": 0,
         "illumos": 6, "redox": 0, "haiku": 0, "serenityos": 0, "sovrenos": 0}

HEX = """target_hex text n:
  i: 0
  as long as i < n
    a: peek_byte(text,i) - 48
    if a > 9
      a: a - 39
    b: peek_byte(text,i + 1) - 48
    if b > 9
      b: b - 39
    poke_byte(code,clen,a * 16 + b)
    clen: clen + 1
    i: i + 2
  return 0
"""

def run(args, **kwargs):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)], check=True, **kwargs)

def bridge(target, d):
    flags = ["-Os", "-fPIC", "-fvisibility=hidden", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
             "-fno-jump-tables", "-fno-tree-switch-conversion", "-fcf-protection=none",
             "-mno-sse", "-mno-sse2", "-mno-red-zone"]
    run(["gcc", "-c", ROOT / ("tools/native_" + target + "_runtime.c"), "-o", d / "runtime.o", *flags])
    run(["gcc", "-c", ROOT / "tools/native_bsd_entry.S", "-o", d / "entry.o"])
    objects = [d / "entry.o", d / "runtime.o"]
    if target == "haiku":
        run(["gcc", "-c", ROOT / "tools/native_haiku_call.S", "-o", d / "haiku.o"])
        objects.append(d / "haiku.o")
    (d / "blob.ld").write_text("SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }\n")
    run(["ld", "-T", d / "blob.ld", "-o", d / "bridge.elf", *objects])
    undef = run(["nm", "-u", d / "bridge.elf"], capture_output=True).stdout.strip()
    if undef:
        raise ValueError("bridge has undefined symbols: " + repr(undef))
    reloc = run(["readelf", "-r", d / "bridge.elf"], capture_output=True).stdout
    if b"There are no relocations" not in reloc:
        raise ValueError("bridge is not position independent")
    symbols = run(["nm", "-n", d / "bridge.elf"], capture_output=True, text=True).stdout
    start = int(next(x.split()[0] for x in symbols.splitlines() if x.split()[-1] == "bp_syscall_entry"), 16)
    run(["objcopy", "-O", "binary", "-j", ".blob", d / "bridge.elf", d / "bridge.bin"])
    data = (d / "bridge.bin").read_bytes()
    task = "emit_target_bridge:\n  sec_at: clen + " + str(start) + "\n"
    for i in range(0, len(data), 256):
        h = data[i:i + 256].hex()
        task += '  dummy: target_hex("' + h + '",' + str(len(h)) + ')\n'
    task += "  return 0\n"
    return task, {"bridge_bytes": len(data), "bridge_sha256": hashlib.sha256(data).hexdigest(),
                  "bridge_source_sha256": hashlib.sha256((ROOT / ("tools/native_" + target + "_runtime.c")).read_bytes()).hexdigest()}

def source_for(target, blob_task):
    core = (ROOT / "tools/fast/native_core.sov").read_text()
    # A bridge replaces Linux-specific policy installation. No foreign sandbox
    # certification is inferred. The core's W^X, static PIE and NX stay intact.
    core = replace_task(core, "emit_coresec", lambda _: "emit_coresec:\n  return 0\n")
    def main(body):
        block = """  if need_rt is 0
    poke_byte(code,clen,87)
    clen: clen+1
    poke_byte(code,clen,86)
    clen: clen+1
    poke_byte(code,clen,232)
    clen: clen+1
    sec_fix: hole()
    poke_byte(code,clen,94)
    clen: clen+1
    poke_byte(code,clen,95)
    clen: clen+1
"""
        if body.count(block) != 1:
            raise ValueError("Linux-only policy entry seam changed")
        body = body.replace(block, "", 1)
        body = body.replace("  dummy: dce_scan(nlen)\n", "  dummy: dce_scan(nlen)\n  # Linux-only buffered syscall blob has no foreign ABI equivalent yet.\n  buf_on: 0\n", 1)
        old = """  poke_i64(code,clen,1080863911587661705)
  clen: clen+8
  poke_i32(code,clen,5)
  clen: clen+1
"""
        new = """  poke_byte(code,clen,137)
  poke_byte(code,clen + 1,199)
  clen: clen + 2
  poke_byte(code,clen,184)
  poke_i32(code,clen + 1,60)
  clen: clen + 5
  poke_byte(code,clen,232)
  clen: clen + 1
  sec_fix: hole()
"""
        if body.count(old) != 1:
            raise ValueError("process exit seam changed")
        body = body.replace(old, new, 1)
        body = body.replace("  emit_prelude()\n", "  emit_prelude()\n  poke_i32(code,sec_fix,sec_at - sec_fix - 4)\n", 1)
        old = """  if need_rt is 0
    if sec_at > 0
         poke_i32(code,sec_fix,sec_at - sec_fix - 4)
"""
        if body.count(old) != 1:
            raise ValueError("policy patch seam changed")
        return body.replace(old, "", 1)
    core = replace_task(core, "main", main)
    def prelude(body):
        body = body.replace("emit_prelude:\n", "emit_prelude:\n  dummy: emit_target_bridge()\n", 1)
        old = """      poke_i64(code,clen,1423867557970360)     # mov eax,1 ; syscall
      clen: clen+7
      poke_byte(code,clen,144)
      poke_byte(code,clen+1,144)
      poke_byte(code,clen+2,144)
      poke_byte(code,clen+3,144)
      poke_byte(code,clen+4,144)
      clen: clen+5
"""
        new = """      poke_byte(code,clen,184)
      poke_i32(code,clen + 1,1)
      clen: clen + 5
      call_at(sec_at)
      poke_byte(code,clen,144)
      poke_byte(code,clen + 1,144)
      clen: clen + 2
"""
        if body.count(old) != 1:
            raise ValueError("integer print syscall seam changed")
        return body.replace(old, new)
    core = replace_task(core, "emit_prelude", prelude)
    for name in ("intr_syscall", "emit_print_bytes", "emit_print_str", "st_stop"):
        def syscalls(body):
            return re.sub(r"(?m)^([ \t]*)poke_i32\(code,clen,1295\)\n[ \t]*clen: clen\+2\n",
                          r"\1call_at(sec_at)\n", body)
        core = replace_task(core, name, syscalls)
    if OSABI[target]:
        core = core.replace("  poke_byte(img,6,1)\n", "  poke_byte(img,6,1)\n  poke_byte(img,7," + str(OSABI[target]) + ")\n", 1)
    return core + "\n" + HEX + "\n" + blob_task

def build(target, output):
    with tempfile.TemporaryDirectory(prefix="sov-foreign-") as td:
        d = Path(td)
        task, receipt = bridge(target, d)
        source = source_for(target, task)
        (d / "compiler.sov").write_text(source)
        run([ROOT / "compilers/linux/compiler", d / "compiler.sov", "-o", output, "--unsafe"], cwd=ROOT)
        receipt.update(target=target, compiler_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                       source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                       native_verified=False,
                       buffered_print="not legal: template embeds Linux syscalls",
                       sandbox="target OS policy installation not yet implemented")
        return receipt

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", choices=OSABI)
    ap.add_argument("-o", "--output", type=Path)
    a = ap.parse_args()
    output = a.output or ROOT / "compilers/operating-systems" / a.target / "compiler"
    print(json.dumps(build(a.target, output), indent=2))
if __name__ == "__main__":
    main()
