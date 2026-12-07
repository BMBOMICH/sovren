"""Darwin pthread import/bridge generation; no production CLI additions."""
from pathlib import Path
import re
import struct
import subprocess
from build_shared import replace_task

ROOT = Path(__file__).resolve().parents[2]
IMPORTS = ["_pthread_create", "_pthread_join", "_pthread_key_create",
           "_pthread_getspecific", "_pthread_setspecific", "_pthread_attr_init",
           "_pthread_attr_destroy", "_pthread_attr_setstacksize", "_pthread_attr_setguardsize"]


def runtime(text, arm=False):
    # A pthread owns its native stack, termination and C runtime TCB.
    number = 93 if arm else 60
    text = replace_task(text, "_sov_entry", lambda body:
        body.replace("        syscall("+str(number)+", 0, 0, 0, 0, 0, 0)\n", ""))
    text = replace_task(text, "_sov_spawn", lambda _: """_sov_spawn d:
    unsafe:
        if d is 0
            d: _sov_ntmem(4096)
            poke_i64(d, 104, 8245933069871837011)
            return d
        if peek_i64(d, 104) is not 8245933069871837011
            return _sov_ntdie()
        if syscall(65539, peek_i64(d, 120), d, 0, 0, 0, 0) < 0
            return _sov_ntdie()
        return d
""")

    def join(body):
        start = body.index("        tid: atomic_load(d)\n")
        end = body.index("        tls: _sov_tls_base()\n", start)
        return body[:start]+"""        if syscall(65540, d, 0, 0, 0, 0, 0) is not 0
            return _sov_ntdie()
        value: peek_i64(d, 16)
"""+body[end:]
    return replace_task(text, "_sov_joinx", join)


def import_tasks():
    return """mp_import_at: 0
mp_import_base:
  if mp_import_at is 0
    dlen: band(dlen + 16383,0 - 16384)
    mp_import_at: dlen + 1
    dlen: dlen + 16392
    dat_mut: 1
  return mp_import_at - 1
mp_bind_byte p v:
  poke_byte(p,mp_bind_n,v)
  mp_bind_n: mp_bind_n + 1
  return 0
mp_bind_uleb p value:
  as long as value >= 128
    dummy: mp_bind_byte(p,band(value,127) + 128)
    value: bshr(value,7)
  return mp_bind_byte(p,value)
mp_bind p:
  mp_bind_n: 0
  if mp_import_at is 0
    return 0
  dummy: mp_bind_byte(p,17)
  dummy: mp_bind_byte(p,81)
  dummy: mp_bind_byte(p,114)
  dummy: mp_bind_uleb(p,mp_import_at - 1)
IMPORT_BIND
  dummy: mp_bind_byte(p,0)
  return mp_bind_n
""".replace("IMPORT_BIND", "\n".join(
    '  dummy: mp_bind_byte(p,64)\n'
    '  dummy: mp_hex(p + mp_bind_n,"'+(name.encode()+b"\0").hex()+'",'+str((len(name)+1)*2)+')\n'
    '  mp_bind_n: mp_bind_n + '+str(len(name)+1)+'\n'
    '  dummy: mp_bind_byte(p,144)\n'
    '  dummy: mp_bind_byte(p,128)\n'
    '  dummy: mp_bind_uleb(p,'+str(0)+')'
    for name in IMPORTS))


def binding_task(short=False):
    # SET_DYLIB_ORDINAL_IMM(1), SET_TYPE_IMM(pointer), SET_SEGMENT(2), ULEB(offset).
    # DO_BIND advances by pointer size; ADD_ADDR_ULEB supplies the 8-byte stride.
    text=import_tasks()
    if short:
        text=text.replace('  dummy: mp_bind_uleb(p,0)\n', '  dummy: mp_bind_uleb(p,4)\n')
    return "mp_bind_n: 0\n"+text


