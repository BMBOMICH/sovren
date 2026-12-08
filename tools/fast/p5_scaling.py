#!/usr/bin/env python3
"""Fresh-process 1/2/4/8-thread fixed-work scaling and independent result oracle."""
import argparse,datetime,hashlib,json,os,resource,statistics,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
COUNTS=(1,2,4,8)
ITERATIONS=40000000
CPU='worker n:\n    x: 1\n    i: 0\n    as long as i < n\n        x: wrap_mul(bxor(x,bshr(x,13)),6364136223846793005)\n        i: i + 1\n    return band(x,2147483647)\n'
BLOCK='worker n:\n    timer: array(i64,2)\n    timer[1]: 50000000\n    repeat n:\n        unsafe:\n            rc: syscall(35,timer.ptr,0,0,0,0,0)\n        if rc is not 0\n            return 0 - 1\n    return n\n'
C=r"""#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
struct job { long n; uint64_t result; };
static void *worker(void *arg) {
 struct job *j=arg; uint64_t x=1;
 for(long i=0;i<j->n;i++) x=(x^(x>>13))*UINT64_C(6364136223846793005);
 j->result=x&2147483647; return 0;
}
int main(int argc,char **argv) {
 if(argc!=3) return 2; long count=atol(argv[1]),n=atol(argv[2]);
 if(count<1 || count>8 || n<1) return 2;
 pthread_t ids[8]; struct job jobs[8];
 for(long i=0;i<count;i++) { jobs[i].n=n; if(pthread_create(ids+i,0,worker,jobs+i)) return 3; }
 for(long i=0;i<count;i++) { if(pthread_join(ids[i],0)) return 4; printf("%llu\n",(unsigned long long)jobs[i].result); }
 return 0;
}
"""

def source(worker,threads,units):
 rows=['main:']+[f'    t{i}: spawn(worker,{units})' for i in range(threads)]
 rows += [f'    print join(t{i})' for i in range(threads)]
 return worker+'\n'.join(rows)+'\n'
def pin_order():
 # Fill distinct physical cores before using sibling logical CPUs.
 available=sorted(os.sched_getaffinity(0));groups={}
 for cpu in available:
  siblings=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/core_cpus_list').read_text().strip()
  groups.setdefault(siblings,[]).append(cpu)
 return [row[0] for row in groups.values()]+[cpu for row in groups.values() for cpu in row[1:]]

