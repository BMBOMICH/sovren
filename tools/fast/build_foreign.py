#!/usr/bin/env python3
"""Build foreign ELF/SovrenOS SXE drivers with explicit syscall ABI bridges.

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
from compiler_sources import read_source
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
    core = read_source(ROOT / "tools/fast/native_core.sov")
    # A bridge replaces Linux-specific policy installation. No foreign sandbox
    # certification is inferred. The core's W^X, static PIE and NX stay intact.
    core = replace_task(core, "emit_coresec", lambda _: "emit_coresec:\n  return 0\n")
    # The precompiled helper table contains Linux syscall bodies. Foreign
    # compilers must compile their Sovren bodies through the target bridge.
    core = replace_task(core, "native_init", lambda _:
                        "native_init:\n  native_ready: 0 - 1\n  native_count: 0\n  return 0\n")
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
    core=replace_task(core,"emit_prelude",lambda body:body.replace(
        "emit_prelude:\n","emit_prelude:\n  dummy: emit_target_bridge()\n",1))
    def direct(body):
        old="""  poke_byte(code,clen,15)
  poke_byte(code,clen + 1,5)
  clen: clen + 2
"""
        if body.count(old)!=1:raise ValueError("direct print syscall seam changed")
        body=body.replace(old,"  call_at(sec_at)\n",1)
        old="""  poke_byte(code,clen + 5,15)
  poke_byte(code,clen + 6,5)
  poke_byte(code,clen + 7,15)
  poke_byte(code,clen + 8,11)
  clen: clen + 9
"""
        if body.count(old)!=1:raise ValueError("direct print exit seam changed")
        return body.replace(old,"  clen: clen + 5\n  call_at(sec_at)\n  poke_i32(code,clen,2831)\n  clen: clen + 2\n",1)
    core=replace_task(core,"emit_print_direct",direct)
    for name in ("intr_syscall", "emit_print_bytes", "emit_print_str", "st_stop"):
        def syscalls(body):
            if name == "intr_syscall":
                # A target bridge is a real call. Retain the caller frame and
                # call-safe locals instead of applying Linux syscall leaf rules.
                body = body.replace("  hi: 1\n", "  hi: 1\n  hc: 1\n", 1)
            return re.sub(r"(?m)^([ \t]*)poke_i32\(code,clen,1295\)\n[ \t]*clen: clen\+2\n",
                          r"\1call_at(sec_at)\n", body)
        core = replace_task(core, name, syscalls)
    if OSABI[target]:
        core = core.replace("  poke_byte(img,6,1)\n", "  poke_byte(img,6,1)\n  poke_byte(img,7," + str(OSABI[target]) + ")\n", 1)
    return core + "\n" + HEX + "\n" + blob_task

SXE_WRITER = """write_image_fd fd csz dsz:
  if ff_used > 0
    return 1
  hdr: arena + 15732736
  co: 4096
  doff: band(co + csz + 4095,0 - 4096)
  count: 1
  if dsz > 0
    count: 2
  poke_i64(hdr,0,4544595)
  poke_i64(hdr,8,1)
  poke_i64(hdr,16,co)
  poke_i64(hdr,24,count)
  poke_i64(hdr,32,1)
  poke_i64(hdr,40,co)
  poke_i64(hdr,48,csz)
  if dsz > 0
    poke_i64(hdr,56,3)
    poke_i64(hdr,64,doff)
    poke_i64(hdr,72,dsz)
  k: 0
  as long as k < rf_n
    rpos: peek_i64(arena + RF_POS,k * 8)
    roff: peek_i64(arena + RF_OFF,k * 8)
    if roff < 0
      return 1
    poke_i32(code,rpos,doff + roff - co - rpos - 4)
    k: k + 1
  if sxe_write(fd,hdr,co) is not 0
    return 1
  if sxe_write(fd,code,csz) is not 0
    return 1
  if dsz > 0
    if sxe_write(fd,arena + ZPAD_AT,doff - co - csz) is not 0
      return 1
    return sxe_write(fd,dbuf,dsz)
  return 0
sxe_write fd data n:
  sent: 0
  as long as sent < n
    take: syscall(1,fd,data + sent,n - sent,0,0,0)
    if take is not 0 - 4
      if take < 1 or take > n - sent
        return 1
      sent: sent + take
  return 0
