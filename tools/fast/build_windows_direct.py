#!/usr/bin/env python3
"""Build a direct, PIC PE32+ writer using the maintained single frontend.

No linker or C compiler runs when the shipped cross compiler emits an image.
The bridge uses native SystemFunction036 for getrandom and fails unsupported
services with ENOSYS. No absolute data/code references or writable code pages.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import subprocess
import tempfile
from build_foreign import source_for, run
from build_shared import replace_task
ROOT = Path(__file__).resolve().parents[2]
IMPORTS = ("ExitProcess", "WriteFile", "GetStdHandle", "VirtualAlloc",
           "VirtualFree", "VirtualProtect", "SystemFunction036")
FIX = {"pe_fix_exit": 0, "pe_fix_write": 1, "pe_fix_handle": 2,
       "pe_fix_alloc": 3, "pe_fix_free": 4, "pe_fix_protect": 5, "pe_fix_entropy": 6}
IAT = (136, 144, 152, 160, 168, 176, 192)

def metadata():
    data = bytearray(208)
    data += b"kernel32.dll\0advapi32.dll\0"
    if len(data) % 2: data += b"\0"
    names = []
    for name in IMPORTS:
        names.append(len(data))
        data += b"\0\0" + name.encode() + b"\0"
        if len(data) % 2: data += b"\0"
    # All address fields below are subsequently rebased to the metadata RVA.
    pointers = {0: 64, 12: 208, 16: 136, 20: 120, 32: 221, 36: 192}
    for i, at in enumerate(names):
        ilt = 64 + i * 8 if i < 6 else 120
        pointers[ilt] = at
        pointers[IAT[i]] = at
    reloc = (len(data) + 3) // 4 * 4
    data.extend(b"\0" * (reloc - len(data)))
    data += struct.pack("<III", 0, 12, 0)
    task = "pe_metadata p base:\n"
    for i in range(0, len(data), 240):
        h = data[i:i + 240].hex()
        task += '  dummy: pe_hex(p + ' + str(i) + ',"' + h + '",' + str(len(h)) + ')\n'
    for at, value in sorted(pointers.items()):
        # RVA fields in thunks occupy their low 32 bits, the high bits stay zero.
        task += "  poke_i32(p," + str(at) + ",base + " + str(value) + ")\n"
    task += "  return 0\n"
    task += """pe_hex p text n:
  i: 0
  as long as i < n
    a: peek_byte(text,i) - 48
    if a > 9
      a: a - 39
    b: peek_byte(text,i + 1) - 48
    if b > 9
      b: b - 39
    poke_byte(p,i / 2,a * 16 + b)
    i: i + 2
  return 0
"""
    return task, len(data), reloc

def bridge(d, *, memory_services=True):
    flags = [] if memory_services else ["-DPE_OUTPUT_SERVICES"]
    run(["gcc", "-c", *flags, ROOT / "tools/fast/windows_syscall.S", "-o", d / "bridge.o"])
    symbols = run(["nm", "-n", d / "bridge.o"], capture_output=True, text=True).stdout
    syms = {line.split()[2]: int(line.split()[0], 16) for line in symbols.splitlines() if len(line.split()) == 3}
    run(["objcopy", "-O", "binary", "-j", ".text", d / "bridge.o", d / "bridge.bin"])
    raw = (d / "bridge.bin").read_bytes()
    if b"There are no relocations" not in run(["readelf", "-r", d / "bridge.o"], capture_output=True).stdout:
        raise ValueError("PE bridge must contain no object relocations")
    task = "emit_target_bridge:\n  sec_at: clen + " + str(syms["pe_syscall_entry"]) + "\n"
    required = set(FIX) if memory_services else {"pe_fix_exit", "pe_fix_write", "pe_fix_handle", "pe_fix_entropy"}
    if not required.issubset(syms):
        raise ValueError("PE bridge is missing a required import fixup")
    fixes = sorted((syms[name], FIX[name]) for name in required)
    pos = 0
    for at, index in [*fixes, (len(raw), None)]:
        while pos < at:
            end = min(pos + 240, at)
            h = raw[pos:end].hex()
            task += '  dummy: target_hex("' + h + '",' + str(len(h)) + ')\n'
            pos = end
        if index is not None:
            if raw[at:at + 4] != b"\0" * 4:
                raise ValueError("IAT fixup is not a zero displacement")
            task += "  rf_add(0 - " + str(index + 1) + ")\n"
            pos += 4
    task += "  return 0\n"
    return task, raw

def build(output, source_output=None):
    with tempfile.TemporaryDirectory(prefix="sov-pe-direct-") as td:
        d = Path(td)
        task, raw = bridge(d)
        core = source_for("sovrenos", task)
        def main(body):
            # Windows starts with an ABI-aligned call frame, rather than a
            # Linux argc/argv stack. The language calls keep their SysV seam.
            body = body.replace("  dummy: hot_endbr()\n", "  dummy: hot_endbr()\n  poke_i32(code,clen,149717832)\n  clen: clen + 4\n", 1)
            old = """    poke_i64(code,clen,2626879823648951112)
    clen: clen+8
    poke_byte(code,clen,8)
    clen: clen+1
"""
            new = """    poke_i32(code,clen,4130471729)
    clen: clen + 4
"""
            body = body.replace(old, new)
            old = old[2:].replace("\n    ", "\n  ")
            new = new[2:].replace("\n    ", "\n  ")
            if old not in body:
                raise ValueError("PE argument entry seam changed")
            body = body.replace(old, new, 1)
            return body
        core = replace_task(core, "main", main)
        meta, size, reloc = metadata()
        writer = (ROOT / "tools/fast/windows_writer.sov").read_text()
        fix = "\n".join("    if off is 0 - " + str(i + 1) + "\n      off: mb + " + str(at)
                        for i, at in enumerate(IAT)).lstrip()
        writer = writer.replace("PE_IAT_FIXUPS", fix)
        writer = writer.replace("PE_META_SIZE", str(size)).replace("PE_RELOC_AT", str(reloc))
        core = replace_task(core, "write_image_fd", lambda _: writer)
        core += "\n" + meta
        (d / "compiler.sov").write_text(core)
        if source_output is not None:
            source_output.write_text(core)
        run([ROOT / "compilers/linux/compiler", d / "compiler.sov", "-o", output, "--unsafe"], cwd=ROOT)
    return {"compiler_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "source_sha256": hashlib.sha256(core.encode()).hexdigest(), "bridge_bytes": len(raw),
            "entropy": "ADVAPI32!SystemFunction036", "dll_characteristics": "0x160",
            "native_verified": False, "argument_support": "argc=0, argv=NULL; Windows argv bridge remains open"}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "compilers/windows/compiler")
    ap.add_argument("--source-output", type=Path, help="Export complete derived source for independent host bootstrap")
    a = ap.parse_args()
    print(json.dumps(build(a.output, a.source_output), indent=2))
if __name__ == "__main__":
    main()
