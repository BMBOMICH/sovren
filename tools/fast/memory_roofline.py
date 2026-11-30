#!/usr/bin/env python3
"""Exact-byte memory kernels versus glibc; clocks exclude output.

Default remains 8 MiB x32. Explicit 64 MiB x1 is a separately named new
fixture, and cannot establish provenance of a missing historical workload.
Absolute 8 MiB x32 budgets are independent of the retained glibc ratio:
copy <=30 ms; original set <=30 ms; later set <=2 ms.
"""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
N=8*1024*1024
REPEAT=32
SOV='''use mem
now ts:
    dummy: syscall(228,1,ts,0,0,0,0)
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
main:
    p: mem_new(8388608)
    q: mem_new(8388608)
    ts: _sov_alloc(16)
    stamp: _sov_alloc(8)
    _sov_mem_set(p,52,8388608)
    _sov_mem_set(q,0,8388608)
    start: now(ts)
    i: 0
    as long as i < 32
        OPERATION
        i: i + 1
    elapsed: now(ts) - start
    poke_i64(stamp,0,elapsed)
    dummy: syscall(1,1,stamp,8,0,0,0)
    sent: 0
    as long as sent < 8388608
        got: syscall(1,1,OUTPUT + sent,8388608 - sent,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''
C='''#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
int main(void){unsigned char *p=malloc(8388608),*q=malloc(8388608);if(!p||!q)return 1;
memset(p,52,8388608);memset(q,0,8388608);uint64_t start=now();for(int i=0;i<32;i++){OPERATION;}
uint64_t elapsed=now()-start;write(1,&elapsed,8);size_t sent=0;while(sent<8388608){ssize_t got=write(1,OUTPUT+sent,8388608-sent);if(got<=0)return 1;sent+=got;}free(p);free(q);return 0;}
'''
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def evaluate_targets(row):
    """Apply each unchanged budget to its exact workload and observed median."""
    row['relative_target_met']=row['ratio']<=row['target_ratio']
    gates=[]
    if row['bytes_per_operation']==N and row['operations']==REPEAT:
        ceilings=([('copy-original-8MiB-x32',30000000)] if row['name']=='copy' else
                  [('set-original-8MiB-x32',30000000),('set-later-8MiB-x32',2000000)])
        observed=(statistics.median(row['samples_ns']['sov']) if 'samples_ns' in row else
                  row['median_ms']['sov']*1000000)
        for gate,ceiling in ceilings:
            gates.append(dict(id=gate,ceiling_ns=ceiling,observed_ns=observed,
                              target_met=observed<=ceiling))
    row['absolute_gates']=gates
    row['absolute_gates_applicable']=bool(gates)
    row['target_met']=row['relative_target_met'] and all(gate['target_met'] for gate in gates)
    return row

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=7);ap.add_argument('--bytes',type=int,choices=[8*1024*1024,64*1024*1024],default=N);ap.add_argument('--operations',type=int,choices=range(1,65),default=REPEAT);ap.add_argument('--output');a=ap.parse_args()
    size=a.bytes;operations=a.operations
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});cc=ROOT/a.compiler;rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-membw-') as td:
        t=Path(td)
        for name,sop,cop,output,byte in [('set','_sov_mem_set(p,i,8388608)','memset(p,i,8388608)','p',31),('copy','mem_copy(q,p,8388608)','memcpy(q,p,8388608)','q',52)]:
            src=t/f'{name}.sov';src.write_text(unsafe_tasks(SOV.replace('OPERATION',sop).replace('OUTPUT',output).replace('8388608',str(size)).replace('i < 32','i < '+str(operations))))
            twin=t/f'{name}.c';twin.write_text(C.replace('OPERATION',cop).replace('OUTPUT',output).replace('8388608',str(size)).replace('i<32','i<'+str(operations)))
            images={'sov':t/f'{name}-sov','glibc':t/f'{name}-glibc'}
            commands=[[cc,src,'-o',images['sov']],['gcc','-O3','-march=native','-fno-builtin-memset','-fno-builtin-memcpy',twin,'-o',images['glibc']]]
            for cmd in commands:
                p=run(cmd);assert p.returncode==0,(cmd,p.stderr[-500:])
            samples={k:[] for k in images};byte=(operations-1)&255 if name=='set' else byte;expected=bytes([byte])*size
            for i in range(a.repeat):
                for lane in (list(images) if i%2==0 else list(images)[::-1]):
                    p=run([images[lane]]);assert p.returncode==0,(name,lane,p.returncode,p.stderr[:200])
                    assert p.stdout[8:]==expected,(name,lane,'byte mismatch')
                    ns=struct.unpack('<Q',p.stdout[:8])[0];assert ns>0;samples[lane].append(ns)
            med={k:statistics.median(v) for k,v in samples.items()};ratio=med['sov']/med['glibc']
            row=dict(name=name,bytes_per_operation=size,operations=operations,samples_ns=samples,median_ms={k:v/1e6 for k,v in med.items()},ratio=ratio,target_ratio=1.05,target_met=ratio<=1.05,byte_equal=True,stdout_sha256=hashlib.sha256(expected).hexdigest(),source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),twin_sha256=hashlib.sha256(twin.read_bytes()).hexdigest())
            evaluate_targets(row)
            rows.append(row);print(name,row['median_ms'],'ratio',round(ratio,3),'relative target',row['relative_target_met'],'absolute gates',row['absolute_gates'],'all targets',row['target_met'],flush=True)
    report=dict(fixture='new exact-byte '+str(size)+'-byte x'+str(operations)+' memory kernels; historical source not recovered',compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),scope='in-process clock, allocation/pre-touch/output excluded; serial alternating fresh processes pinned to one CPU',gcc_flags=commands[1][1:5],rows=rows,correct=True,targets_met=all(x['target_met'] for x in rows))
    report['relative_targets_met']=all(row['relative_target_met'] for row in rows)
    absolute=[gate for row in rows for gate in row['absolute_gates']]
    report['absolute_targets_met']=all(gate['target_met'] for gate in absolute) if absolute else None
    report['absolute_gate_scope']='Only exact 8 MiB x32; original and later memset budgets remain separate'
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report['targets_met'] else 1
if __name__=='__main__':raise SystemExit(main())
