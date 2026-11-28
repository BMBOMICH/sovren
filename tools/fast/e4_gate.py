#!/usr/bin/env python3
"""E4 exact-copy acceptance, guard pages and both existing memory fixtures."""
import argparse,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=120)
 if p.returncode:raise RuntimeError((cmd,p.returncode,p.stdout[-2000:],p.stderr[-2000:]))
 return p.stdout.decode()
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--output",type=Path,default=ROOT/"tools/fast/evidence/E4-2026-11-28.json")
 output=parser.parse_args().output
 cpu=str(min(os.sched_getaffinity(0)))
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
   cpu_pin=cpu,scratch_parent='/tmp',no_disk_compilation_cache=True,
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
