#!/usr/bin/env python3
"""One PE writer policy: retain minimal programs, link reachable Windows services.

The hosted compiler is built by this same cross compiler from this complete
derived Sovren source. Neither shipping driver invokes a C compiler/linker.
"""
from pathlib import Path
import argparse,hashlib,json,re,struct,subprocess,sys,tempfile
from build_shared import replace_task
from build_foreign import completed_output, fresh_output, source_for
import build_windows_direct as minimal
import windows_cfg
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
from build_windows_port import KERNEL
def run(args,**kw):
 return subprocess.run(["timeout","-k","2s","15s",*map(str,args)],cwd=ROOT,check=True,**kw)
def full_metadata():
 groups=[("kernel32.dll",KERNEL),
         ("api-ms-win-core-synch-l1-2-0.dll",["WaitOnAddress","WakeByAddressSingle","WakeByAddressAll"]),
         ("advapi32.dll",["SystemFunction036","ConvertStringSecurityDescriptorToSecurityDescriptorA","SetKernelObjectSecurity"])]
 slots=sum(len(ns)+1 for _,ns in groups);ilt=((len(groups)+1)*20+7)//8*8;iat=ilt+slots*8
 raw=bytearray(iat+slots*8);pointers={};index=0
 for gi,(dll,names) in enumerate(groups):
  dn=len(raw);raw+=dll.encode()+b"\0"
  if len(raw)&1:raw+=b"\0"
  pointers[gi*20]=ilt+index*8;pointers[gi*20+12]=dn;pointers[gi*20+16]=iat+index*8
  for name in names:
   off=len(raw);raw+=b"\0\0"+name.encode()+b"\0"
   if len(raw)&1:raw+=b"\0"
   pointers[ilt+index*8]=off;pointers[iat+index*8]=off;index+=1
  index+=1
 reloc=(len(raw)+3)//4*4;raw+=bytes(reloc-len(raw))+struct.pack("<III",0,12,0)
 state=(len(raw)+7)//8*8;raw+=bytes(state+8-len(raw))
 text="pe_metadata_full p base:\n"
 for i in range(0,len(raw),240):
  h=raw[i:i+240].hex();text+='  dummy: pe_hex(p + '+str(i)+',"'+h+'",'+str(len(h))+')\n'
 for off,value in sorted(pointers.items()):text+="  poke_i32(p,"+str(off)+",base + "+str(value)+")\n"
 return text+"  return 0\n",len(raw),reloc,iat,slots*8,state
def full_bridge(d):
 flags=["-Os","-fPIC","-fvisibility=hidden","-ffreestanding","-fno-builtin",
 "-fno-stack-protector","-fno-asynchronous-unwind-tables","-fno-unwind-tables",
 "-fno-jump-tables","-fno-tree-switch-conversion","-fcf-protection=none",
 "-mno-red-zone","-mgeneral-regs-only","-fno-tree-loop-distribute-patterns"]
 for src,out in [("native_windows_runtime.c","full-runtime.o"),("native_windows_entry.S","full-entry.o")]:
  run(["gcc","-c",ROOT/"tools"/src,"-o",d/out,*flags],capture_output=True)
 (d/"full.ld").write_text("SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }")
 run(["ld","-T",d/"full.ld","-o",d/"full.elf",d/"full-entry.o",d/"full-runtime.o"],capture_output=True)
 assert not run(["nm","-u",d/"full.elf"],capture_output=True).stdout.strip()
 assert b"There are no relocations" in run(["readelf","-r",d/"full.elf"],capture_output=True).stdout
 symbols={v[2]:int(v[0],16) for line in run(["nm","-n",d/"full.elf"],capture_output=True,text=True).stdout.splitlines() if len(v:=line.split())==3}
 run(["objcopy","-O","binary","-j",".blob",d/"full.elf",d/"full.bin"])
 raw=(d/"full.bin").read_bytes()
 fixnames=["wp_api_syscall","wp_state_syscall","wp_api_start","wp_state_start","wp_state_veh","wp_cfg_thread","wp_cfg_signal"]
 fixes=sorted((symbols[n],3001 if "_cfg_" in n else 2000 if "_api_" in n else 2001) for n in fixnames)
 text="emit_windows_full:\n  sec_at: clen + "+str(symbols["wp_syscall_entry"])+"\n"
 text+="  pe_cfg_veh: clen + "+str(symbols["wp_veh_entry"])+"\n"
 text+="  pe_cfg_thread: clen + "+str(symbols["wp_thread_entry"])+"\n"
 text+="  pe_full_start: clen + "+str(symbols["wp_start_entry"])+"\n"
 pos=0
 for at,index in [*fixes,(len(raw),None)]:
  while pos<at:
   end=min(pos+240,at);h=raw[pos:end].hex();text+='  dummy: target_hex("'+h+'",'+str(len(h))+')\n';pos=end
  if index is not None:
   assert raw[at:at+4]==bytes(4);text+="  rf_add(0 - "+str(index)+")\n";pos+=4
 return text+"  return 0\n",raw
