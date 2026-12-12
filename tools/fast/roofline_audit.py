#!/usr/bin/env python3
"""Fresh, serial x86 crypto/I/O measurements against independent OpenSSL C.

Each crypto/buf lane emits an eight-byte little-endian elapsed-ns header and
the complete result. Results are compared byte-for-byte outside timed regions.
Cold lanes include the complete public operation and first-call setup.
Warm lanes reuse key/context setup, then repeat complete message operations.
No compiled output or result is reused across separate invocations.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import struct
import tempfile
import time

from loop_bench import wait_process
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
N=1048576
C_HEAD=r'''#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>
#include <time.h>
/* Public OpenSSL 3 ABI. This host has libcrypto.so.3 but no development
 * headers. Opaque types and signatures follow the OpenSSL 3.0 man pages:
 * https://docs.openssl.org/3.0/man3/EVP_EncryptInit/
 * https://docs.openssl.org/3.0/man3/SHA256_Init/
 */
typedef struct evp_cipher_ctx_st EVP_CIPHER_CTX;
typedef struct evp_cipher_st EVP_CIPHER;
typedef struct engine_st ENGINE;
typedef struct evp_md_ctx_st EVP_MD_CTX;
typedef struct evp_md_st EVP_MD;
extern EVP_CIPHER_CTX *EVP_CIPHER_CTX_new(void);
extern void EVP_CIPHER_CTX_free(EVP_CIPHER_CTX *ctx);
extern const EVP_CIPHER *EVP_aes_128_ecb(void);
extern const EVP_CIPHER *EVP_chacha20(void);
extern int EVP_EncryptInit_ex(EVP_CIPHER_CTX *ctx,const EVP_CIPHER *type,ENGINE *impl,const unsigned char *key,const unsigned char *iv);
extern int EVP_CIPHER_CTX_set_padding(EVP_CIPHER_CTX *ctx,int pad);
extern int EVP_EncryptUpdate(EVP_CIPHER_CTX *ctx,unsigned char *out,int *outl,const unsigned char *in,int inl);
extern int EVP_EncryptFinal_ex(EVP_CIPHER_CTX *ctx,unsigned char *out,int *outl);
extern unsigned char *SHA256(const unsigned char *data,size_t count,unsigned char *md);
extern EVP_MD_CTX *EVP_MD_CTX_new(void);
extern void EVP_MD_CTX_free(EVP_MD_CTX *ctx);
extern const EVP_MD *EVP_sha256(void);
extern int EVP_DigestInit_ex(EVP_MD_CTX *ctx,const EVP_MD *type,ENGINE *impl);
extern int EVP_DigestUpdate(EVP_MD_CTX *ctx,const void *data,size_t count);
extern int EVP_DigestFinal_ex(EVP_MD_CTX *ctx,unsigned char *out,unsigned int *size);
extern const char *OpenSSL_version(int type);
static uint64_t now(void) { struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t))exit(2); return (uint64_t)t.tv_sec*1000000000+t.tv_nsec; }
static void send_all(const void *data,size_t n) { const char *p=data; while(n){ssize_t s=write(1,p,n); if(s<=0)exit(3);p+=s;n-=s;} }
int main(void) {
'''
C_TAIL='''  uint64_t elapsed=now()-t0;
  send_all(&elapsed,8); send_all(out,outlen);
  return 0;
}
'''

def _sources(name,warm=0):
    if name=='print':
        sov='''main:
    i: 0
    as long as i < 200000
        print i
        i: i + 1
'''
        c=C_HEAD+'''  for(int i=0;i<200000;i++) printf("%d\\n",i);
  return 0;
}
'''
        return sov,c,b''.join(str(i).encode()+b'\n' for i in range(200000))
    if name=='buf':
        sov='''use buf
use time
main:
    stamp: _sov_alloc(8)
    t0: time_now_ns()
    p: buf_new(4096)
    i: 0
    as long as i < 30000
        p: buf_add_n(p, "abcdefgh", 8)
        i: i + 1
    t1: time_now_ns()
    poke_i64(stamp, 0, t1 - t0)
    syscall(1, 1, stamp, 8, 0, 0, 0)
    out: p + 16
    n: buf_len(p)
    syscall(1, 1, out, n, 0, 0, 0)
'''
        c=C_HEAD+'''  uint64_t t0=now();
  size_t cap=4096,n=0; unsigned char *out=malloc(cap); if(!out)return 1;
  for(int i=0;i<30000;i++) { if(n+8>cap){cap*=2; unsigned char *q=malloc(cap);if(!q)return 1;memcpy(q,out,n);out=q;} memcpy(out+n,"abcdefgh",8);n+=8; }
  size_t outlen=n;
'''+C_TAIL
        return sov,c,b'abcdefgh'*30000
    size=1600000 if name=='aes128ecb' else N
    imports={'aes128ecb':'crypto/aes','chacha20':'crypto/chacha20','sha256':'crypto/sha256'}[name]
    sov=f'''use {imports}
use time
main:
    n: {size}
    data: _sov_alloc(n)
    out: _sov_alloc(n + 32)
    key: _sov_alloc(32)
    nonce: _sov_alloc(16)
    stamp: _sov_alloc(8)
    mem_zero(data, n)
    mem_zero(nonce, 16)
    i: 0
    as long as i < 32
        poke_byte(key, i, i)
        i: i + 1
    t0: time_now_ns()
'''
    c=C_HEAD+f'''  size_t n={size},outlen=n;
  unsigned char *data=calloc(n,1),*out=malloc(n+32),key[32],iv[16]={{0}};
  if(!data||!out)return 1;
  for(int i=0;i<32;i++)key[i]=i;
  uint64_t t0=now();
'''
    if name=='aes128ecb':
        sov+='''    rk: _sov_alloc(176)
    ae_expand(key, rk)
    ae_ecb_enc(rk, 10, data, out, n / 16)
'''
        c+='''  EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new(); if(!ctx)return 1;
  int got=0,last=0;
  if(!EVP_EncryptInit_ex(ctx,EVP_aes_128_ecb(),NULL,key,NULL)||!EVP_CIPHER_CTX_set_padding(ctx,0)||!EVP_EncryptUpdate(ctx,out,&got,data,(int)n)||!EVP_EncryptFinal_ex(ctx,out+got,&last))return 1;
  outlen=got+last;
  EVP_CIPHER_CTX_free(ctx);
'''
        expected=None
    elif name=='chacha20':
        sov+='    cc_crypt(key, nonce, 1, data, n, out)\n'
        c+='''  iv[0]=1;
  EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();if(!ctx)return 1;
  int got=0,last=0;
  if(!EVP_EncryptInit_ex(ctx,EVP_chacha20(),NULL,key,iv)||!EVP_EncryptUpdate(ctx,out,&got,data,(int)n)||!EVP_EncryptFinal_ex(ctx,out+got,&last))return 1;
  outlen=got+last;
  EVP_CIPHER_CTX_free(ctx);
'''
        expected=None
    else:
        sov+='    sha256_bytes(data, n, out)\n'
        c+='  if(!SHA256(data,n,out))return 1;outlen=32;\n'
        expected=hashlib.sha256(bytes(N)).digest()
    outlen='32' if name=='sha256' else 'n'
    sov+=f'''    t1: time_now_ns()
    poke_i64(stamp, 0, t1 - t0)
    syscall(1, 1, stamp, 8, 0, 0, 0)
    syscall(1, 1, out, {outlen}, 0, 0, 0)
'''
    if warm:
        before,operation=sov.split('    t0: time_now_ns()\n',1)
        if name=='aes128ecb':
            before+='    rk: _sov_alloc(176)\n    ae_expand(key, rk)\n'
            operation='    ae_ecb_enc(rk, 10, data, out, n / 16)\n'
            setup='''  EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new(); if(!ctx)return 1;
  if(!EVP_EncryptInit_ex(ctx,EVP_aes_128_ecb(),NULL,key,NULL)||!EVP_CIPHER_CTX_set_padding(ctx,0))return 1;
  int got=0,last=0;
'''
            body='''    if(!EVP_EncryptInit_ex(ctx,NULL,NULL,NULL,NULL)||!EVP_EncryptUpdate(ctx,out,&got,data,(int)n)||!EVP_EncryptFinal_ex(ctx,out+got,&last))return 1;
    outlen=got+last;
'''
            finish='  EVP_CIPHER_CTX_free(ctx);\n'
        elif name=='chacha20':
            operation='    cc_crypt(key, nonce, 1, data, n, out)\n'
            setup='''  iv[0]=1;
  EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();if(!ctx)return 1;
  if(!EVP_EncryptInit_ex(ctx,EVP_chacha20(),NULL,key,iv))return 1;
  int got=0,last=0;
'''
            body='''    if(!EVP_EncryptInit_ex(ctx,NULL,NULL,NULL,iv)||!EVP_EncryptUpdate(ctx,out,&got,data,(int)n)||!EVP_EncryptFinal_ex(ctx,out+got,&last))return 1;
    outlen=got+last;
'''
            finish='  EVP_CIPHER_CTX_free(ctx);\n'
        else:
            operation='    sha256_bytes(data, n, out)\n'
            setup='''  EVP_MD_CTX *ctx=EVP_MD_CTX_new();if(!ctx)return 1;
  if(!EVP_DigestInit_ex(ctx,EVP_sha256(),NULL))return 1;
  unsigned int digest_n=0;
'''
            body='''    if(!EVP_DigestInit_ex(ctx,NULL,NULL)||!EVP_DigestUpdate(ctx,data,n)||!EVP_DigestFinal_ex(ctx,out,&digest_n))return 1;
    outlen=digest_n;
'''
            finish='  EVP_MD_CTX_free(ctx);\n'
        # First complete message warms instruction/data pages and provider setup.
        # The timed iterations reset each message to exactly the same input/key/IV.
        sov=before+operation+'    t0: time_now_ns()\n    rep: 0\n'+f'    as long as rep < {warm}\n'+''.join('    '+line+'\n' for line in operation.splitlines())+'        rep: rep + 1\n'+f'''    t1: time_now_ns()
    poke_i64(stamp, 0, t1 - t0)
    syscall(1, 1, stamp, 8, 0, 0, 0)
    syscall(1, 1, out, {outlen}, 0, 0, 0)
'''
        c=c.split('  uint64_t t0=now();\n',1)[0]+setup+'  {\n'+body+'  }\n  uint64_t t0=now();\n'+f'  for(int rep=0;rep<{warm};rep++) {{\n'+body+'  }\n'
        c+='  uint64_t elapsed=now()-t0;\n'+finish+'  send_all(&elapsed,8); send_all(out,outlen);\n  return 0;\n}\n'
        return sov,c,expected
    return sov,c+C_TAIL,expected


# CLOCK_REALTIME can jump in WSL. Keep both language lanes on MONOTONIC.
SOV_CLOCK = """private roofline_now:
    ts: _sov_alloc(16)
    failed: syscall(228,1,ts,0,0,0,0)
    if failed is not 0
        return 0
    sec: peek_i64(ts,0)
    ns: peek_i64(ts,8)
    return sec * 1000000000 + ns
