#!/usr/bin/env python3
"""Exact backend and modular-core generations, semantics and protections."""
from pathlib import Path
import argparse,hashlib,json,os,re,resource,shutil,statistics,subprocess,tempfile,time
import pack_compiler
from driver_packs import backend, CORE_SOURCES
from agent8_backend_gate import elf
ROOT=Path(__file__).resolve().parents[2]
def run(args,**kw):
 p=subprocess.run(['timeout','-k','2s','15s',*map(str,args)],cwd=ROOT,capture_output=True,**kw)
 if p.returncode:raise AssertionError((list(map(str,args)),p.returncode,p.stdout,p.stderr))
 return p
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True,type=Path);a=ap.parse_args()
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 compiler=ROOT/'compilers/linux/compiler'
 with tempfile.TemporaryDirectory(prefix='sov8-envelope-gate-') as td:
  d=Path(td);raw=d/'raw';run([compiler,ROOT/'tools/fast/native_core.sov','-o',raw,'--unsafe','--allow-fs'])
  reference=raw.read_bytes();gen=d/'raw2';run([raw,ROOT/'tools/fast/native_core.sov','-o',gen,'--unsafe','--allow-fs']);assert gen.read_bytes()==reference
  previous=compiler.read_bytes()
  assert backend().read_bytes()==reference
  assert pack_compiler.unpack(compiler)==previous
  core_raw=d/'core-raw';run([raw,ROOT/CORE_SOURCES['linux-x64'],'-o',core_raw,'--unsafe','--allow-fs','--driver-core'])
  assert core_raw.read_bytes()==previous
  packed=d/'packed';receipt=pack_compiler.pack(previous,packed)
  receipt.update(backend_bytes=len(reference),backend_sha256=hashlib.sha256(reference).hexdigest())
  assert receipt['format']=='flat-elf' and receipt['runtime_decoder'] is False
  assert packed.read_bytes()==previous,'flat core package must retain every raw byte'
  proof=elf(packed,62);assert proof['wx'] and proof['nx_stack'] and proof['pie']
  # Every raw generation stays exact; every complete build stage is reproduced.
  for i in range(3):
   gen=d/('gen'+str(i));run([packed,ROOT/'tools/fast/native_core.sov','-o',gen,'--unsafe','--allow-fs'])
   assert gen.read_bytes()==reference,('raw fixed point changed',i)
   core_gen=d/('core-gen'+str(i));run([gen,ROOT/CORE_SOURCES['linux-x64'],'-o',core_gen,'--unsafe','--allow-fs','--driver-core'])
   again=d/('packed'+str(i));pack_compiler.pack(core_gen.read_bytes(),again)
   assert again.read_bytes()==packed.read_bytes(),('envelope fixed point changed',i)
  rows=[]
  for name,source,args in (
   ('hello',(ROOT/'tools/fast/fixtures/rollout_hello.sov').read_text(),[]),
   ('argv','main argc argv:\n    print argc\n    unsafe:\n        print as text peek_ptr(argv,1)\n    return 0\n',['alpha beta']),
   ('mutable','g: 0\nmain:\n    g: 42\n    print g\n    return 0\n',[]),
   ('library','use num\nmain:\n    unsafe:\n        print num_text(42)\n    return 0\n',[])):
   src=d/(name+'.sov');src.write_text(source);times=[]
   for cc in (raw,packed):
    out=d/(name+cc.name);run([cc,src,'-o',out]);result=run([out,*args])
    if cc==raw:expected=out.read_bytes();stdout=result.stdout
    else:assert out.read_bytes()==expected and result.stdout==stdout
    samples=[]
    for _ in range(7):
     t=time.perf_counter_ns();run([cc,src,'-o',out]);samples.append((time.perf_counter_ns()-t)/1e6)
    times.append(dict(compiler=cc.name,fresh_process_ms=samples,median_ms=statistics.median(samples)))
   rows.append(dict(fixture=name,stdout=stdout.decode(),image_sha256=hashlib.sha256(expected).hexdigest(),image_bytes=len(expected),timings=times))
  trace=d/'trace';out=d/'traced-image'
  run(['strace','-f','-o',trace,'-e','trace=mmap,mprotect,openat,open,creat,execve,execveat,memfd_create',packed,ROOT/'tools/fast/fixtures/rollout_hello.sov','-o',out])
  t=trace.read_text();assert not re.search(r'PROT_(?:WRITE\|PROT_EXEC|EXEC\|PROT_WRITE)',t)
  assert t.count('execve(')==1 and t.count('execveat(')==1 and str(backend()) in t and 'memfd_create(' not in t
  writes=[line for line in t.splitlines() if re.search(r'\b(open|openat|creat)\(',line) and re.search(r'O_WRONLY|O_RDWR|O_CREAT',line)]
  assert writes and all(str(out) in line for line in writes),writes
  receipt.update(schema=1,date='2026-11-27',fixed_point=True,raw_fixed_point_generations=3,envelope_fixed_point_generations=3,fixtures=rows,syscall_trace_sha256=hashlib.sha256(t.encode()).hexdigest(),runtime_write_opens=writes,runtime_wx_violations=0,backend_runtime_execs=1,unexpected_runtime_execs=0)
 a.output.write_text(json.dumps(receipt,indent=2)+'\n');print('Modular core: '+str(receipt['bytes'])+' B; raw and envelope fixed points, semantics, W^X/PIE/NX and no disk intermediates passed')
if __name__=='__main__':main()