SCANNER="""pe_has word n:
  i: 0
  as long as i + n <= slen
    j: 0
    as long as j < n and peek_byte(src,i + j) is peek_byte(word,j)
      j: j + 1
    if j is n
      return 1
    i: i + 1
  return 0
"""
def runtime_source():
 text=(ROOT/"tools/fast/rt.sov").read_text()
 def startup(body):
  for old in ("""        if syscall(157, 4, 0, 0, 0, 0, 0) is not 0
            syscall(231, 79, 0, 0, 0, 0, 0)
            return 0 - 1
""", """        if _sov_seccomp() is not 0
            syscall(231, 79, 0, 0, 0, 0, 0)
            return 0 - 1
"""):
   assert body.count(old)==1
   body=body.replace(old,"",1)
  return body
 text=replace_task(text,"_sov_startup",startup)
 # Native Windows threads own their kernel-created guarded stacks and handles.
 text=replace_task(text,"_sov_entry",lambda body:body.replace(
  "        syscall(60, 0, 0, 0, 0, 0, 0)\n", ""))
 text=replace_task(text,"_sov_spawn",lambda _:"""_sov_spawn d:
    unsafe:
        if d is 0
            d: _sov_ntmem(4096)
            poke_i64(d, 104, 8245933069871837011)
            return d
        if peek_i64(d, 104) is not 8245933069871837011
            return _sov_ntdie()
        tid: syscall(65539, peek_i64(d, 120), d, 0, 0, 0, 0)
        if tid < 0
            return _sov_ntdie()
        return d
""")
 def joined(body):
  begin=body.index("        tid: atomic_load(d)\n")
  end=body.index("        tls: _sov_tls_base()\n",begin)
  return body[:begin]+"""        if syscall(65540, d, 0, 0, 0, 0, 0) is not 0
            return _sov_ntdie()
        value: peek_i64(d, 16)
"""+body[end:]
 text=replace_task(text,"_sov_joinx",joined)
 return "# Windows native threads, TLS slots and address-based waits; Linux BPF policy is OS-specific.\n"+text

def process_tls(core):
 # Win32 TLS owns allocator/exception state. Keep Windows' GS/TEB untouched.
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
 core=core.replace('"tools/fast/rt.sov"','"compilers/windows/rt.sov"')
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
 core=replace_task(core,"nt_hot_tls",lambda _:"""nt_hot_tls offset reg store:
  if store is 1
    if reg is 0
      return ex_tls_store(offset)
    dummy: emit_hex("504889c8",4)
    dummy: ex_tls_store(offset)
    dummy: emit_hex("58",1)
    return 0
  if reg is 0
    return ex_tls_load(offset)
  dummy: emit_hex("50",1)
  dummy: ex_tls_load(offset)
  if reg is 1
    dummy: emit_hex("4889c1",3)
  if reg is 2
    dummy: emit_hex("4889c2",3)
  if reg is 8
    dummy: emit_hex("4989c0",3)
  dummy: emit_hex("58",1)
  return 0
""")
 # Retain the ordinary spawn parser, type/effect checks and entry rooting.
 # The runtime selects Win32 CreateThread and a kernel-handle join.
 def bridge(body):
  at=body.index("\n")+1
  body=body[:at]+"  tls_start: clen\n"+body[at:]
  for indent,name in (("    ","emit_windows_full"),("  ","emit_windows_minimal")):
   old=indent+"return "+name+"()\n"
   assert body.count(old)==1
   body=body.replace(old,indent+"dummy: "+name+"()\n"+indent+"sec_at: tls_start\n"+indent+"dummy: windows_tls_patch()\n"+indent+"return 0\n",1)
  return body
 return replace_task(core,"emit_target_bridge",bridge)

