#!/usr/bin/env python3
"""Build the maintained frontend and pure Sovren Wasm writer as one native driver."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,tempfile
from build_shared import replace_task
from compiler_sources import read_source
from source_dependencies import stage_relative_includes
ROOT=Path(__file__).resolve().parents[2]
PROFILES={"wasm32-unknown-unknown":0,"webassembly-system-interface":1,
"wasm32-single-instruction-multiple-data":2,"wasm32-threads-atomics":3,
"wasm64-memory64":4,"webassembly-text":5,"browser":6,"edge":7,
"emscripten":8,"component-model":9}
HELPERS="""wb_udiv a b:
  if b is 0
    stop 74
  if b < 0
    if bxor(a,9223372036854775808) >= bxor(b,9223372036854775808)
      return 1
    return 0
  if a >= 0
    return a / b
  q: (bshr(a,1) / b) * 2
  r: a - q * b
  if bxor(r,9223372036854775808) >= bxor(b,9223372036854775808)
    q: q + 1
  return q
wb_urem a b:
  return a - wb_udiv(a,b) * b
wb_sp: 0
wb_stack_end: 0
wb_heap: 0
wb_heap_end: 0
wb_fd: 0
wb_alloc_callback n:
  n: band(n + 15,0 - 16)
  if n < 0 or n > 536870912
    stop 74
  if wb_heap + n > wb_heap_end or wb_heap is 0
    size: 4194304
    if n > size
      size: band(n + 4095,0 - 4096)
    wb_heap: syscall(9,0,size,3,34,0 - 1,0)
    if wb_heap < 0
      stop 74
    wb_heap_end: wb_heap + size
  p: wb_heap
  wb_heap: wb_heap + n
  return p
wb_write_callback path ptr n:
  return syscall(1,path,ptr,n,0,0,0)
wb_clone p n:
  q: wb_alloc_callback(n)
  dummy: wb_copy(q,p,n)
  return q
wb_hex p text n:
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
def frontend_policy(core):
 # The combined pure-Sovren writer exceeds the historical dynamic bootstrap
 # buffer before legacy emitters can grow it. Keep this target within the
 # existing fixed-layout ceiling without changing other compiler targets.
 old="    CODE_CAP: 67108864\n"
 new="    CODE_CAP: 268435456\n    code: p3_initial(CODE_CAP)\n"
 if core.count(old)!=1:raise ValueError("dynamic code-capacity initializer changed")
 core=core.replace(old,new,1)
 # The larger writer owns a separate mapping, so release the whole old
 # source/code window rather than retaining the native 64 MiB code slice.
 old_unmap="    syscall(11,arena + 67108864,67108864,0,0,0,0)"
 new_unmap="    syscall(11,arena + 67108864,134217728,0,0,0,0)"
 if core.count(old_unmap)!=1:raise ValueError("native code reservation changed")
 core=core.replace(old_unmap,new_unmap,1)
 core=replace_task(core,"main",lambda body:body.replace("  simd_off: 0\n","  simd_off: 1\n",1).replace("  dummy: dce_scan(nlen)\n","  dummy: dce_scan(nlen)\n  buf_on: 0\n",1))
 core=replace_task(core,"emit_simd",lambda body:body.replace("      dummy: emit_bcopy()\n","      dummy: emit_bcopy()\n      dummy: wb_emit_sse_eq()\n",1))
 # Linux prctl/seccomp cannot install a policy inside a Wasm instance.
 # The engine owns memory isolation and the checked host import surface.
 core=replace_task(core,"emit_coresec",lambda _:"""emit_coresec:
  sec_at: clen
  dummy: emit_hex("f30f1efac3",5)
  return 0
""")
 # Wasm has no Linux auxiliary vector. Retain protected guest frames and
 # seed them from the engine's cryptographic random bridge, failing closed.
 core=replace_task(core,"emit_canary_seed",lambda _:"""emit_canary_seed:
  seed_at: clen
  # Publish one nonzero cookie atomically for shared-memory engine workers.
  dummy: emit_hex("f30f1efa575652514883ec104889e7be0800000031d2b83e0100000f054883f80874074885c074020f0b488b14244885d275020f0b31c0f0480fb115",60)
  dummy: rf_add(canary_data())
  dummy: emit_hex("4883c410595a5e5fc3",9)
  return 0
""")
 return core+"\n"+(ROOT/"tools/fast/wasm_simd.sov").read_text()
def read_core():
 return read_source()
