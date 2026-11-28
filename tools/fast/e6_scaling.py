#!/usr/bin/env python3
"""E6 native clone/futex workers: pinned throughput, channels, crypto and TLS."""
import argparse,datetime,hashlib,json,os,socket,ssl,statistics,struct,subprocess,tempfile,threading,time
from pathlib import Path
from assigned_bench import host,sha
from agent2_transport import IO
ROOT=Path(__file__).resolve().parents[2]
COUNTS=(1,2,4,8)
N=262144
REPS=16
MASK=(1<<64)-1
def run(cmd,**kw):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=90,**kw)
 assert p.returncode==0,(cmd,p.returncode,p.stdout[-200:],p.stderr[-1600:]);return p

def checksum(data):
 x=1
 for b in data:x=((x^b)*1099511628211)&MASK
 return x if x<1<<63 else x-(1<<64)

def cpus_by_core():
 allowed=os.sched_getaffinity(0);rows=[];seen=set();extra=[]
 for line in subprocess.check_output(['lscpu','-p=CPU,CORE,SOCKET'],text=True).splitlines():
  if line.startswith('#'):continue
  cpu,core,socket=map(int,line.split(',')[:3])
  if cpu not in allowed:continue
  key=(socket,core)
  if key in seen:extra.append(cpu)
  else:seen.add(key);rows.append(cpu)
 return rows+extra,len(seen)

def certificates(t):
 def cmd(*a):return run(a)
 cmd('openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',t/'ca.key','-out',t/'ca.pem','-days','2','-subj','/CN=E6 ephemeral CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign')
 cmd('openssl','req','-newkey','rsa:2048','-nodes','-keyout',t/'leaf.key','-out',t/'leaf.csr','-subj','/CN=localhost')
 (t/'ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost\n')
 cmd('openssl','x509','-req','-in',t/'leaf.csr','-CA',t/'ca.pem','-CAkey',t/'ca.key','-CAcreateserial','-out',t/'leaf.pem','-days','2','-sha256','-extfile',t/'ext')
 cmd('openssl','verify','-CAfile',t/'ca.pem','-verify_hostname','localhost',t/'leaf.pem')
 cmd('openssl','x509','-in',t/'ca.pem','-outform','DER','-out',t/'ca.der')
 return (t/'ca.der').read_bytes()

PIN='''pin cpu:
    unsafe:
        mask: _sov_alloc(128)
        mem_zero(mask,128)
        poke_byte(mask,cpu / 8,bshl(1,cpu % 8))
        return syscall(203,0,128,mask,0,0,0)
fold p n:
    unsafe:
        x: 1
        i: 0
        as long as i < n
            x: wrap_mul(bxor(x,peek_byte(p,i)),1099511628211)
            i: i + 1
        return x
'''

