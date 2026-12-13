#!/usr/bin/env python3
"""Build source-derived Apple cross compilers; no SDK, linker or C at use time.

All generated program data references remain PC relative. Ad-hoc SHA-256
signatures use the compiler's checked build-id hash primitive, not fake slots.
Native Apple loader/device verification must run on an appropriate Apple host.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import struct
import subprocess
import tempfile
import macho_threads
from build_shared import replace_task
from rehost_arm64 import rehost
from build_foreign import source_for, foreign_seed, foreign_runtime
ROOT = Path(__file__).resolve().parents[2]
TARGETS = {"macos": (1, 0, 0x000B0000, "x64"),
           "macos-arm64": (1, 0, 0x000B0000, "arm64"),
           "ios": (2, 0, 0x000C0000, "arm64"),
           "ios-simulator": (7, 0, 0x000C0000, "arm64"),
           "tvos": (3, 0, 0x000C0000, "arm64"),
           "tvos-simulator": (8, 0, 0x000C0000, "arm64"),
           "watchos": (4, 0, 0x00070000, "arm64"),
           "watchos-simulator": (9, 0, 0x00070000, "arm64"),
           "visionos": (11, 0, 0x00010000, "arm64"),
           "visionos-simulator": (12, 0, 0x00010000, "arm64"),
           "arm64e": (2, 2, 0x000C0000, "arm64"),
           "arm64_32": (4, 1, 0x00070000, "arm64_32")}

def run(args, **kwargs):
    return subprocess.run(["timeout","-k","2s","15s",*map(str,args)],
                          check=True, cwd=ROOT, **kwargs)

def header(spec, data):
    platform, subtype, minimum, arch = spec
    short = arch == "arm64_32"
    segsize, head = (56,28) if short else (72,32)
    buf = bytearray(head)
    fields = []
    base = 16384 if short else 0x100000000
    def cmd(kind, size):
        at = len(buf)
        buf.extend(bytes(size))
        struct.pack_into("<II",buf,at,kind,size)
        return at
    def segment(name, mode, dynamic):
        at = cmd(1 if short else 25,segsize)
        buf[at+8:at+8+len(name)] = name.encode()
        if short:
            if name == "__PAGEZERO": struct.pack_into("<I",buf,at+28,base)
            else:
                struct.pack_into("<II",buf,at+40,mode,mode)
                fields.extend([(at+24,4,dynamic+" + MP_BASE"),(at+28,4,dynamic+"_mem"),
                               (at+32,4,dynamic),(at+36,4,dynamic+"_size")])
        else:
            if name == "__PAGEZERO": struct.pack_into("<Q",buf,at+32,base)
            else:
                struct.pack_into("<II",buf,at+56,mode,mode)
                fields.extend([(at+24,8,dynamic+" + MP_BASE"),(at+32,8,dynamic+"_mem"),
                               (at+40,8,dynamic),(at+48,8,dynamic+"_size")])
    segment("__PAGEZERO",0,"")
    segment("__TEXT",5,"tx")
    if data: segment("__DATA",3,"da")
    segment("__LINKEDIT",1,"lk")
    at=cmd(14,32);struct.pack_into("<I",buf,at+8,12);buf[at+12:at+26]=b"/usr/lib/dyld\0"
    at=cmd(12,56);struct.pack_into("<III",buf,at+8,24,0,0x10000);struct.pack_into("<I",buf,at+20,0x10000)
    name=b"/usr/lib/libSystem.B.dylib\0";buf[at+24:at+24+len(name)]=name
    at=cmd(0x80000028,24);fields.append((at+8,8,"co"))
    at=cmd(0x80000022,48);fields.extend([(at+16,4,"lk"),(at+20,4,"bind_n")])
    at=cmd(2,24);fields.extend([(at+8,4,"lk"),(at+16,4,"lk")])
    at=cmd(11,80)
    at=cmd(50,24);struct.pack_into("<IIII",buf,at+8,platform,minimum,minimum,0)
    at=cmd(29,16);fields.extend([(at+8,4,"sigoff"),(at+12,4,"siglen")])
    count=(4 if data else 3)+8
    struct.pack_into("<IIIIIII",buf,0,0xfeedface if short else 0xfeedfacf,
                     0x0200000c if short else 0x01000007 if arch=="x64" else 0x0100000c,
                     subtype if arch!="x64" else 3,2,count,len(buf)-head,0x01200085)
    lines=[]
    for i in range(0,len(buf),240):
        part=buf[i:i+240]
        lines.append('    dummy: mp_hex(img + '+str(i)+', "'+part.hex()+'", '+str(len(part)*2)+')')
    for off,size,value in fields:
        lines.append("    poke_i"+str(size*8)+"(img,"+str(off)+","+value+")")
    # AArch64 code-address ADRP pairs are emitted relative to a page-aligned
    # code origin. Keep that origin aligned within __TEXT as on the ELF lane.
    # Darwin's 16 KiB segment alignment and protections remain unchanged.
    code_origin=len(buf) if arch=="x64" else (len(buf)+4095)//4096*4096
    return code_origin,"\n".join(lines)

def writer(spec):
    arch=spec[3]
    page=4096 if arch=="x64" else 16384
    base=16384 if arch=="arm64_32" else 0x100000000
    n0,b0=header(spec,False)
    n1,b1=header(spec,True)
    patch = """    poke_i32(code,rpos,da + roff - co - rpos - 4)"""
    if arch!="x64":
        patch="""    delta: bshr(da + roff,12) - bshr(co + rpos,12)
    word: a64_get32(rpos)
    a64_put32(rpos,bor(band(word,31),2415919104 + band(delta,3) * 536870912 + band(bshr(delta,2),524287) * 32))
    word: a64_get32(rpos + 4)
    a64_put32(rpos + 4,band(word,4290774015) + band(da + roff,4095) * 1024)"""
    return """MP_BASE: BASE_VALUE
