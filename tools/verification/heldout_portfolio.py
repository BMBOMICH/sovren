#!/usr/bin/env python3
"""Held-out portfolio, exact outputs, checkpoint comparison, and IPO resource budgets."""
import argparse,hashlib,json,math,os,random,resource,statistics,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(cmd,timeout=60,expected_stderr=None):
    start=time.perf_counter_ns()
    p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=timeout)
    if p.returncode:raise RuntimeError((list(map(str,cmd)),p.returncode,p.stderr[-2000:].decode(errors='replace')))
    if expected_stderr is not None and p.stderr != expected_stderr:raise RuntimeError(('unexpected complete stderr',list(map(str,cmd)),p.stderr.hex()))
    return p.stdout,time.perf_counter_ns()-start
def interval(a,b,seed=1729):
    rng=random.Random(seed);v=[]
    for _ in range(2000):
        ids=[rng.randrange(len(a)) for _ in a]
        v.append(statistics.median(a[i] for i in ids)/statistics.median(b[i] for i in ids))
    v.sort();return [v[49],v[1949]]
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True,type=Path)
    ap.add_argument('--repeat',type=int,default=15)
    ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    ap.add_argument('--checkpoint',type=Path,default=ROOT/'work/resume-20261210/sequential/promoted/sovren-backend-linux-x64.pack');a=ap.parse_args()
    os.environ['SOVREN_ARM64_KERNEL']='/root/sovren-arm64-test-kernel';os.environ['TMPDIR']='/tmp'
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    work=a.output.parent/(a.output.stem+'-artifacts');work.mkdir(parents=True,exist_ok=True)
    assert str(work.resolve()).startswith(('/tmp/','/var/tmp/'))
    compiler=a.compiler.resolve();old=a.checkpoint.resolve()
    goose=json.loads((ROOT/'work/resume-20261210/sequential/m17-goose.json').read_text())
    # Inventory and weights are fixed before timing; a missing/broken row cannot be dropped.
    cases=[dict(name='goose-'+r['name'],source=r['source'],twin=r['twin'],expected=r['stdout_sha256']) for r in goose['rows']]
    import sys
    sys.path.insert(0,str(ROOT/'tools/fast'))
    from c3_audit import ROWS
    manifest={r['name']:r['stdout_sha256'] for r in json.loads((ROOT/'tools/fast/targets/bench_manifest.json').read_text())['rows'] if 'stdout_sha256' in r}
    for name,(_,_,_,expected) in ROWS.items():
        cases.append(dict(name='exec-'+name,source='tests/exec/'+name+'.sov',twin='tools/fast/twins/'+name+'.c',expected=hashlib.sha256(expected).hexdigest() if expected is not None else manifest[name],flags=['--allow-fs'] if name=='io' else []))
    assert a.repeat>=7 and len(cases)==29 and len({c['name'] for c in cases})==29, 'nonempty fixed 29-case population and >=7 samples required'
    result=dict(schema=1,items=['M17','M19'],compiler_sha256=sha(compiler),checkpoint_backend_sha256=sha(old),
        native_core_sha256=sha(ROOT/'tools/fast/native_core.sov'),cpu=min(os.sched_getaffinity(0)),repeat=a.repeat,
        gcc_flags=['-O3','-march=native','-flto'],weights='equal weight per 29 predeclared retained workloads',
        policy='serial, rotated three-lane fresh processes; median spawn-to-reap wall; no discarded samples; current sources and libraries in every lane',
        budgets=dict(compile_wall_ms_max=250,compile_rss_KiB_max=65536,code_growth_ratio_max=1.25,code_growth_allowance_bytes=4096),
        budget_scope='cold per-application Sovren build (sources <= 1 MiB); 250 ms observed wall acceptance budget, 64 MiB observed RSS and <=25% plus one page emitted growth versus checkpoint; M16 has stricter independent goals',
        pgo=dict(implemented=False,profile_provenance=None,status='OPEN; no profile-trained result claimed'),
        lto=dict(status='automatic source/module reachability and bounded IPO; no separate object LTO or dynamic ABI devirtualization claim'),
        rows=[])
    (work/'predeclared-inventory.json').write_text(json.dumps(dict(cases=cases,budgets=result['budgets']),indent=2)+'\n')
    for case in cases:
        name=case['name'];images={k:work/(name+'-'+k) for k in ['sov','checkpoint','gcc']}
        commands={'sov':[compiler,ROOT/case['source'],'-o',images['sov'],*case.get('flags',[])],
                  'checkpoint':[old,ROOT/case['source'],'-o',images['checkpoint'],*case.get('flags',[])],
                  'gcc':['gcc',*result['gcc_flags'],ROOT/case['twin'],'-o',images['gcc']]}
        row=dict(**case,commands={k:list(map(str,v)) for k,v in commands.items()},source_sha256=sha(ROOT/case['source']),twin_sha256=sha(ROOT/case['twin']))
        try:
            builds={}
            for lane,cmd in commands.items():
                timing=work/(name+'-'+lane+'.buildtime');start=time.perf_counter_ns()
                out,_=run(['/usr/bin/time','-f','%e %M','-o',timing,*cmd])
                wall=time.perf_counter_ns()-start;elapsed,rss=timing.read_text().split()
                builds[lane]=dict(wall_ns=wall,time_elapsed_s=float(elapsed),peak_rss_KiB=int(rss),image_bytes=images[lane].stat().st_size,image_sha256=sha(images[lane]))
            samples={k:[] for k in images}
            for i in range(a.repeat):
                order=list(images);order=order[i%3:]+order[:i%3]
                if i%2:order=order[::-1]
                for lane in order:
                    data,elapsed=run([images[lane]],expected_stderr=b'')
                    if hashlib.sha256(data).hexdigest()!=case['expected']:raise ValueError((name,lane,'independent pinned output mismatch',data[:160]))
                    samples[lane].append(elapsed)
            med={k:statistics.median(v) for k,v in samples.items()}
            ratio=med['sov']/med['checkpoint'];ci=interval(samples['sov'],samples['checkpoint'])
            identical=images['sov'].read_bytes()==images['checkpoint'].read_bytes()
            budgets=dict(compile_time=builds['sov']['wall_ns']<=250e6,compile_rss=builds['sov']['peak_rss_KiB']<=65536,
                code_growth=builds['sov']['image_bytes']<=builds['checkpoint']['image_bytes']*1.25+4096)
            row.update(builds=builds,samples_ns=samples,median_ms={k:v/1e6 for k,v in med.items()},
                versus_checkpoint=ratio,versus_gcc=med['sov']/med['gcc'],checkpoint_ratio_95pct_bootstrap=ci,
                checkpoint_image_identical=identical,significant_regression=not identical and ci[0]>1,
                budgets=budgets,correct=True)
            print(name,'checkpoint',round(ratio,3),'gcc',round(row['versus_gcc'],3),'same',identical,flush=True)
        except Exception as exc:row.update(correct=False,error=repr(exc));print('FAIL',name,repr(exc),flush=True)
        result['rows'].append(row);a.output.write_text(json.dumps(result,indent=2)+'\n')
    valid=[r for r in result['rows'] if r.get('correct')]
    result['correctness_passed']=len(valid)==len(cases)
    if valid:
        result['geomean_vs_checkpoint']=math.exp(statistics.mean(math.log(r['versus_checkpoint']) for r in valid))
        result['geomean_vs_gcc']=math.exp(statistics.mean(math.log(r['versus_gcc']) for r in valid))
    result['significant_regressions']=[r['name'] for r in valid if r['significant_regression']]
    result['budgets_passed']=bool(valid) and all(all(r['budgets'].values()) for r in valid)
    result['m17_passed']=result['correctness_passed'] and not result['significant_regressions'] and result['geomean_vs_checkpoint']<1
    result['m19_resource_budgets_passed']=result['correctness_passed'] and result['budgets_passed']
    result['m19_complete']=False
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['rows']},indent=2),flush=True)
    return 0 if result['m17_passed'] and result['m19_resource_budgets_passed'] else 1
if __name__=='__main__':raise SystemExit(main())
