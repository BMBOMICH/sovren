"""Milestone 7 replay harness. All build images and receipts live in /tmp/m7."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,time,re

ROOT=Path(__file__).resolve().parents[2]
D=Path('/tmp/m7');D.mkdir(exist_ok=True)
CONTROL=Path('/tmp/control_compiler')
FAST=Path(os.environ.get('FAST_ENGINE', '/tmp/fsp-m7'))

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(args,timeout=40,env=None):
    try:
        p=subprocess.run(list(map(str,args)),cwd=ROOT,env=env,capture_output=True,
                         stdin=subprocess.DEVNULL,timeout=timeout)
        return dict(rc=p.returncode,stdout=p.stdout.decode(errors='replace'),
                    stderr=p.stderr.decode(errors='replace'))
    except subprocess.TimeoutExpired as e:
        return dict(rc='timeout',stdout=(e.stdout or b'').decode(errors='replace'),
                    stderr=(e.stderr or b'').decode(errors='replace'))

def lock_sha(rel):
    """Current artifact hash from the Wave 0 lock, never a literal.

    A hard-coded hash here goes stale the moment the core is promoted, which is
    exactly the failure N25 recorded: the gate then fails for the wrong reason
    and stops protecting anything.
    """
    import json
    lock = ROOT/'tools/fast/targets/baseline_lock.json'
    if not lock.is_file():return None
    return json.loads(lock.read_text()).get(rel,{}).get('sha256')

def setup():
    shutil.copyfile(ROOT/'compilers/linux/compiler',CONTROL);CONTROL.chmod(0o755)
    want=lock_sha('compilers/linux/compiler')
    assert want is None or sha(CONTROL)==want,('control drift vs baseline_lock',sha(CONTROL),want)
    p=call(['gcc','-O2','-static','-o',FAST,ROOT/'tools/fast_singlepass.c'],timeout=120)
    (D/'build.json').write_text(json.dumps(p,indent=2)+'\n')
    assert p['rc']==0,p
    print('BUILT',FAST,FAST.stat().st_size,'CONTROL',sha(CONTROL),flush=True)

def sweep():
    assert FAST.exists() and CONTROL.exists()
    report=dict(control=sha(CONTROL),fast=sha(FAST),cases=[],caching=False)
    counts=dict(match=0,wrong=0,fallback=0,skip=0)
    paths=sorted((ROOT/'tests').glob('*.sov'))
    if len(sys.argv)>2 and sys.argv[2]=='runnable':
        previous=json.loads((D/'sweep.json').read_text())
        names={r['name'] for r in previous['cases'] if r['verdict']!='skip'}
        paths=[s for s in paths if s.stem in names]
    for src in paths:
        ref=D/'reference-test';out=D/'fast-test'
        ref.unlink(missing_ok=True);out.unlink(missing_ok=True)
        a=call([CONTROL,src,'-o',ref],timeout=40)
        row=dict(name=src.stem,control_compile=a)
        if a['rc']!=0 or not ref.exists():row['verdict']='skip'
        else:
            a=call([ref],timeout=10);row['control_run']=a
            if a['rc']=='timeout':row['verdict']='skip'
            else:
                b=call([FAST,src,'-o',out]);row['fast_compile']=b
                if b['rc']==3:row['verdict']='fallback'
                elif b['rc']!=0 or not out.exists():row['verdict']='wrong'
                else:
                    b=call([out],timeout=10);row['fast_run']=b
                    row['verdict']='match' if a==b else 'wrong'
        counts[row['verdict']]+=1;report['cases'].append(row)
        print(src.stem,row['verdict'],flush=True)
        report['counts']=counts;(D/'sweep.json').write_text(json.dumps(report,indent=2)+'\n')
    print('SWEEP',counts,flush=True)

def probe():
    env={**os.environ,'FAST_SAVE':str(D/'spliced.sov'),'FAST_DEBUG':'1'}
    p=call([FAST,ROOT/'compilers/linux/compiler.sov','-o','/tmp/gen1'],timeout=120,env=env)
    (D/'gen1-build.json').write_text(json.dumps(p,indent=2)+'\n')
    print('GEN1 BUILD',p['rc'],p['stderr'][-1200:],flush=True)
    assert p['rc']==0,p
    print('GEN1',Path('/tmp/gen1').stat().st_size,sha(Path('/tmp/gen1')),flush=True)
    q=call(['/tmp/gen1',ROOT/'tests/q0.sov','-o',D/'q0-gen1'],timeout=20)
    (D/'gen1-q0.json').write_text(json.dumps(q,indent=2)+'\n')
    print('GEN1 Q0',q,flush=True)

def addresses():
    report=[]
    for name in ('abi_probe','termkit-demo'):
        src=ROOT/'tests'/f'{name}.sov'
        ref=D/'address-ref';fast=D/'address-fast'
        assert call([CONTROL,src,'-o',ref])['rc']==0
        assert call([FAST,src,'-o',fast])['rc']==0
        a,b,c=call([ref]),call([ref]),call([fast])
        lines=[r['stdout'].splitlines(keepends=True) for r in (a,b,c)]
        assert len({len(x) for x in lines})==1
        slots=[]
        for i,(x,y,z) in enumerate(zip(*lines)):
            if x!=y:
                assert all(re.fullmatch(r'[0-9]+\n',s) and 4096<int(s)<2**47 for s in (x,y,z)),(name,i,x,y,z)
                slots.append(i)
            else: assert x==z,(name,i,x,z)
        assert slots and a['rc']==b['rc']==c['rc'] and a['stderr']==b['stderr']==c['stderr']
        report.append(dict(name=name,oracle_runs=[a,b],fast_run=c,address_lines=slots,
                           verdict='same behavior; explicitly identified ASLR-dependent address lines'))
        print('ADDRESS VERIFIED',name,slots,flush=True)
    (D/'address-check.json').write_text(json.dumps(report,indent=2)+'\n')

def workload51():
    paths=sorted((ROOT/'tests').glob('*.sov'))+sorted((ROOT/'work').rglob('*.sov'))[:40]
    assert len(paths)==51,len(paths)
    assert sha(Path('/tmp/gen2'))==sha(CONTROL)
    report=dict(scope='published M6 bench/sweep.py manifest: tests/*.sov plus first 40 work/**/*.sov',
                control=sha(CONTROL),candidate=sha(Path('/tmp/gen2')),cases=[],caching=False)
    out=D/'workload-image'
    for src in paths:
        builds=[]
        for compiler in (CONTROL,Path('/tmp/gen2')):
            out.unlink(missing_ok=True)
            r=call([compiler,src,'-o',out],timeout=40)
            builds.append(dict(result=r,sha256=sha(out) if r['rc']==0 and out.exists() else None))
        ok=builds[0]==builds[1] and builds[0]['result']['rc']!='timeout'
        report['cases'].append(dict(source=str(src.relative_to(ROOT)),builds=builds,match=ok))
        (D/'workload51.json').write_text(json.dumps(report,indent=2)+'\n')
        print('WORKLOAD',len(report['cases']),str(src.relative_to(ROOT)),ok,flush=True)
    passed=sum(r['match'] for r in report['cases'])
    print('WORKLOAD RESULT',passed,'/',len(paths),flush=True)
    assert passed==len(paths)

if __name__=='__main__':
    {'setup':setup,'sweep':sweep,'probe':probe,'addresses':addresses,'workload51':workload51}[sys.argv[1]]()
