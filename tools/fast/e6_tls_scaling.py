#!/usr/bin/env python3
"""Parallel real executable TLS clients; process scope is explicit.

Native CPU/channel/crypto thread scaling is measured by e6_scaling.py. Here,
standard Sovren executables retain startup, sandbox and runtime initialization.
Each client performs one independently verified full handshake and response;
client processes are launched by a pinned Python worker per concurrency slot.
No unsupported in-process ELF embedding or shared capability globals are used.
"""
import concurrent.futures,statistics,struct,subprocess,threading,time
from pathlib import Path
from agent2_transport import SOV
from e6_scaling import RESPONSE,Server,run
from assigned_bench import sha
ROOT=Path(__file__).resolve().parents[2]
def rows(t,cpus,der,compiler=None):
 src=t/'tls-client.sov';src.write_text(SOV);binary=t/'tls-client';run([compiler or ROOT/'compilers/linux/compiler',src,'-o',binary,'--allow-net']);rows=[]
 for mode,kind in [(1,'tls12'),(2,'tls13')]:
  for count in (1,2,4,8):
   samples=[];proofs=[]
   for rep in range(3):
    server=Server(t,kind,count*2,cpus);server.start();barrier=threading.Barrier(count+1);attempts=[]
    def worker(cpu):
     import os
     os.sched_setaffinity(0,{cpu});barrier.wait();out=[]
     for _ in range(2):
      p=subprocess.Popen([str(binary)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT);data,err=p.communicate(struct.pack('<qqqq',server.port,mode,len(RESPONSE)+1,len(der))+der,timeout=25)
      ns,n=struct.unpack('<qq',data[:16]) if len(data)>=16 else (0,0);out.append(dict(pid=p.pid,returncode=p.returncode,client_elapsed_ns=ns,response_bytes=n,response_sha256=__import__('hashlib').sha256(data[16:]).hexdigest(),stderr=err.decode(errors='replace')[-1000:],correct=p.returncode==0 and ns>0 and n==len(RESPONSE) and data[16:]==RESPONSE))
     return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=count) as pool:
     futures=[pool.submit(worker,cpu) for cpu in cpus[:count]];begin=time.perf_counter_ns();barrier.wait();attempts=[r for f in futures for r in f.result()];elapsed=time.perf_counter_ns()-begin
    server.thread.join(20);assert not server.thread.is_alive();assert len({r['pid'] for r in attempts})==2*count;samples.append(elapsed);proofs.append(dict(clients=attempts,tls=server.records,server_errors=server.errors,correct=all(r['correct'] for r in attempts) and not server.errors and len(server.records)==2*count))
   med=statistics.median(samples);correct=all(r['correct'] for r in proofs);rows.append(dict(kind=kind,threads=count,concurrent_client_processes=count,per_client_slot_work=2,unit='full verified handshakes',samples_ns=samples,median_ns=med,throughput=count*2*1e9/med if correct else None,worker_cpu_affinity=cpus[:count],correct=correct,proofs=proofs,source_sha256=sha(src),image_sha256=sha(binary),scope='Parallel executable clients, two fresh processes per slot. Wall timer includes process startup, sandbox, context/trust setup, full verified handshake, complete byte-equal HTTP response and close. This TLS row is process concurrency; it does not qualify same-process public TLS spawn.'))
   print(kind,count,'parallel clients',round(med/1e6,3),'ms','verified' if correct else 'FAILED (all attempts retained)',flush=True)
 return rows
