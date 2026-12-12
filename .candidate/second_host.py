"""Private namespace overlay; original runner package state stays unchanged."""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tarfile,tempfile,time
R=Path(__file__).resolve().parents[1];out=R/'candidate-ci';src=R/'.candidate/toolchain'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
manifest=json.loads((src/'manifest.json').read_text())
if '--inside' in sys.argv:
 d=Path(sys.argv[-1]);subprocess.run(['mount','--make-rprivate','/'],check=True)
 # Overlay whole directory roots first; individual program/library files
 # retain their original absolute paths and hashes from the toolchain pin.
 roots=manifest['roots']
 for root in roots:
  target=Path(root);assert target.is_dir(),root
  subprocess.run(['mount','--bind',d/root.lstrip('/'),target],check=True)
  subprocess.run(['mount','-o','remount,bind,ro',target],check=True)
 for row in manifest['files']:
  if row['type']!='file' or any(Path(row['path']).is_relative_to(Path(root)) for root in roots):continue
  target=Path(row['path']);assert target.is_file(),row['path']
  subprocess.run(['mount','--bind',d/row['path'].lstrip('/'),target],check=True)
  subprocess.run(['mount','-o','remount,bind,ro',target],check=True)
 artifacts=Path('/var/tmp/candidate-driver-reproduction-'+str(os.getpid()))
 code=subprocess.call(['/usr/bin/python3','-B',R/'tools/fast/driver_reproduction.py','--artifacts',artifacts,'--output',out/'second-host-driver.json'],cwd=R)
 import shutil
 if artifacts.exists():shutil.copytree(artifacts,out/'second-host-driver-artifacts')
 raise SystemExit(code)
assert sha(src/'public-toolchain.tar.gz')==manifest['archive_sha256']
host=dict(platform=__import__('platform').platform(),hostname=__import__('socket').gethostname(),cpuinfo=Path('/proc/cpuinfo').read_text(),runner=dict(name=os.environ.get('RUNNER_NAME'),os=os.environ.get('RUNNER_OS'),arch=os.environ.get('RUNNER_ARCH')))
with tempfile.TemporaryDirectory(prefix='sovren-pinned-toolchain-') as td:
 d=Path(td)
 with tarfile.open(src/'public-toolchain.tar.gz','r:gz') as tar:
  for m in tar.getmembers():assert not Path(m.name).is_absolute() and '..' not in Path(m.name).parts
  tar.extractall(d,filter='fully_trusted')
 for row in manifest['files']:
  p=d/row['path'].lstrip('/')
  if row['type']=='file':assert sha(p)==row['sha256'],row['path']
  else:assert p.is_symlink() and os.readlink(p)==row['target'],row['path']
 args=['sudo','-n','unshare','--mount','--fork','/usr/bin/python3','-B',str(Path(__file__).resolve()),'--inside',str(d)]
 started=time.time();p=subprocess.run(args,cwd=R)
host.update(exit_code=p.returncode,seconds=time.time()-started,archive_sha256=manifest['archive_sha256'],manifest_sha256=sha(src/'manifest.json'),namespace_only=True,independent_actions_runner=True)
(out/'second-host-environment.json').write_text(json.dumps(host,indent=2)+'\n')
raise SystemExit(p.returncode)
