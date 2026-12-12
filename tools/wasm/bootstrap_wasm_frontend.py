from pathlib import Path
import os
import subprocess
import hashlib
import json
ROOT=Path(__file__).resolve().parents[2]
BUILD=Path(os.environ.get('SOVREN_WASM_BUILD_DIR',str(Path.home()/'.cache/sovren-wasm-development')));BUILD.mkdir(parents=True,exist_ok=True)
source=ROOT/'compilers/webassembly/shared/bootstrap.sov'
rows=[]
p=subprocess.run([ROOT/'compilers/linux/compiler',source,'-o',BUILD/'full-wasm-generation-0'],cwd=ROOT,capture_output=True,timeout=180)
if p.returncode:
    print(p.stdout.decode(errors='replace'),p.stderr.decode(errors='replace'),flush=True)
    raise SystemExit(1)
for i in range(1,4):
    previous=BUILD/f'full-wasm-generation-{i-1}'
    out=BUILD/f'full-wasm-generation-{i}'
    out.unlink(missing_ok=True)
    p=subprocess.run([previous,source,'--native-bootstrap','-o',out],cwd=ROOT,capture_output=True,timeout=180)
    row={'generation':i,'rc':p.returncode,'stdout':p.stdout.decode(errors='replace'),'stderr':p.stderr.decode(errors='replace'),'sha256':hashlib.sha256(out.read_bytes()).hexdigest() if out.is_file() else None}
    print(json.dumps(row),flush=True);rows.append(row)
    (BUILD/'full-wasm-bootstrap.json').write_text(json.dumps(rows,indent=2)+'\n')
    if p.returncode or not out.is_file():raise SystemExit(1)
assert rows[-1]['sha256']==rows[-2]['sha256'],'bootstrap has not converged'
out=BUILD/'full-self-host.wasm';out.unlink(missing_ok=True)
p=subprocess.run([BUILD/'full-wasm-generation-3',source,'-o',out],cwd=ROOT,capture_output=True,timeout=180)
print('Wasm self image',p.returncode,p.stdout.decode(errors='replace'),p.stderr.decode(errors='replace'),flush=True)
if p.returncode or not out.is_file():raise SystemExit(1)
print('Self image size',out.stat().st_size,'sha256',hashlib.sha256(out.read_bytes()).hexdigest(),flush=True)
