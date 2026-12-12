#!/usr/bin/env python3
"""Fresh-process gates for the native pure-Sovren Wasm writer. No result cache."""
from pathlib import Path
import argparse,hashlib,json,os,resource,shutil,statistics,subprocess,tempfile,time
import build_wasm_direct
from port_wasm import build_driver
from build_shared import replace_task
ROOT=Path(__file__).resolve().parents[2]
# The atomic instruction gate uses a reserved, in-bounds guest page. It does
# not infer Linux allocator/TLS compatibility from an opcode test.
FIXTURES={
"empty":("main:\n    return 0\n",""),
"hello":("main:\n    print 42\n    return 0\n","42\n"),
"loop":("sum n:\n    i: 0\n    total: 0\n    as long as i < n\n        total: total + i\n        i: i + 1\n    return total\nmain:\n    print sum(10)\n    return 0\n","45\n"),
"mutable":("g: 0\nmain:\n    g: 42\n    print g\n    return 0\n","42\n"),
"integer_edges":("main:\n    print 0 - 9223372036854775807 - 1\n    print 9223372036854775807\n    return 0\n","-9223372036854775808\n9223372036854775807\n"),
"first_return":("main:\n    return 0\n    return 42\n",""),
"atomics":("main:\n    p: 80000000\n    poke_i64(p,0,40)\n    print atomic_add(p,2)\n    print peek_i64(p,0)\n    return 0\n","40\n42\n"),
"concurrent_atomics":("main:\n    i: 0\n    as long as i < 1000\n        old: atomic_add(117440512,1)\n        i: i + 1\n    return 0\n",""),
"simd":('main:\n    unsafe:\n        p: _sov_alloc(32)\n        i: 0\n        as long as i < 16\n            poke_byte(p,i,97 + i)\n            i: i + 1\n        poke_byte(p,16,0)\n        print simd_eq(as text p,"abcdefghijklmnop")\n        print simd_eq(as text p,"abcdefghijklmnoq")\n        print simd_eq("a","ab")\n        print simd_eq("","")\n',"1\n0\n0\n1\n")}
def run(args,**kw):
 p=subprocess.run(["timeout","-k","2s","15s",*map(str,args)],cwd=ROOT,capture_output=True,**kw)
 if p.returncode:raise AssertionError((list(map(str,args)),p.returncode,p.stdout.decode(errors="replace")[-2000:],p.stderr.decode(errors="replace")[-2000:]))
 return p.stdout
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("profile",choices=build_wasm_direct.PROFILES);ap.add_argument("--output",type=Path,required=True);ap.add_argument("--export-dir",type=Path);a=ap.parse_args()
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 with tempfile.TemporaryDirectory(prefix="sov8-wasm-gate-") as td:
  d=Path(td)
  for label in ("library","tools","compilers"):
   (d/label).symlink_to(ROOT/label,target_is_directory=True)
  driver=d/"compiler";receipt=build_wasm_direct.build(a.profile,driver);oracle=build_driver(d);rows=[]
  reference_source=build_wasm_direct.read_core()
  reference_source=build_wasm_direct.frontend_policy(reference_source)
  (d/"reference.sov").write_text(reference_source)
  frontend=d/"reference-frontend";run([ROOT/"compilers/linux/compiler",d/"reference.sov","-o",frontend,"--unsafe","--allow-fs"])
  receipt["oracle_frontend_source_sha256"]=hashlib.sha256(reference_source.encode()).hexdigest()
  for name,(source,expected) in FIXTURES.items():
   if name in ("atomics","concurrent_atomics") and a.profile!="wasm32-threads-atomics":continue
   if name=="simd" and a.profile!="wasm32-single-instruction-multiple-data":continue
   if name in ("atomics","concurrent_atomics"):
    lines=source.splitlines()
    source=lines[0]+"\n    unsafe:\n"+"\n".join("    "+line for line in lines[1:])+"\n"
   src=d/(name+".sov");src.write_text(source);out=d/(name+".wasm")
   times=[]
   for _ in range(5):
    before=time.perf_counter_ns();run([driver,src,"-o",out]);times.append((time.perf_counter_ns()-before)/1e6)
    blob=out.read_bytes()
    if _==0:first=blob
    assert blob==first,"nondeterministic output"
   if a.profile=="webassembly-text":
    assert blob.startswith(b"(module")
    raw=d/(name+"-core.wasm");run(["wat2wasm","--enable-all",out,"-o",raw])
   elif a.profile=="component-model":
    assert blob.startswith(b"\0asm\x0d\0\x01\0");raw=None
    validator=shutil.which("wasm-tools")
    if not validator:raise AssertionError("component-aware wasm-tools validator required on PATH")
    run([validator,"validate",out])
   else:
    assert blob.startswith(b"\0asm\x01\0\0\0");raw=out
   if raw:run(["wasm-validate","--enable-all",raw])
   fast=b'(export "main"' in run(["wasm-tools","print",out]) if a.profile!="webassembly-text" else b'(export "main"' in blob
   if name=="empty" and a.profile not in ("component-model","webassembly-text"):assert fast and raw.stat().st_size<=200,raw.stat().st_size
   reference=d/"reference.wasm"
   if not fast:
    elf=d/"reference.elf";run([frontend,src,"-o",elf])
    run([oracle,elf,reference,build_wasm_direct.PROFILES[a.profile]])
    if reference.read_bytes()!=blob:
     debug=ROOT/"work/tmp/wasm-diff";debug.mkdir(parents=True,exist_ok=True)
     (debug/"direct.wasm").write_bytes(blob);shutil.copy2(reference,debug/"oracle.wasm");shutil.copy2(elf,debug/"input.elf");shutil.copy2(src,debug/"input.sov")
    assert reference.read_bytes()==blob,("typed .sov lowering differs from independent C oracle",name,len(blob),reference.stat().st_size)
   row=dict(fixture=name,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),expected_stdout=expected,
            median_ms=statistics.median(times),fresh_process_ms=times,valid=True,validator="wasm-tools component validator" if a.profile=="component-model" else "WABT --enable-all",semantic_ir_constant_lowering=bool(fast),c_oracle_byte_equal=not bool(fast),native_verified=False)
   if raw and name in ("atomics","concurrent_atomics","simd"):
    wat=run(["wasm2wat","--enable-all",raw]);needle=b".atomic." if name!="simd" else b"v128."
    assert needle in wat,(name,"required instruction family absent")
    row["required_instruction_family"]=needle.decode()
   rows.append(row)
   if a.export_dir:
    a.export_dir.mkdir(parents=True,exist_ok=True);shutil.copy2(out,a.export_dir/(a.profile+"--"+name+(".wat" if a.profile=="webassembly-text" else ".wasm")))
  destination=ROOT/"compilers/webassembly"/a.profile/"compiler"
  assert driver.read_bytes()==destination.read_bytes(), "installed Wasm driver differs from repeated construction"
 receipt.update(date="2026-11-28",rows=rows,scope="Typed C-oracle byte equality, deterministic emission, WABT core validation; engine results recorded separately")
 a.output.write_text(json.dumps(receipt,indent=2)+"\n");print(a.profile+": direct .sov writer gates passed")
if __name__=="__main__":main()
