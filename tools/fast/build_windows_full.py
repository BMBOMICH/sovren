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
def source(d):
 mintask,minraw=minimal.bridge(d)
 fulltask,fullraw=full_bridge(d)
 dispatch="""emit_target_bridge:
  if peek_i64(arena,500000) is 1
    return emit_windows_full()
  return emit_windows_minimal()
"""
 core=source_for("sovrenos",dispatch)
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
  w=template.replace("write_image_fd fd","write_image_"+name+" fd",1)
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
 core+="\n"+mintask.replace("emit_target_bridge:","emit_windows_minimal:",1)+"\n"+fulltask+"\n"+SCANNER
 core+="\n"+writer("minimal",minsize,minreloc,minimal.IAT[0])+"\n"+writer("full",fullsize,fullreloc,fulliat,True)
 core+="\n"+minmeta.replace("pe_metadata p base:","pe_metadata_minimal p base:",1)+"\n"+fullmeta
 return core,dict(minimal_bridge_bytes=len(minraw),full_bridge_bytes=len(fullraw),full_metadata_bytes=fullsize,full_iat=fulliat,argument_support="Windows UTF-16 command line parsed to UTF-8 argc/argv")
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