MP_PAGE: PAGE_VALUE
write_image_fd fd csz dsz:
  dd: dsz
  if rf_n is 0
    dd: 0
  co: HEADER0
  if dd > 0
    co: HEADER1
  tx: 0
  tx_size: band(co + csz + MP_PAGE - 1,0 - MP_PAGE)
  tx_mem: tx_size
  da: tx_size
  da_size: dd
  da_mem: band(dd + MP_PAGE - 1,0 - MP_PAGE)
  lk: da + da_mem
  bind_buf: arena + 500032
  bind_n: mp_bind(bind_buf)
  sigoff: band(lk + bind_n + 15,0 - 16)
  npages: (sigoff + 4095) / 4096
  cdlen: 96 + npages * 32
  siglen: cdlen + 20
  lk_size: sigoff - lk + siglen
  lk_mem: band(lk_size + MP_PAGE - 1,0 - MP_PAGE)
  total: sigoff + siglen
  img: syscall(9,0,total,3,34,0 - 1,0)
  if img < 0
    return 1
  if dd is 0
BODY0
  if dd > 0
BODY1
  k: 0
  as long as k < rf_n
    rpos: peek_i64(arena + RF_POS,k * 8)
    roff: peek_i64(arena + RF_OFF,k * 8)
PATCH
    k: k + 1
  dummy: mp_copy(img + co,code,csz)
  dummy: mp_copy(img + da,dbuf,dd)
  dummy: mp_copy(img + lk,bind_buf,bind_n)
  dummy: mp_be32(img,sigoff,4208856256)
  dummy: mp_be32(img,sigoff + 4,siglen)
  dummy: mp_be32(img,sigoff + 8,1)
  dummy: mp_be32(img,sigoff + 16,20)
  cd: sigoff + 20
  dummy: mp_be32(img,cd,4208856066)
  dummy: mp_be32(img,cd + 4,cdlen)
  dummy: mp_be32(img,cd + 8,132096)
  dummy: mp_be32(img,cd + 12,65538)
  dummy: mp_be32(img,cd + 16,96)
  dummy: mp_be32(img,cd + 20,88)
  dummy: mp_be32(img,cd + 28,npages)
  dummy: mp_be32(img,cd + 32,sigoff)
  poke_byte(img,cd + 36,32)
  poke_byte(img,cd + 37,2)
  poke_byte(img,cd + 39,12)
  dummy: copy_str("sovren",6,img + cd + 88)
  dummy: mp_be64(img,cd + 72,tx_size)
  dummy: mp_be64(img,cd + 80,1)
  pg: 0
  as long as pg < npages
    page_bytes: sigoff - pg * 4096
    if page_bytes > 4096
      page_bytes: 4096
    dummy: bid_bytes(img + pg * 4096,page_bytes,img + cd + 96 + pg * 32)
    pg: pg + 1
  w: syscall(1,fd,img,total,0,0,0)
  dummy: syscall(11,img,total,0,0,0,0)
  if w is total
    return 0
  return 1
