import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import hashlib, importlib.util, json, subprocess, sys

R = Path(next((x for x in sys.argv[1:] if not x.startswith('--')), str(_sovren_root())))
W = R/'work/repair/resume/arm-final'
W.mkdir(parents=True, exist_ok=True)
spec=importlib.util.spec_from_file_location('corpus', R/'tests/conformance/language_conformance.py')
c=importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args, timeout=240):
    try:
        q=subprocess.run(list(map(str,args)),cwd=R,capture_output=True,timeout=timeout)
        return dict(rc=q.returncode,stdout=q.stdout.decode(errors='replace'),stderr=q.stderr.decode(errors='replace')[-3000:])
    except subprocess.TimeoutExpired:
        return dict(rc=124,stdout='',stderr='timeout')

rows=[]
targets=('linux/arm64-shared-object','android/shared-object') if '--shared-only' in sys.argv else ('linux/arm64','android')
for target in targets:
    d=W/target.replace('/','-'); d.mkdir(exist_ok=True)
    src=R/'compilers'/target/'compiler.sov'
    cc=d/'cross'; cc2=d/'cross2'
    row=dict(target=target,source_sha256=sha(src),execution='QEMU AArch64 Linux syscall execution; Android device not validated',native_platform_validated=False,generations=[],cases=[])
    def save():
        (d/'report.json').write_text(json.dumps(row,indent=2))
    row['build']=run([R/'compilers/linux/compiler',src,'-o',cc])
    row['build2']=run([R/'compilers/linux/compiler',src,'-o',cc2])
    row['reproducible']=row['build']['rc']==row['build2']['rc']==0 and sha(cc)==sha(cc2)
    save()
    if not row['reproducible']: raise SystemExit(1)
    prefix=['qemu-aarch64']
    if 'shared-object' in target:
        prefix+=['-L','/usr/aarch64-linux-gnu',R/'work/repair/resume/shared/loader']
    import shlex
    row['positive']=run([sys.executable,R/'tests/conformance/native.py','--native',cc,'--runner',shlex.join(list(map(str,prefix))),'--output',d/'positive.json'])
    save()
    for name,want in c.EXPECTED.items():
        image=d/(name+'.elf')
        build=run([cc,c.CORPUS/name,'-o',image])
        cell=dict(name=name,build=build,passed=False)
        if build['rc']==0:
            image.chmod(0o755)
            execute=run([*prefix,image,*c.CASE_ARGV.get(name,[])])
            cell.update(execution=execute,passed=execute['rc']==0 and execute['stdout']=='\n'.join(want)+'\n' and execute['stderr']=='')
        row['cases'].append(cell); save()
    image=d/'gen-0'
    row['emit_self']=run([cc,src,'-o',image]); save()
    if row['emit_self']['rc']==0:
        image.chmod(0o755); row['generations'].append(sha(image))
        for i in range(1,4):
            out=d/f'gen-{i}'
            q=run([*prefix,image,src,'-o',out])
            row.setdefault('self_checks',[]).append(q); save()
            if q['rc']!=0: break
            out.chmod(0o755); row['generations'].append(sha(out)); image=out; save()
    row['fixed_point']=len(row['generations'])==4 and len(set(row['generations']))==1
    row['passed']=row['reproducible'] and row['positive']['rc']==0 and all(x['passed'] for x in row['cases']) and row['fixed_point']
    save(); rows.append(row)
    print(json.dumps({k:row[k] for k in ('target','reproducible','fixed_point','passed')}),flush=True)
    if row['passed']:
        import shutil
        shutil.copy2(cc,R/'compilers'/target/'compiler')
    else: raise SystemExit(1)
(W/'report.json').write_text(json.dumps(rows,indent=2))
