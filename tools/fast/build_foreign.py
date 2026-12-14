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
import stat
import subprocess
import tempfile
from build_shared import replace_task
from compiler_sources import read_source
from foreign_source_safety import lexical_source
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
    if target == "openbsd":
        sites = [i for i in range(len(data)-1) if data[i:i+2] == b"\x0f\x05"]
        if len(sites) != 1:
            raise ValueError("OpenBSD bridge must have one shared native syscall site")
        task += "  ob_sys: sec_at - " + str(start) + " + " + str(sites[0]) + "\n  ob_pin: clen\n"
        calls = sorted(set(map(int, re.findall(r"\b(?:call|raw)\((\d+),", (ROOT/"tools/native_openbsd_runtime.c").read_text()))))
        for n in calls:
            task += "  poke_i32(code,clen,0)\n  poke_i32(code,clen + 4," + str(n) + ")\n  clen: clen + 8\n"
    task += "  return 0\n"
    return task, {"bridge_bytes": len(data), "bridge_sha256": hashlib.sha256(data).hexdigest(),
                  "bridge_source_sha256": hashlib.sha256((ROOT / ("tools/native_" + target + "_runtime.c")).read_bytes()).hexdigest()}

TARGET_CALL = """target_call:
  if task_id > 0
    return call_at(sec_at)
  poke_byte(code,clen,232)
  poke_i32(code,clen + 1,sec_at - clen - 5)
  clen: clen + 5
  return 0
"""

def foreign_seed(d):
    # No Linux AT_RANDOM dependency. Entropy must come from the target kernel;
    # failure traps before user code instead of using a predictable canary.
    assembly = r""".text
.global seed, seed_call, seed_key
seed:
 endbr64
 push %rdi
 push %rsi
 push %rdx
 sub $16,%rsp
 mov $318,%eax
 mov %rsp,%rdi
 mov $8,%esi
 xor %edx,%edx
seed_call:
 call seed_call
 cmp $8,%rax
 je 1f
 ud2
1:
 mov (%rsp),%rax
seed_key:
 mov %rax,0(%rip)
 add $16,%rsp
 pop %rdx
 pop %rsi
 pop %rdi
 ret
"""
    (d / "seed.S").write_text(assembly)
    run(["gcc", "-c", d / "seed.S", "-o", d / "seed.o"])
    run(["objcopy", "-O", "binary", "-j", ".text", d / "seed.o", d / "seed.bin"])
    syms = run(["nm", "-n", d / "seed.o"], capture_output=True, text=True).stdout
    offsets = {x.split()[2]: int(x.split()[0], 16) for x in syms.splitlines() if len(x.split()) == 3}
    data = (d / "seed.bin").read_bytes()
    return ("emit_canary_seed:\n  seed_at: clen\n  dummy: target_hex(\"" + data.hex() + "\"," + str(len(data) * 2) + ")\n"
            + "  poke_i32(code,seed_at + " + str(offsets["seed_call"] + 1) + ",sec_at - seed_at - " + str(offsets["seed_call"] + 5) + ")\n"
            + "  dummy: rf_at(seed_at + " + str(offsets["seed_key"] + 3) + ",canary_data())\n  return 0\n")