mp_copy destination source n:
  i: 0
  as long as i < n
    poke_byte(destination,i,peek_byte(source,i))
    i: i + 1
  return 0
mp_hex p text n:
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
mp_be32 p off v:
  poke_byte(p,off,band(bshr(v,24),255))
  poke_byte(p,off + 1,band(bshr(v,16),255))
  poke_byte(p,off + 2,band(bshr(v,8),255))
  poke_byte(p,off + 3,band(v,255))
  return 0
mp_be64 p off v:
  dummy: mp_be32(p,off,bshr(v,32))
  dummy: mp_be32(p,off + 4,band(v,4294967295))
  return 0
""".replace("BASE_VALUE",str(base)).replace("PAGE_VALUE",str(page)).replace("HEADER0",str(n0)).replace("HEADER1",str(n1)).replace("BODY0",b0).replace("BODY1",b1).replace("PATCH",patch)

def x64_thread_bridge(d):
    raw,symbols=macho_threads.compile_bridge(d,"x64",
        (ROOT/"tools/native_darwin_runtime.c").read_text(),
        (ROOT/"tools/native_bsd_entry.S").read_text())
    text="emit_target_bridge:\n  tls_start: clen\n  sec_at: clen + "+str(symbols["bp_syscall_entry"])+"\n"
    at=symbols["mp_import_ref"]
    for start,end in [(0,at),(at+4,len(raw))]:
        if start:
            text+="  dummy: rf_add(mp_import_base())\n"
        for pos in range(start,end,240):
            h=raw[pos:min(pos+240,end)].hex()
            text+='  dummy: target_hex("'+h+'",'+str(len(h))+')\n'
    text+="  dummy: windows_tls_patch()\n  return 0\n"
    return text,dict(bridge_bytes=len(raw),bridge_sha256=hashlib.sha256(raw).hexdigest())


def arm_bridge(d, short):
    runtime=(ROOT/("tools/native_darwin_arm64_32_runtime.c" if short else "tools/native_darwin_arm64_runtime.c")).read_text()
    runtime=runtime.replace("H I bp_dispatch(", "static I linux_dispatch(",1)
    mapping={63:0,64:1,57:3,62:8,222:9,226:10,215:11,29:16,67:17,68:18,232:26,233:28,
             23:32,24:33,101:35,172:39,221:59,93:60,94:231,260:61,129:62,25:72,
             82:74,83:75,45:76,46:77,49:80,50:81,38:264,34:83,35:263,78:89,
             52:91,166:95,169:96,174:102,176:104,175:107,177:108,173:110,
             228:149,229:150,113:228,56:257,80:5,79:262,278:318}
    runtime+="\nH I bp_dispatch(U n,U a,U b,U c,U d,U e,U f){\n"
    runtime+="".join(" if(n=="+str(a)+")return linux_dispatch("+str(b)+",a,b,c,d,e,f);\n" for a,b in mapping.items())
    runtime+=" return -38;\n}\n"
    assembly=[".text",".global bp_syscall_entry",".hidden bp_syscall_entry","bp_syscall_entry:",
              " sub sp,sp,#160"]
    for i in range(1,19,2):
        assembly.append(" stp x"+str(i)+",x"+str(i+1)+",[sp,#"+str((i-1)*8)+"]")
    assembly+=[" str x30,[sp,#144]"," mov x6,x5"," mov x5,x4"," mov x4,x3",
               " mov x3,x2"," mov x2,x1"," mov x1,x0"," mov x0,x8"," bl bp_dispatch"]
    for i in range(1,19,2):
        assembly.append(" ldp x"+str(i)+",x"+str(i+1)+",[sp,#"+str((i-1)*8)+"]")
    assembly+=[" ldr x30,[sp,#144]"," add sp,sp,#160"," ret",'.section .note.GNU-stack,"",@progbits']
    raw,symbols=macho_threads.compile_bridge(d,"arm64_32" if short else "arm64",runtime,"\n".join(assembly)+"\n")
    lines=["mp_call_fixes: 0", "mp_call_count: 0", "mp_call_capacity: 0",
           "mp_bridge:",
           # GCC resolves local function addresses with ADRP/ADD against the
           # page-aligned blob linked at zero. Preserve that page congruence
           # when placing it after the emitted startup instructions.
           "  as long as band(clen,4095) is not 0", "    emit4(3573751839)",
           "  mp_entry: clen + "+str(symbols["bp_syscall_entry"]),
           "  poke_i64(arena,500000,mp_entry + 1)"]
    at=0
    while at<len(raw):
        if at==symbols["mp_import_ref"]:
            lines.append("  dummy: rf_emit(0,mp_import_base())")
            at+=8
        else:
            lines.append("  emit4("+str(int.from_bytes(raw[at:at+4],"little"))+")")
            at+=4
    # Startup emits exception TLS reads before the prelude emits this bridge.
    # Resolve those calls only after its actual saved-register entry is known.
    lines += ["  mp_i: 0", "  as long as mp_i < mp_call_count",
              "    mp_site: peek_i64(mp_call_fixes,mp_i * 8)",
              "    poke_i32(code,mp_site,2483027968 + band(bshr(mp_entry - mp_site,2),67108863))",
              "    mp_i: mp_i + 1", "  mp_call_count: 0", "  return 0",
              "mp_syscall:", "  pos: peek_i64(arena,500000)",
              "  if pos > 0",
              "    emit4(2483027968 + band(bshr(pos - 1 - clen,2),67108863))",
              "    return 0",
              "  if mp_call_count >= mp_call_capacity",
              "    capacity: mp_call_capacity * 2",
              "    if capacity < 16", "      capacity: 16",
              "    mp_saved_p: p",
              "    mp_call_fixes: p3_region(mp_call_fixes,mp_call_capacity * 8,capacity * 8)",
              "    p: mp_saved_p",
              "    mp_call_capacity: capacity",
              "  poke_i64(mp_call_fixes,mp_call_count * 8,clen)",
              "  mp_call_count: mp_call_count + 1", "  emit4(2483027968)",
              "  return 0"]
    return "\n".join(lines)+"\n",raw

def arm_process_tls(core):
    # Darwin owns TPIDR_EL0. Standalone foreign images keep the runtime pointer
    # in their own writable data instead of overwriting the system thread TCB.
    core = "mp_tls_cell: 0\n" + core
    core += """
