from pathlib import Path
import hashlib,json,os,platform,subprocess,sys,time
R=Path(__file__).resolve().parents[1];O=R/'candidate-ci';O.mkdir(exist_ok=True)
j=json.loads((R/'.candidate/input-identities.json').read_text());bad=[]
for row in j['files']:
 p=R/row['path']
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:
  raw=subprocess.check_output(['git','show','HEAD:'+row['path']],cwd=R)
  if hashlib.sha256(raw).hexdigest()!=row['sha256']:bad.append(row['path']);continue
  p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()
(O/'identity.json').write_text(json.dumps(dict(commit=commit,profile='windows-x64-package-only',platform=platform.platform(),identity_errors=bad),indent=2)+'\n')
assert not bad
with (O/'native-install.log').open('wb') as f:
 start=time.time();p=subprocess.run([sys.executable,'-B','tools/verification/native_windows.py','--output',O/'native-install.json'],cwd=R,stdout=f,stderr=subprocess.STDOUT,timeout=180)
after=[r['path'] for r in j['files'] if hashlib.sha256((R/r['path']).read_bytes()).hexdigest()!=r['sha256']]
(O/'post-identity.json').write_text(json.dumps(dict(drift=after)))
(O/'summary.json').write_text(json.dumps(dict(scope=j['qualification_scope'],rows=[dict(name='native-install',exit_code=p.returncode,seconds=time.time()-start)],passed=p.returncode==0 and not after),indent=2)+'\n')
raise SystemExit(int(p.returncode!=0 or bool(after)))
