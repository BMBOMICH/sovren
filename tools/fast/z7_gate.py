#!/usr/bin/env python3
"""Rebuild all ten Wasm profiles and verify native timing and engine semantics."""
from pathlib import Path
import argparse,hashlib,json,os,statistics,subprocess,tempfile,time
import build_wasm_direct
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def command(args,**kw):
 return subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,text=True,timeout=60,env=dict(os.environ,NODE_NO_WARNINGS="1"),**kw)
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",type=Path,required=True);a=ap.parse_args()
 affinity=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{affinity[-1]})
 profiles=[];engines=[];baseline=[]
 with tempfile.TemporaryDirectory(prefix="sovren-z7-") as td:
  d=Path(td);stage=d/"images";stage.mkdir()
  for profile in build_wasm_direct.PROFILES:
   report=d/(profile+".json")
   p=command(["python3","-B",ROOT/"tools/fast/agent8_wasm_direct_gate.py",profile,"--output",report,"--export-dir",stage])
   assert p.returncode==0,(profile,p.stdout,p.stderr[-2000:])
   rec=json.loads(report.read_text());profiles.append(rec)
   source=d/"hello.sov";source.write_text("main:\n    print 42\n    return 0\n")
   rel="compilers/webassembly/"+profile+"/compiler"
   old=d/"baseline-compiler";old.write_bytes(subprocess.check_output(["git","show","HEAD:"+rel],cwd=ROOT));old.chmod(0o755)
   dest=d/"before.wasm";times=[]
   for _ in range(5):
    t=time.perf_counter_ns();b=command([old,source,"-o",dest]);times.append((time.perf_counter_ns()-t)/1e6)
   baseline.append(dict(profile=profile,driver_sha256=sha(old),bytes=dest.stat().st_size if dest.exists() else None,rc=b.returncode,median_ms=statistics.median(times),samples_ms=times))
   for row in rec["rows"]:
    fixture=row["fixture"];image=stage/(profile+"--"+fixture+(".wat" if profile=="webassembly-text" else ".wasm"));raw=image
    if profile=="webassembly-text":
     raw=image.with_suffix(".wasm");v=command(["wat2wasm","--enable-all",image,"-o",raw]);assert v.returncode==0,v.stderr
    cmd=["wasmtime","run",raw] if profile=="component-model" else ["node",ROOT/"tools/fast/agent8_wasm_engine.mjs","--child",ROOT,raw]
    e=command(cmd);assert e.returncode==0 and e.stdout==row["expected_stdout"] and e.stderr=="",(profile,fixture,e.returncode,e.stdout,e.stderr)
    engines.append(dict(profile=profile,fixture=fixture,engine=cmd[0],image_sha256=sha(image),passed=True))
    if fixture=="concurrent_atomics":
     c=command(["node",ROOT/"tools/fast/agent8_wasm_engine.mjs","--concurrent",ROOT,raw]);assert c.returncode==0,(c.stdout,c.stderr)
     engines[-1]["concurrent"]=json.loads(c.stdout)
   hello=next(x for x in rec["rows"] if x["fixture"]=="hello")
   # Performance measures the actual native compiler, separately from the
   # timeout supervisor used by functional tests.
   driver=ROOT/rel;native=d/"native-hello.wasm";native_times=[]
   for _ in range(31):
    native.unlink(missing_ok=True)
    t=time.perf_counter_ns()
    built=subprocess.run([str(driver),str(source),"-o",str(native)],cwd=ROOT,capture_output=True,check=True)
    native_times.append((time.perf_counter_ns()-t)/1e6)
    if built.stdout or built.stderr or sha(native)!=hello["sha256"]:
     raise RuntimeError("complete Wasm hello image or build streams differ")
   rec["hello_native_process"]={"samples_ms":native_times,"median_ms":statistics.median(native_times),"timing_role":"diagnostic_only","image_sha256":sha(native)}
   # Preserve scheduler outliers without discarding successful functional evidence.
   print(profile,hello["bytes"],round(statistics.median(native_times),3),flush=True)
  # A missing entropy service must trap before the protected guest runs.
  code="""import fs from 'node:fs';import {Runtime,MemoryFS} from './tools/wasm/sovren-runtime.mjs';class Refuse extends Runtime{syscall(...a){if(a[1]===318n)return -38n;return super.syscall(...a)}}const r=await new Refuse({filesystem:new MemoryFS()}).instantiate(fs.readFileSync(process.argv[1]));try{await r.run([]);process.exit(8)}catch(e){if(!(e instanceof WebAssembly.RuntimeError))throw e}"""
  negative=command(["node","--input-type=module","-e",code,stage/"wasm32-unknown-unknown--loop.wasm"])
  assert negative.returncode==0,(negative.stdout,negative.stderr)
 files=["tools/fast/native_core.sov","tools/fast/borrow_check.sov","tools/fast/float_narrow.sov","tools/fast/build_wasm_direct.py","tools/fast/wasm_ir.sov","tools/fast/agent8_wasm_direct_gate.py","tools/fast/wasm_writer.sov","tools/wasm/sovren-runtime.mjs"]
 if len(profiles)!=10 or not engines:raise RuntimeError("incomplete Wasm population")
 receipt=dict(schema=1,item="Z7",date="2026-11-28",status="PASS",base_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),cpu_pin=affinity[-1],sources={f:sha(ROOT/f) for f in files},profiles=profiles,baseline=baseline,engine_rows=engines,entropy_refusal_passed=True,timing_scope="31 fresh native Linux x86-64 compiler processes for hello, excluding the functional timeout supervisor, on one pinned WSL2 logical CPU. All samples retained. Timing is diagnostic only.",security="Host PIE/NX/W^X/CET and guest canaries retained. Engine cryptographic random initializes a nonzero cookie atomically for shared-memory workers; entropy refusal traps. Kernel prctl/seccomp is inapplicable inside Wasm; engine isolation and checked imports own that boundary.",limits=["The atomic opcode fixture uses reserved guest memory independent of Linux allocator/TLS startup; full Linux allocator startup on Wasm is not certified."])
 a.output.write_text(json.dumps(receipt,indent=2)+"\n")
 print("Verified",len(profiles),"profiles and",len(engines),"engine fixtures")
if __name__=="__main__":main()
