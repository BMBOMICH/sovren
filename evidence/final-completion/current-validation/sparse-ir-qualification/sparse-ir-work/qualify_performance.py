from pathlib import Path
import os,sys,subprocess,json,hashlib,statistics,importlib.util
r=Path('/root/sovren-fast');os.chdir(r);d=r/'work/completion-20261207/sparse-ir-work';os.sched_setaffinity(0,{0})
spec=importlib.util.spec_from_file_location('bench',r/'tests/tccbench/bench.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
def run(c):
 p=subprocess.run(list(map(str,c)),capture_output=True,timeout=60);assert p.returncode==0,(c,p.returncode,p.stdout[-300:],p.stderr[-500:]);return p
(d/'launch.c').write_text((r/'tools/fast/startup_measure.c').read_text().replace('runs < 3','runs < 1'))
run(['cc','-O2',d/'launch.c','-o',d/'launch'])
ccs={'baseline':r/'work/completion-20261207/apple-threads/x64-record-5','candidate':d/'scratch5'}
rows=[]
for name,src,flags,count in [('small',r/'tests/tccbench/s.sov',[],21),('medium',r/'tests/tccbench/m.sov',[],21),('large',r/'tests/tccbench/l.sov',[],21),('self',None,['--unsafe','--allow-fs'],15),('jobs1',r/'work/completion-20261207/compact-jobs-profile/cold_jobs.sov',['-j','1'],3),('jobs4',r/'work/completion-20261207/compact-jobs-profile/cold_jobs.sov',['-j','4'],3)]:
 if name.startswith('jobs'):os.sched_setaffinity(0,{0,2,4,6})
 commands={k:[cc,(r/'tools/fast/native_core.sov' if k=='baseline' else d/'compiler.sov') if src is None else src,'-o',d/(name+'-c-'+k),*flags] for k,cc in ccs.items()}
 if name in ['small','medium','large']:
  case={'small':'s','medium':'m','large':'l'}[name];commands['tcc']=[r/'tests/tccinst/bin/tcc','-B'+str(r/'tests/tccinst/lib/tcc'),'-o',d/(name+'-tcc'),r/f'tests/tccbench/{case}.c']
 times={k:[] for k in commands}
 for i in range(count):
  order=list(commands);at=i%len(order);order=order[at:]+order[:at]
  for k in order:times[k].extend(json.loads(run([d/'launch',1,*commands[k]]).stdout))
 med={k:statistics.median(v)/1e6 for k,v in times.items()};sha={k:hashlib.sha256((d/(name+'-c-'+k)).read_bytes()).hexdigest() for k in ccs}
 if name=='self':
  for k in ccs:assert sha[k]==hashlib.sha256(ccs[k].read_bytes()).hexdigest(),(k,'self fixed point')
 if name.startswith('jobs'):
  a=run([d/(name+'-c-baseline')]);bjob=run([d/(name+'-c-candidate')]);assert (a.stdout,a.stderr)==(bjob.stdout,bjob.stderr),name
 row=dict(case=name,median_ms=med,samples_ns=times,candidate_over_baseline=med['candidate']/med['baseline'],sha256=sha)
 if 'tcc' in med:
  row['candidate_over_tcc']=med['candidate']/med['tcc'];case={'small':'s','medium':'m','large':'l'}[name]
  for k in commands:
   p=subprocess.run([str(d/(name+'-tcc' if k=='tcc' else name+'-c-'+k))],capture_output=True);want=b.oracle((r/f'tests/tccbench/{case}.c' if k=='tcc' else src).read_text(),k=='tcc');assert (p.returncode,p.stdout,p.stderr)==want,(name,k,p.returncode,want)
 rows.append(row);(d/'native-paired.json').write_text(json.dumps(dict(policy='Fresh native children, rotating order, physical CPU set; two untimed warm children before each native sample; no saved translations.',rows=rows),indent=2)+'\n');print(name,med,flush=True)