def compile_bridge(directory, arch, dispatch_source, entry_source):
    arm = arch != "x64"
    short = arch == "arm64_32"
    prefix = "aarch64-linux-gnu-" if arm else ""
    flags = ["-Os", "-fPIC", "-fvisibility=hidden", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
             "-fno-jump-tables", "-fno-tree-switch-conversion", "-fno-tree-loop-distribute-patterns"]
    flags += ["-mgeneral-regs-only", "-ffixed-x18"] if arm else ["-fcf-protection=none", "-mno-red-zone", "-mgeneral-regs-only"]
    if short:
        flags += ["-mabi=ilp32"]
    kernel_source = dispatch_source.replace("static I raw(", "H I mp_kernel(", 1)
    kernel_source = re.sub(r"\braw\(", "mp_kernel(", kernel_source)
    kernel_source = kernel_source.replace('H I bp_dispatch(', 'static I base_dispatch(', 1)
    # arm_bridge already has a Linux-shaped intermediate dispatcher.
    kernel_source = kernel_source.replace('H I bp_dispatch(', 'static I base_dispatch(', 1)
    kernel_source += """
extern H I mp_threads(U,U,U,U);
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f) {
 if(n==65538||n==65539||n==65540)return mp_threads(n,a,b,c);
 if(n==158)return mp_threads(n,a,b,c);\n if(n==65542)return mp_threads(158,4097,a,0);
 if(n==202) {
  if((b&127)==0)return call(515,0x1000001,a,(D)c,0,0,0);
  if((b&127)==1) {
   I result=call(516,0x1000001|(c==1?0:0x100),a,0,0,0,0);
   return result==-2?0:result;
  }
  return -38;
 }
 return base_dispatch(n,a,b,c,d,e,f);
}
"""
    # ARM Linux service numbers are normalized by base_dispatch, while the new
    # thread/futex/TLS calls must reach the common Linux-shaped service handler.
    if arm:
        kernel_source = kernel_source.replace(" if(n==202) {", " if(n==98||n==202) {")
    (directory/"thread-runtime.c").write_text(kernel_source)
    common = (ROOT/"tools/native_darwin_threads.c").read_text()
    (directory/"threads.c").write_text(common)
    if not arm:
        entry_source += """
.text
.global mp_services,mp_import_ref
.hidden mp_services
mp_services:
 endbr64
 .byte 0x48,0x8d,0x05
mp_import_ref: .long 0
 ret
"""
    else:
        entry_source += """
.text
.global mp_services,mp_import_ref
.hidden mp_services
mp_services:
 .inst 0xd503245f
mp_import_ref:
 adrp x0,0
 add x0,x0,0
 ret
"""
    (directory/"thread-entry.S").write_text(entry_source)
    objects=[]
    for name in ("thread-runtime.c","threads.c","thread-entry.S"):
        output=directory/(name+".o")
        subprocess.run([prefix+"gcc","-c",directory/name,"-o",output,*flags],check=True,capture_output=True)
        objects.append(output)
    (directory/"threads.ld").write_text("SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }")
    subprocess.run([prefix+"ld",*(["-m","aarch64linux32"] if short else []),"-T",directory/"threads.ld","-o",directory/"threads.elf",*objects],check=True,capture_output=True)
    assert not subprocess.check_output([prefix+"nm","-u",directory/"threads.elf"]).strip()
    assert b"There are no relocations" in subprocess.check_output([prefix+"readelf","-r",directory/"threads.elf"])
    symbols={values[2]:int(values[0],16) for line in subprocess.check_output([prefix+"nm","-n",directory/"threads.elf"],text=True).splitlines() if len(values:=line.split())==3}
    subprocess.run([prefix+"objcopy","-O","binary","-j",".blob",directory/"threads.elf",directory/"threads.bin"],check=True)
    data=(directory/"threads.bin").read_bytes()
    return data,symbols


