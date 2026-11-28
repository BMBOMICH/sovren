"""Replace restricted canonical Wasm drivers in the isolated candidate."""
from pathlib import Path
import os
import json, subprocess, hashlib
ROOT=Path(__file__).resolve().parents[2]
BUILD=Path(os.environ.get('SOVREN_WASM_BUILD_DIR',str(Path.home()/'.cache/sovren-wasm-development')));BUILD.mkdir(parents=True,exist_ok=True)
registry=json.loads((ROOT/'compilers/registry.json').read_text())
profiles={'webassembly/wasm32-unknown-unknown':0,'webassembly/webassembly-system-interface':1,'webassembly/wasm32-single-instruction-multiple-data':2,
          'webassembly/wasm32-threads-atomics':3,'webassembly/wasm64-memory64':4,'webassembly/webassembly-text':5,
          'webassembly/browser':6,'webassembly/edge':7,'webassembly/emscripten':8,
          'webassembly/component-model':9}
print([(e['id'],e['source']) for e in registry['entries'] if e['id'].startswith('webassembly/')],flush=True)
rows=[]
for entry in registry['entries']:
    if not entry['id'].startswith('webassembly/'):continue
    name=entry['id'];profile=profiles[name]
    source=ROOT/entry['source'];exe=ROOT/entry['executable']
    source.write_text('# unsafe-module\n# Full Sovren language compiler, profile '+str(profile)+'.\nwasm_default_variant: '+str(profile)+'\ninclude compilers/webassembly/shared/frontend.sov\n')
    products=[]
    for i in range(2):
        out=BUILD/('registered-'+name.replace('/','-')+'-'+str(i))
        q=subprocess.run([BUILD/'full-wasm-generation-3',source,'--native-bootstrap','-o',out],cwd=ROOT,capture_output=True,timeout=180)
        if q.returncode:raise RuntimeError(q.stdout.decode(errors='replace')+q.stderr.decode(errors='replace'))
        products.append(out.read_bytes())
    assert products[0]==products[1],name
    exe.write_bytes(products[0]);exe.chmod(0o755)
    row={'id':name,'profile':profile,'reproducible':True,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'compiler_sha256':hashlib.sha256(exe.read_bytes()).hexdigest()}
    rows.append(row);print(json.dumps(row),flush=True)
(BUILD/'registered-wasm-builds.json').write_text(json.dumps(rows,indent=2)+'\n')