def source(d):
 assert (ROOT/"compilers/windows/rt.sov").read_text()==runtime_source(),"stale Windows runtime source"
 mintask,minraw=minimal.bridge(d)
 outputtask,outputraw=minimal.bridge(d,memory_services=False)
 fulltask,fullraw=full_bridge(d)
 dispatch="""emit_target_bridge:
  if pe_full_required is 1
    return emit_windows_full()
  return emit_windows_minimal()
"""
 core=source_for("sovrenos",dispatch)
 # Compiler state must not occupy the growable parser/IR scratch slab.
 core="pe_full_required: 0\npe_full_start: 0\npe_full_fix: 0\n"+core
 # Flatten maintained compiler includes before moving the derived source to a
 # temporary build directory or a native Windows bootstrap checkout.
 core=re.sub(r"^include ([^\n]+)$",lambda m:(ROOT/"tools/fast"/m[1]).read_text(),core,flags=re.M)

 # Windows source paths use both separators, including UNC checkouts.
 core=replace_task(core,"dir_of",lambda body:body.replace(
  "if peek_byte(p,i) is 47", "if peek_byte(p,i) is 47 or peek_byte(p,i) is 92"))
 core=windows_cfg.instrument(process_tls(core))
 # Tiny strings need only scalar byte loads. Probe each byte before the next
 # one, then retain the complete CPU/OS dispatch for longer strings. In hosted
 # VMs repeated CPUID dominates public concatenate/length allocation loops.
 def short_strlen(body):
  needle="  at: clen\n"
  assert body.count(needle)==1
  return body.replace(needle,needle+'''  if fallback is vsl_addr
    dummy: emit_hex("31c0",2)
    short_i: 0
    as long as short_i < 16
      if short_i is 0
        dummy: emit_hex("803f00",3)
      if not
        dummy: emit_hex("807f",2)
        poke_byte(code,clen,short_i)
        clen: clen + 1
        poke_byte(code,clen,0)
        clen: clen + 1
      dummy: emit_hex("7501c3",3)
      dummy: emit_hex("ffc0",2)
      short_i: short_i + 1
''',1)
 core=replace_task(core,"emit_simd_guard",short_strlen)
 # The Linux terminal wipe intrinsic must enter the Windows service bridge.
 # Its assembly leaf erases the final stack without fetching a return address.
 def fault_exit(body):
  lo=body.index('  if kw_is(wp, "rt_fault_exit", 13) is 1\n')
  hi=body.index('  if kw_is(wp,"iabs",4) is 1\n',lo)
  return body[:lo]+"""  if kw_is(wp, "rt_fault_exit", 13) is 1
    hi: 1
    dummy: two_args()
    dummy: emit_hex("4889c74889ce",6)
    dummy: mov_imm(65541)
    dummy: call_at(sec_at)
    dummy: emit_hex("0f0b",2)
    return 0
"""+body[hi:]
 core=replace_task(core,"do_call",fault_exit)
 # Windows enters through its loader rather than a Linux argc/auxv stack.
 # Seed protected frames through the target's SystemFunction036 bridge.
 core=replace_task(core,"emit_canary_seed",lambda _:"""emit_canary_seed:
  seed_at: clen
  dummy: emit_hex("f30f1efa575652b83e010000488d3d",15)
  dummy: rf_add(canary_data())
  dummy: emit_hex("be0800000031d2",7)
  dummy: call_at(sec_at)
  dummy: emit_hex("4883f80875045a5e5fc30f0b",12)
  return 0
""")
 def main(body):
  prefix="""  dummy: hot_endbr()
  pe_full_required: 0
  if need_rt > 0 or pe_has("main ",5) is 1
    pe_full_required: 1
  dummy: target_hex("4883ec08",8)
  if pe_full_required is 1
    poke_byte(code,clen,232)
    clen: clen + 1
    pe_full_fix: clen
    dummy: hole()
    dummy: target_hex("488b38488b7008",14)
  if not
    dummy: target_hex("31ff31f6",8)
  dummy: target_hex("5756",4)
"""
  assert body.count("  dummy: hot_endbr()\n")==1
  body=body.replace("  dummy: hot_endbr()\n",prefix,1)
  old="""    poke_i64(code,clen,2626879823648951112)
    clen: clen+8
    poke_byte(code,clen,8)
    clen: clen+1
"""
  assert old in body
  body=body.replace(old,'    dummy: target_hex("488b7c2408488b3424",18)\n',1)
  old=old[2:].replace("\n    ","\n  ")
  assert old in body;body=body.replace(old,'  dummy: target_hex("5e5f",4)\n',1)
  seam="  emit_prelude()\n"
  assert seam in body
  return body.replace(seam,seam+"""  if pe_full_required is 1
    sf: pe_full_fix
    poke_i32(code,sf,pe_full_start - sf - 4)
""",1)
 core=replace_task(core,"main",main)
 minmeta,minsize,minreloc=minimal.metadata()
 fullmeta,fullsize,fullreloc,fulliat,fulliatsize,state=full_metadata()
 template=(ROOT/"tools/fast/windows_writer.sov").read_text()
 def writer(name,size,reloc,iat,full=False):
  w=windows_cfg.writer(template,size).replace("write_image_fd fd","write_image_"+name+" fd",1)
  w=w.replace("pe_metadata(","pe_metadata_"+name+"(")
  fix="\n".join("    if off is 0 - "+str(i+1)+"\n      off: mb + "+str(at) for i,at in enumerate(minimal.IAT))
  if full:fix="    if off is 0 - 2000\n      off: mb + "+str(iat)+"\n    if off is 0 - 2001\n      off: mb + "+str(state)
  w=w.replace("    PE_IAT_FIXUPS",fix).replace("PE_META_SIZE",str(size)).replace("PE_RELOC_AT",str(reloc))
  w=w.replace("dsz > DATA_CAP - 512","dsz > DATA_CAP - "+str(size+16))
  if full:
   w=w.replace("4096 + mb + 136","4096 + mb + "+str(iat)).replace("poke_i32(hdr,300,72)","poke_i32(hdr,300,"+str(fulliatsize)+")")
  return w
 entry="""write_image_fd fd csz dsz:
  if pe_full_required is 1
    return write_image_full(fd,csz,dsz)
  return write_image_minimal(fd,csz,dsz)
"""
 core=replace_task(core,"write_image_fd",lambda _:entry)
 # Without runtime or an explicit syscall token, generated code only needs
 # output, termination and the mandatory canary entropy service. The lexical
 # test is conservative (comments/strings can only retain extra services).
 # The outer bridge still supplies TLS isolation and the ordinary CFG stubs.
 core+="\n"+mintask.replace("emit_target_bridge:","emit_windows_services:",1)
 core+="\n"+outputtask.replace("emit_target_bridge:","emit_windows_output:",1)
 core+='\nemit_windows_minimal:\n  if pe_has("syscall",7) is 1\n    return emit_windows_services()\n  return emit_windows_output()\n'
 core+="\n"+fulltask+"\n"+SCANNER
 core+="\n"+writer("minimal",minsize,minreloc,minimal.IAT[0])+"\n"+writer("full",fullsize,fullreloc,fulliat,True)
 core+="\n"+minmeta.replace("pe_metadata p base:","pe_metadata_minimal p base:",1)+"\n"+fullmeta
 return core,dict(minimal_bridge_bytes=len(minraw),output_bridge_bytes=len(outputraw),full_bridge_bytes=len(fullraw),full_metadata_bytes=fullsize,full_iat=fulliat,argument_support="Windows UTF-16 command line parsed to UTF-8 argc/argv")
