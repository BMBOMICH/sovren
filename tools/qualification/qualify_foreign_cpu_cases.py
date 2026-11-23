import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import argparse,importlib.util,json,subprocess,sys
R=_sovren_root();W=R/'work/repair/resume/foreign-cpu-cases';W.mkdir(exist_ok=True,parents=True)
CPU=Path(__file__).with_name('unicorn_foreign_probe.py')
sp=importlib.util.spec_from_file_location('corpus',R/'tests/conformance/language_conformance.py');c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
p=argparse.ArgumentParser();p.add_argument('--targets',nargs='+',required=True);a=p.parse_args()
def run(cmd,t=180):
 try:
  q=subprocess.run(list(map(str,cmd)),cwd=R,capture_output=True,timeout=t);return {'rc':q.returncode,'stdout':q.stdout.decode(errors='replace'),'stderr':q.stderr.decode(errors='replace')[-3000:]}
 except subprocess.TimeoutExpired:return {'rc':124,'stdout':'','stderr':'timeout'}
for target in a.targets:
 d=W/target;d.mkdir(exist_ok=True);src=R/'compilers/operating-systems'/target/'compiler.sov';cc=d/'cross'
 row={'target':target,'execution':'Unicorn x86-64 with modeled native kernel ABI','native_platform_validated':False,'cases':[]}
 def save():(d/'report.json').write_text(json.dumps(row,indent=2))
 row['build']=run([R/'compilers/linux/compiler',src,'-o',cc]);save()
 if row['build']['rc']:continue
 row['positive']=run([sys.executable,R/'tests/conformance/native.py','--native',cc,'--runner',str(sys.executable)+' '+str(CPU)+' '+target,'--output',d/'positive.json'],600);save()
 for name,want in c.EXPECTED.items():
  image=d/(name+'.image');image.unlink(missing_ok=True);b=run([cc,c.CORPUS/name,'-o',image]);cell={'name':name,'build':b,'passed':False}
  if b['rc']==0 and image.exists():
   e=run([sys.executable,CPU,target,image,*c.CASE_ARGV.get(name,[])]);cell['execution']=e;cell['passed']=e['rc']==0 and e['stdout']=='\n'.join(want)+'\n'
  row['cases'].append(cell);save()
 row['corpus_passed']=sum(x['passed'] for x in row['cases']);save()
 print(json.dumps({'target':target,'positive_rc':row['positive']['rc'],'corpus_passed':row['corpus_passed']}),flush=True)
