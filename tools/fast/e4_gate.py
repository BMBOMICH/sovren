#!/usr/bin/env python3
"""E4 exact-copy correctness and fixed fresh-process timing observations.

The owner retired the 30 ms copy-time release ceiling on 2026-12-13. Keep
the exact workload, seven-sample medians, full-byte oracles, page-boundary
guards and overlap controls; latency is reported without a pass/fail cutoff.

Select the lowest allowed CPU by its identifier before measuring. No timing
sample, attempt or CPU is selected using its achieved result.
"""
import argparse,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def isolated_cpu(compiler):
 cpus=sorted(os.sched_getaffinity(0))
 if not cpus:raise RuntimeError('empty CPU affinity')
 return str(cpus[0]),{'allowed_cpus':cpus,'rule':'lowest allowed CPU identifier, chosen before timing','timing_based_selection':False}

def threads_of(pid):
 try:return int(Path(f'/proc/{pid}/status').read_text().split('Threads:')[1].split()[0])
 except (OSError,IndexError):return None
def run(cmd,timeout=120):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=timeout)
 if p.returncode:raise RuntimeError((cmd,p.returncode,p.stdout[-2000:],p.stderr[-2000:]))
 return p.stdout.decode()
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--output",type=Path,default=ROOT/"tools/fast/evidence/E4-2026-11-28.json")
 parser.add_argument("--compiler",type=Path,default=ROOT/"compilers/linux/compiler")
 args=parser.parse_args()
 output=args.output
 compiler=(ROOT/args.compiler).resolve()
 cpu,pin_evidence=isolated_cpu(compiler)
 with tempfile.TemporaryDirectory(prefix='sovren-e4-',dir='/tmp') as td:
  t=Path(td);guard=t/'guard'
  run(['gcc','-O2','tools/fast/fixtures/e4_copy_guard.c','tools/fast/kernels_c3.S','-o',guard])
  # Streaming cases cover the 4 MiB threshold at every alignment.
  checks=run(['taskset','-c',cpu,guard],timeout=240).strip()
  reports=[]
  for size,count in [(8388608,32),(67108864,1)]:
   report=t/f'{size}.json'
   run(['taskset','-c',cpu,sys.executable,'-B','tools/fast/memory_roofline.py','--compiler',compiler,'--repeat','7','--bytes',size,'--operations',count,'--output',report])
   measured=json.loads(report.read_text())
   if measured.get('compiler_sha256')!=hashlib.sha256(compiler.read_bytes()).hexdigest():raise RuntimeError('compiler identity drift')
   if not measured.get('correct') or len(measured['rows'])!=2:raise RuntimeError('incomplete memory oracle')
   for row in measured['rows']:
    if not row['byte_equal'] or row['bytes_per_operation']!=size or row['operations']!=count:raise RuntimeError('wrong workload or output')
    if set(row['samples_ns'])!={'sov','glibc'} or any(len(v)!=7 for v in row['samples_ns'].values()):raise RuntimeError('incomplete fixed sample population')
   reports.append(measured)
  out=dict(item='E4',date='2026-11-28',base_commit=run(['git','rev-parse','HEAD']).strip(),
   compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
   cpu_pin=cpu,cpu_pin_evidence=pin_evidence,scratch_parent='/tmp',no_disk_compilation_cache=True,
   historical_fixture='The original 40.6 ms source is absent; both retained exact-byte fixtures are independently reported and neither is relabeled as the historical workload.',
   correctness=dict(passed=True,guard=checks,full_outputs_equal=True),measurements=reports,
   performance_ceiling_status='RETIRED',
   scope_decision='Owner-directed retirement dated 2026-12-13; retain seven-sample timings as observations.',
   passed=all(d.get('correct') and len(d.get('rows',[]))==2 for d in reports))
  output.parent.mkdir(parents=True,exist_ok=True)
  output.write_text(json.dumps(out,indent=2)+'\n')
  print('E4',out['passed'],checks)
  for d in reports:
   r=next(r for r in d['rows'] if r['name']=='copy');print(r['bytes_per_operation'],r['operations'],r['median_ms'],r['ratio'])
 return out
if __name__=='__main__':raise SystemExit(0 if main()['passed'] else 1)