mp_tls_data:
  if mp_tls_cell is 0
    mp_tls_cell: dcell() + 1
  dat_mut: 1
  return mp_tls_cell - 1
"""
    core = replace_task(core, "ex_tls_load", lambda _: """ex_tls_load offset:
  hi: 1
  dummy: rf_emit(10,mp_tls_data())
  dummy: a64_ldr_x(10,10,0)
  dummy: a64_ldr_x(0,10,offset)
  ex_k: 0
  return 0
""")
    core = replace_task(core, "ex_tls_store", lambda _: """ex_tls_store offset:
  hi: 1
  dummy: rf_emit(10,mp_tls_data())
  dummy: a64_ldr_x(10,10,0)
  dummy: a64_str_x(0,10,offset)
  return 0
""")
    def intrinsics(body):
        old = """    dummy: emit4(3577466944)
    if p5_dynamic is 1
      dummy: a64_add_imm(0,0,16)"""
        if body.count(old) != 1:
            raise ValueError("ARM64 TLS-base seam changed")
        body = body.replace(old, """    dummy: rf_emit(0,mp_tls_data())
    dummy: a64_ldr_x(0,0,0)""", 1)
        old = """    if p5_dynamic is 0
      dummy: emit4(3575369792)"""
        if body.count(old) != 1:
            raise ValueError("ARM64 TLS-set seam changed")
        return body.replace(old, """    dummy: rf_emit(10,mp_tls_data())
    dummy: a64_str_x(0,10,0)""", 1)
    return replace_task(core, "do_call", intrinsics)

def arm_source(d, spec, native_host=False):
    maintained=(ROOT/"tools/fast/native_core_arm64.sov").read_text()
    # Native ARM64 compiler processes use ARM64 Linux syscall numbers, which
    # the Darwin bridge translates. Its stat buffer uses the bridge's x64 ABI.
    core=maintained.replace("peek_i32(sb,16)","peek_i32(sb,24)") if native_host else rehost(maintained)
    core=macho_threads.arm_tls(core)
    blob,raw=arm_bridge(d,spec[3]=="arm64_32")
    # Retain the maintained startup/exception/exit sequence. LC_MAIN supplies
    # register arguments instead of a Linux initial stack, but imported runtime
    # helpers still need startup even when the root itself has no runtime word.
    start_rows=[]
    replace_task(core,"emit_start",lambda body:start_rows.append(body) or body)
    original_start=start_rows[0]
    exception_tail=original_start[original_start.index("  if arm_ex_enabled is 1\n"):
                                  original_start.index('  a64_push(0)\n  call_name("_sov_exit"')]
    # Entry emission precedes the general syscall bridge. These two writes
    # have a known Darwin ABI and must not branch to its not-yet-known address.
    exception_tail=exception_tail.replace("a64_num_x(8,64)","a64_num_x(16,4)")
    exception_tail=exception_tail.replace("emit4(3556769793)","emit4(3556773889)")
    start="""emit_start auto_rt:
  emit4(3573752927)
  a64_sub_imm(31,31,32)
  a64_str_x(0,31,0)
  a64_str_x(1,31,16)
  can_seed_fix: clen
  emit4(2483027968)
  call_name(arena + NAME_AT + 256,12,2)
  a64_ldr_x(0,31,0)
  a64_ldr_x(1,31,16)
  p: clen
  emit4(2483027968)
  a64_add_imm(31,31,32)