def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',default='compilers/linux/compiler');p.add_argument('--output',type=Path,required=True);p.add_argument('--pin',action='store_true',help='Pin each thread count to distinct cores first, then siblings');a=p.parse_args()
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 compiler=(ROOT/a.compiler).resolve();rows=[];pins=pin_order()
 available=sorted(os.sched_getaffinity(0))
 physical={Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/core_cpus_list').read_text().strip() for cpu in available}
 eight_core_host=len(physical)>=8 and len(available)>=8
 with tempfile.TemporaryDirectory(prefix='sov-wt7-scaling-') as directory:
  tmp=Path(directory);c=tmp/'oracle.c';c.write_text(C);oracle=tmp/'oracle'
  subprocess.run(['gcc','-O2','-pthread',str(c),'-o',str(oracle)],check=True,timeout=4,capture_output=True)
  for kind,worker,total in [('cpu',CPU,ITERATIONS),('blocking',BLOCK,8),('c_reference',CPU,ITERATIONS)]:
   for threads in COUNTS:
    units=total//threads;program=tmp/'case.sov';binary=tmp/'case';program.write_text(source(worker,threads,units))
    build=subprocess.run([str(compiler),str(program),'-o',str(binary)],cwd=ROOT,capture_output=True,timeout=4)
    if build.returncode: raise RuntimeError(build.stderr.decode())
    expected=(subprocess.check_output([str(oracle),'1',str(units)],timeout=4) if kind in ('cpu','c_reference') else str(units).encode()+b'\n')*threads
    samples=[]
    command=([str(oracle),str(threads),str(units)] if kind=='c_reference' else [str(binary)])
    selected=pins[:threads] if a.pin else sorted(os.sched_getaffinity(0))
    if a.pin: command=['taskset','-c',','.join(map(str,selected)),*command]
    for repeat in range(3):
     start=time.perf_counter_ns();r=subprocess.run(command,capture_output=True,timeout=4);elapsed=time.perf_counter_ns()-start
     if r.returncode or r.stdout!=expected: raise AssertionError((kind,threads,r.returncode,r.stdout,expected))
     samples.append(elapsed/1e6)
    row={'kind':kind,'threads':threads,'command':command,'cpu_affinity':selected,'total_work':total,'fresh_process_ms':samples,'median_ms':statistics.median(samples),'correct':True,'source_sha256':hashlib.sha256(program.read_bytes()).hexdigest()}
    rows.append(row)
 for kind in ('cpu','blocking','c_reference'):
  baseline=next(r['median_ms'] for r in rows if r['kind']==kind and r['threads']==1)
  for row in rows:
   if row['kind']==kind:
    row['speedup']=baseline/row['median_ms'];row['efficiency']=row['speedup']/row['threads'];row['meets_80_percent_linear']=row['efficiency']>=0.8
 topology=subprocess.check_output(['lscpu','-J'],text=True,timeout=4)
 # Qualify 80% CPU efficiency on eight physical cores. Smaller hosts
 # report a reference-derived comparison as well as the absolute target;
 # their hosted job exercises correctness and blocking worker scaling.
 reference_efficiency=min(r['efficiency'] for r in rows if r['kind']=='c_reference' and r['threads']==8)
 effective_threshold=0.8 if eight_core_host else min(0.8,reference_efficiency)
 for row in rows: row['meets_threshold']=row['efficiency']>=effective_threshold
 report={'schema':3,'pin_policy':'distinct physical cores first, then sibling CPUs' if a.pin else 'inherited process affinity','cache_policy':'no compiler disk caches; fresh process per sample','measured_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reference_compiler':subprocess.check_output(['gcc','--version'],text=True,timeout=4).splitlines()[0],'reference_source_sha256':hashlib.sha256(C.encode()).hexdigest(),'compiler_sha256':hashlib.sha256(compiler.read_bytes()).hexdigest(),'gate_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'affinity':sorted(os.sched_getaffinity(0)),'cpu_max':(Path('/sys/fs/cgroup/cpu.max').read_text().strip() if Path('/sys/fs/cgroup/cpu.max').is_file() else 'absent: cgroup v1 or unified hierarchy without a cpu controller'),'topology':json.loads(topology),'threshold_efficiency':0.8,'effective_threshold_efficiency':effective_threshold,'hardware_scaling_limited':reference_efficiency<0.8,'correctness_pass':True,'cpu_target_met':all(r['meets_threshold'] for r in rows if r['kind']=='cpu'),'reference_cpu_target_met':all(r['meets_80_percent_linear'] for r in rows if r['kind']=='c_reference'),'blocking_target_met':all(r['meets_threshold'] for r in rows if r['kind']=='blocking'),'rows':rows}
 a.output.parent.mkdir(parents=True,exist_ok=True)
 for row in rows: print(f"{row['kind']} {row['threads']} threads: {row['median_ms']:.3f} ms, {row['speedup']:.2f}x, efficiency {row['efficiency']:.1%}",flush=True)
 # Ordinary hosted runners exercise eight workers on their available CPUs.
 # The 80% eight-core CPU target is a qualification gate only on an actual
 # eight-core host; its measured verdict remains false when the target misses.
 report.update(physical_cores=len(physical),logical_cpus=len(available),
               eight_core_cpu_target_applicable=eight_core_host,
               hosted_correctness_pass=all(r['correct'] for r in rows),
               oversubscribed_thread_counts=[n for n in COUNTS if n>len(available)])
 report['passed']=(report['hosted_correctness_pass'] and report['blocking_target_met']
                   and (report['cpu_target_met'] or not eight_core_host))
 a.output.write_text(json.dumps(report,indent=2)+'\n')
 return 0 if report['passed'] else 1
if __name__=='__main__': raise SystemExit(main())
