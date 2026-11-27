#!/usr/bin/env python3
"""Supplementary domain fixtures with independent C/Python oracles, no historical substitution."""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
C_HEAD=r'''#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static void sendall(const void *v,size_t n){const char *p=v;while(n){ssize_t s=write(1,p,n);if(s<=0)exit(3);p+=s;n-=s;}}
'''
SOV_CLOCK='''now ts:
    dummy: syscall(228,1,ts,0,0,0,0)
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
send p n:
    sent: 0
    as long as sent < n
        got: syscall(1,1,p + sent,n - sent,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''
LZ_C=r'''static unsigned best(const unsigned char *p,int n,int pos){int bd=1,bl=0,lim=pos<1024?pos:1024;for(int d=1;d<=lim;d++){if(p[pos-d]==p[pos]){int l=1;while(l<66&&pos+l<n&&p[pos+l]==p[pos-d+l])l++;if(l>bl){bl=l;bd=d;if(bl>=66)break;}}}return bd*256+bl;}
static int size(const unsigned char *p,int n){int items=0,groups=0,lit=0,tok=0,pos=0;while(pos<n){int ml=best(p,n,pos)%256;if(ml>=3){tok+=2;pos+=ml;}else{lit++;pos++;}items++;if(items%8==0)groups++;}return 4+groups+(items%8!=0)+lit+tok;}
static unsigned char *pack(const unsigned char *p,int n){unsigned char *o=malloc(size(p,n)+8);if(!o)exit(2);for(int k=0;k<4;k++)o[k]=(unsigned)n>>(k*8);int at=4,ctrl=0,cnum=0,cat=0,pos=0;while(pos<n){if(cnum==0){cat=at;o[at++]=0;}unsigned r=best(p,n,pos);int bd=r/256,ml=r%256;if(ml>=3){unsigned t=(bd-1)*64+ml-3;o[at++]=t;o[at++]=t>>8;pos+=ml;}else{ctrl|=1<<cnum;o[at++]=p[pos++];}if(++cnum==8){o[cat]=ctrl;ctrl=cnum=0;}}if(cnum)o[cat]=ctrl;return o;}
static unsigned char *unpack(const unsigned char *p,int n){unsigned char *o=malloc(n+1);if(!o)exit(2);int at=0,i=4,ctrl=0,cnum=8;while(at<n){if(cnum==8){ctrl=p[i++];cnum=0;}if(ctrl&(1<<cnum))o[at++]=p[i++];else{unsigned t=p[i]|p[i+1]<<8;i+=2;int d=t/64+1,l=t%64+3;if(d>at||at+l>n)exit(4);for(int j=0;j<l;j++){o[at]=o[at-d];at++;}}cnum++;}o[n]=0;return o;}
'''
def sha(data):return hashlib.sha256(data).hexdigest()
def run(cmd):
    start=time.perf_counter_ns();p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
    return p,time.perf_counter_ns()-start

def lz_decode(data):
    n=int.from_bytes(data[:4],'little');out=bytearray();i=4
    while len(out)<n:
        ctrl=data[i];i+=1
        for bit in range(8):
            if len(out)==n:break
            if ctrl&(1<<bit):out.append(data[i]);i+=1
            else:
                token=int.from_bytes(data[i:i+2],'little');i+=2;distance=token//64+1;length=token%64+3
                assert 0<distance<=len(out) and len(out)+length<=n
                for _ in range(length):out.append(out[-distance])
    assert i==len(data)
    return bytes(out)

def sources(name):
    if name.startswith('lz-'):
        n=16384;kind=name[3:];values=bytearray();state=1
        for i in range(n):
            state=(state*1664525+1013904223)&0xffffffff
            values.append((65+i%4) if kind=='repetitive' else ((state>>24)&255))
        expr='65 + i % 4' if kind=='repetitive' else 'band(bshr(state,24),255)'
        ce='65+i%4' if kind=='repetitive' else '(state>>24)&255'
        sov='use lz\n'+SOV_CLOCK+f'''main:
    p: _sov_alloc({n})
    state: 1
    i: 0
    as long as i < {n}
        state: band(wrap_add(wrap_mul(state,1664525),1013904223),4294967295)
        poke_byte(p,i,{expr})
        i: i + 1
    packed_size: lz_size(p,{n})
    ts: _sov_alloc(16)
    header: _sov_alloc(16)
    start: now(ts)
    packed: lz_pack(p,{n})
    plain: lz_unpack(packed)
    elapsed: now(ts) - start
    poke_i64(header,0,elapsed)
    poke_i64(header,8,packed_size)
    send(header,16)
    send(packed,packed_size)
    send(plain,{n})
'''
        c=C_HEAD+LZ_C+f'''int main(void){{int n={n};unsigned char *p=malloc(n);if(!p)return 2;uint32_t state=1;for(int i=0;i<n;i++){{state=state*1664525u+1013904223u;p[i]={ce};}}int packed_size=size(p,n);uint64_t start=now();unsigned char *packed=pack(p,n),*plain=unpack(packed,n);uint64_t header[2]={{now()-start,packed_size}};sendall(header,16);sendall(packed,packed_size);sendall(plain,n);free(p);free(packed);free(plain);}}
'''
        return sov,c,bytes(values),n,'Custom 1024-byte-window Sovren LZ pack+unpack; initial size prepass outside timer; pack internal size pass included; not LZ4'
    body='abcdefgh'*8;request=('POST /audit HTTP/1.0\r\nHost: localhost\r\nContent-Length: 64\r\n\r\n'+body).encode();count=1000;size=len(request)*count
    sov='use http\n'+SOV_CLOCK+f'''main:
    ts: _sov_alloc(16)
    stamp: _sov_alloc(8)
    out: _sov_alloc({size})
    start: now(ts)
    i: 0
    as long as i < {count}
        p: http_post_req("localhost","/audit","{body}")
        _sov_mem_copy(out + i * {len(request)},p,{len(request)})
        i: i + 1
    poke_i64(stamp,0,now(ts) - start)
    send(stamp,8)
    send(out,{size})