"""+exception_tail+"""  a64_push(0)
  call_name("_sov_exit",9,1)
  a64_add_imm(31,31,16)
  a64_num_x(16,1)
  emit4(3556773889)
  emit4(3558866944)
  return p
"""
    if spec[3]=="arm64_32":
        # Darwin ILP32 argv entries are four bytes; the language pointer slots
        # stay eight bytes. Emit this checked conversion before saving args.
        run(["aarch64-linux-gnu-as",ROOT/"tools/fast/macho_argv32.S","-o",d/"argv32.o"],capture_output=True)
        if b"There are no relocations" not in run(["aarch64-linux-gnu-readelf","-r",d/"argv32.o"],capture_output=True).stdout:
            raise ValueError("ILP32 argument adapter contains relocations")
        run(["aarch64-linux-gnu-objcopy","-O","binary","-j",".text",d/"argv32.o",d/"argv32.bin"],capture_output=True)
        adapter=(d/"argv32.bin").read_bytes()
        words="".join("  emit4("+str(int.from_bytes(adapter[i:i+4],"little"))+")\n" for i in range(0,len(adapter),4))
        start=start.replace("  emit4(3573752927)\n","  emit4(3573752927)\n"+words,1)
    core=replace_task(core,"emit_start",lambda _:start)
    # LC_MAIN has no Linux auxiliary vector. Seed canaries with Darwin's
    # getentropy syscall and retain fail-closed behavior on either error ABI.
    seed="""emit_canary_seed:
  seed_at: clen
  emit4(3573752927)
  a64_sub_imm(31,31,32)
  a64_str_x(0,31,16)
  a64_str_x(1,31,24)
  a64_add_imm(0,31,0)
  a64_num_x(1,8)
  a64_num_x(16,500)
  emit4(3556773889)
  bad_cf: clen
  emit4(1409286146)
  a64_cmp_imm(0,0)
  bad_rc: clen
  emit4(1409286145)
  a64_ldr_x(9,31,0)
  dummy: rf_emit(10,canary_data())
  a64_str_x(9,10,0)
  a64_ldr_x(0,31,16)
  a64_ldr_x(1,31,24)
  a64_add_imm(31,31,32)
  emit4(3596551104)
  a64_patch19(bad_cf,clen)
  a64_patch19(bad_rc,clen)
  emit4(3558866944)
  return 0
