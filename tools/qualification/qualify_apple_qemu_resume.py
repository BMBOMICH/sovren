import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import argparse,hashlib,importlib.util,json,subprocess,sys
R=_sovren_root();W=R/'work/repair/resume/apple/qemu';W.mkdir(exist_ok=True,parents=True)
LOADER=R/'work/repair/resume/apple/darwin-qemu-loader'
sp=importlib.util.spec_from_file_location('corpus',R/'tests/conformance/language_conformance.py');c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
p=argparse.ArgumentParser();p.add_argument('--target',default='arm64_32');a=p.parse_args();t=a.target;d=W/t;d.mkdir(exist_ok=True)
src=R/'compilers/apple'/t/'compiler.sov';cc=d/'cross';cc2=d/'cross-2';row={'target':t,'native_platform_validated':False,'execution':'QEMU AArch64 with modeled Darwin ABI; SVC trap rendezvous in disposable loaded memory','primitives_substituted':False,'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'cases':[],'generations':[]}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save():(d/'report.json').write_text(json.dumps(row,indent=2))
def run(args,timeout=240):
 try:
  q=subprocess.run(list(map(str,args)),cwd=R,capture_output=True,timeout=timeout);return {'rc':q.returncode,'stdout':q.stdout.decode(errors='replace'),'stderr':q.stderr.decode(errors='replace')[-4000:]}
 except subprocess.TimeoutExpired:return {'rc':124,'stdout':'','stderr':'timeout'}
row['build']=run([R/'compilers/linux/compiler',src,'-o',cc]);row['build2']=run([R/'compilers/linux/compiler',src,'-o',cc2]);row['reproducible']=row['build']['rc']==row['build2']['rc']==0 and sha(cc)==sha(cc2);save()
assert row['reproducible'],row
row['positive']=run([sys.executable,R/'tests/conformance/native.py','--native',cc,'--runner','qemu-aarch64 '+str(LOADER),'--output',d/'positive.json'],600);save()
for name,want in c.EXPECTED.items():
 image=d/(name+'.macho');image.unlink(missing_ok=True);b=run([cc,c.CORPUS/name,'-o',image]);cell={'name':name,'build':b,'passed':False}
 if b['rc']==0 and image.is_file():
  e=run(['qemu-aarch64',LOADER,image,*c.CASE_ARGV.get(name,[])]);cell['execution']=e;cell['passed']=e['rc']==0 and e['stdout']=='\n'.join(want)+'\n'
 row['cases'].append(cell);save()
row['corpus_passed']=sum(x['passed'] for x in row['cases']);image=d/'gen-0.macho';image.unlink(missing_ok=True);row['self_emit']=run([cc,src,'-o',image]);row['self_checks']=[];save()
if row['self_emit']['rc']==0:
 row['generations'].append(sha(image));save()
 for i in range(1,4):
  out=d/f'gen-{i}.macho';out.unlink(missing_ok=True);q=run(['qemu-aarch64',LOADER,image,src,'-o',out],1800);row['self_checks'].append(q);save()
  if q['rc']!=0 or not out.is_file():break
  row['generations'].append(sha(out));image=out;save()
row['fixed_point']=len(row['generations'])==4 and len(set(row['generations']))==1
row['passed']=row['reproducible'] and row['positive']['rc']==0 and row['corpus_passed']==16 and row['fixed_point'];save()
print(json.dumps({k:row[k] for k in ('target','reproducible','corpus_passed','fixed_point','passed')}),flush=True)
