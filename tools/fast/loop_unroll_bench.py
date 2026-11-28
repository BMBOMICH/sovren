#!/usr/bin/env python3
"""Unchanged pinned 200M-step LCG versus a prior compiler and native GCC."""
from pathlib import Path
import subprocess,tempfile,statistics,resource,json,hashlib,os,time,argparse
ap=argparse.ArgumentParser();ap.add_argument('--baseline',required=True);ap.add_argument('--compiler',default='compilers/linux/compiler');a=ap.parse_args()
r=Path(__file__).resolve().parents[2];os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
src=r/'tests/exec/lcg.sov';cs=r/'tools/fast/twins/lcg.c'
def run(cmd):
 start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=r,capture_output=True,timeout=18)
 assert p.returncode==0,(cmd,p.returncode,p.stderr)
 return p.stdout,time.perf_counter_ns()-start
with tempfile.TemporaryDirectory(prefix='sov-unroll-bench-') as td:
 t=Path(td);images={k:t/k for k in ['baseline','candidate','gcc']}
 for k,cc in [('baseline',(r/a.baseline).resolve()),('candidate',(r/a.compiler).resolve())]:run([cc,src,'-o',images[k]])
 run(['gcc','-O3','-march=native','-flto',cs,'-o',images['gcc']])
 vals={k:[] for k in images};expected='617aacc345ddc0bbc3cdd1d272bed92d040ba3e4a1d18f0db64906bef5476c1a'
 for i in range(5):
  for k in list(images)[::1 if i%2==0 else -1]:
   data,ns=run([images[k]]);assert hashlib.sha256(data).hexdigest()==expected,(k,data);vals[k].append(ns)
 report=dict(source=str(src.relative_to(r)),source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),twin=str(cs.relative_to(r)),twin_sha256=hashlib.sha256(cs.read_bytes()).hexdigest(),compiler_sha256=hashlib.sha256(((r/a.compiler).resolve()).read_bytes()).hexdigest(),scope='unchanged 200M-step LCG; fresh serial alternating pinned process wall times including GNU timeout; five samples per lane',samples_ns=vals,median_ms={k:statistics.median(v)/1e6 for k,v in vals.items()},image_bytes={k:v.stat().st_size for k,v in images.items()},stdout_sha256=expected)
 (r/'tools/fast/evidence/loop-unroll-bench.json').write_text(json.dumps(report,indent=2)+'\n');print(report['median_ms'],report['image_bytes'])
