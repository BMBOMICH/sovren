"""Qualify the published 51-case manifest against the original compiler.

Distinguishes equal images, executed comparisons, refusals, and legacy fallback.
"""
from pathlib import Path
import hashlib, json, os, re, subprocess

ROOT=Path(__file__).resolve().parents[2]
D=Path('/tmp/m7/pure-workloads');D.mkdir(exist_ok=True)
ENGINE=os.environ.get('FAST_ENGINE','/tmp/pure-gen2')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args,timeout=40):
    try:
        p=subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,timeout=timeout)
        return dict(rc=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'))
    except subprocess.TimeoutExpired:return dict(rc='timeout')
def main():
    sources=sorted((ROOT/'tests').glob('*.sov'))+sorted((ROOT/'work').rglob('*.sov'))[:40]
    assert len(sources)==51,len(sources)
    report=[]
    for src in sources:
        output=D/'image';reference=D/'reference';trace=D/'exec.trace'
        output.unlink(missing_ok=True);reference.unlink(missing_ok=True)
        control=run(['/tmp/control_compiler',src,'-o',output])
        if output.exists():output.rename(reference)
        candidate=run(['strace','-qq','-f','-e','execve','-o',trace,ENGINE,src,'-o',output])
        fallback='compiler_multipass' in trace.read_text()
        row=dict(source=str(src.relative_to(ROOT)),control=control,candidate=candidate,fallback=fallback)
        if control['rc']==0 and reference.exists():
            assert candidate['rc']==0 and output.exists(),row
            row['image_equal']=sha(reference)==sha(output)
            if row['image_equal']:row['proof']='byte-identical image'
            else:
                a=run([reference],10);b=run([output],10)
                if a==b and a['rc']!='timeout':row['proof']='executed output/exit/stderr match'
                else:
                    # Confirm varying control address lines with a second run.
                    again=run([reference],10)
                    aa=a.get('stdout','').splitlines();bb=b.get('stdout','').splitlines();cc=again.get('stdout','').splitlines()
                    slots=[i for i,(x,y) in enumerate(zip(aa,cc)) if x!=y]
                    assert len(aa)==len(bb)==len(cc) and slots and a['rc']==b['rc']==again['rc'] and a.get('stderr')==b.get('stderr')==again.get('stderr'),(row,a,b,again)
                    for i,(x,y,z) in enumerate(zip(aa,bb,cc)):
                        if i in slots:assert all(re.fullmatch(r'-?\d+',v) and abs(int(v))>4096 for v in (x,y,z))
                        else:assert x==y==z,(row,i,x,y,z)
                    row['proof']='executed match with verified varying address lines';row['address_lines']=slots
                row['control_run']=a;row['candidate_run']=b
        else:
            assert control['rc']!='timeout' and candidate==control,(row,control,candidate)
            row['proof']='identical refusal'
        report.append(row)
        (D/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print('PURE WORKLOAD',len(report),row['source'],row['proof'],'fallback='+str(fallback),flush=True)
    print('PURE WORKLOAD RESULT',len(report),'/51; fallbacks',sum(r['fallback'] for r in report),flush=True)
if __name__=='__main__':main()
