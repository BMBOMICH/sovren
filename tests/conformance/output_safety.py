#!/usr/bin/env python3
"""Actual syscall faults, source inode aliases, and concurrent atomic outputs."""
import argparse,concurrent.futures,hashlib,json,os,resource,shlex,subprocess,sys,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'tools/fast'))
from trace_capability import qualify_fault_injector
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--native',type=Path,default=R/'compilers/linux/compiler')
p.add_argument('--runner',default='')
p.add_argument('--output',default='/tmp/output-safety.json')
a=p.parse_args();rows=[];runner=shlex.split(a.runner)
resource.setrlimit(resource.RLIMIT_AS,(1073741824,resource.getrlimit(resource.RLIMIT_AS)[1]))
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def invoke(cmd):
 try:
  q=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=R,capture_output=True,timeout=18)
  return q.returncode,(q.stdout+q.stderr).decode(errors='replace')[-2000:]
 except subprocess.TimeoutExpired:return 124,'timeout'
def h(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
with tempfile.TemporaryDirectory(prefix='sovren-output-safety-') as td:
 w=Path(td);src=w/'input.sov';out=w/'artifact';exe=[*runner,a.native]
 source='main:\n'+''.join(f'    print {i}\n' for i in range(200))
 src.write_text(source);rc,log=invoke([*exe,src,'-o',out])
 if rc or not out.is_file():raise SystemExit(f'baseline compile failed: {rc} {log}')
 gold=h(out)
 if not runner:
  inject=w/'inject';rc,log=invoke(['cc','-O2',R/'tests/conformance/inject_write.c','-o',inject])
  if rc:raise SystemExit(f'injector compile failed: {rc} {log}')
  qualify_fault_injector(inject)
  for mode in ['short','eintr','io','kill']:
   out.write_text('STALE');rc,log=invoke([inject,mode,*exe,src,'-o',out])
   temps=list(w.glob('artifact.sovtmp.*'))
   # SIGKILL cannot execute cleanup. Its unpublished temp is isolated in this
   # fixture and removed below; the public destination must still be absent.
   ok=(rc==0 and h(out)==gold and not temps) if mode in ['short','eintr'] else (
       rc not in [0,124,125,126,127] and not out.exists() and (mode=='kill' or not temps))
   rows.append(dict(case='injected-'+mode,rc=rc,pass_test=ok,log=log,
                    artifact_sha256=h(out),unpublished_temps=len(temps)))
   for tmp in temps:tmp.unlink()
 for alias_type in ['same-path','relative-alias','hardlink','symlink']:
  src.write_text(source);before=src.read_bytes();alias=src
  if alias_type in ['hardlink','symlink']:
   alias=w/'alias';alias.unlink(missing_ok=True)
   if alias_type=='hardlink':os.link(src,alias)
   else:alias.symlink_to(src)
  if alias_type=='relative-alias':alias=str(w)+'/./input.sov'
  rc,log=invoke([*exe,src,'-o',alias])
  rows.append(dict(case=alias_type,rc=rc,pass_test=rc==2 and src.read_bytes()==before and 'aliases' in log,log=log))
 for ordering in ['before','after']:
  out.write_text('stale');args=[src,'-o',out]
  args.insert(0 if ordering=='before' else len(args),'--unsupported-mode')
  rc,log=invoke([*exe,*args])
  rows.append(dict(case='unsupported-mode-'+ordering,rc=rc,
                   pass_test=rc==2 and not out.exists() and src.read_text()==source,log=log))
 broken=w/'broken.sov';broken.write_text('main:\n    print missing_symbol\n')
 out.write_text('stale');rc,log=invoke([*exe,broken,'-o',out])
 rows.append(dict(case='failed-build-invalidates-stale',rc=rc,pass_test=rc==2 and not out.exists(),log=log))
 inputs=[];allowed=set()
 for i in range(16):
  s=w/f'parallel-{i}.sov';s.write_text('main:\n'+''.join(f'    print {i+j}\n' for j in range(1+i*17)));inputs.append(s)
  rc,log=invoke([*exe,s,'-o',out])
  if rc:raise SystemExit(f'parallel baseline failed: {rc} {log}')
  allowed.add(h(out))
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  results=list(pool.map(lambda s:invoke([*exe,s,'-o',out]),inputs))
 rows.append(dict(case='16-same-output-writers',returncodes=[x[0] for x in results],
                  artifact_sha256=h(out),pass_test=all(x[0]==0 for x in results)
                  and h(out) in allowed and not list(w.glob('artifact.sovtmp.*'))))
result=dict(results=rows,runner=runner,compiler_sha256=h(a.native),
            fault_scope='native x86 Linux syscall injection' if not runner else 'alias/concurrency; no emulated syscall injection',
            pass_all=all(x['pass_test'] for x in rows))
Path(a.output).write_text(json.dumps(result,indent=2)+'\n')
for row in rows:
 if not row['pass_test']:print('FAIL',json.dumps(row))
print('Output safety',sum(x['pass_test'] for x in rows),'/',len(rows))
raise SystemExit(0 if result['pass_all'] else 1)