"""
    core=replace_task(core,"emit_canary_seed",lambda _:seed)
    core=core.replace("main_fix: emit_start()","main_fix: emit_start(auto_rt)",1)
    core=replace_task(core,"intr_syscall",lambda body:body.replace("emit4(3556769793)","mp_syscall()"))
    # stop can be runtime-free; terminate through Darwin directly after the
    # optional runtime exit helper instead of calling an absent syscall bridge.
    core=replace_task(core,"st_stop",lambda body:body.replace(
        "a64_num_x(8,93)\n  emit4(3556769793)",
        "a64_num_x(16,1)\n  emit4(3556773889)"))
    # Keep the immutable machine kernels and canary checker. Gate only their
    # emission on the corresponding source features; no executable code is
    # assembled or linked by a shipping driver.
    def prelude(body):
        before,rest=body.split("  sw_sha_addr: clen\n",1)
        printpart=before.split("  ps_addr: clen\n",1)[1]
        printpart=printpart.replace("  emit4(3531606024)","  a64_num_x(16,4)").replace("  emit4(3556769793)","  emit4(3556773889)")
        crypto,check=rest.split("  # P1.4b: shared checker;",1)
        # The raw print routines do not call other functions, so x30 is intact.
        text="emit_prelude:\n  if mp_has(\"print\",5) is 1\n    ps_addr: clen\n"
        text+="".join("  "+line+"\n" for line in printpart.splitlines())
        text+="  if mp_has(\"syscall\",7) is 1\n    dummy: mp_bridge()\n"
        text+="  if mp_has(\"sw_sha256\",9) is 1 or mp_has(\"hw_\",3) is 1\n    sw_sha_addr: clen\n"
        text+="".join("  "+line+"\n" for line in crypto.splitlines())
        check=check.replace("  dummy: emit_hw()\n", '  if mp_has("hw_",3) is 1\n    dummy: emit_hw()\n').replace("  dummy: emit_reduce_arm()\n", '  if mp_has("vsum_",5) is 1 or mp_has("vdot_",5) is 1\n    dummy: emit_reduce_arm()\n')
        text+="  # P1.4b: shared checker;"+check
        return text
    core=replace_task(core,"emit_prelude",prelude)
    image_writer=writer(spec)
    if native_host:
        # The compiler process uses Linux ARM64 service numbers before the
        # Darwin bridge. The cross compiler process uses x86-64 numbers.
        services={9:222,1:64,11:215}
        image_writer=re.sub(r"\bsyscall\((9|1|11),",
                            lambda m:"syscall("+str(services[int(m.group(1))])+",",image_writer)
    core=replace_task(core,"write_image_fd",lambda _:image_writer)
    return core+"\n"+blob+"""
mp_has word n:
  i: 0
  as long as i + n <= slen
    j: 0
    as long as j < n and peek_byte(src,i + j) is peek_byte(word,j)
      j: j + 1
    if j is n
      return 1
    i: i + 1
  return 0