def source(kind,cpus,der=b'',port=0):
 count=len(cpus);units=10000000 if kind=='cpu' else (2000 if kind=='channel' else (2 if kind.startswith('tls') else REPS*N))
 imports='' if kind in ('cpu','channel') else ('use tls\n' if kind.startswith('tls') else 'use crypto/'+{'aes':'aes','chacha':'chacha20','sha':'sha256'}[kind]+'\n')
 s='use mem\n'+imports+IO+PIN+'worker cpu ready chan[i64] release chan[i64] done chan[i64] finish chan[i64]:\n    unsafe:\n        if pin(cpu) is not 0\n            return 0 - 1\n'
 body=''
 if kind=='cpu':body='        x: 1\n        i: 0\n        as long as i < 10000000\n            x: wrap_mul(bxor(x,bshr(x,13)),6364136223846793005)\n            i: i + 1\n';finish='        return band(x,2147483647)\n'
 elif kind=='channel':body='        i: 0\n        as long as i < 2000\n            send(done,cpu * 2000 + i)\n            i: i + 1\n';finish='        return 2000\n'
 elif kind.startswith('tls'):
  s+=f'        cert: _sov_alloc({len(der)+8})\n'
  for i in range(0,len(der)//8*8,8):
   v=int.from_bytes(der[i:i+8],'little');v=str(v) if v<1<<63 else '0 - '+str((1<<64)-v)
   s+=f'        poke_i64(cert,{i},{v})\n'
  for i in range(len(der)//8*8,len(der)):s+=f'        poke_byte(cert,{i},{der[i]})\n'
  s+=f'        tc: tl_context_new()\n        if tl_trust_add(tc,cert,{len(der)}) is not 1\n            return 0 - 2\n        out: _sov_alloc(512)\n'
  op='tl_client_ctx' if kind=='tls12' else 'tl13_client_ctx'
  body=f'''        result: 0
        repeat 2:
            fd: sock_connect(127,0,0,1,{port})
            if fd < 0
                return 0 - 3
            n: {op}(tc,fd,"localhost","GET /audit HTTP/1.0\\r\\nHost: localhost\\r\\n\\r\\n",out,512)
            sock_close(fd)
            if n is not 103
                return 0 - 4
            result: wrap_add(result,fold(out,n))
'''
  finish='        tl_context_free(tc)\n        return result\n'
 else:
  s+=f'''        data: _sov_alloc({N})
        out: _sov_alloc({N+32})
        key: _sov_alloc(32)
        nonce: _sov_alloc(16)
        mem_zero(nonce,16)
        i: 0
        as long as i < {N}
            poke_byte(data,i,i % 251)
            i: i + 1
        i: 0
        as long as i < 32
            poke_byte(key,i,i)
            i: i + 1
'''
  if kind=='aes':s+='        rk: _sov_alloc(176)\n        ae_expand(key,rk)\n';op=f'ae_ecb_enc(rk,10,data,out,{N//16})'
  elif kind=='chacha':op=f'cc_crypt(key,nonce,1,data,{N},out)'
  else:op=f'sha256_bytes(data,{N},out)'
  s+='        '+op+'\n';body=f'        repeat {REPS}:\n            {op}\n';finish=f'        return fold(out,{32 if kind=="sha" else N})\n'
 s+='        send(ready,syscall(186,0,0,0,0,0,0))\n        send(ready,syscall(39,0,0,0,0,0,0))\n        recv(release)\n'+body
 if kind!='channel':s+='        send(done,1)\n'
 s+='        recv(finish)\n'+finish
 s+='main:\n    unsafe:\n        ready: chan(i64,32)\n        release: chan(i64,8)\n        done: chan(i64,64)\n        finish: chan(i64,8)\n        print syscall(39,0,0,0,0,0,0)\n'
 for i,cpu in enumerate(cpus):s+=f'        t{i}: spawn(worker,{cpu},ready,release,done,finish)\n'
 s+=f'        repeat {count*2}:\n            print recv(ready)\n        ts: _sov_alloc(16)\n        start: now(ts)\n        repeat {count}:\n            send(release,1)\n'
 if kind=='channel':
  s+=f'        total: 0\n        repeat {count*2000}:\n            total: total + recv(done)\n'
 else:s+=f'        repeat {count}:\n            recv(done)\n'
 s+='        elapsed: now(ts) - start\n        print elapsed\n'
 if kind=='channel':s+='        print total\n'
 s+=f'        repeat {count}:\n            send(finish,1)\n'
 for i in range(count):s+=f'        print join(t{i})\n'
 return s,units

class Server:
 def __init__(self,t,kind,count,cpus):
  self.server=socket.socket();self.server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);self.server.bind(('127.0.0.1',0));self.server.listen(64);self.server.settimeout(15);self.port=self.server.getsockname()[1];self.errors=[];self.records=[];self.count=count;self.cpu=cpus[-1]
  self.ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);self.ctx.load_cert_chain(t/'leaf.pem',t/'leaf.key');v=ssl.TLSVersion.TLSv1_2 if kind=='tls12' else ssl.TLSVersion.TLSv1_3;self.ctx.minimum_version=self.ctx.maximum_version=v;self.ctx.set_ciphers('ECDHE-RSA-AES128-GCM-SHA256');self.threads=[]
 def handle(self,conn):
  try:
   with self.ctx.wrap_socket(conn,server_side=True) as c:
    c.settimeout(15);request=b''
    while b'\r\n\r\n' not in request:
     b=c.recv(4096)
     if not b:break
     request+=b
    assert request==b'GET /audit HTTP/1.0\r\nHost: localhost\r\n\r\n',request
    self.records.append(dict(version=c.version(),session_reused=c.session_reused,cipher=c.cipher()[0]));c.sendall(RESPONSE)
    try:c.unwrap()
    except (ssl.SSLEOFError,ConnectionResetError):pass
  except Exception as e:self.errors.append(repr(e))
 def serve(self):
  try:
   for _ in range(self.count):
    c,_=self.server.accept();th=threading.Thread(target=self.handle,args=(c,));th.start();self.threads.append(th)
   for th in self.threads:th.join(20)
  except Exception as e:self.errors.append(repr(e))
  finally:self.server.close()
 def start(self):self.thread=threading.Thread(target=self.serve);self.thread.start()
 def finish(self):
  self.thread.join(30);assert not self.thread.is_alive() and not self.errors,(self.thread.is_alive(),self.errors)
  assert len(self.records)==self.count and not any(r['session_reused'] for r in self.records),self.records