def source_for(target, blob_task):
    core = read_source(ROOT / "tools/fast/native_core.sov")
    core = core.replace("if elf_seal_data() is 0 and dsz > rp", "if 0 is 1", 1)
    # Keep Linux's startup data-sealing ABI out of foreign images. Their
    # memory dispatch probes CPUID/XGETBV at the direct call boundary.
    cache = "\nSIMD_AVX_CACHE: 1\n"
    if core.count(cache) != 1:
        raise ValueError("SIMD dispatch cache seam changed")
    core = core.replace(cache, "\nSIMD_AVX_CACHE: 0\n", 1)
    # The Linux process-exit stub is not a target ABI or a shared object.
    core = replace_task(core, "z1_zero_return", lambda _: "z1_zero_return csz dsz:\n  return 0\n")
    if target == "openbsd":
        core = "ob_sys: 0\nob_pin: 0\n" + core
    # A bridge replaces Linux-specific policy installation. No foreign sandbox
    # certification is inferred. The core's W^X, static PIE and NX stay intact.
    core = replace_task(core, "emit_coresec", lambda _: "emit_coresec:\n  return 0\n")
    # Runtime fast paths embed Linux segment-register TLS accesses.
    core = replace_task(core, "emit_rt_small", lambda _: "emit_rt_small:\n  return 0\n")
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
        body = body.replace(old, "", 1)
        stack = r"(?m)^([ ]+)poke_i64\(code,clen,2626879823648951112\)\n\1clen: clen\+8\n\1poke_byte\(code,clen,8\)\n\1clen: clen\+1\n"
        if target in ("freebsd", "dragonfly", "haiku", "serenityos"):
            # Retain the target loader's argument registers across startup.
            preserve = "  dummy: w3(73,137,252)\n"
            if target in ("haiku", "serenityos"):
                preserve += "  dummy: w3(73,137,245)\n"
                restore = 'dummy: emit_hex("4c89e74c89ee",6)\n'
            else:
                restore = 'dummy: emit_hex("498b3c24498d742408",9)\n'
            body = body.replace("  dummy: hot_endbr()\n", "  dummy: hot_endbr()\n" + preserve, 1)
            body, count = re.subn(stack, lambda m: m[1] + restore, body)
            if count != 2:
                raise ValueError("target argument-entry seam changed: " + str(count))
        return body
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
    if target == "serenityos":
        # This loader rejects unknown program-header types, including
        # PT_GNU_PROPERTY and PT_NULL. Keep its property payload as PT_NOTE.
        core = replace_task(core, "elf_header", lambda body:
                            body.replace("phdr(img,ph,1685382483,4,560,560,32)",
                                         "phdr(img,ph,4,4,560,560,32)", 1))
    if target == "openbsd":
        def openbsd_header(body):
            body = body.replace("  phdr(img,ph,4,4,512,512,80)", "  phdr(img,ph,4,4,512,512,104)", 1)
            note = """  # Required OpenBSD native ELF brand note.
  poke_i32(img,592,8)
  poke_i32(img,596,4)
  poke_i32(img,600,1)
  poke_i64(img,604,19231843201413199)
  poke_i32(img,612,0)
"""
            return body.replace("  gpr_note(img)\n", "  gpr_note(img)\n" + note, 1)
        calls = sorted(set(map(int, re.findall(r"\b(?:call|raw)\((\d+),", (ROOT/"tools/native_openbsd_runtime.c").read_text()))))
        def pin_header(body):
            body = openbsd_header(body)
            body = body.replace("  poke_byte(img,56,n)", "  n: n + 1\n  poke_byte(img,56,n)", 1)
            tail = "  ph: ph + 56\n  phdr(img,ph,1705237481,4,co + ob_pin,co + ob_pin," + str(len(calls)*8) + ")\n  poke_i64(img,ph + 48,4)\n"
            for i, native in enumerate(calls):
                tail += "  poke_i32(code,ob_pin + " + str(i*8) + ",co + ob_sys)\n"
            return body.replace("  return 0\n", tail+"  return 0\n", 1)
        core = replace_task(core, "elf_header", pin_header)
        core = replace_task(core, "elf_header", lambda body:
                            body.replace("phdr(img,ph,1685382483,4,560,560,32)",
                                         "phdr(img,ph,6,4,64,64,n * 56)", 1))
    if target == "netbsd":
        def netbsd_header(body):
            body = body.replace("  phdr(img,ph,4,4,512,512,80)", "  phdr(img,ph,4,4,512,512,104)", 1)
            note = """  # Native NetBSD ELF identification note (10.1 ABI).
  poke_i32(img,592,7)
  poke_i32(img,596,4)
  poke_i32(img,600,1)
  poke_i64(img,604,75124387898702)
  poke_i32(img,612,1001000000)
"""
            return body.replace("  gpr_note(img)\n", "  gpr_note(img)\n" + note, 1)
        core = replace_task(core, "elf_header", netbsd_header)
    if target == "redox":
        # The pinned Redox exec loader accepts static ET_EXEC, not ET_DYN
        # without PT_DYNAMIC. Keep all PC-relative offsets invariant.
        def redox_header(body):
            tail="  poke_byte(img,16,2)\n  poke_i64(img,24,co + 4194304)\n  rp: 64\n  as long as rp < 64 + n * 56\n    if peek_i32(img,rp) is not 1685382481\n      poke_i64(img,rp + 16,peek_i64(img,rp + 16) + 4194304)\n    rp: rp + 56\n"
            return body.replace('  return 0\n',tail+'  return 0\n',1)
        core=replace_task(core,'elf_header',redox_header)
    core = core.replace("call_at(sec_at)", "target_call()")
    core = core + "\n" + HEX + "\n" + blob_task + "\n" + TARGET_CALL
    # Generated sources are retained beside each driver, not beside native_core.
    for name in ("borrow_check.sov", "float_narrow.sov"):
        core = core.replace("include " + name, (ROOT / "tools/fast" / name).read_text())
    # Reciprocal division intentionally computes modulo 2^64, including when
    # the compiler itself is built with checked arithmetic.
    core = core.replace("e1_e: e1_m * d", "e1_e: wrap_mul(e1_m,d)")
    return core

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