def source_for(variant):
 core=read_core()
 # Static translator handles SSE2, not VEX. This is the existing scalar
 # lowering decision, made by this backend rather than a new user mode.
 core=frontend_policy(core)
 def capture(body):
  needle="  if p3ct_async is 0 and lower_ir_x64() is 1\n"
  if body.count(needle)!=1:raise ValueError("verified IR close seam changed")
  return body.replace(needle,"  dummy: wb_fast_capture()\n"+needle,1)
 core=replace_task(core,"close_task",capture)
 writer="""write_image_fd fd csz dsz:
  fast: wb_fast_write(fd,VARIANT)
  if fast is 1
    return 0
  if fast < 0
    return 1
  hdr: arena + 15732736
  dd: dsz
  if rf_n is 0
    dd: 0
  ro: 0
  if dd > 0
    if dat_mut is 0
      ro: 1
  elf_header(hdr,csz,dd,ro)
  co: DAT_AT
  db: DAT_AT
  rp: 0
  if dd > 0
    if ro is 1
      co: DAT_AT + dd
    if ro is 0
      rp: elf_ro_prefix()
      db: band(DAT_AT + csz + rp + 4095,0 - 4096)
  k: 0
  as long as k < rf_n
    rpos: peek_i64(arena + RF_POS,k * 8)
    roff: peek_i64(arena + RF_OFF,k * 8)
    rv: db + roff - rp
    if roff < rp
      rv: DAT_AT + csz + roff
    poke_i32(code,rpos,rv - co - rpos - 4)
    k: k + 1
  dummy: wb_init()
  total: co + csz
  if dd > 0 and ro is 0
    total: db + dd - rp
  img: wb_alloc_callback(total)
  dummy: wb_zero(img,total)
  dummy: wb_copy(img,hdr,DAT_AT)
  if dd > 0 and ro is 0
    dummy: wb_copy(img + co + csz,dbuf,rp)
    dummy: wb_copy(img + db,dbuf + rp,dd - rp)
  if not
    dummy: wb_copy(img + DAT_AT,dbuf,dd)
  dummy: wb_copy(img + co,code,csz)
  state: wb_alloc_callback(80)
  poke_i64(state,64,VARIANT)
  wb_fd: fd
  result: wb_sov_wasm_backend(state,img,total,fd)
  if result > 0
    return 0
  print peek_i64(state,40)
  print peek_i64(state,48)
  return 1
""".replace("VARIANT",str(variant))
 core=replace_task(core,"write_image_fd",lambda _:writer)
 backend=(ROOT/"tools/fast/wasm_writer.sov").read_text()
 backend=replace_task(backend,"wb_zero",lambda _:"""wb_zero p n:
  i: 0
  as long as i + 8 <= n
    poke_i64(p,i,0)
    i: i + 8
  as long as i < n
    poke_byte(p,i,0)
    i: i + 1
  return 0
""")
 backend=replace_task(backend,"wb_copy",lambda _:"""wb_copy dest source n:
  i: 0
  as long as i + 8 <= n
    poke_i64(dest,i,peek_i64(source,i))
    i: i + 8
  as long as i < n
    poke_byte(dest,i,peek_byte(source,i))
    i: i + 1
  return 0
""")
 # Reuse the adapter's exact bytes through a bounded lazy initializer.
 init=backend[backend.index("wb_init:"):].splitlines()
 chunks=[];active=False
 for line in init:
  if line.startswith("  wb_g_wasm_component_prefix:") or line.startswith("  wb_g_wasm_component_suffix:"):active=True
  elif active and not line.startswith("  dummy: wb_hex("):active=False
  if active:chunks.append(line)
 if len(chunks)<300:raise ValueError("component adapter initialization seam changed")
 lazy="wf_component_init:\n"+"\n".join(chunks)+"\n  return 0\n"
 return core+"\n"+HELPERS+"\n"+backend+"\n"+(ROOT/"tools/fast/wasm_ir.sov").read_text()+"\n"+lazy

def build(profile,output):
 source=source_for(PROFILES[profile])
 with tempfile.TemporaryDirectory(prefix="sov8-wasm-build-") as td:
  p=Path(td)/"compiler.sov";p.write_text(source)
  stage_relative_includes(ROOT/"tools/fast/native_core.sov",td,source)
  subprocess.run(["timeout","-k","2s","15s",str(ROOT/"compilers/linux/compiler"),str(p),"-o",str(output),"--unsafe","--allow-fs"],cwd=ROOT,check=True)
 return dict(profile=profile,variant=PROFILES[profile],source_sha256=hashlib.sha256(source.encode()).hexdigest(),driver_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),driver_bytes=output.stat().st_size,direct_sov_writer=True,lowering="maintained frontend, in-memory static x86 lowering, pure .sov Wasm binary encoding")
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("profile",choices=PROFILES);ap.add_argument("-o",required=True,type=Path);a=ap.parse_args()
 print(json.dumps(build(a.profile,a.o),indent=2))
if __name__=="__main__":main()
