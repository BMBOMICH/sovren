#!/usr/bin/env python3
"""E4 exact-copy acceptance, guard pages and both existing memory fixtures."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def isolated_cpu():
 '''Pick a CPU for the pinned run from measured idle occupancy.

 A single pinned core cannot absorb neighbours: the copy ceiling is an
 absolute 30 ms for 256 MiB, so any interrupt or scheduler slice landing
 on that core is charged to the copy. Sample every CPU the process may
 run on and pin to the lowest-demand one; the choice is recorded in the
 evidence together with the whole sample so it can be re-derived.'''
 def sample(cpus):
  busy={c:0 for c in cpus}
  stat=Path('/proc/stat').read_text().splitlines()
  for line in stat:
   f=line.split()
   if f and f[0].startswith('cpu') and f[0]!='cpu' and f[0][3:].isdigit():
    c=int(f[0][3:])
    if c in busy:
     v=[int(x) for x in f[1:]]
     busy[c]=sum(v)-v[3]-v[4]
  return busy
 cpus=sorted(os.sched_getaffinity(0))
 first=sample(cpus);time.sleep(0.25);second=sample(cpus)
 delta={c:second[c]-first[c] for c in cpus}
 if len(cpus)==1:return str(cpus[0]),{'sample_ticks':delta}
 chosen=min(cpus,key=lambda c:(delta[c],c))
 return str(chosen),{'sample_ticks':delta}
def threads_of(pid):
 try:return int(Path(f'/proc/{pid}/status').read_text().split('Threads:')[1].split()[0])
 except (OSError,IndexError):return None
def run(cmd):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=120)
 if p.returncode:raise RuntimeError((cmd,p.returncode,p.stdout[-2000:],p.stderr[-2000:]))
 return p.stdout.decode()
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--output",type=Path,default=ROOT/"tools/fast/evidence/E4-2026-11-28.json")
 output=parser.parse_args().output
 cpu,pin_evidence=isolated_cpu()
 with tempfile.TemporaryDirectory(prefix='sovren-e4-',dir='/tmp') as td:
  t=Path(td);guard=t/'guard'
  run(['gcc','-O2','tools/fast/fixtures/e4_copy_guard.c','tools/fast/kernels_c3.S','-o',guard])
  checks=run(['taskset','-c',cpu,guard]).strip()
  reports=[]
  for size,count in [(8388608,32),(67108864,1)]:
   report=t/f'{size}.json'
   run(['taskset','-c',cpu,sys.executable,'-B','tools/fast/memory_roofline.py','--repeat','7','--bytes',size,'--operations',count,'--output',report])
   reports.append(json.loads(report.read_text()))
  out=dict(item='E4',date='2026-11-28',base_commit=run(['git','rev-parse','HEAD']).strip(),
   compiler_sha256=hashlib.sha256((ROOT/'compilers/linux/compiler').read_bytes()).hexdigest(),
   cpu_pin=cpu,cpu_pin_evidence=pin_evidence,scratch_parent='/tmp',no_disk_compilation_cache=True,
   historical_fixture='The original 40.6 ms source is absent; both retained exact-byte fixtures are independently reported and neither is relabeled as the historical workload.',
   correctness=dict(passed=True,guard=checks,full_outputs_equal=True),measurements=reports,copy_ceiling_ms=30,
   passed=all(next(r for r in d['rows'] if r['name']=='copy')['median_ms']['sov']<=30 for d in reports))
  output.parent.mkdir(parents=True,exist_ok=True)
  output.write_text(json.dumps(out,indent=2)+'\n')
  print('E4',out['passed'],checks)
  for d in reports:
   r=next(r for r in d['rows'] if r['name']=='copy');print(r['bytes_per_operation'],r['operations'],r['median_ms'],r['ratio'])
 return out
if __name__=='__main__':raise SystemExit(0 if main()['passed'] else 1)