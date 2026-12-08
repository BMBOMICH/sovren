from pathlib import Path
import sys,subprocess,json,hashlib,shutil,struct,traceback
root=Path('/root/sovren-fast');work=root/'work/completion-20261207/promoted-20261208';stage=work/'promotion-stage';stage.mkdir(exist_ok=True)
sys.path.insert(0,str(root/'tools/fast'))
import build_foreign,build_macho,build_windows_full,build_shared,build_wasm_direct,rehost_arm64,driver_packs as dp
seed=root/'work/completion-20261207/combined-qualified/compiler-5';original=subprocess.run
report={'base_commit':original(['git','rev-parse','HEAD'],cwd=root,capture_output=True,text=True).stdout.strip(),'seed_sha256':dp.sha(seed),'phase':'staging','rows':[],'retained_without_source':['operating-systems/menuetos','windows/store']}
if (work/'promotion.json').exists():
 report=json.loads((work/'promotion.json').read_bytes())
files=report.get('files',{});drivers=report.get('drivers',{})
files['compilers/drivers/'+dp.BACKENDS['linux-x64']]=str(seed);drivers['linux']=str(seed)
def save():
 report['files']=files;report['drivers']=drivers
 (work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
def run(argv,*args,**kwargs):
 if isinstance(argv,(list,tuple)):argv=[seed if str(x) in (str(root/'compilers/linux/compiler'),'compilers/linux/compiler') else x for x in argv]
 return original(argv,*args,**kwargs)
subprocess.run=run
def command(argv):
 r=run(list(map(str,argv)),cwd=root,capture_output=True,timeout=120)
 if r.returncode:raise RuntimeError((list(map(str,argv)),r.returncode,r.stdout[-700:].decode(errors='replace'),r.stderr[-2000:].decode(errors='replace')))
 return r

def record(name,fn):
 if any(r['target']==name and r.get('passed') for r in report['rows']):
  print('ALREADY STAGED',name,flush=True);return
 d=stage/name.replace('/','-');d.mkdir(exist_ok=True)
 data=fn(d);report['rows'].append(dict(target=name,passed=True,details=data));save();print('STAGED',name,flush=True)
def register(rel,path):files[rel]=str(path)
def linux(d):
 register('compilers/drivers/'+dp.BACKENDS['linux-x64'],seed);drivers['linux']=str(seed)
 return dict(bytes=seed.stat().st_size,sha256=dp.sha(seed),fixed_point='retained qualified maintained generations; not repeated')
record('linux',linux)
def arm(d):
 hosted=d/'compiler.hosted'
 if not hosted.exists():rehost_arm64.build(hosted)
 previous=dp.backend('linux-arm64');generations=[]
 for i in range(6):
  image=d/('native-'+str(i))
  if not image.exists():command(['qemu-aarch64',previous,root/'tools/fast/native_core_arm64.sov','-o',image,'--unsafe','--allow-fs'])
  generations.append(image);previous=image
  print('ARM generation',i,dp.sha(image),flush=True)
  if len(generations)>=3 and len({dp.sha(x) for x in generations[-3:]})==1:break
 assert len(generations)>=3 and len({dp.sha(x) for x in generations[-3:]})==1
 register('compilers/drivers/'+dp.BACKENDS['linux-arm64'],previous)
 register('compilers/linux/arm64/compiler.hosted',hosted);register('compilers/linux/arm64/compiler',hosted);register('compilers/android/compiler',hosted)
 drivers['linux/arm64']=drivers['android']=str(hosted)
 return dict(hosted_sha256=dp.sha(hosted),native_sha256=dp.sha(previous))
record('linux-arm64',arm)
def shared(d):
 for arch in ['x64','arm64']:
  driver=d/arch;build_shared.build(arch,driver)
  if arch=='arm64':
   for rel in ['compilers/linux/arm64-shared-object/compiler','compilers/android/shared-object/compiler']:register(rel,driver)
   drivers['linux/arm64-shared-object']=drivers['android/shared-object']=str(driver)
 return dict(passed=True)
record('shared',shared)
def windows(d):
 runtime=root/'compilers/windows/rt.sov';before=runtime.read_bytes()
 try:
  runtime.write_text(build_windows_full.runtime_source())
  runtime_copy=d/'rt.sov';runtime_copy.write_bytes(runtime.read_bytes());register('compilers/windows/rt.sov',runtime_copy)
  driver=d/'compiler';source=d/'compiler.sov';native=d/'compiler.exe';receipt=build_windows_full.build(driver,source,native)
  register('compilers/windows/compiler',driver);register('compilers/windows/compiler.sov',source);register('compilers/drivers/'+dp.BACKENDS['win-x64'],native);drivers['windows']=str(driver)
  return receipt
 finally:runtime.write_bytes(before)
record('windows',windows)
for target in build_foreign.OSABI:
 def foreign(d,target=target):
  driver=d/'compiler';source=d/'compiler.sov';receipt=build_foreign.build(target,driver,source)
  base='compilers/operating-systems/'+target+'/'
  register(base+'compiler',driver);register(base+'compiler.sov',source);register(base+'rt.sov',d/'rt.sov');drivers['operating-systems/'+target]=str(driver)
  suffix='sxe' if target=='sovrenos' else target
  native=d/('compiler.'+suffix);command([driver,source,'-o',native,'--unsafe','--allow-fs']);register(base+'compiler.'+suffix,native)
  return dict(**receipt,native_sha256=dp.sha(native))
 record('foreign/'+target,foreign)
for target in build_macho.TARGETS:
 def apple(d,target=target):
  runtime=root/'compilers/apple'/target/'rt.sov';before=runtime.read_bytes() if runtime.exists() else None
  try:
   driver=d/'compiler';source=d/'compiler.sov';native_source=d/'native.sov';receipt=build_macho.build(target,driver,source,native_source)
   runtime_copy=d/'rt.sov';runtime_copy.write_bytes(runtime.read_bytes())
   base='compilers/apple/'+target+'/'
   register(base+'compiler',driver);register(base+'compiler.sov',source);register(base+'rt.sov',runtime_copy);drivers['apple/'+target]=str(driver)
   if target in ['macos','macos-arm64']:
    native=d/'compiler.macos';command([driver,native_source,'-o',native,'--unsafe','--allow-fs']);register(base+'compiler.macos',native);receipt['native_sha256']=dp.sha(native)
   return receipt
  finally:
   if before is None:runtime.unlink(missing_ok=True)
   else:runtime.write_bytes(before)
 record('apple/'+target,apple)
for profile in build_wasm_direct.PROFILES:
 def wasm(d,profile=profile):
  driver=d/'compiler';receipt=build_wasm_direct.build(profile,driver);register('compilers/webassembly/'+profile+'/compiler',driver);drivers['webassembly/'+profile]=str(driver);return receipt
 record('wasm/'+profile,wasm)
# Each supported target pack comes from the staged current driver. Retained
# engines without a maintained builder preserve their exact prior bytes.
index=dp.index()
for row in index['packs']:
 if row['host']=='linux-x64' and row['target'] in drivers:
  register('compilers/drivers/'+row['file'],Path(drivers[row['target']]))
report['files']=files;report['drivers']=drivers;report['phase']='staged';save()
print('STAGED FILES',len(files),'TARGETS',len(drivers),'RETAINED',report['retained_without_source'],flush=True)
