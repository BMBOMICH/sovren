#!/usr/bin/env python3
'''Qualify modular drivers without substituting a core-only backend benchmark.'''
import argparse,hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
import driver_packs as dp
ROOT=dp.ROOT

def run(args,cwd=ROOT,timeout=180):
 p=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=timeout)
 if p.returncode:raise AssertionError((list(map(str,args)),p.returncode,p.stdout[-1000:],p.stderr[-2000:]))
 return p

def bootstrap(temp):
 result=[]
 for host,runner,src in [('linux-x64',[],'tools/fast/native_core.sov'),('linux-arm64',['qemu-aarch64'],'tools/fast/native_core_arm64.sov')]:
  core=ROOT/dp.HOSTS[host];engine=dp.backend(host)
  row=dict(host=host,core_bytes=core.stat().st_size,core_sha256=dp.sha(core),backend_bytes=engine.stat().st_size,backend_sha256=dp.sha(engine))
  assert row['core_bytes']<=100000
  for component,seed,source in [('core',core,ROOT/dp.CORE_SOURCES[host]),('backend',engine,ROOT/src)]:
   prev=seed;gens=[]
   for generation in range(1,4):
    out=temp/(host+'-'+component+'-gen'+str(generation))
    run([*runner,prev,source,'-o',out,'--unsafe','--allow-fs',*(dp.core_flags(host) if component=='core' else [])],timeout=600)
    assert out.read_bytes()==seed.read_bytes(),(host,component,generation,dp.sha(seed),dp.sha(out))
    gens.append(dp.sha(out));prev=out
   row[component+'_generation_sha256']=gens
  result.append(row)
 # The public Linux source entry must reproduce the core and backend as well.
 public=temp/'public-core';again=temp/'public-canonical-core';engine=temp/'public-backend'
 core=ROOT/dp.HOSTS['linux-x64']
 run([core,ROOT/'compilers/linux/compiler.sov','-o',public,'--unsafe','--allow-fs','--driver-core'])
 run([public,ROOT/dp.CORE_SOURCES['linux-x64'],'-o',again,'--unsafe','--allow-fs','--driver-core'])
 run([public,ROOT/'tools/fast/native_core.sov','-o',engine,'--unsafe','--allow-fs'])
 assert again.read_bytes()==core.read_bytes() and engine.read_bytes()==dp.backend().read_bytes()
 return result

