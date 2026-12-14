"""Do not accept another commit or another installed compiler as this candidate."""
from pathlib import Path
import argparse,hashlib,json,os,platform,subprocess,sys,time
R=Path(__file__).resolve().parents[1];out=R/'candidate-ci';out.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
ap=argparse.ArgumentParser();ap.add_argument('--profile',required=True);a=ap.parse_args()
expected=json.loads((R/'.candidate/input-identities.json').read_text())
errors=[]
for row in [*expected['files'],*expected['generated_helpers']]:
 p=R/row['path']
 if not p.is_file() or sha(p)!=row['sha256']:
  errors.append(row['path']);continue
 if os.name!='nt' and 'mode' in row:p.chmod(row['mode'])
identity=dict(profile=a.profile,platform=platform.platform(),machine=platform.machine(),
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),
 reviewed_local_candidate=expected['local_candidate_manifest_sha256'],identity_errors=errors)
(out/'identity.json').write_text(json.dumps(identity,indent=2)+'\n')
if errors:raise SystemExit(2)
rows=[]
def run(name,args):
 with (out/(name+'.log')).open('wb') as log:
  started=time.time()
  try:
   p=subprocess.run([str(x) for x in args],cwd=R,stdout=log,stderr=subprocess.STDOUT,timeout=1800)
   rc=p.returncode
  except subprocess.TimeoutExpired:
   rc=124
 status='PASS' if rc==0 else 'FAIL'
 artifact=Path(args[args.index('--output')+1]) if '--output' in args else out/(name+'.json')
 if rc and artifact.is_file():
  payload=json.loads(artifact.read_text())
  failed=[row for row in payload.get('rows',[]) if row.get('passed') is not True]
  if payload.get('status')=='BLOCKED' or (failed and all(row.get('status')=='BLOCKED' for row in failed)):
   status='BLOCKED'
 rows.append(dict(name=name,exit_code=rc,status=status,seconds=time.time()-started))
 (out/'summary.json').write_text(json.dumps(dict(rows=rows,passed=all(r['exit_code']==0 for r in rows)),indent=2)+'\n')
py=sys.executable
run('runner-environment',[py,'-B','.candidate/runner_environment.py'])
run('native-fleet',[py,'-B','tools/verification/native_fleet.py','--profile',a.profile,'--output',out/'native-fleet.json'])
for suite in ['R2','R3','R4','R5']:
 run(suite,[py,'-B','tools/verification/qualification.py','--profile',a.profile,'--suite',suite,'--output',out/(suite+'.json')])
if a.profile=='linux-arm64':
 for name,script,args in [('startup','security_arm64_startup.py',['--mode','native']),
   ('arm64-policy','security_arm64.py',['--mode','native','--runtime-only']),
   ('bti','arm64_host.py',['--case','bti'])]:
  run(name,[py,'-B','tools/verification/'+script,*args,*(['--evidence',out/'startup.evidence'] if name=='startup' else ['--output',out/(name+'.json')])])
if a.profile.startswith('linux-'):
 run('secret-memory',[py,'-B','tools/fast/secret_memory.py','--lane',('arm64' if a.profile=='linux-arm64' else 'x86'),'--output',out/'secret-memory.json'])
 import shutil,tempfile
 from tempfile import mkdtemp
 private=Path(mkdtemp(prefix='candidate-kernel-',dir='/var/tmp'))
 run('kernel-seccomp',[py,'-B','tools/verification/kernel_seccomp.py','--mode','native','--output',private/'kernel-seccomp.json'])
 shutil.copytree(private,out/'kernel-seccomp-retained')
 lane='arm64' if a.profile=='linux-arm64' else 'x86'
 run('arena-api',[py,'-B','tools/verification/arena_api.py','--lane',lane,'--output',out/'arena-api.json'])
 run('library-regressions',[py,'-B','tools/verification/library_regressions.py','--lane',lane,'--output',out/'library-regressions.json'])
 run('library-surface',[py,'-B','tools/verification/library_surface.py','--lane',lane,'--output',out/'library-surface.json'])
if a.profile=='macos-x64':
 run('mac-strings',[py,'-B','.candidate/mac_strings.py'])
 run('apple-language',[py,'-B','tools/verification/apple_language.py','compilers/apple/macos/compiler.macos',out/'apple-language.json'])
 run('apple-selfbuild',[py,'-B','tools/verification/apple_language.py','compilers/apple/macos/compiler.macos',out/'apple-selfbuild.json','compilers/apple/macos/compiler.native.sov'])
 run('desktop-security',[py,'-B','tools/verification/security_desktop.py','--mode','macos','--arch','x86_64','--output',out/'desktop-security.json','--artifacts',R/'.candidate/security-artifacts'])
if a.profile=='macos-arm64':
 run('apple-language',[py,'-B','tools/verification/apple_language.py','compilers/apple/macos-arm64/compiler.macos',out/'apple-language.json'])
 run('apple-selfbuild',[py,'-B','tools/verification/apple_language.py','compilers/apple/macos-arm64/compiler.macos',out/'apple-selfbuild.json','compilers/apple/macos-arm64/compiler.native.sov'])
 run('desktop-security',[py,'-B','tools/verification/security_desktop.py','--mode','macos','--arch','arm64','--output',out/'desktop-security.json','--artifacts',R/'.candidate/security-artifacts'])
if a.profile=='windows-x64':
 run('store-package',[py,'-B','tools/verification/store_package.py','--output',out/'store-package.json'])
 run('windows-language',[py,'-B','tools/verification/windows_language.py','compilers/windows/compiler.exe',out/'windows-language.json'])
 run('native-install',[py,'-B','tools/verification/native_windows.py','--output',out/'native-install.json'])
 run('allocation-diagnostic',[py,'-B','.candidate/allocation_diagnostic.py'])
 run('short-strings',[py,'-B','.candidate/short_strings.py','--root',R,'--output',out/'short-strings.json'])
 run('desktop-security',[py,'-B','tools/verification/security_desktop.py','--mode','windows','--arch','x86_64','--output',out/'desktop-security.json','--artifacts',R/'.candidate/security-artifacts'])
if a.profile=='linux-arm64':
 run('native-timing',[py,'-B','tools/verification/arm64_host.py','--case','timing','--output',out/'native-timing.json'])
if a.profile=='linux-x64':
 run('C01',[py,'-B','tools/fast/limits.py'])
 run('hardware-topology',[py,'-B','tools/verification/physical_cores.py','--output',out/'physical-cores.json'])
 run('second-host-reproduction',[py,'-B','.candidate/second_host.py'])
run('count-regression',[py,'-B','.candidate/count_check.py','--profile',a.profile,'--output',out/'count-regression.json'])
run('post-run-identity',[py,'-c',"import json,hashlib;from pathlib import Path;r=Path('.');j=json.loads((r/'.candidate/input-identities.json').read_text());bad=[x['path'] for x in j['files'] if not (r/x['path']).is_file() or hashlib.sha256((r/x['path']).read_bytes()).hexdigest()!=x['sha256']];(r/'candidate-ci/post-identity.json').write_text(json.dumps({'drift':bad}));raise SystemExit(bool(bad))"])
raise SystemExit(int(any(r['exit_code'] for r in rows)))