""",raw

def build(target, output, source_output=None, native_source_output=None):
    spec=TARGETS[target]
    with tempfile.TemporaryDirectory(prefix="sov8-macho-") as temporary:
        d=Path(temporary)
        if spec[3]=="x64":
            task,receipt=x64_thread_bridge(d)
            core=macho_threads.x64_tls(source_for("sovrenos",task))
            # The foreign ABI probes AVX support at each vector call. Most
            # string lengths fit the scalar prefix. Read one byte at a time,
            # with the original pointer and guarded long path intact.
            def short_length(body):
                anchor = "  at: clen\n"
                if body.count(anchor) != 1:
                    raise ValueError("unexpected Intel string guard")
                return body.replace(anchor, anchor + '''  if fallback is vsl_addr
    # eax = 0. Return at NUL, or enter the usual probe after 16 bytes.
    dummy: emit_hex("31c0803c07007501c3ffc083f81072f2",16)
''', 1)
            core=replace_task(core,"emit_simd_guard",short_length)
            core=replace_task(core,"emit_canary_seed",lambda _:foreign_seed(d))
            core=replace_task(core,"write_image_fd",lambda _:writer(spec))
            # Fast write/exit bridge; all other syscalls retain the complete
            # maintained Darwin dispatch when the source/runtime can reach it.
            # eax carries the Linux syscall number; Darwin reports errno in CF.
            run(["gcc","-c",ROOT/"tools/fast/macho_fast_bridge.S","-o",d/"fast.o"],capture_output=True)
            run(["objcopy","-O","binary","-j",".text",d/"fast.o",d/"fast.bin"],capture_output=True)
            fast=(d/"fast.bin").read_bytes().hex()
            core=replace_task(core,"emit_target_bridge",lambda body:
                body.replace("emit_target_bridge:\n",
                    'emit_target_bridge:\n  if mp_has("syscall",7) is 0\n    sec_at: clen\n    dummy: target_hex("'+fast+'",'+str(len(fast))+')\n    return 0\n',1))
            core+="\n"+'mp_has word n:\n  i: 0\n  as long as i + n <= slen\n    j: 0\n    as long as j < n and peek_byte(src,i + j) is peek_byte(word,j)\n      j: j + 1\n    if j is n\n      return 1\n    i: i + 1\n  return 0\n'
            # LC_MAIN is called with argc/argv in SysV registers.
            def lcmain(body):
                args = "poke_i64(code,clen,2626879823648951112)\n{0}clen: clen+8\n{0}poke_byte(code,clen,8)\n{0}clen: clen+1\n"
                body=body.replace("  dummy: hot_endbr()\n", "  dummy: hot_endbr()\n  dummy: target_hex(\"4883ec085756\",12)\n",1)
                body=body.replace("    "+args.format("    "),"")
                body=body.replace("  "+args.format("  "),"  dummy: target_hex(\"5e5f\",4)\n",1)
                return body
            core=replace_task(core,"main",lcmain)
            raw=b""
        else:
            core,raw=arm_source(d,spec)
        # Both cross and native compiler processes select the actual foreign
        # runtime. A Linux prctl/seccomp startup cannot initialize Darwin.
        runtime_path="compilers/apple/"+target+"/rt.sov"
        def target_runtime(text):
            return text.replace('"tools/fast/rt.sov"','"'+runtime_path+'"').replace('"tools/fast/rt_arm64.sov"','"'+runtime_path+'"')
        core=target_runtime(core)+macho_threads.binding_task(spec[3]=="arm64_32")
        (ROOT/runtime_path).write_text(macho_threads.runtime(foreign_runtime("darwin",arm64=spec[3]!="x64"),arm=spec[3]!="x64"))
        if source_output is not None:
            source_output.write_text(core)
        if native_source_output is not None:
            native=core if spec[3]=="x64" else target_runtime(arm_source(d,spec,native_host=True)[0])+macho_threads.binding_task(spec[3]=="arm64_32")
            native_source_output.write_text(native)
        source=d/"compiler.sov";source.write_text(core)
        run([ROOT/"compilers/linux/compiler",source,"-o",output,"--unsafe","--allow-fs"],capture_output=True)
    return {"target":"apple/"+target,"driver_sha256":hashlib.sha256(output.read_bytes()).hexdigest(),
            "source_sha256":hashlib.sha256(core.encode()).hexdigest(),
            "bridge_sha256":receipt["bridge_sha256"] if spec[3]=="x64" else hashlib.sha256(raw).hexdigest(),"native_verified":False,
            "signing":"ad-hoc SHA-256, CS_RUNTIME; no Apple authorization",
            "source_bytes":len(core)}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target",choices=TARGETS)
    ap.add_argument("-o","--output",required=True,type=Path)
    ap.add_argument("--source-output",type=Path)
    ap.add_argument("--native-source-output",type=Path)
    a=ap.parse_args()
    print(json.dumps(build(a.target,a.output,a.source_output,a.native_source_output),indent=2))
if __name__=="__main__":
    main()
