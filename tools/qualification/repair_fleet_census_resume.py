import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import hashlib,json,subprocess,sys,time
R=Path(sys.argv[1] if len(sys.argv)>1 else str(_sovren_root()))
W=R/'work/repair/resume/fleet-census';W.mkdir(parents=True,exist_ok=True)
entries=json.loads((R/'compilers/registry.json').read_text())['entries']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
row={'schema':1,'stage':'current-source reproducible driver builds','bootstrap_sha256':sha(R/'compilers/linux/compiler'),'records':[], 'runtime_or_self_qualification_implied':False}
for e in entries:
    s=R/e['source']; a=W/(e['id'].replace('/','_')+'.cross');b=a.with_suffix('.cross2')
    q=[]
    for out in (a,b):
        try:
            p=subprocess.run([R/'compilers/linux/compiler',s,'-o',out],cwd=R,capture_output=True,timeout=120)
            q.append({'rc':p.returncode,'output':(p.stdout+p.stderr).decode(errors='replace')[-2000:]})
        except subprocess.TimeoutExpired:q.append({'rc':124,'output':'timeout'})
    same=q[0]['rc']==q[1]['rc']==0 and a.is_file() and b.is_file() and sha(a)==sha(b)
    row['records'].append({'id':e['id'],'source':e['source'],'source_sha256':sha(s),'built':q[0]['rc']==0,'reproducible':same,'cross_driver_sha256':sha(a) if a.is_file() else None,'builds':q})
    (W/'report.json').write_text(json.dumps(row,indent=2))
    print(e['id'], 'reproducible' if same else 'FAILED',flush=True)
row['built']=sum(x['built'] for x in row['records']);row['reproducible']=sum(x['reproducible'] for x in row['records']);row['drivers']=len(row['records'])
(W/'report.json').write_text(json.dumps(row,indent=2));print(row['built'],row['reproducible'],row['drivers'])