def conventional_elf(core, target):
    # Keep the executable mapping first. OpenBSD reserves/extends its data
    # segment after exec; putting text after that segment can lose the mapping.
    # PHDR precedes LOAD as required by the ELF gABI.
    header = """elf_header img csz dsz ro:
  co: 4096
  db: band(co + csz + 4095,0 - 4096)
  n: 4
  if dsz > 0
    n: n + 1
  poke_i32(img,0,1179403647)
  poke_i32(img,4,65794)
  poke_byte(img,7,OSABI_VALUE)
  poke_byte(img,16,3)
  poke_byte(img,18,62)
  poke_byte(img,20,1)
  poke_i64(img,24,co)
  poke_i64(img,32,64)
  poke_i64(img,40,0)
  poke_byte(img,52,64)
  poke_byte(img,54,56)
  poke_byte(img,56,n)
  poke_byte(img,58,64)
  ph: 64
  phdr(img,ph,6,4,64,64,n * 56)
  poke_i64(img,ph + 48,8)
  ph: ph + 56
  phdr(img,ph,1,5,0,0,co + csz)
  if dsz > 0
    ph: ph + 56
    phdr(img,ph,1,6,db,db,dsz)
  ph: ph + 56
  phdr(img,ph,1685382481,6,0,0,0)
  ph: ph + 56
  bid_note(img)
  gpr_note(img)
  phdr(img,ph,4,4,512,512,80)
  poke_i64(img,ph + 48,4)
  return 0
""".replace('OSABI_VALUE',str(OSABI[target]))
    if target == 'openbsd':
        calls=sorted(set(map(int,re.findall(r"\b(?:call|raw)\((\d+),",(ROOT/'tools/native_openbsd_runtime.c').read_text()))))
        header=header.replace('  n: 4','  n: 5',1).replace('512,512,80','512,512,104',1)
        tail="  poke_i32(img,592,8)\n  poke_i32(img,596,4)\n  poke_i32(img,600,1)\n  poke_i64(img,604,19231843201413199)\n  poke_i32(img,612,0)\n"
        tail+='  ph: ph + 56\n  phdr(img,ph,1705237481,4,co + ob_pin,co + ob_pin,'+str(len(calls)*8)+')\n  poke_i64(img,ph + 48,4)\n'
        for i,native in enumerate(calls):tail+='  poke_i32(code,ob_pin + '+str(i*8)+',co + ob_sys)\n'
        header=header.replace('  return 0\n',tail+'  return 0\n',1)
    if target == 'haiku':
        # Modern x86-64 C ABI metadata avoids the loader's ancient-BeOS
        # fallback. All offsets are in the reserved, read-only header page.
        header=header.replace('  n: 4','  n: 5',1)
        tail="  ph: ph + 56\n  phdr(img,ph,2,4,640,640,96)\n  poke_i64(img,ph + 48,8)\n"
        abi_name=b"\0_gSharedObjectHaikuABI\0"
        values={640:4,648:736,656:5,664:760,672:6,680:784,
                688:10,696:len(abi_name),704:11,712:24,720:0,728:0,
                736:1,740:2,744:1,748:0,752:0,
                808:1,816:832,824:4,832:262144}
        for offset,value in values.items():
            width=32 if offset in (736,740,744,748,752,808,832) else 64
            tail+=f"  poke_i{width}(img,{offset},{value})\n"
        tail+="  poke_byte(img,812,17)\n  poke_byte(img,814,1)\n"
        for i,value in enumerate(abi_name):
            tail+=f"  poke_byte(img,{760+i},{value})\n"
        header=header.replace('  return 0\n',tail+'  return 0\n',1)
    writer="""write_image_fd fd csz dsz:
  if ff_used > 0
    return 1
  hdr: arena + 15732736
  co: 4096
  db: band(co + csz + 4095,0 - 4096)
  dd: dsz
  if rf_n is 0
    dd: 0
  elf_header(hdr,csz,dd,0)
  k: 0
  as long as k < rf_n
    rpos: peek_i64(arena + RF_POS,k * 8)
    roff: peek_i64(arena + RF_OFF,k * 8)
    if roff < 0
      return 1
    poke_i32(code,rpos,db + roff - co - rpos - 4)
    k: k + 1
  if sxe_write(fd,hdr,co) is not 0
    return 1
  if sxe_write(fd,code,csz) is not 0
    return 1
  if dd > 0
    if sxe_write(fd,arena + ZPAD_AT,db - co - csz) is not 0
      return 1
    return sxe_write(fd,dbuf,dd)
  return 0
"""
    core=replace_task(core,'elf_header',lambda _:header)
    core=replace_task(core,'write_image_fd',lambda _:writer)
    return core+'\n'+SXE_WRITER[SXE_WRITER.index('sxe_write fd'):]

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

