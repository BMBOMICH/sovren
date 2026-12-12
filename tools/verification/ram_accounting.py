#!/usr/bin/env python3
"""Separate executable layout, resident pages, stack watermark and compiler-tree RAM."""
import argparse,hashlib,json,os,struct,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'tools/verification'))
from arm64_guest import run_guest
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def layout(p):
 d=Path(p).read_bytes();phoff=struct.unpack_from('<Q',d,32)[0];sz,n=struct.unpack_from('<HH',d,54);segments=[];pages=set()
 for i in range(n):
  row=struct.unpack_from('<IIQQQQQQ',d,phoff+i*sz);kind,flags,offset,vaddr,_,filesz,memsz,align=row
  if kind==1:
   ids=list(range(vaddr//4096,(vaddr+memsz+4095)//4096));pages.update(ids)
   segments.append(dict(offset=offset,virtual_address=vaddr,file_bytes=filesz,memory_bytes=memsz,flags=flags,page_count=len(ids)))
 return dict(file_bytes=len(d),sha256=sha(p),loadable_pages=len(pages),loadable_segments=segments)
def checked(cmd,**kw):
 p=subprocess.run(list(map(str,cmd)),cwd=R,capture_output=True,timeout=120,**kw)
 if p.returncode:raise RuntimeError((cmd,p.returncode,p.stderr[-1000:]))
 return p
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
 os.environ['SOVREN_ARM64_KERNEL']='/root/sovren-arm64-test-kernel';os.environ['TMPDIR']='/tmp'
 w=a.output.parent/(a.output.stem+'-artifacts');w.mkdir(exist_ok=False)
 assert str(w.resolve()).startswith(('/tmp/','/var/tmp/'))
 for cc,name in [('gcc','trace-x64'),('aarch64-linux-gnu-gcc','trace-arm64')]:
  checked([cc,'-O2','-static','-Wall','-Wextra','-Werror',R/'tools/verification/ram_trace.c','-o',w/name])
 (w/'minimal.sov').write_text('main:\n    return 0\n')
 cc=R/'compilers/linux/compiler';backend=cc
 for name,ss in [('minimal282B',w/'minimal.sov'),('hello4104B',R/'tests/hello.sov')]:
  checked([cc,ss,'-o',w/name])
 rows=[]
 cases=[
  ('minimal282B',[w/'minimal282B'],w/'minimal282B',None),
  ('hello4104B',[w/'hello4104B'],w/'hello4104B',None),
  ('x64core',[cc,R/'tools/fast/native_core.sov','-o',w/'x64core-output','--unsafe','--allow-fs'],cc,cc),
  ('minimal-compiler-tree',[cc,w/'minimal.sov','-o',w/'minimal-build-output'],cc,w/'minimal282B'),
  ('hello-compiler-tree',[cc,R/'tests/hello.sov','-o',w/'hello-build-output'],cc,w/'hello4104B')]
 for name,cmd,image,expected in cases:
  row=dict(name=name,execution='native x86-64 Linux under WSL2',argv=list(map(str,cmd)),layout=layout(image),resident_runs=[],stack_runs=[])
  for mode in (0,1):
   for repeat in range(3 if mode==0 else 1):
    if '-o' in cmd:Path(cmd[cmd.index('-o')+1]).unlink(missing_ok=True)
    out=w/f'{name}-{mode}-{repeat}.json';checked([w/'trace-x64',mode,out,*cmd])
    data=json.loads(out.read_text());assert data['root_rc']==0 and not data['tracer_error']
    if expected:
     target=Path(cmd[cmd.index('-o')+1]);assert target.read_bytes()==Path(expected).read_bytes()
    row['stack_runs' if mode else 'resident_runs'].append(data)
  rows.append(row);print(name,'RSS',max(x['tree_observed_peak']['rss_bytes'] for x in row['resident_runs']),flush=True)
 # The same observer runs as an ordinary guest process, tracing its own child.
 inp={'trace-arm64':w/'trace-arm64','minimal.sov':w/'minimal.sov','tests/hello.sov':R/'tests/hello.sov',
      'compilers/linux/arm64/compiler.arm64':R/'compilers/linux/arm64/compiler.arm64',
      'tools/fast/native_core_arm64.sov':R/'tools/fast/native_core_arm64.sov',
      'tools/fast/rt_arm64.sov':R/'tools/fast/rt_arm64.sov','library/sys.sov':R/'library/sys.sov'}
 ac='/job/compilers/linux/arm64/compiler.arm64'
 commands=[[ac,'minimal.sov','-o','minimal-arm64'],[ac,'tests/hello.sov','-o','hello-arm64']]
 exports=['minimal-arm64','hello-arm64']
 guestcases=[
  ('ARM64core',[ac,'tools/fast/native_core_arm64.sov','-o','armcore-out','--unsafe','--allow-fs'],R/'compilers/linux/arm64/compiler.arm64'),
  ('minimal-arm64',['/job/minimal-arm64'],None),
  ('hello-arm64',['/job/hello-arm64'],None)]
 indices=[]
 for name,cmd,image in guestcases:
  for mode in (0,1):
   out=f'{name}-{mode}.json';indices.append((name,mode,len(commands),out,image))
   commands.append(['/job/trace-arm64',str(mode),out,*cmd]);exports.append(out)
 exports.append('armcore-out')
 # The compiler clears dumpability after startup. A root observer in this
 # isolated telemetry guest can keep reading smaps without altering the binary.
 # Security/conformance runners retain their ordinary uid65534 execution.
 import arm64_guest
 init=(R/'tools/verification/arm64_guest_init.c').read_text()
 needle='setgroups(0, NULL) || setgid(65534) || setuid(65534)'
 assert init.count(needle)==1
 observer_init=w/'telemetry-guest-init.c'
 observer_init.write_text(init.replace(needle,'setgroups(0, NULL)'))
 arm64_guest.INIT=observer_init.resolve()
 statuses,artifacts=run_guest(kernel=Path(os.environ['SOVREN_ARM64_KERNEL']),inputs=inp,commands=commands,exports=exports,
                             evidence=w/'arm64-guest',command_timeout=120,timeout=180)
 for status in statuses:assert status['status']=='exit' and status['rc']==0,status
 files=dict(zip(exports,artifacts))
 for name,data in files.items():assert data is not None; (w/name).write_bytes(data)
 assert files['armcore-out']==(R/'compilers/linux/arm64/compiler.arm64').read_bytes()
 for name,cmd,image in guestcases:
  row=dict(name=name,execution='AArch64 Linux guest under QEMU TCG with root forensic observer; no native hardware claim',
           argv=cmd,layout=layout(image or w/name),resident_runs=[],stack_runs=[])
  for n,mode,index,out,_ in indices:
   if n==name:row['stack_runs' if mode else 'resident_runs'].append(json.loads(files[out]))
  rows.append(row);print(name,'guest telemetry captured',flush=True)
 report=dict(schema=1,item='M21',compiler_sha256=sha(cc),backend_sha256=sha(backend),
  observer_source_sha256=sha(R/'tools/verification/ram_trace.c'),rows=rows,
  accounting=dict(mapped='union of PT_LOAD pages separately from full /proc/<pid>/smaps mappings',
   resident='PSS/RSS and Private_Clean+Private_Dirty (USS), sampled at every syscall/exec/fork stop; per-field maxima need not coincide',
   tree='co-observed sum over all live traced children; syscall-boundary observed peak, with kernel per-process VmHWM separately',
   stack='separate run paints unused stack below the initial SP at exec; lowest changed byte and syscall SP yield write high-water; painted-run RSS is never used as ordinary resident evidence',
   heap='brk heap mappings and anonymous writable mappings separately; no malloc heap exists in these static no-libc executables; explicit mmap arenas are capacity, not logical live allocator payload',
   limits='stack expansion below the initially painted VMA, if any, is flagged; allocator payload liveness of backend internal arenas is not inferred from mapping capacity'),
  ordinary_heap_live_peak_bytes=0,
  ordinary_heap_scope='minimal/hello and maintained core driver contain no general-purpose heap allocation call; compiler backend raw arenas are reported separately',
  compiler_size_cap_enabled=False,
  passed=all(r['stack_runs'][0]['root_rc']==0 for r in rows))
 a.output.write_text(json.dumps(report,indent=2)+'\n');return 0
if __name__=='__main__':raise SystemExit(main())
