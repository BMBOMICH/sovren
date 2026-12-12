#!/usr/bin/env python3
"""Zero-flag LCG31: independent affine oracle, held-out sizes, raw samples and code."""
import argparse,hashlib,json,os,statistics,struct,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def oracle(n,seed):
 a,b=1103515245,12345;ra,rb=1,0;mask=(1<<31)-1
 while n:
  if n&1:ra,rb=(a*ra)&mask,(a*rb+b)&mask
  a,b=(a*a)&mask,(a*b+b)&mask;n>>=1
 return (ra*seed+rb)&mask

def run(cmd):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=30)
 if p.returncode:raise RuntimeError((cmd,p.returncode,p.stderr.decode(errors='replace')))
 return p.stdout

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True,type=Path);ap.add_argument('--repeat',type=int,default=21);ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler');a=ap.parse_args()
 os.environ['SOVREN_ARM64_KERNEL']='/root/sovren-arm64-test-kernel';cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
 work=a.output.parent/(a.output.stem+'-artifacts');work.mkdir(exist_ok=True,parents=True);assert str(work.resolve()).startswith(('/tmp/','/var/tmp/'))
 cc=a.compiler.resolve();baseline=ROOT/'work/resume-20261210/sequential/promoted/sovren-backend-linux-x64.pack'
 report=dict(item='M18',compiler_sha256=sha(cc),baseline_sha256=sha(baseline),cpu_pin=cpu,repeat=a.repeat,rows=[],gcc_version=run(['gcc','--version']).decode().splitlines()[0],oracle='modular affine binary composition',semantics='checked signed arithmetic; 31-bit recurrence remains within signed 64-bit, so GCC signed arithmetic matches',public_optimization_flags=[],scope='2M plan workload and separate 200M retained fixture; no size substitution')
 for n,seed in [(0,123456789),(1,2147483647),(257,42),(2000000,123456789),(2000003,17),(200000000,123456789)]:
  stem=f'lcg31-{n}-{seed}';src=work/(stem+'.sov');twin=work/(stem+'.c')
  src.write_text(f'main:\n    x: {seed}\n    i: 0\n    as long as i < {n}\n        x: band(x * 1103515245 + 12345,2147483647)\n        i: i + 1\n    print x\n')
  twin.write_text('#include <stdio.h>\n#include <stdint.h>\nint main(void){int64_t x='+str(seed)+';for(int64_t i=0;i<'+str(n)+';i++)x=(x*1103515245+12345)&2147483647;printf("%ld\\n",x);return 0;}\n')
  images={'sov':work/(stem+'-sov'),'baseline':work/(stem+'-baseline'),'gcc':work/(stem+'-gcc')}
  commands=[[cc,src,'-o',images['sov']],[baseline,src,'-o',images['baseline']],['gcc','-O3','-march=native',twin,'-o',images['gcc']]]
  for cmd in commands:run(cmd)
  expected=(str(oracle(n,seed))+'\n').encode();times={k:[] for k in images}
  for i in range(a.repeat):
   order=list(images);order=order[i%3:]+order[:i%3]
   for lane in order:
    start=time.perf_counter_ns();got=run([images[lane]]);elapsed=time.perf_counter_ns()-start
    assert got==expected,(n,seed,lane,got,expected);times[lane].append(elapsed)
  med={k:statistics.median(v)/1e6 for k,v in times.items()};row=dict(iterations=n,seed=seed,samples_ns=times,median_ms=med,ratio=med['sov']/med['gcc'],versus_checkpoint=med['sov']/med['baseline'],output_sha256=hashlib.sha256(expected).hexdigest(),source_sha256=sha(src),twin_sha256=sha(twin),images={k:dict(path=str(v),sha256=sha(v),bytes=v.stat().st_size) for k,v in images.items()},correct=True)
  raw=images['sov'].read_bytes();entry=struct.unpack_from('<Q',raw,24)[0];off=struct.unpack_from('<Q',raw,32)[0];width,count=struct.unpack_from('<HH',raw,54)
  for j in range(count):
   tag,fl,p,va,_,fs,ms,al=struct.unpack_from('<IIQQQQQQ',raw,off+j*width)
   if tag==1 and fl&1:
    code=work/(stem+'.text.bin');code.write_bytes(raw[p:p+fs]);asm=run(['objdump','-D','-b','binary','-m','i386:x86-64','--adjust-vma='+str(va),'--start-address='+str(entry),code]);(work/(stem+'.asm')).write_bytes(asm)
  report['rows'].append(row);print(n,seed,med,'ratio',row['ratio'],flush=True)
 report['two_million_target_met']=next(x for x in report['rows'] if x['iterations']==2000000)['ratio']<=1
 report['historical_7_5508ms_target_met']=next(x for x in report['rows'] if x['iterations']==2000000)['median_ms']['sov']<=7.5508
 report['long_loop_target_met']=next(x for x in report['rows'] if x['iterations']==200000000)['ratio']<=1
 report['passed']=all(x['correct'] for x in report['rows']) and report['two_million_target_met'] and report['long_loop_target_met'];a.output.write_text(json.dumps(report,indent=2)+'\n');return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