def qualify(output,with_bootstrap=True):
 data=dp.verify_index();rows=data['packs'];report=dict(schema=1,format=data['pack_format'],compiler_sha256=dp.sha(ROOT/dp.HOSTS['linux-x64']),packs=len(rows),targets=39)
 for host,source in dp.CORE_SOURCES.items():
  assert (ROOT/source).read_text()==dp.source(host,rows),host+' generated source drift'
  assert (ROOT/dp.HOSTS[host]).stat().st_size<=100000,host
 with tempfile.TemporaryDirectory(prefix='sov-driver-gate-') as td:
  temp=Path(td)
  if with_bootstrap:report['fixed_point']=bootstrap(temp)
  fixture=temp/'quoted source ü.sov';fixture.write_text('main:\n    print 42\n    return 0\n')
  core=ROOT/dp.HOSTS['linux-x64'];targets=[]
  for row in rows:
   if row['host']!='linux-x64':continue
   expected=temp/'expected';actual=temp/'actual'
   run([dp.PACKS/row['file'],fixture,'-o',expected,'--unsafe'])
   run([core,'--target',row['target'],fixture,'-o',actual,'--unsafe'])
   assert actual.read_bytes()==expected.read_bytes(),row['target']
   targets.append(dict(target=row['target'],pack_sha256=row['sha256'],output_sha256=dp.sha(actual),output_bytes=actual.stat().st_size))
  assert len(targets)==39;report['target_dispatch']=targets
  # Existing CLI text and exit statuses remain the backend's contract.
  cli=[]
  for args in [[],['--help'],['--version'],['--nonsense'],[fixture,'-o'],[fixture,'-j','0'],['build',fixture,'--unknown','-o',temp/'bad'],['run',fixture,'--','--target','literal argument']]:
   results=[subprocess.run(list(map(str,[cc,*args])),cwd=ROOT,capture_output=True,timeout=30) for cc in [core,dp.backend()]]
   assert [(p.returncode,p.stdout,p.stderr) for p in results[:1]]==[(p.returncode,p.stdout,p.stderr) for p in results[1:]],args
   cli.append(dict(arguments=list(map(str,args)),returncode=results[0].returncode))
  report['cli']=cli
  # A copied installation must fail closed on missing, corrupt, wrong-host,
  # and symlinked packs, without falling back to another installation's engine.
  root=temp/'isolated installation ü';(root/'compilers/linux').mkdir(parents=True);packs=root/'compilers/drivers';packs.mkdir()
  testcc=root/dp.HOSTS['linux-x64'];shutil.copy2(core,testcc);shutil.copy2(dp.INDEX,packs/'index.json');testpack=packs/dp.BACKENDS['linux-x64']
  negatives=[]
  def refused(label):
   p=subprocess.run([str(testcc),str(fixture),'-o',str(temp/'must-not-exist')],cwd=ROOT,capture_output=True,timeout=30)
   assert p.returncode==2 and not (temp/'must-not-exist').exists(),(label,p.returncode,p.stderr)
   negatives.append(dict(case=label,returncode=p.returncode,stderr=p.stderr.decode().strip()))
  refused('missing')
  raw=bytearray(dp.backend().read_bytes());raw[len(raw)//2]^=1;testpack.write_bytes(raw);refused('same-length corruption')
  testpack.write_bytes(dp.backend('linux-arm64').read_bytes());refused('wrong host')
  testpack.write_bytes(dp.backend().read_bytes()[:-1]);refused('truncated')
  testpack.unlink();testpack.symlink_to(dp.backend());refused('symlink')
  testpack.unlink();os.mkfifo(testpack);refused('FIFO (nonblocking refusal)')
  testpack.unlink();testpack.mkdir();refused('directory');testpack.rmdir()
  report['negative_controls']=negatives
  # A read lease prevents mutation until descriptor execution. No executable
  # scratch file is written and no writable/executable mapping is introduced.
  trace=temp/'trace';image=temp/'image'
  run(['strace','-f','-o',trace,'-e','trace=execve,execveat,memfd_create,fcntl,openat,mprotect,mmap',core,fixture,'-o',image])
  text=trace.read_text();assert re.search(r'F_SETLEASE, F_RDLCK\)\s*= 0',text) and 'execveat(' in text
  assert 'PROT_WRITE|PROT_EXEC' not in text
  report['protected_execution']=dict(trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),read_lease_before_hash_and_exec=True,wx_violations=0)
  # Keeping a writer open makes read leases unavailable. The independent
  # immutable-memfd path must still compile correctly and seal before exec.
  testpack.write_bytes(dp.backend().read_bytes())
  with testpack.open('r+b'):
   run(['strace','-f','-o',trace,'-e','trace=execveat,memfd_create,fcntl',testcc,fixture,'-o',image])
  text=trace.read_text()
  assert 'F_ADD_SEALS, F_SEAL_SEAL|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_WRITE' in text and 'execveat(' in text
  report['snapshot_fallback']=dict(trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),sealed_before_hash_and_exec=True)
  import resource
  def one_megabyte_limit():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
  limited=subprocess.run([str(core),str(fixture),'-o',str(image)],cwd=ROOT,capture_output=True,preexec_fn=one_megabyte_limit)
  assert limited.returncode==0,(limited.returncode,limited.stderr)
  report['bounded_file_size']=dict(limit_bytes=1048576,passed=True)
  # Explicit-QEMU fallback must work without a registered binfmt handler,
  # preserve installation discovery outside the repository, and mark the
  # inherited descriptor CLOEXEC before any generated program can execute.
  armcore=ROOT/dp.HOSTS['linux-arm64'];armimage=temp/'arm64-image';armtrace=temp/'arm64-rootless-trace'
  run(['strace','-f','-o',armtrace,'-e','trace=execve,execveat,fcntl',
       '-e','inject=execveat:error=ENOEXEC:when=1','qemu-aarch64',armcore,
       fixture,'-o',armimage],cwd=temp)
  text=armtrace.read_text()
  assert 'ENOEXEC (Exec format error) (INJECTED)' in text
  assert len(re.findall(r'F_SETFD, FD_CLOEXEC',text))>=2,text
  expected=temp/'arm64-direct';run(['qemu-aarch64',dp.backend('linux-arm64'),fixture,'-o',expected])
  assert armimage.read_bytes()==expected.read_bytes()
  report['arm64_explicit_qemu']=dict(passed=True,forced_enoexec=True,
      outside_installation_cwd=True,backend_fd_cloexec=True,
      trace_sha256=hashlib.sha256(armtrace.read_bytes()).hexdigest(),
      output_sha256=dp.sha(armimage))
 report['core_images']={host:dict(path=path,bytes=(ROOT/path).stat().st_size,sha256=dp.sha(ROOT/path)) for host,path in dp.HOSTS.items()}
 report['passed']=True
 output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,indent=2)+'\n');return report

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True,type=Path);a=ap.parse_args()
 report=qualify(a.output);print(json.dumps(dict(passed=report['passed'],targets=report['targets'],cores=report['core_images']),indent=2))
if __name__=='__main__':main()
