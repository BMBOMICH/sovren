#!/usr/bin/env python3
"""True LZ4 block cross-decoding, malformed inputs and fresh paired process clocks."""
import argparse,ctypes,hashlib,json,os,random,resource,statistics,struct,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
IO='''readn p n:
    unsafe:
        i: 0
        as long as i < n
            r: syscall(0,0,p + i,n - i,0,0,0)
            if r <= 0
                return 0
            i: i + r
        return 1
send p n:
    unsafe:
        i: 0
        as long as i < n
            r: syscall(1,1,p + i,n - i,0,0,0)
            if r <= 0
                return 0
            i: i + r
        return 1
now p:
    unsafe:
        syscall(228,1,p,0,0,0,0)
        return peek_i64(p,0) * 1000000000 + peek_i64(p,8)
'''
SOV='use lz4\n'+IO+'''main:
    unsafe:
        h: _sov_alloc(32)
        readn(h,16)
        n: peek_i64(h,0)
        cn: peek_i64(h,8)
        if n < 0 or n > 2097152 or cn < 0 or cn > 2110000
            return 2
        p: _sov_alloc(n + 1)
        cp: _sov_alloc(cn + 1)
        readn(p,n)
        readn(cp,cn)
        bound: lz4_bound(n)
        packed: _sov_alloc(bound)
        plain: _sov_alloc(n + 1)
        cross: _sov_alloc(n + 1)
        ts: _sov_alloc(16)
        start: now(ts)
        z: lz4_pack(p,n,packed,bound)
        if z < 0
            return 3
        d: lz4_unpack(packed,z,plain,n)
        elapsed: now(ts) - start
        c: lz4_unpack(cp,cn,cross,n)
        poke_i64(h,0,elapsed)
        poke_i64(h,8,z)
        poke_i64(h,16,d)
        poke_i64(h,24,c)
        send(h,32)
        send(packed,z)
        if d >= 0
            send(plain,d)
        if c >= 0
            send(cross,c)
'''
INVALID='use lz4\n'+IO+'''main:
    unsafe:
        h: _sov_alloc(16)
        readn(h,16)
        n: peek_i64(h,0)
        cap: peek_i64(h,8)
        if n < 0 or n > 10000 or cap < 0 or cap > 10000
            return 2
        p: _sov_alloc(n + 1)
        out: _sov_alloc(cap + 1)
        readn(p,n)
        result: lz4_unpack(p,n,out,cap)
        poke_i64(h,0,result)
        send(h,8)
'''
C=r'''#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>
extern int LZ4_compressBound(int);
extern int LZ4_compress_default(const char*,char*,int,int);
extern int LZ4_decompress_safe(const char*,char*,int,int);
static void rd(void *v,int n){char*p=v;while(n){int k=read(0,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static void wr(const void *v,int n){const char*p=v;while(n){int k=write(1,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
int main(void){int64_t h[4];rd(h,16);int n=h[0],cn=h[1];if(n<0||n>2097152||cn<0||cn>2110000)return 2;char*p=malloc(n+1),*cp=malloc(cn+1),*packed=malloc(LZ4_compressBound(n)),*plain=malloc(n+1),*cross=malloc(n+1);if(!p||!cp||!packed||!plain||!cross)return 2;rd(p,n);rd(cp,cn);uint64_t start=now();int z=LZ4_compress_default(p,packed,n,LZ4_compressBound(n));int d=LZ4_decompress_safe(packed,plain,z,n);h[0]=now()-start;int c=LZ4_decompress_safe(cp,cross,cn,n);h[1]=z;h[2]=d;h[3]=c;wr(h,32);wr(packed,z);if(d>=0)wr(plain,d);if(c>=0)wr(cross,c);free(p);free(cp);free(packed);free(plain);free(cross);}
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,data=None):
    start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,input=data,capture_output=True,timeout=18);return p,time.perf_counter_ns()-start

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=3);ap.add_argument('--verify-only',action='store_true');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cc=ROOT/a.compiler;lib=ctypes.CDLL('liblz4.so.1');lib.LZ4_compressBound.argtypes=[ctypes.c_int];lib.LZ4_compress_default.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int];lib.LZ4_decompress_safe.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int];rng=random.Random(20261127);cases=[];bench=[]
    def packed(data):
        cap=lib.LZ4_compressBound(len(data));out=ctypes.create_string_buffer(cap);n=lib.LZ4_compress_default(data,out,len(data),cap);assert n>0;return out.raw[:n]
    with tempfile.TemporaryDirectory(prefix='sov-lz4-') as td:
        t=Path(td);sources={'sov':SOV,'gcc':C,'invalid':INVALID};images={}
        for lane,source in sources.items():
            src=t/(lane+('.c' if lane=='gcc' else '.sov'));src.write_text(source);out=t/lane
            cmd=['gcc','-O3','-march=native',src,'-Wl,-l:liblz4.so.1','-o',out] if lane=='gcc' else [cc,src,'-o',out]
            p,_=run(cmd);assert p.returncode==0,(lane,p.returncode,p.stderr);images[lane]=out
        def check(lane,data):
            cp=packed(data);p,wall=run([images[lane]],struct.pack('<qq',len(data),len(cp))+data+cp);assert p.returncode==0,(lane,len(data),p.returncode,p.stderr)
            ns,z,d,c=struct.unpack('<qqqq',p.stdout[:32]);assert d==c==len(data) and 0<ns<=wall,(lane,len(data),ns,z,d,c)
            raw=p.stdout[32:];encoded=raw[:z];assert raw[z:]==data*2,(lane,'decoded bytes')
            out=ctypes.create_string_buffer(len(data)+1);got=lib.LZ4_decompress_safe(encoded,out,z,len(data));assert got==len(data) and out.raw[:got]==data,(lane,'independent cross-decode',got)
            return ns,z
        for n in [0,1,3,4,5,11,12,13,14,15,16,19,31,32,63,64,255,256,270,511,1024,4097,65535,65536]:
            for kind in ['repetitive','random']:
                data=((b'abcde'*((n+4)//5))[:n] if kind=='repetitive' else rng.randbytes(n));ns,z=check('sov',data);cases.append(dict(bytes=n,kind=kind,encoded_bytes=z,source_sha256=sha(data),passed=True))
        for bad,cap in [(b'',10),(b'\xf0',20),(b'\xf0\xff',20),(b'\x10',10),(b'\x00\x00\x00',10),(b'\x00\x01\x00',10),(b'\x1fA\x01\x00\xff',100),(b'\x20AB',1),(b'\xff'+b'\xff'*30,64)]:
            p,_=run([images['invalid']],struct.pack('<qq',len(bad),cap)+bad);assert p.returncode==0 and struct.unpack('<q',p.stdout)[0]<0,(bad,cap,p.returncode,p.stdout);cases.append(dict(malformed_hex=bad.hex(),capacity=cap,rejected=True))
        if not a.verify_only:
            for kind in ['repetitive','random']:
                data=(b'abcd'*262144 if kind=='repetitive' else rng.randbytes(1048576));samples={'sov':[],'gcc':[]};sizes={}
                for i in range(a.repeat):
                    for lane in list(samples)[::1 if i%2==0 else -1]:ns,z=check(lane,data);samples[lane].append(ns);sizes[lane]=z
                med={k:statistics.median(v) for k,v in samples.items()};bench.append(dict(name='lz4-'+kind,bytes=len(data),source_sha256=sha(data),samples_ns=samples,median_ns=med,encoded_bytes=sizes,ratio=med['sov']/med['gcc'],bytes_per_second={k:len(data)*1e9/v for k,v in med.items()},byte_equal=True));print(kind,med,flush=True)
    report=dict(compiler_sha256=sha(cc.read_bytes()),library_sha256=sha((ROOT/'library/core/lz4.sov').read_bytes()),source_sha256=sha(SOV.encode()),twin_sha256=sha(C.encode()),sov_flags=[],gcc_flags=['-O3','-march=native'],oracle='system liblz4.so.1; independent cross-decoding in both directions',checks=len(cases),cases=cases,rows=bench,scope='LZ4 block pack plus unpack; input and output allocations excluded, encoder scratch allocation/zeroing included; no frame header',historical_row_closed=False,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(cases),'LZ4 interoperability/rejection cases;',len(bench),'paired throughput rows')
if __name__=='__main__':main()