def process_tls_source(core):
    # These bridges have no native-thread adapter. Keep TLS in the process's
    # writable image and reject thread spawning instead of changing the OS TCB.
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
    # The x86 hot allocator uses Linux FS-relative TLS encodings. Foreign
    # processes use image-local TLS, so retain the complete portable checker.
    core=replace_task(core,'emit_rt_hot',lambda _: 'emit_rt_hot:\n  return 0\n')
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
    return core

def sovrenos_source(core):
    # This kernel has process address spaces but no FS-base or thread ABI.
    # Native TLS is an image-local data pointer; spawned OS threads are rejected.
    # Its native capability enforcement remains the kernel's contract, not a
    # fabricated Linux BPF installation.
    core=core.replace('"tools/fast/rt.sov"','"tools/fast/rt_sovrenos.sov"')
    core=process_tls_source(core)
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

def foreign_runtime(target, arm64=False):
    runtime = (ROOT / ("tools/fast/rt_arm64.sov" if arm64 else "tools/fast/rt.sov")).read_text()
    # Linux BPF and prctl do not describe a foreign kernel policy. The foreign
    # startup initializes arguments and process-local TLS; an explicit attempt
    # to install the Linux sandbox remains unsupported and fails honestly.
    runtime = replace_task(runtime, "_sov_seccomp", lambda _: "_sov_seccomp:\n    unsafe:\n        return 0 - 38\n")
    runtime = replace_task(runtime, "_sov_startup", lambda _: """_sov_startup argc argv:
    unsafe:
        dummy: _sov_tls_start(268435456)
        g_argc: argc
        g_argv: argv
        return 0
""")
    if target == "darwin":
        # Darwin has no Linux mremap. Grow the private registry with a checked
        # allocate/copy/retire transaction. The old mapping survives allocation
        # or policy failure; secret metadata receives the same protection first.
        mmap, munmap = (222, 215) if arm64 else (9, 11)
        def span_growth(body):
            old = """            b: syscall(MREMAP, rt_sr, old, size, 1, 0, 0)
            if b < 0
                return 0
""".replace("MREMAP", str(216 if arm64 else 25))
            new = """            b: syscall(MMAP, 0, size, 3, 34, 0 - 1, 0)
            if b < 0
                return 0
            if _sov_secret_cover(b, size) is 0
                syscall(MUNMAP, b, size, 0, 0, 0, 0)
                return 0
            _sov_mem_copy(b, rt_sr, old)
            _sov_wipe(rt_sr, old)
            if syscall(MUNMAP, rt_sr, old, 0, 0, 0, 0) is not 0
                _sov_mem_copy(rt_sr, b, old)
                _sov_wipe(b, size)
                syscall(MUNMAP, b, size, 0, 0, 0, 0)
                return 0
""".replace("MMAP", str(mmap)).replace("MUNMAP", str(munmap))
            if body.count(old) != 1:
                raise ValueError("foreign span-growth seam changed")
            return body.replace(old, new, 1)
        runtime = replace_task(runtime, "_sov_span_add", span_growth)
    return "# Foreign kernel runtime: process-local TLS; Linux BPF is unsupported.\n" + runtime