'''
    c=C_HEAD+f'''int main(void){{unsigned char *out=malloc({size});if(!out)return 2;uint64_t start=now();for(int i=0;i<{count};i++){{char *p=malloc({len(request)+1});if(!p)return 2;int n=snprintf(p,{len(request)+1},"POST /audit HTTP/1.0\\r\\nHost: %s\\r\\nContent-Length: %d\\r\\n\\r\\n%s","localhost",64,"{body}");if(n!={len(request)})return 4;memcpy(out+i*{len(request)},p,{len(request)});free(p);}}uint64_t elapsed=now()-start;sendall(&elapsed,8);sendall(out,{size});free(out);}}
'''
    return sov,c,request*count,count,'HTTP/1.0 POST request serialization and result copy; allocations included; no sockets, TLS handshake or transport'

def inventory(compiler):
    """Require actual fresh, hash-matched benchmark rows for every domain."""
    expected=sha(compiler.read_bytes()); rows=[]
    for name,evidence,minimum in [
        ('broader-regex','agent2-regex',6),
        ('lz4-block-throughput','agent2-lz4',2),
        ('http-and-tls-transport','agent2-transport',6),
        ('multithread-contention','agent2-contention',8),
    ]:
        path=ROOT/'tools/fast/evidence'/(evidence+'.json')
        if not path.exists():
            rows.append(dict(name=name,status='unverified',reason='Fresh executable evidence is absent',evidence=str(path.relative_to(ROOT))))
            continue
        data=json.loads(path.read_text())
        measured=data.get('rows',[])
        ok=data.get('compiler_sha256')==expected and data.get('passed') is True and len(measured)>=minimum
        ok=ok and all(len(r.get('samples_ns',{}).get('sov',[]))>=3 and len(r.get('samples_ns',{}).get('gcc',[]))>=3 for r in measured)
        if name=='http-and-tls-transport':
            ok=ok and {r['name'] for r in measured}=={'http-loopback','tls12-loopback','tls13-loopback'}
            ok=ok and all(r.get('status')=='verified' for r in measured)
        if name=='multithread-contention':
            ok=ok and {(r['threads'],r['shared']) for r in measured}=={(n,shared) for n in (1,2,4,8) for shared in (False,True)}
            ok=ok and all(r.get('unique_ticket_sum_verified') is True for r in measured)
        rows.append(dict(name=name,status='verified' if ok else 'unverified',evidence=str(path.relative_to(ROOT)),scope=data.get('scope'),rows=len(measured),historical_row_closed=False))
    return rows

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--only',choices=['lz-repetitive','lz-random','http-serialize']);ap.add_argument('--repeat',type=int,choices=range(1,8),default=3);ap.add_argument('--inventory-only',action='store_true');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cc=ROOT/a.compiler;report=dict(schema=1,compiler_sha256=sha(cc.read_bytes()),canonical_rule='Supplementary fixtures pinned 2026-11-27; never close missing Nov 17 originals or different algorithms/scopes.',host=list(os.uname()),supplementary=[],domain_rows=inventory(cc))
    report['open_rows']=[r for r in report['domain_rows'] if r['status']!='verified']
    report['complete']=not report['open_rows']
    if not a.inventory_only:
        with tempfile.TemporaryDirectory(prefix='sov-domain-audit-') as td:
            t=Path(td)
            for name in ([a.only] if a.only else ['lz-repetitive','lz-random','http-serialize']):
                sov,c,expected,units,scope=sources(name);ss=t/(name+'.sov');cs=t/(name+'.c');ss.write_text(sov);cs.write_text(c);images={'sov':t/'sov','gcc':t/'gcc'}
                commands={'sov':[cc,ss,'-o',images['sov']],'gcc':['gcc','-O3','-march=native',cs,'-o',images['gcc']]}
                for lane,cmd in commands.items():
                    p,_=run(cmd);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr[:1000])
                samples={k:[] for k in images};reference=None
                for i in range(a.repeat):
                    for lane in list(images)[::1 if i%2==0 else -1]:
                        p,wall=run([images[lane]]);assert p.returncode==0,(name,lane,p.returncode,p.stderr[:200]);elapsed=struct.unpack('<Q',p.stdout[:8])[0];data=p.stdout[8:];assert 0<elapsed<=wall
                        if name.startswith('lz-'):
                            packed_size=struct.unpack('<Q',data[:8])[0];packed=data[8:8+packed_size];plain=data[8+packed_size:];assert plain==expected and lz_decode(packed)==expected
                        else:assert data==expected
                        if reference is None:reference=data
                        assert reference==data,(name,lane,'byte mismatch');samples[lane].append(elapsed)
                med={k:statistics.median(v) for k,v in samples.items()};row=dict(name=name,scope=scope,work_units=units,unit='input bytes' if name.startswith('lz-') else 'requests',source=sov,twin=c,source_sha256=sha(sov.encode()),twin_sha256=sha(c.encode()),samples_ns=samples,median_ns=med,ratio=med['sov']/med['gcc'],work_per_second={k:units*1e9/v for k,v in med.items()},result_sha256=sha(reference),byte_equal=True,historical_row_closed=False)
                report['supplementary'].append(row);print(name,round(med['sov']/1e6,3),'ms',round(row['ratio'],3),'x gcc',flush=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(report['supplementary']),'supplementary rows;',len(report['open_rows']),'explicit open domain rows')
if __name__=='__main__':main()
