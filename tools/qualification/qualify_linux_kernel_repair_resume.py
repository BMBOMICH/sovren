import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
R=_sovren_root();D=R/'work/repair/resume/linux-kernel';D.mkdir(exist_ok=True)
cc=Path(sys.argv[1]) if len(sys.argv)>1 else R/'work/repair/resume/linux-kernel-fixed';src=R/'compilers/linux/compiler.sov'
row={'target':'linux','source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'generations':[hashlib.sha256(cc.read_bytes()).hexdigest()],'cases':[],'kernel_contracts':[]}
def run(args,t=240):
 try:
  q=subprocess.run(list(map(str,args)),cwd=R,capture_output=True,timeout=t);return {'rc':q.returncode,'stdout':q.stdout.decode(errors='replace'),'stderr':q.stderr.decode(errors='replace')[-4000:]}
 except subprocess.TimeoutExpired:return {'rc':124,'stdout':'','stderr':'timeout'}
def save():(D/'report.json').write_text(json.dumps(row,indent=2))
row['positive']=run([sys.executable,R/'tests/conformance/native.py','--native',cc,'--output',D/'positive.json']);save()
spec=importlib.util.spec_from_file_location('corpus',R/'tests/conformance/language_conformance.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
for name,want in c.EXPECTED.items():
 p=D/(name+'.elf');q=run([cc,c.CORPUS/name,'-o',p]);cell={'name':name,'build':q,'passed':False}
 if q['rc']==0:
  p.chmod(0o755);e=run([p,*c.CASE_ARGV.get(name,[])]);cell['execution']=e;cell['passed']=e['rc']==0 and e['stdout']=='\n'.join(want)+'\n' and e['stderr']==''
 row['cases'].append(cell);save()
for i in range(1,4):
 out=D/f'gen-{i}';q=run([cc,src,'-o',out]);row.setdefault('self_checks',[]).append(q);save()
 if q['rc']!=0:break
 row['generations'].append(hashlib.sha256(out.read_bytes()).hexdigest());out.chmod(0o755);cc=out;save()
for name,text,flags,want in [('kernel-switch','main:\n    _t_switch(0, 0)\n',['--kernel'],0),('host-reject','main:\n    _t_switch(0, 0)\n',[],1),('kernel-arity','main:\n    _t_switch(0)\n',['--kernel'],1)]:
 p=D/(name+'.sov');p.write_text(text);q=run([cc,p,'-o',D/(name+'.image'),*flags]);row['kernel_contracts'].append({'name':name,'result':q,'passed':q['rc']==want});save()
row['fixed_point']=len(row['generations'])==4 and len(set(row['generations']))==1
row['passed']=row['positive']['rc']==0 and row['fixed_point'] and all(x['passed'] for x in row['cases']+row['kernel_contracts']);save();print(json.dumps({k:row[k] for k in ('target','fixed_point','passed')}))
raise SystemExit(0 if row['passed'] else 1)
