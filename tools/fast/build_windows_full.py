#!/usr/bin/env python3
"""One PE writer policy: retain minimal programs, link reachable Windows services.

The hosted compiler is built by this same cross compiler from this complete
derived Sovren source. Neither shipping driver invokes a C compiler/linker.
"""
from pathlib import Path
import argparse,hashlib,json,re,struct,subprocess,sys,tempfile
from build_shared import replace_task
from build_foreign import source_for
import build_windows_direct as minimal
import windows_cfg
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
from build_windows_port import KERNEL
def run(args,**kw):
 return subprocess.run(["timeout","-k","2s","15s",*map(str,args)],cwd=ROOT,check=True,**kw)
def full_metadata():
 groups=[("kernel32.dll",KERNEL),("advapi32.dll",["SystemFunction036"])]
 slots=sum(len(ns)+1 for _,ns in groups);ilt=64;iat=ilt+slots*8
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
 fixnames=["wp_api_syscall","wp_state_syscall","wp_api_start","wp_state_start","wp_state_veh"]
 fixes=sorted((symbols[n],2000 if "_api_" in n else 2001) for n in fixnames)
 text="emit_windows_full:\n  sec_at: clen + "+str(symbols["wp_syscall_entry"])+"\n"
 text+="  pe_cfg_veh: clen + "+str(symbols["wp_veh_entry"])+"\n"
 text+="  poke_i64(arena,500008,clen + "+str(symbols["wp_start_entry"])+")\n"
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
 return "# Windows process-local runtime; Linux BPF sandbox and native threads are unavailable.\n"+replace_task(text,"_sov_startup",startup)

def process_tls(core):
 # Keep Windows' GS/TEB intact. The supported single-thread runtime owns an
 # image-local state pointer; unsupported thread creation is diagnosed.
 core=core.replace('"tools/fast/rt.sov"','"compilers/windows/rt.sov"')
 core="windows_tls_cell: 0\n"+core+"""
windows_tls_data:
  if windows_tls_cell is 0
    windows_tls_cell: dcell() + 1
  dat_mut: 1
  return windows_tls_cell - 1
"""
 core=replace_task(core,"ex_tls_decl",lambda _:"ex_tls_decl id q n:\n  return 0\n")
 core=replace_task(core,"nt_hot_offset",lambda _:"nt_hot_offset off:\n  return 0 - 1\n")
 core=replace_task(core,"nt_spawn",lambda _:"nt_spawn:\n  return tx_error()\n")
 core=replace_task(core,"ex_tls_load",lambda _:"""ex_tls_load offset:
  hi: 1
  dummy: ld_abs(windows_tls_data())
  dummy: w3(72,139,128)
  poke_i32(code,clen,offset)
  clen: clen + 4
  ex_k: 0
  return 0
""")
 core=replace_task(core,"ex_tls_store",lambda _:"""ex_tls_store offset:
  hi: 1
  dummy: w3(73,137,195)
  dummy: ld_abs(windows_tls_data())
  dummy: w3(76,137,152)
  poke_i32(code,clen,offset)
  clen: clen + 4
  dummy: w3(76,137,216)
  return 0
""")
 def bridge(body):
  at=body.index("\n")+1
  wrapper="""  tls_start: clen
  dummy: emit_hex("483d9e000000",6)
  tls_other: jnz_f()
  dummy: emit_hex("4881ff01100000",7)
  tls_bad: jnz_f()
  dummy: emit_hex("488935",3)
  dummy: rf_add(windows_tls_data())
  dummy: emit_hex("31c0c3",3)
  dummy: patch_at(tls_bad)
  dummy: emit_hex("48c7c0daffffffc3",8)
  dummy: patch_at(tls_other)
"""
  body=body[:at]+wrapper+body[at:]
  for indent,name in (("    ","emit_windows_full"),("  ","emit_windows_minimal")):
   old=indent+"return "+name+"()\n"
   assert body.count(old)==1
   body=body.replace(old,indent+"dummy: "+name+"()\n"+indent+"sec_at: tls_start\n"+indent+"return 0\n",1)
  return body
 return replace_task(core,"emit_target_bridge",bridge)

def source(d):
 assert (ROOT/"compilers/windows/rt.sov").read_text()==runtime_source(),"stale Windows runtime source"
 mintask,minraw=minimal.bridge(d)
 outputtask,outputraw=minimal.bridge(d,memory_services=False)
 fulltask,fullraw=full_bridge(d)
 dispatch="""emit_target_bridge:
  if peek_i64(arena,500000) is 1
    return emit_windows_full()
  return emit_windows_minimal()
"""
 core=source_for("sovrenos",dispatch)
 # Flatten maintained compiler includes before moving the derived source to a
 # temporary build directory or a native Windows bootstrap checkout.
 core=re.sub(r"^include ([^\n]+)$",lambda m:(ROOT/"tools/fast"/m[1]).read_text(),core,flags=re.M)

 core=windows_cfg.instrument(process_tls(core))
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
  poke_i64(arena,500000,0)
  if need_rt > 0 or pe_has("main ",5) is 1
    poke_i64(arena,500000,1)
  dummy: target_hex("4883ec08",8)
  if peek_i64(arena,500000) is 1
    poke_byte(code,clen,232)
    clen: clen + 1
    poke_i64(arena,500016,clen)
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
  return body.replace(seam,seam+"""  if peek_i64(arena,500000) is 1
    sf: peek_i64(arena,500016)
    poke_i32(code,sf,peek_i64(arena,500008) - sf - 4)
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
  if peek_i64(arena,500000) is 1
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
def build(output,source_output=None,native_output=None):
 with tempfile.TemporaryDirectory(prefix="sov8-win-full-") as td:
  d=Path(td);text,receipt=source(d);p=d/"compiler.sov";p.write_text(text)
  run([ROOT/"compilers/linux/compiler",p,"-o",output,"--unsafe"])
  if source_output:source_output.write_text(text)
  if native_output:run([output,p,"-o",native_output,"--unsafe","--allow-fs"])
 receipt.update(source_sha256=hashlib.sha256(text.encode()).hexdigest(),compiler_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
 if native_output:receipt.update(native_compiler_sha256=hashlib.sha256(native_output.read_bytes()).hexdigest(),native_compiler_bytes=native_output.stat().st_size)
 return receipt
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("-o",required=True,type=Path);ap.add_argument("--source-output",type=Path);ap.add_argument("--native-output",type=Path);a=ap.parse_args()
 print(json.dumps(build(a.o,a.source_output,a.native_output),indent=2))
if __name__=="__main__":main()
