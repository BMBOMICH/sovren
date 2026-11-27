#!/usr/bin/env python3
"""Thompson byte regex: independent Python/POSIX checks and full-scan process clocks."""
import argparse,hashlib,json,os,random,re,resource,statistics,struct,subprocess,tempfile,time
from pathlib import Path
from agent2_lz4 import IO
ROOT=Path(__file__).resolve().parents[2]
SOV='use regex\n'+IO+'''main:
    unsafe:
        h: _sov_alloc(24)
        readn(h,24)
        pn: peek_i64(h,0)
        n: peek_i64(h,8)
        iterations: peek_i64(h,16)
        if pn < 0 or pn > 1024 or n < 0 or n > 1048576 or iterations < 1 or iterations > 10000
            return 2
        p: _sov_alloc(pn + 1)
        text: _sov_alloc(n + 1)
        readn(p,pn)
        poke_byte(p,pn,0)
        readn(text,n)
        rx: rx_compile(p)
        if rx is 0
            poke_i64(h,0,0)
            poke_i64(h,8,0)
            poke_i64(h,16,0)
            send(h,24)
            return 0
        ts: _sov_alloc(16)
        start: now(ts)
        count: 0
        i: 0
        as long as i < iterations
            count: count + rx_contains(rx,text,n)
            i: i + 1
        elapsed: now(ts) - start
        poke_i64(h,0,elapsed)
        poke_i64(h,8,count)
        poke_i64(h,16,1)
        send(h,24)
'''
C=r'''#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>
#include <time.h>
#include <regex.h>
static void rd(void*v,int n){char*p=v;while(n){int k=read(0,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
int main(void){int64_t h[3];rd(h,24);int pn=h[0],n=h[1],r=h[2];if(pn<0||pn>1024||n<0||n>1048576||r<1||r>10000)return 2;char*p=calloc(pn+1,1),*text=calloc(n+1,1);rd(p,pn);rd(text,n);regex_t rx;int valid=regcomp(&rx,p,REG_EXTENDED|REG_NOSUB|REG_NEWLINE)==0;uint64_t s=now();int count=0;if(valid)for(int i=0;i<r;i++)count+=regexec(&rx,text,0,0,0)==0;h[0]=now()-s;h[1]=count;h[2]=valid;write(1,h,24);if(valid)regfree(&rx);free(p);free(text);}
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,data=None):
    start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,input=data,capture_output=True,timeout=18);return p,time.perf_counter_ns()-start

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=3);ap.add_argument('--verify-only',action='store_true');ap.add_argument('--output');a=ap.parse_args();resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))});cc=ROOT/a.compiler;cases=[];rows=[];rng=random.Random(20261127)
    with tempfile.TemporaryDirectory(prefix='sov-regex-') as td:
        t=Path(td);images={}
        for lane,source in [('sov',SOV),('gcc',C)]:
            src=t/(lane+('.sov' if lane=='sov' else '.c'));src.write_text(source);out=t/lane;cmd=[cc,src,'-o',out] if lane=='sov' else ['gcc','-O3','-march=native',src,'-o',out];p,_=run(cmd);assert p.returncode==0,(lane,p.returncode,p.stderr);images[lane]=out
        def check(lane,pat,data,repeat=1,want=None,valid=True):
            p,wall=run([images[lane]],struct.pack('<qqq',len(pat),len(data),repeat)+pat+data);assert p.returncode==0,(lane,pat,p.returncode,p.stderr);ns,count,compiled=struct.unpack('<qqq',p.stdout);assert compiled==int(valid),(pat,lane,compiled)
            if valid:assert 0<ns<=wall and count==(int(bool(re.search(pat,data))) if want is None else want)*repeat,(pat,data[:60],lane,count,want)
            return ns
        patterns=[b'',b'ab',b'^abc$',b'a.b',b'[a-z]+',b'[^0-9]+$',b'(ab|cd)+e?',b'^ab?c+d*$',b'a[0-9]*z',b'(a|b)*c',b'\\.\\+\\?',b'[a-cx-z]+',b'^(foo|bar|baz)$',b'a(b|c)?d',b'(|ab)c']
        texts=[b'',b'abc',b'abcd',b'ababe',b'cde',b'12345',b'.+?',b'foo',b'aaaaac',b'zzzz',b'xyza',b'a\nb']+[bytes(rng.choice(b'abcxyz019-+') for _ in range(rng.randrange(1,40))) for _ in range(8)]
        for pat in patterns:
            for data in texts:
                check('sov',pat,data);cases.append(dict(pattern=pat.decode(),input_sha256=sha(data),passed=True))
        for pat in [b'(',b'[',b'[]',b'[z-a]',b'a**',b'a+?',b'a{2}',b'\\',b'abc)',b'*a']:
            check('sov',pat,b'test',valid=False);cases.append(dict(pattern=pat.decode(),rejected=True))
        # A backtracking implementation needs exponential work on this miss.
        check('sov',b'^(a|aa)*b$',b'a'*1024,want=0);cases.append(dict(pattern='^(a|aa)*b$',input_bytes=1024,passed=True,expected=False))
        if not a.verify_only:
            fixtures=[('literal-suffix',b'needle$',b'x'*16378+b'needle',1),('class-suffix',b'[A-Z][a-z]+[0-9]+$',b'x'*16378+b'Aa1234',1),('alternation',b'(alpha|beta|gamma)+$',b'x'*16375+b'alphabeta',1),('quantifiers',b'^ab?c+d*$',b'a'+b'c'*16381+b'dd',1),('ambiguous-miss',b'^(a|aa)*b$',b'a'*16384,0),('class-miss',b'^[0-9]+$',b'1'*16383+b'x',0)]
            for name,pat,data,want in fixtures:
                samples={'sov':[],'gcc':[]};iterations=8
                for i in range(a.repeat):
                    for lane in list(samples)[::1 if i%2==0 else -1]:samples[lane].append(check(lane,pat,data,iterations,want))
                med={k:statistics.median(v) for k,v in samples.items()};rows.append(dict(name=name,pattern=pat.decode(),input_sha256=sha(data),bytes_per_match=len(data),iterations=iterations,logical_bytes=len(data)*iterations,samples_ns=samples,median_ns=med,ratio=med['sov']/med['gcc'],logical_bytes_per_second={k:len(data)*iterations*1e9/v for k,v in med.items()},byte_equal=True));print(name,med,flush=True)
    report=dict(compiler_sha256=sha(cc.read_bytes()),library_sha256=sha((ROOT/'library/core/regex.sov').read_bytes()),source_sha256=sha(SOV.encode()),twin_sha256=sha(C.encode()),sov_flags=[],gcc_flags=['-O3','-march=native'],checks=len(cases),cases=cases,rows=rows,scope='Byte regex search over complete pinned buffers; compilation/allocation excluded; eight searches per fresh process',oracle='Python bytes re.search for finite semantic matrix; independent glibc POSIX ERE for throughput',limitations='Documented Thompson subset; no backreferences/lookaround/Unicode/braced or lazy quantifiers. Anchors are absolute; throughput sources have no newline.',historical_row_closed=False,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(cases),'regex semantic/rejection cases;',len(rows),'paired full-scan rows')
if __name__=='__main__':main()
