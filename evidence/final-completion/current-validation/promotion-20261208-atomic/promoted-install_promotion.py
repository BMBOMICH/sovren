from pathlib import Path
import sys,subprocess,json,shutil,hashlib,os
root=Path('/root/sovren-fast');work=root/'work/completion-20261207/promoted-20261208';report=json.loads((work/'promotion.json').read_bytes());assert report['phase']=='staged'
sys.path.insert(0,str(root/'tools/fast'));import driver_packs as dp
backup=work/'promotion-backup';backup.mkdir(exist_ok=True)
managed=set(report['files'])|set(dp.HOSTS.values())|set(dp.CORE_SOURCES.values())|{'compilers/drivers/index.json','tools/fast/core_driver_runtime.sov','library/registry.json','library/stdlib.lock','release-files.json','compilers/registry.json','tools/fast/targets/baseline_lock.json'}
for rel in sorted(managed):
 src=root/rel;dst=backup/rel
 if src.exists() and not dst.exists():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
report['phase']='installing-staged-artifacts';(work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
for rel,source in report['files'].items():
 dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dst)
 if dst.suffix not in {'.sov','.json','.py'}:dst.chmod(dst.stat().st_mode|0o111)
index=dp.index()
for row in index['packs']:
 path=dp.PACKS/row['file'];row.update(bytes=path.stat().st_size,sha256=dp.sha(path))
dp.INDEX.write_text(json.dumps(index,indent=2)+'\n')
report['phase']='building-three-host-cores';(work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
report['cores']=dp.build(install=True,output=work/'promoted-cores')
report['phase']='cores-installed';(work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report['cores'],indent=2),flush=True)
for command in [[sys.executable,'tools/release/registry.py'],[sys.executable,'tools/registry_refresh.py'],[sys.executable,'tools/release_pins.py']]:
 result=subprocess.run(command,cwd=root,capture_output=True,text=True);print(' '.join(command),result.stdout,result.stderr,flush=True);assert result.returncode==0
report['phase']='pins-regenerated';(work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
# Use only c_lock: --freeze on the full master would run the forbidden early sweep.
import importlib.util
from types import SimpleNamespace
spec=importlib.util.spec_from_file_location('master_pin_adoption',root/'tools/fast/master_gate.py');master=importlib.util.module_from_spec(spec);spec.loader.exec_module(master);master.ARGS=SimpleNamespace(freeze=True)
result=master.c_lock();print('LOCK',result,flush=True);assert result[0]=='PASS'
# Refresh the changed-source regression baseline during the same pin adoption.
# Absolute acceptance ceilings are evaluated by the subsequent unfrozen master.
import tempfile
with tempfile.TemporaryDirectory(prefix='sov-promoted-timing-') as td:
 timing=master.c_timing(Path(td));print('TIMING BASELINE',timing,flush=True)
 report['timing_baseline_result']=timing
report['phase']='promoted';report['core_lock_result']=result
report['promoted_hashes']={rel:dp.sha(root/rel) for rel in sorted(managed) if (root/rel).is_file()}
(work/'promotion.json').write_text(json.dumps(report,indent=2)+'\n')
print('PROMOTED',len(report['files']),'artifacts and regenerated pins once',flush=True)