def build(output,source_output=None,native_output=None,*,compiler=None):
 compiler=compiler or ROOT/"compilers/linux/compiler"
 artifacts=[p for p in (output,source_output,native_output) if p is not None]
 if len({p.resolve() for p in artifacts})!=len(artifacts):raise ValueError("compiler outputs and retained source require distinct paths")
 for artifact in artifacts:fresh_output(artifact)
 with tempfile.TemporaryDirectory(prefix="sov8-win-full-") as td:
  d=Path(td);text,receipt=source(d);p=d/"compiler.sov";p.write_text(text)
  run([compiler,p,"-o",output,"--unsafe","--allow-fs"])
  completed_output(output)
  if native_output:
   run([output,p,"-o",native_output,"--unsafe","--allow-fs"])
   completed_output(native_output)
  if source_output:source_output.write_bytes(text.encode())
 receipt.update(source_sha256=hashlib.sha256(text.encode()).hexdigest(),compiler_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
 if native_output:receipt.update(native_compiler_sha256=hashlib.sha256(native_output.read_bytes()).hexdigest(),native_compiler_bytes=native_output.stat().st_size)
 return receipt
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("-o",required=True,type=Path);ap.add_argument("--source-output",type=Path);ap.add_argument("--native-output",type=Path)
 ap.add_argument("--compiler",type=Path,help="explicit Linux host seed; default is the installed launcher");a=ap.parse_args()
 print(json.dumps(build(a.o.absolute(),a.source_output.absolute() if a.source_output else None,a.native_output.absolute() if a.native_output else None,
                        compiler=a.compiler.resolve() if a.compiler else None),indent=2))
if __name__=="__main__":main()