def derive(target, d, *, canonical_runtime):
    task, receipt = bridge(target, d)
    source = source_for(target, task)
    if target == "sovrenos":
        source = sovrenos_source(source)
        source = replace_task(source, "emit_canary_seed", lambda _: sovrenos_seed(d))
    else:
        source = process_tls_source(source)
        source = replace_task(source, "emit_canary_seed", lambda _: foreign_seed(d))
    if target in ("openbsd", "serenityos", "haiku"):
        source = conventional_elf(source, target)
    source = lexical_source(source)
    if canonical_runtime:
        source = source.replace('"tools/fast/rt.sov"', '"compilers/operating-systems/' + target + '/rt.sov"')
    return source, foreign_runtime(target), receipt


def fresh_output(path):
    if path.exists() or path.is_symlink():
        raise ValueError(f"build output must be a fresh path: {path}")
    if path.resolve().is_relative_to(ROOT / "compilers"):
        raise ValueError(f"build in scratch; cannot promote directly to an installation: {path}")


def completed_output(path):
    if not path.is_file() or path.is_symlink() or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size == 0:
        raise ValueError(f"compiler did not produce a nonempty regular file: {path}")


def build(target, output, source_output=None, *, compiler=None):
    compiler = compiler or ROOT / "compilers/linux/compiler"
    fresh_output(output)
    if source_output is not None:
        if len({p.resolve() for p in (output, source_output, source_output.with_name("rt.sov"))}) != 3:
            raise ValueError("compiler, retained source and runtime need distinct output paths")
        fresh_output(source_output)
        fresh_output(source_output.with_name("rt.sov"))
    with tempfile.TemporaryDirectory(prefix="sov-foreign-") as td:
        d = Path(td)
        source, runtime, receipt = derive(target, d, canonical_runtime=source_output is not None)
        (d / "compiler.sov").write_text(source)
        run([compiler, d / "compiler.sov", "-o", output, "--allow-fs"], cwd=ROOT)
        completed_output(output)
        if source_output is not None:
            source_output.write_bytes(source.encode())
            source_output.with_name("rt.sov").write_bytes(runtime.encode())
        receipt.update(target=target, compiler_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                       source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                       runtime_sha256=hashlib.sha256(runtime.encode()).hexdigest(),
                       native_verified=False,
                       buffered_print="not legal: template embeds Linux syscalls",
                       sandbox="target OS policy installation not yet implemented")
        return receipt

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", choices=OSABI)
    ap.add_argument("-o", "--output", required=True, type=Path)
    ap.add_argument("--source-output", type=Path, help="retain the generated compiler source and matching runtime")
    ap.add_argument("--compiler", type=Path, help="explicit Linux host seed; default is the installed launcher")
    a = ap.parse_args()
    print(json.dumps(build(a.target, a.output.absolute(), a.source_output.absolute() if a.source_output else None,
                           compiler=a.compiler.resolve() if a.compiler else None), indent=2))
if __name__ == "__main__":
    main()