RESPONSE=b'HTTP/1.0 200 OK\r\nContent-Length: 64\r\n\r\n'+bytes(range(64))
assert len(RESPONSE)==103

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);ap.add_argument('--only');a=ap.parse_args();cpus,physical=cpus_by_core();assert len(cpus)>=8,cpus
 result=dict(item='E6',date='2026-11-28',host=host(),compiler_sha256=sha(ROOT/'compilers/linux/compiler'),cpu_order=cpus,physical_cores=physical,logical_cpus=len(cpus),native_thread_lifecycle='CPU/channel/crypto: public spawn/join clone/futex. TLS: parallel initialized executable clients, explicitly process scope. Native thread rows verify same PID and distinct kernel TIDs.',samples_per_row=3,rows=[])
 with tempfile.TemporaryDirectory(prefix='sovren-e6-',dir='/tmp') as td:
  t=Path(td);der=certificates(t);expected={};data=bytes(i%251 for i in range(N));expected['sha']=checksum(hashlib.sha256(data).digest())
  for kind,cipher,key,iv in [('aes','-aes-128-ecb',bytes(range(16)),None),('chacha','-chacha20',bytes(range(32)),bytes([1])+bytes(15))]:
   cmd=['openssl','enc',cipher,'-K',key.hex(),'-nopad']+(['-iv',iv.hex()] if iv else []);expected[kind]=checksum(run(cmd,input=data).stdout)
  x=1
  for _ in range(10000000):x=((x^(x>>13))*6364136223846793005)&MASK
  expected['cpu']=x&2147483647;expected['tls12']=expected['tls13']=((2*checksum(RESPONSE)+(1<<63))%(1<<64))-(1<<63)
  for kind in ([a.only] if a.only else ['cpu','channel','aes','chacha','sha']):
   for count in COUNTS:
    samples=[];proofs=[]
    # Fresh server port is supplied at compile time; no public compiler flags added.
    for rep in range(3):
     server=Server(t,kind,count*2,cpus) if kind.startswith('tls') else None
     sov,units=source(kind,cpus[:count],der,server.port if server else 0);src=t/f'{kind}-{count}-{rep}.sov';src.write_text(sov);binary=src.with_suffix('');run([ROOT/'compilers/linux/compiler',src,'-o',binary]+(['--allow-net'] if server else []))
     if server:server.start()
     start=time.perf_counter_ns();p=run(['taskset','-c',','.join(map(str,cpus)),binary]);wall=time.perf_counter_ns()-start
     if server:server.finish()
     raw=list(map(int,p.stdout.split()));pid=raw[0];values=raw[1:];ready=values[:2*count];tids=[v for v in ready if v!=pid];pids=[v for v in ready if v==pid];assert len(set(tids))==len(tids)==count and len(pids)==count,(kind,count,raw)
     elapsed=values[count*2];assert 0<elapsed<=wall
     outputs=values[count*2+1:]
     if kind=='channel':
      assert outputs[0]==sum(cpu*2000*2000+1999*2000//2 for cpu in cpus[:count]);outputs=outputs[1:];assert outputs==[2000]*count
     else:assert outputs==[expected[kind]]*count,(kind,count,outputs,expected[kind])
     samples.append(elapsed);proofs.append(dict(linux_tids=tids,pids=pids,result=outputs,source_sha256=sha(src),image_sha256=sha(binary),tls=server.records if server else None))
    med=statistics.median(samples);row=dict(kind=kind,threads=count,per_thread_work=units,unit='iterations' if kind=='cpu' else ('messages' if kind=='channel' else ('full verified handshakes' if kind.startswith('tls') else 'bytes')),samples_ns=samples,median_ns=med,throughput=count*units*1e9/med,worker_cpu_affinity=cpus[:count],proofs=proofs,correct=True)
    result['rows'].append(row);print(kind,count,round(med/1e6,3),'ms',flush=True)
  if a.only is None:
   from e6_tls_scaling import rows as tls_rows
   result['rows']+=tls_rows(t,cpus,der)
 for row in result['rows']:
  base=next(r['throughput'] for r in result['rows'] if r['kind']==row['kind'] and r['threads']==1);row['speedup']=row['throughput']/base if row['throughput'] and base else None;row['efficiency']=row['speedup']/row['threads'] if row['speedup'] else None
 result.update(correctness_pass=all(r['correct'] for r in result['rows']),native_thread_correctness_pass=all(r['correct'] for r in result['rows'] if not r['kind'].startswith('tls')),eight_physical_core_qualified=physical>=8,scaling_80_percent_qualified=physical>=8 and all(r['efficiency'] is not None and r['efficiency']>=.8 for r in result['rows'] if r['kind']!='channel'),scope='Weak scaling, fixed work per thread. Worker setup and final full-output FNV checksum outside timer; release, complete public operations, completion and channel work inside. TLS executable wall timer includes startup, full trust setup, byte-equal response and close; every connection freshly verified without resumption. TLS server shares host CPUs, so results include server contention.',no_new_compiler_cli_flags=True,no_disk_caches=True)
 result['atomic_contention_gate']='tools/fast/agent2_contention.py --repeat 3'
 result['gate_sha256']=sha(Path(__file__))
 result['tls_gate_sha256']=sha(ROOT/'tools/fast/e6_tls_scaling.py')
 Path(a.output).write_text(json.dumps(result,indent=2)+'\n')
 return 0 if result['correctness_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
