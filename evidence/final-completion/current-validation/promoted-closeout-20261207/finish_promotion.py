from pathlib import Path
import sys,json,subprocess,importlib.util
from types import SimpleNamespace
r=Path('/root/sovren-fast');w=r/'work/completion-20261207/closeout';p=w/'promotion.json'
report=json.loads(p.read_text());assert report['phase']=='cores-installed'
def run(cmd):
 print('COMMAND',*map(str,cmd),flush=True)
 result=subprocess.run(list(map(str,cmd)),cwd=r);assert result.returncode==0,(cmd,result.returncode)
run([sys.executable,'tools/fast/driver_packs_gate.py','--output',w/'promoted-driver-gate.json'])
report['phase']='cores-qualified';p.write_text(json.dumps(report,indent=2)+'\n')
for command in [[sys.executable,'tools/release/registry.py'],[sys.executable,'tools/registry_refresh.py'],[sys.executable,'tools/release_pins.py']]:run(command)
report['phase']='pins-regenerated';p.write_text(json.dumps(report,indent=2)+'\n')
sys.path.insert(0,str(r/'tools/fast'))
spec=importlib.util.spec_from_file_location('master_pin_adoption',r/'tools/fast/master_gate.py');master=importlib.util.module_from_spec(spec);spec.loader.exec_module(master);master.ARGS=SimpleNamespace(freeze=True)
result=master.c_lock();print('LOCK',result,flush=True);assert result[0]=='PASS'
report['phase']='promoted';report['core_lock_result']=result;p.write_text(json.dumps(report,indent=2)+'\n')
run([sys.executable,'tools/fleet_gate.py','--build','--output',w/'promoted-fleet.json'])
print('PROMOTION AND FLEET COMPLETE',flush=True)
