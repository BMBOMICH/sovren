import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import argparse,hashlib,json,subprocess,sys,time
R=_sovren_root();W=R/'work/repair/resume/foreign-cpu-self';W.mkdir(exist_ok=True,parents=True)
CPU=Path(__file__).with_name('unicorn_foreign_probe.py')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args):
 try:
  q=subprocess.run(list(map(str,args)),cwd=R,capture_output=True,timeout=240)
  return {'rc':q.returncode,'stdout':q.stdout.decode(errors='replace')[-4000:],'stderr':q.stderr.decode(errors='replace')[-4000:]}
 except subprocess.TimeoutExpired:return {'rc':124,'stderr':'timeout'}
p=argparse.ArgumentParser();p.add_argument('--targets',nargs='+',default=['freebsd','dragonfly','netbsd','openbsd','illumos']);a=p.parse_args()
for target in a.targets:
 d=W/target;d.mkdir(exist_ok=True);src=R/'compilers/operating-systems'/target/'compiler.sov';cc=d/'cross';image=d/'gen-0.image'
 row={'target':target,'source_sha256':sha(src),'execution':'Unicorn x86-64 with modeled foreign kernel ABI','native_platform_validated':False,'checks':[],'generations':[]}
 def save():(d/'report.json').write_text(json.dumps(row,indent=2))
 for name,args in [('build',[R/'compilers/linux/compiler',src,'-o',cc]),('emit-self',[cc,src,'-o',image])]:
  q=run(args);row['checks'].append({'name':name,**q});save()
  if q['rc']!=0:break
 if image.is_file() and row['checks'][-1]['rc']==0:
  row['generations'].append(sha(image))
  for i in range(1,4):
   out=d/f'gen-{i}.image';out.unlink(missing_ok=True);q=run([sys.executable,CPU,target,image,src,'-o',out]);row['checks'].append({'name':f'self-{i}',**q});save()
   if q['rc']!=0 or not out.is_file():break
   row['generations'].append(sha(out));image=out;save()
 row['fixed_point']=len(row['generations'])==4 and len(set(row['generations']))==1;save()
 print(json.dumps({'target':target,'generations':len(row['generations']),'fixed_point':row['fixed_point']}),flush=True)
