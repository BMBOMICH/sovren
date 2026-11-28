import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
R=_sovren_root();W=R/'work/repair/resume/menuetos';W.mkdir(exist_ok=True,parents=True)
CPU=Path(__file__).with_name('menuetos_cpu_runner.py')
USE_QEMU='--qemu' in sys.argv
RUNNER=['qemu-x86_64','-B','0x1000000000',W/'qemu-loader'] if USE_QEMU else [sys.executable,CPU]
sp=importlib.util.spec_from_file_location('corpus',R/'tests/conformance/language_conformance.py');c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
native=R/'tests/conformance/native.py';scope={'__file__':str(native),'__name__':'menuet_cases'}
argv=sys.argv;sys.argv=[str(native)];exec(native.read_text().split('rows=[]\n')[0],scope);sys.argv=argv
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd,timeout=240):
 try:
  q=subprocess.run(list(map(str,cmd)),cwd=R,capture_output=True,timeout=timeout);return {'rc':q.returncode,'stdout':q.stdout.decode(errors='replace'),'stderr':q.stderr.decode(errors='replace')[-4000:]}
 except subprocess.TimeoutExpired:return {'rc':124,'stdout':'','stderr':'timeout'}
src=R/'compilers/operating-systems/menuetos/compiler.sov';cc=W/'cross';cc2=W/'cross-2'
row={'target':'menuetos','source_sha256':sha(src),'execution':('QEMU x86-64 with unchanged instructions and modeled MenuetOS INT 0x60' if USE_QEMU else 'Unicorn x86-64 with published MenuetOS 64 ABI model'),'native_platform_validated':False,'exit_status_contract':'Menuet syscall 512 terminates without a POSIX status argument; checks require termination and exact output','cases':[],'positive':[],'generations':[]}
def save():(W/('report-qemu.json' if USE_QEMU else 'report.json')).write_text(json.dumps(row,indent=2))
row['build']=run([R/'compilers/linux/compiler',src,'-o',cc]);row['build2']=run([R/'compilers/linux/compiler',src,'-o',cc2]);row['reproducible']=row['build']['rc']==row['build2']['rc']==0 and sha(cc)==sha(cc2);save()
assert row['reproducible'],row
for case in scope['cases']:
 p=W/'input.sov';p.write_text(case['source']);image=W/'positive.image';image.unlink(missing_ok=True)
 b=run([cc,p,'-o',image,*case['flags']]);cell={'name':case['name'],'build':b,'passed':False,'posix_reference_exit_status':case['rc'],'exit_status_available':False}
 if b['rc']==0:
  e=run([*RUNNER,image,*case['args']]);cell['execution']=e;cell['passed']=e['rc']==0 and e['stdout']==case['stdout'] and e['stderr']==''
 row['positive'].append(cell);save()
print('Menuet output checks',sum(x['passed'] for x in row['positive']),len(row['positive']),flush=True)
for name,want in c.EXPECTED.items():
 image=W/(name+'.image');image.unlink(missing_ok=True);b=run([cc,c.CORPUS/name,'-o',image]);cell={'name':name,'build':b,'passed':False}
 if b['rc']==0:
  e=run([*RUNNER,image,*c.CASE_ARGV.get(name,[])]);cell['execution']=e;cell['passed']=e['rc']==0 and e['stdout']=='\n'.join(want)+'\n' and e['stderr']==''
 row['cases'].append(cell);save()
print('Menuet corpus',sum(x['passed'] for x in row['cases']),len(row['cases']),flush=True)
image=W/'gen-0.image';image.unlink(missing_ok=True);row['self_emit']=run([cc,src,'-o',image]);row['self_checks']=[];save()
if row['self_emit']['rc']==0:
 row['generations'].append(sha(image));save()
 for i in range(1,4):
  out=W/f'gen-{i}.image';out.unlink(missing_ok=True);q=run([*RUNNER,image,src,'-o',out],1200);row['self_checks'].append(q);save()
  if q['rc']!=0 or not out.is_file():break
  row['generations'].append(sha(out));image=out;save()
row['fixed_point']=len(row['generations'])==4 and len(set(row['generations']))==1
row['passed']=row['reproducible'] and all(x['passed'] for x in row['positive']+row['cases']) and row['fixed_point'];save()
print(json.dumps({k:row[k] for k in ('target','reproducible','fixed_point','passed')}),flush=True)