def x64_tls(core):
    core="windows_tls_fixes: 0\nwindows_tls_count: 0\nwindows_tls_capacity: 0\n"+core+"""
windows_tls_call:
  if sec_at > 0
    return call_at(sec_at)
  if windows_tls_count >= windows_tls_capacity
    capacity: windows_tls_capacity * 2
    if capacity < 16
      capacity: 16
    windows_tls_fixes: p3_region(windows_tls_fixes,windows_tls_capacity * 8,capacity * 8)
    windows_tls_capacity: capacity
  hc: 1
  hc_at: 1
  poke_byte(code,clen,232)
  clen: clen + 1
  poke_i64(windows_tls_fixes,windows_tls_count * 8,clen)
  windows_tls_count: windows_tls_count + 1
  dummy: hole()
  return 0
windows_tls_patch:
  i: 0
  as long as i < windows_tls_count
    at: peek_i64(windows_tls_fixes,i * 8)
    poke_i32(code,at,sec_at - at - 4)
    i: i + 1
  windows_tls_count: 0
  return 0
"""
    core=replace_task(core,"ex_tls_load",lambda _:"""ex_tls_load offset:
  hi: 1
  dummy: emit_hex("9c514153b802000100",9)
  dummy: windows_tls_call()
  dummy: emit_hex("415b59488b80",6)
  poke_i32(code,clen,offset)
  clen: clen + 4
  dummy: emit_hex("9d",1)
  ex_k: 0
  return 0
""")
    core=replace_task(core,"ex_tls_store",lambda _:"""ex_tls_store offset:
  hi: 1
  dummy: emit_hex("9c50514153b802000100",10)
  dummy: windows_tls_call()
  dummy: emit_hex("4c8b5c24104c8998",8)
  poke_i32(code,clen,offset)
  clen: clen + 4
  dummy: emit_hex("415b59589d",5)
  return 0
""")
    core=replace_task(core,"emit_rt_hot",lambda _:"emit_rt_hot:\n  return 0\n")
    return core


def arm_tls(core):
    # pthread calls with the descriptor in x0. Ordinary ARM64 tasks consume
    # stack slots, so publish a one-argument C callback for _sov_entry. Its
    # declaration can still be ahead of the parser here. The inner cfunc call
    # already supplies both argument views to the worker.
    def entry(body):
        old = "  if not\n    dummy: addr_task(entry)\n"
        if body.count(old) != 1:
            raise ValueError("ARM64 pthread entry seam changed")
        return body.replace(old, """  if not
    mp_skip: jmp_f()
    mp_entry: clen
    dummy: emit4(3573752927)
    dummy: emit4(2847898621)
    dummy: emit4(2432697341)
    dummy: a64_push(0)
    dummy: call_task(entry,1)
    dummy: a64_add_imm(31,31,16)
    dummy: p5_frame_return()
    dummy: patch_at(mp_skip)
    dummy: p5_code_addr(0,mp_entry)
""", 1)
    core = replace_task(core, "nt_spawn", entry)

    def get():
        return """  a64_sub_imm(31,31,32)
  a64_str_x(8,31,0)
  a64_str_x(30,31,8)
  emit4(3577430536)
  a64_str_x(8,31,16)
  a64_num_x(8,65538)
  dummy: mp_syscall()
"""
    def finish():
        return """  a64_ldr_x(8,31,16)
  emit4(3575333384)
  a64_ldr_x(8,31,0)
  a64_ldr_x(30,31,8)
  a64_add_imm(31,31,32)
"""
    core=replace_task(core,"ex_tls_load",lambda _:"ex_tls_load offset:\n  hi: 1\n"+get()+
                      "  a64_ldr_x(0,0,offset)\n"+finish()+"  ex_k: 0\n  return 0\n")
    core=replace_task(core,"ex_tls_store",lambda _:"""ex_tls_store offset:
  hi: 1
  a64_sub_imm(31,31,16)
  a64_str_x(0,31,0)
  a64_str_x(9,31,8)
"""+get()+"""  a64_ldr_x(9,31,32)
  a64_str_x(9,0,offset)
"""+finish()+"""  a64_ldr_x(0,31,0)
  a64_ldr_x(9,31,8)
  a64_add_imm(31,31,16)
  return 0
""")
    def intrinsics(body):
        lo=body.index('  if kw_is(wp,"tls_base",8) is 1\n')
        hi=body.index('  if kw_is(wp,"thread_start",12) is 1\n',lo)
        return body[:lo]+"""  if kw_is(wp,"tls_base",8) is 1
    dummy: one_args_empty()
    hi: 1
"""+''.join("  "+line+"\n" for line in get().splitlines())+''.join("  "+line+"\n" for line in finish().splitlines())+"""    tx_type: 0
    return 0
  if kw_is(wp,"tls_set",7) is 1
    dummy: one_args()
    hi: 1
    a64_num_x(8,65542)
    dummy: mp_syscall()
    tx_type: 0
    return 0
"""+body[hi:]
    return replace_task(core,"do_call",intrinsics)