"""
def sovrenos_seed(d):
    obj, binary = d / "seed.o", d / "seed.bin"
    run(["gcc", "-c", ROOT / "tools/fast/kernels/canary_sovrenos.S", "-o", obj])
    symbols = run(["nm", "-n", obj], capture_output=True, text=True).stdout
    slot = int(next(line.split()[0] for line in symbols.splitlines()
                    if line.split()[-1] == "sov_canary_slot"), 16)
    run(["objcopy", "-O", "binary", "-j", ".text", obj, binary])
    blob = binary.read_bytes()
    return "\n".join(["emit_canary_seed:", "  seed_at: clen",
        '  dummy: emit_hex("' + blob.hex() + '",' + str(len(blob)) + ')',
        "  dummy: rf_at(seed_at + " + str(slot) + ",canary_data())",
        "  return 0", ""])

def sovrenos_source(core):
    # This kernel has process address spaces but no FS-base or thread ABI.
    # Native TLS is an image-local data pointer; spawned OS threads are rejected.
    # Its native capability enforcement remains the kernel's contract, not a
    # fabricated Linux BPF installation.
    core=core.replace('"tools/fast/rt.sov"','"tools/fast/rt_sovrenos.sov"')
    core='sov_tls_cell: 0\n'+core
    core += """
sov_tls_data:
  if sov_tls_cell is 0
    sov_tls_cell: dcell() + 1
  dat_mut: 1
  return sov_tls_cell - 1
"""
    core=replace_task(core,'ex_tls_load',lambda _:"""ex_tls_load offset:
  hi: 1
  dummy: ld_abs(sov_tls_data())
  dummy: w3(72,139,128)
  poke_i32(code,clen,offset)
  clen: clen + 4
  ex_k: 0
  return 0
""")
    core=replace_task(core,'ex_tls_store',lambda _:"""ex_tls_store offset:
  hi: 1
  dummy: w3(73,137,195)
  dummy: ld_abs(sov_tls_data())
  dummy: w3(76,137,152)
  poke_i32(code,clen,offset)
  clen: clen + 4
  dummy: w3(76,137,216)
  return 0
""")
    core=replace_task(core,'nt_spawn',lambda _:"""nt_spawn:
  return tx_error()
""")
    def tls_bridge(body):
        at=body.index('\n')+1
        wrapper="""  tls_start: clen
  dummy: emit_hex("483d9e000000",6)
  tls_other: jnz_f()
  dummy: emit_hex("4881ff01100000",7)
  tls_bad: jnz_f()
  dummy: emit_hex("488935",3)
  dummy: rf_add(sov_tls_data())
  dummy: emit_hex("31c0c3",3)
  dummy: patch_at(tls_bad)
  dummy: emit_hex("48c7c0daffffffc3",8)
  dummy: patch_at(tls_other)
"""
        body=body[:at]+wrapper+body[at:]
        return body.replace('  return 0\n','  sec_at: tls_start\n  return 0\n',1)
    core=replace_task(core,'emit_target_bridge',tls_bridge)
    core=replace_task(core,"write_image_fd",lambda _:SXE_WRITER)
    def entry(body):
        # The native loader passes argc/argv in RDI/RSI. Preserve them across
        # seed/runtime startup and restore before the normal main call.
        stack="""  poke_i64(code,clen,2626879823648951112)
  clen: clen+8
  poke_byte(code,clen,8)
  clen: clen+1
"""
        pattern=r"(?m)^([ ]+)poke_i64\(code,clen,2626879823648951112\)\n\1clen: clen\+8\n\1poke_byte\(code,clen,8\)\n\1clen: clen\+1\n"
        body,n=re.subn(pattern,"",body)
        if n!=2:raise ValueError("native argc/argv entry seam changed: "+str(n))
        seed="""  seed_call: clen
  dummy: mnop(clen,5)
  clen: clen + 5
"""
        body=body.replace(seed,"  w3(87,86,144)\n"+seed,1)
        call="""  poke_byte(code,clen,232)
  clen: clen+1
  main_fix: hole()
"""
        if body.count(call)!=1:raise ValueError("native main call seam changed")
        body=body.replace(call,"  w3(94,95,144)\n"+call,1)
        return body
    return replace_task(core,"main",entry)

def build(target, output):
    with tempfile.TemporaryDirectory(prefix="sov-foreign-") as td:
        d = Path(td)
        task, receipt = bridge(target, d)
        source = source_for(target, task)
        if target == "sovrenos":
            source = sovrenos_source(source)
            source = replace_task(source, "emit_canary_seed", lambda _: sovrenos_seed(d))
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
