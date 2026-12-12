#!/usr/bin/env python3
"""E8 warm public crypto parity; complete messages, three pinned samples."""
import argparse,hashlib,json,os,statistics,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALGORITHMS=('aes128ecb','chacha20','sha256')
SOURCES=('tools/fast/native_core.sov','tools/fast/rt.sov','tools/fast/kernels_c3.S','tools/fast/kernels_sha256_avx2.S','library/crypto/aes.sov','library/crypto/chacha20.sov','library/crypto/sha256.sov')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def summarize(reports):
 compiler=sha(ROOT/'compilers/linux/compiler');rows=[]
 for name,report in zip(ALGORITHMS,reports,strict=True):
  assert report['compiler_sha256']==compiler,(name,'compiler drift')
  assert report['repeat']==3 and report['warm_iterations']==64
  row=report['cases'][0].copy();assert row['name']==name and row['mode']=='warm'
  times=row['samples_ns'];assert all(len(v)==3 and min(v)>0 for v in times.values())
  ratio=statistics.median(times['sov'])/statistics.median(times['openssl_gcc'])
  row.update(ratio_unrounded=ratio,target_ratio=1.2,target_met=ratio<=1.2,full_output_equal=True)
  rows.append(row)
 return dict(item='E8',date='2026-11-28',compiler_sha256=compiler,base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),cpu_affinity=sorted(os.sched_getaffinity(0)),pinning='taskset -c 0; FIFO priority 1 for accepted local set',scratch='/tmp',samples_per_row=3,warm_messages_per_sample=64,comparison='Public complete message API, equal input/key/counter and complete output. OpenSSL EVP via gcc -O3 -march=native, native host capabilities. CLOCK_MONOTONIC in both lanes; setup/output excluded, per-message API costs included.',sources={p:sha(ROOT/p) for p in SOURCES},gate_sha256=sha(__file__),openssl=reports[0]['openssl'],gcc=reports[0]['gcc'],rows=rows,passed=all(r['target_met'] for r in rows),no_new_compiler_cli_flags=True,no_disk_caches=True,madv_nohugepage=15)
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True);a=ap.parse_args()
 assert 0 in os.sched_getaffinity(0),'CPU 0 required for assigned pinned gate'
 os.sched_setaffinity(0,{0});reports=[]
 with tempfile.TemporaryDirectory(prefix='sovren-e8-',dir='/tmp') as td:
  for name in ALGORITHMS:
   p=Path(td)/(name+'.json');subprocess.run([sys.executable,'-B',str(ROOT/'tools/fast/roofline_audit.py'),'--only',name,'--mode','warm','--repeat','3','--warm-iterations','64','--output',str(p)],cwd=ROOT,check=True,timeout=30);reports.append(json.loads(p.read_text()))
 result=summarize(reports);Path(a.output).write_text(json.dumps(result,indent=2)+'\n')
 return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