"""


def sources(name,warm=0):
    sov,c,expected=_sources(name,warm)
    if name!='print':
        assert sov.count('main:\n')==1
        sov=sov.replace('use time\n','')
        sov=sov.replace('main:\n',SOV_CLOCK+'main:\n',1)
        sov=sov.replace('time_now_ns()','roofline_now()')
    return unsafe_tasks(sov),c,expected


def elapsed_payload(data,wall):
    assert len(data)>=8,'missing timing header'
    elapsed=struct.unpack('<Q',data[:8])[0]
    assert 0<elapsed<=wall,('invalid monotonic kernel clock',elapsed,wall)
    return elapsed,data[8:]


def run(cmd):
    return wait_process(list(map(str,cmd)),cwd=ROOT)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--only',choices=['print','buf','aes128ecb','chacha20','sha256'])
    ap.add_argument('--repeat',type=int,default=7)
    ap.add_argument('--warm-iterations',type=int,default=8)
    ap.add_argument('--mode',choices=['cold','warm','both'],default='both')
    ap.add_argument('--output')
    a=ap.parse_args()
    if a.repeat<1 or not 1<=a.warm_iterations<=64:
        ap.error('repeat must be positive; warm iterations must be in 1..64')
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    compiler=ROOT/a.compiler
    result={'compiler_sha256':hashlib.sha256(compiler.read_bytes()).hexdigest(),
            'openssl':run(['openssl','version']).stdout.decode().strip(),
            'gcc':run(['gcc','--version']).stdout.decode().splitlines()[0],
            'processes':'fresh, serial, interleaved, pinned to one allowed CPU',
            'timing_method':'CLOCK_MONOTONIC in both lanes; kernel <= monotonic process wall; blocking communicate/waitpid with SIGALRM deadline; no timeout polling',
            'repeat':a.repeat,'warm_iterations':a.warm_iterations,'sov_flags':[],
            'source_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['tools/fast/rt.sov','library/crypto/sha256.sov','library/crypto/chacha20.sov','library/crypto/aes.sov']},'cases':[]}
    with tempfile.TemporaryDirectory(prefix='sov-roofline-') as td:
        tmp=Path(td)
        cases=[]
        for name in ([a.only] if a.only else ['print','buf','aes128ecb','chacha20','sha256']):
            if name in ('print','buf'):
                cases.append((name,0))
            else:
                if a.mode in ('cold','both'):cases.append((name,0))
                if a.mode in ('warm','both'):cases.append((name,a.warm_iterations))
        for name,iterations in cases:
            sov,c,expected=sources(name,iterations)
            label=name+('-warm' if iterations else '-cold')
            ss=tmp/(label+'.sov');cs=tmp/(label+'.c')
            ss.write_text(sov);cs.write_text(c)
            sb=tmp/(label+'.sovbin');cb=tmp/(label+'.cbin')
            for cmd in ([compiler,ss,'-o',sb],['gcc','-O3','-march=native',cs,'-o',cb,'-l:libcrypto.so.3']):
                p=run(cmd);assert p.returncode==0,(name,cmd,p.returncode,p.stderr[:400])
            times={'sov':[],'openssl_gcc':[]}
            ref=None
            for sample in range(a.repeat):
                lanes=('sov','openssl_gcc') if sample%2==0 else ('openssl_gcc','sov')
                for lane in lanes:
                    start=time.perf_counter_ns()
                    p=run([sb if lane=='sov' else cb])
                    wall=time.perf_counter_ns()-start
                    assert p.returncode==0,(name,lane,p.returncode,p.stderr[:200])
                    data=p.stdout
                    elapsed=wall
                    if name!='print':
                        elapsed,data=elapsed_payload(data,wall)
                    if expected is not None:
                        assert data==expected,(name,lane,'reference mismatch',len(data))
                    if ref is None:ref=data
                    assert data==ref,(name,lane,'lane output mismatch')
                    times[lane].append(elapsed)
            stats={k:{'min_ns':min(v),'median_ns':round(statistics.median(v))} for k,v in times.items()}
            row={'name':name,'mode':'warm' if iterations else 'cold','iterations_per_sample':iterations or 1,
                 'sov_image_sha256':hashlib.sha256(sb.read_bytes()).hexdigest(),'c_image_sha256':hashlib.sha256(cb.read_bytes()).hexdigest(),'sov_source_sha256':hashlib.sha256(sov.encode()).hexdigest(),
                 'c_source_sha256':hashlib.sha256(c.encode()).hexdigest(),
                 'result_sha256':hashlib.sha256(ref).hexdigest(),'result_bytes':len(ref),
                 'gcc_flags':['-O3','-march=native','-l:libcrypto.so.3'],
                 'scope':'process startup, formatting and output' if name=='print' else ('repeated public message operations after one warm-up; AES expanded key and OpenSSL contexts reused; message reset, Sovren API allocations/copies included; input construction and output excluded' if iterations else 'one-shot operation including allocation/key/context/provider setup; input construction and result serialization excluded'),
                 'samples_ns':times,
                 'stats':stats,'ratio_min':round(stats['sov']['min_ns']/stats['openssl_gcc']['min_ns'],3),
                 'ratio_median':round(stats['sov']['median_ns']/stats['openssl_gcc']['median_ns'],3)}
            if name=='print':row['target_met']=stats['sov']['median_ns']<=10000000
            if name=='buf':
                row['sov_MB_s']=round(240000*1000/stats['sov']['median_ns'],1)
                row['target_met']=row['sov_MB_s']>=285
            if name in ('aes128ecb','chacha20','sha256'):
                size=1600000 if name=='aes128ecb' else N
                row['sov_MB_s']=round(size*(iterations or 1)*1000/stats['sov']['median_ns'],1)
                row['openssl_MB_s']=round(size*(iterations or 1)*1000/stats['openssl_gcc']['median_ns'],1)
                row['within_2x']=row['ratio_median']<=2
            result['cases'].append(row)
            print(label,json.dumps(row),flush=True)
    if a.output:Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
