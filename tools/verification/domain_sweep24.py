#!/usr/bin/env python3
"""Fresh, scoped 24-domain inventory; local representatives never become official suite scores."""
import argparse,ctypes,hashlib,json,os,re,statistics,struct,subprocess,sys,time
from pathlib import Path
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'tools/fast'))
from agent2_lz4 import IO as SIO
CIO=r'''#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static void rd(void*v,size_t n){char*p=v;while(n){ssize_t k=read(0,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static void wr(const void*v,size_t n){const char*p=v;while(n){ssize_t k=write(1,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
'''
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else Path(v).read_bytes()).hexdigest()
def run(cmd,data=None):
 t=time.perf_counter_ns();p=subprocess.run(list(map(str,cmd)),cwd=R,input=data,capture_output=True,timeout=120)
 if p.returncode:raise RuntimeError((list(map(str,cmd)),p.returncode,p.stderr[-1500:]))
 return p.stdout,time.perf_counter_ns()-t
def wrap(setup,body,out,csetup,cbody,cout,use=''):
 def ind(s):return ''.join('        '+x+'\n' for x in s.strip().splitlines())
 sov=use+SIO+'main:\n    unsafe:\n'+ind('h: _sov_alloc(16)\nreadn(h,16)\nn: peek_i64(h,0)\nrounds: peek_i64(h,8)\nif n < 1 or n > 1048576 or rounds < 1 or rounds > 10000\n    return 2\n'+setup+'\nts: _sov_alloc(16)\nstart: now(ts)\n'+body+'\nelapsed: now(ts) - start\nprint elapsed\n'+out+'\nreturn 0')
 c=CIO+'int main(void){int64_t h[2];rd(h,16);long n=h[0],rounds=h[1];if(n<1||n>1048576||rounds<1||rounds>10000)return 2;'+csetup+'uint64_t start=now();'+cbody+'printf("%lu\\n",now()-start);fflush(stdout);'+cout+'return 0;}\n'
 return sov,c
def kernel(name):
 if name=='transaction-scan':
  setup='p: _sov_alloc(n * 8)\ni: 0\nas long as i < n\n    poke_i64(p,i * 8,i % 97)\n    i: i + 1'
  body='total: 0\nr: 0\nas long as r < rounds\n    i: 0\n    as long as i < n\n        v: peek_i64(p,i * 8)\n        if v % 3 is 0\n            total: total + v + r\n        i: i + 1\n    r: r + 1'
  return wrap(setup,body,'print total','long*p=malloc(n*8);for(long i=0;i<n;i++)p[i]=i%97;','long total=0;for(long r=0;r<rounds;r++)for(long i=0;i<n;i++)if(p[i]%3==0)total+=p[i]+r;','printf("%ld\\n",total);')
 if name=='integer-matvec':
  setup='a: _sov_alloc(n * n * 8)\nx: _sov_alloc(n * 8)\ny: _sov_alloc(n * 8)\ni: 0\nas long as i < n\n    poke_i64(x,i * 8,i % 7)\n    j: 0\n    as long as j < n\n        poke_i64(a,(i * n + j) * 8,(i + j) % 11)\n        j: j + 1\n    i: i + 1'
  body='r: 0\nas long as r < rounds\n    i: 0\n    as long as i < n\n        sum: 0\n        j: 0\n        as long as j < n\n            sum: sum + peek_i64(a,(i * n + j) * 8) * (peek_i64(x,j * 8) + r)\n            j: j + 1\n        poke_i64(y,i * 8,sum)\n        i: i + 1\n    r: r + 1'
  return wrap(setup,body,'send(y,n * 8)','long*a=malloc(n*n*8),*x=malloc(n*8),*y=malloc(n*8);for(long i=0;i<n;i++){x[i]=i%7;for(long j=0;j<n;j++)a[i*n+j]=(i+j)%11;}','for(long r=0;r<rounds;r++)for(long i=0;i<n;i++){long s=0;for(long j=0;j<n;j++)s+=a[i*n+j]*(x[j]+r);y[i]=s;}','wr(y,n*8);')
 if name=='integer-triad':
  setup='a: _sov_alloc(n * 8)\nb: _sov_alloc(n * 8)\nc: _sov_alloc(n * 8)\ni: 0\nas long as i < n\n    poke_i64(a,i * 8,i % 17)\n    poke_i64(b,i * 8,i % 13)\n    i: i + 1'
  body='r: 0\nas long as r < rounds\n    i: 0\n    as long as i < n\n        v: peek_i64(a,i * 8) + 1\n        poke_i64(a,i * 8,v)\n        poke_i64(c,i * 8,v + 3 * peek_i64(b,i * 8))\n        i: i + 1\n    r: r + 1'
  return wrap(setup,body,'send(c,n * 8)','long*a=malloc(n*8),*b=malloc(n*8),*c=malloc(n*8);for(long i=0;i<n;i++){a[i]=i%17;b[i]=i%13;}','for(long r=0;r<rounds;r++)for(long i=0;i<n;i++){a[i]++;c[i]=a[i]+3*b[i];}','wr(c,n*8);')
 if name=='image-grayscale':
  setup='p: _sov_alloc(n * 3)\nout: _sov_alloc(n)\ni: 0\nas long as i < n * 3\n    poke_byte(p,i,i % 256)\n    i: i + 1'
  body='r: 0\nas long as r < rounds\n    i: 0\n    as long as i < n\n        v: (77 * peek_byte(p,i * 3) + 150 * peek_byte(p,i * 3 + 1) + 29 * peek_byte(p,i * 3 + 2) + 128) / 256\n        poke_byte(out,i,v)\n        i: i + 1\n    r: r + 1'
  return wrap(setup,body,'send(out,n)','unsigned char*p=malloc(n*3),*out=malloc(n);for(long i=0;i<n*3;i++)p[i]=i%256;','for(long r=0;r<rounds;r++)for(long i=0;i<n;i++)out[i]=(77*p[i*3]+150*p[i*3+1]+29*p[i*3+2]+128)/256;','wr(out,n);')
 if name=='crc16-control':
  body='crc: 65535\nr: 0\nas long as r < rounds\n    i: 0\n    as long as i < n\n        crc: bxor(crc,(i % 256) * 256)\n        j: 0\n        as long as j < 8\n            if band(crc,32768) is not 0\n                crc: bxor(bshl(crc,1),4129)\n            if not\n                crc: bshl(crc,1)\n            crc: band(crc,65535)\n            j: j + 1\n        i: i + 1\n    r: r + 1'
  return wrap('',body,'print crc','','unsigned crc=65535;for(long r=0;r<rounds;r++)for(long i=0;i<n;i++){crc^=(i%256)<<8;for(int j=0;j<8;j++)crc=((crc<<1)^((crc&32768)?4129:0))&65535;}','printf("%u\\n",crc);')
 if name=='integer-stencil':
  setup='a: _sov_alloc(n * n * 8)\nb: _sov_alloc(n * n * 8)\ni: 0\nas long as i < n * n\n    poke_i64(a,i * 8,i % 31)\n    poke_i64(b,i * 8,i % 31)\n    i: i + 1'
  body='r: 0\nas long as r < rounds\n    y: 1\n    as long as y < n - 1\n        x: 1\n        as long as x < n - 1\n            pos: y * n + x\n            sum: peek_i64(a,(pos - n) * 8) + peek_i64(a,(pos + n) * 8) + peek_i64(a,(pos - 1) * 8) + peek_i64(a,(pos + 1) * 8)\n            poke_i64(b,pos * 8,sum / 4)\n            x: x + 1\n        y: y + 1\n    swap: a\n    a: b\n    b: swap\n    r: r + 1'
  return wrap(setup,body,'send(a,n * n * 8)','long*a=malloc(n*n*8),*b=malloc(n*n*8);for(long i=0;i<n*n;i++)a[i]=b[i]=i%31;','for(long r=0;r<rounds;r++){for(long y=1;y<n-1;y++)for(long x=1;x<n-1;x++){long p=y*n+x;b[p]=(a[p-n]+a[p+n]+a[p-1]+a[p+1])/4;}long*t=a;a=b;b=t;}','wr(a,n*n*8);')
 if name=='clock-jitter':
  setup='ticks: _sov_alloc(n * 8)'
  body='i: 0\nas long as i < n\n    t1: now(ts)\n    t2: now(ts)\n    poke_i64(ticks,i * 8,t2 - t1)\n    i: i + 1'
  return wrap(setup,body,'send(ticks,n * 8)','long*ticks=malloc(n*8);(void)rounds;','for(long i=0;i<n;i++){uint64_t a=now(),b=now();ticks[i]=b-a;}','wr(ticks,n*8);')
 if name=='sha256':
  setup='p: _sov_alloc(n)\nout: _sov_alloc(32)\ni: 0\nas long as i < n\n    poke_byte(p,i,i % 256)\n    i: i + 1'
  body='r: 0\nas long as r < rounds\n    sha256_bytes(p,n,out)\n    r: r + 1'
  sov,c=wrap(setup,body,'send(out,32)','unsigned char*p=malloc(n),out[32];for(long i=0;i<n;i++)p[i]=i%256;','for(long r=0;r<rounds;r++)SHA256(p,n,out);','wr(out,32);','use sha256\n')
  return sov,c.replace('int main(void)','extern unsigned char*SHA256(const unsigned char*,size_t,unsigned char*);\nint main(void)')
 raise KeyError(name)
def oracle(name,n,rounds):
 pack=lambda seq: b''.join(struct.pack('<q',i) for i in seq)
 if name=='transaction-scan':return (str(sum(i%97+r for r in range(rounds) for i in range(n) if i%97%3==0))+'\n').encode()
 if name=='integer-matvec':return pack(sum((i+j)%11*(j%7+rounds-1) for j in range(n)) for i in range(n))
 if name=='integer-triad':return pack(i%17+rounds+3*(i%13) for i in range(n))
 if name=='image-grayscale':return bytes((77*(i*3%256)+150*((i*3+1)%256)+29*((i*3+2)%256)+128)//256 for i in range(n))
 if name=='crc16-control':
  crc=65535
  for _ in range(rounds):
   for i in range(n):
    crc^=(i%256)*256
    for j in range(8):crc=((crc<<1)^(4129 if crc&32768 else 0))&65535
  return (str(crc)+'\n').encode()
 if name=='integer-stencil':
  a=[i%31 for i in range(n*n)];b=a.copy()
  for r in range(rounds):
   for y in range(1,n-1):
    for x in range(1,n-1):
     p=y*n+x;b[p]=(a[p-n]+a[p+n]+a[p-1]+a[p+1])//4
   a,b=b,a
  return pack(a)
 if name=='sha256':return hashlib.sha256(bytes(i%256 for i in range(n))).digest()
 return None
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--repeat',type=int,default=7);ap.add_argument('--resume',action='store_true');ap.add_argument('--compiler',type=Path,default=R/'compilers/linux/compiler');a=ap.parse_args()
 os.environ['SOVREN_ARM64_KERNEL']='/root/sovren-arm64-test-kernel';os.environ['TMPDIR']='/tmp'
 w=a.output.parent/(a.output.stem+'-artifacts');w.mkdir(exist_ok=a.resume)
 assert str(w.resolve()).startswith(('/tmp/','/var/tmp/'))
 os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
 cc=a.compiler.resolve();inv=json.loads((R/'work/resume-20261210/sequential/workload-plan.json').read_text())
 plan=[
 ('transaction-scan',[1024,100000],16,['tpc']),
 ('integer-matvec',[16,64],8,['mlperf']),
 ('integer-triad',[1024,1048576],4,['stream','roofline']),
 ('image-grayscale',[256,262144],4,['graphics-media']),
 ('crc16-control',[256,8192],4,['coremark']),
 ('integer-stencil',[16,64],8,['numeric']),
 ('clock-jitter',[1000,10000],1,['realtime']),
 ('sha256',[1024,1048576],1,['crypto'])]
 (w/'predeclared-inventory.json').write_text(json.dumps(dict(kernels=plan,domains=[r['id'] for r in inv['domains']],repeat=a.repeat),indent=2)+'\n')
 result=dict(schema=1,item='M23',compiler_sha256=sha(cc),backend_sha256=sha(cc),
  cpu=min(os.sched_getaffinity(0)),repeat=a.repeat,sov_optimizer_flags=[],gcc_flags=['-O3','-march=native'],
  policy='serial fresh processes; alternating lane order; every retained sample checked; internal clocks except whole-process application/startup and compilation rows',rows=[],domains=[])
 if a.resume:
  prior=json.loads(a.output.read_text())
  assert prior['compiler_sha256']==result['compiler_sha256'] and prior['backend_sha256']==result['backend_sha256']
  assert prior['repeat']==a.repeat
  result=prior
 def save():a.output.write_text(json.dumps(result,indent=2)+'\n')
 def build(name,sov,c,flags=(),cflags=()):
  images={};sources={}
  for lane,source in [('sov',sov),('gcc',c)]:
   if source is None:continue
   ss=w/(name+('.sov' if lane=='sov' else '.c'));ss.write_text(source);image=w/(name+'-'+lane)
   cmd=[cc,ss,'-o',image,*flags] if lane=='sov' else ['gcc','-O3','-march=native',ss,*cflags,'-o',image]
   _,elapsed=run(cmd);images[lane]=image;sources[lane]=dict(path=str(ss),sha256=sha(ss),image_sha256=sha(image),image_bytes=image.stat().st_size,compile_wall_ns=elapsed,command=list(map(str,cmd)))
  return images,sources
 def measure(name,sizes,domains,images,sources,makeinput,check,scope,clock='internal'):
  for size in sizes:
   if any(r['name']==name and r.get('size')==size for r in result['rows']):continue
   samples={k:[] for k in images};tails={};details=[]
   for i in range(a.repeat):
    for lane in list(images)[::1 if i%2==0 else -1]:
     data,wall=run([images[lane]],makeinput(size))
     if clock=='internal':
      stamp,tail=data.split(b'\n',1);elapsed=int(stamp);assert 0<elapsed<=wall,(name,lane,elapsed,wall)
     else:elapsed=wall;tail=data
     extra=check(size,tail);samples[lane].append(elapsed);tails[lane]=sha(tail)
     if extra is not None:details.append(dict(lane=lane,sample=i,**extra))
   med={k:statistics.median(v) for k,v in samples.items()}
   row=dict(name=name,domains=domains,size=size,scope=scope,clock=clock,sources=sources,samples_ns=samples,median_ns=med,output_sha256=tails,correct=True)
   if len(images)==2:row['ratio']=med['sov']/med['gcc']
   if details:row['details']=details
   result['rows'].append(row);save();print(name,size,med,flush=True)
 for name,sizes,rounds,domains in plan:
  sov,c=kernel(name);images,sources=build(name,sov,c,cflags=['-Wl,-l:libcrypto.so.3'] if name=='sha256' else [])
  def check(n,tail,name=name,rounds=rounds):
   want=oracle(name,n,rounds)
   if want is not None:assert tail==want,(name,n,'independent full output mismatch',tail[:100],want[:100])
   else:
    ticks=struct.unpack('<'+'q'*n,tail);assert all(0<=t<=1000000000 for t in ticks)
    vals=sorted(ticks);return dict(observed_clock_gap_p50_ns=vals[n//2],p99_ns=vals[min(n-1,int(n*.99))],max_ns=max(vals),hard_realtime_claim=False)
  measure(name,sizes,domains,images,sources,lambda n:struct.pack('<qq',n,rounds),check,
   'Local integer kernel with complete Python output oracle; allocations/initialization outside timer; no official suite score' if name!='clock-jitter' else 'Observed consecutive monotonic clock-call gaps; no WCET, scheduling deadline, energy or hard realtime guarantee')
 # Existing application sources, scaled without changing algorithms.
 for kind,sizes,domains in [('sort',[20000,200000],['llvm-suite','phoronix']),('graph',[1024,20000],['gap']),('bintrees',[12,18],['bench-game'])]:
  for n in sizes:
   if kind=='sort':
    sov=(R/'tests/exec/sortqs.sov').read_text().replace('1000000',str(n)).replace('500000',str(n//2))
    c=(R/'tools/fast/twins/sortqs.c').read_text().replace('1000000',str(n))
    x=123456789;v=[]
    for i in range(n):x=(x*1103515245+12345)&2147483647;v.append(x)
    want=('0\n'+str(sorted(v)[n//2])+'\n').encode()
   elif kind=='graph':
    sov=(R/'tests/goose/graph.sov').read_text().replace('n: 20000','n: '+str(n))
    c=CIO+f'int main(void){{long n={n};unsigned char*seen=calloc(n,1);long*q=malloc(n*8),head=0,tail=1,vis=0;q[0]=0;seen[0]=1;while(head<tail){{long cur=q[head++];vis++;long a[2]={{(cur+1)%n,(cur*7+3)%n}};for(int j=0;j<2;j++)if(!seen[a[j]]){{seen[a[j]]=1;q[tail++]=a[j];}}}}printf("%ld\\n",vis);}}\n'
    want=(str(n)+'\n').encode()
   else:
    sov=(R/'tests/exec/bintrees18.sov').read_text().replace('make_tree(scratch, 19)',f'make_tree(scratch, {n+1})').replace('make_tree(retained, 18)',f'make_tree(retained, {n})').replace('depth <= 18',f'depth <= {n}').replace('22 - depth',f'{n+4} - depth')
    c=(R/'tools/fast/twins/bintrees18.c').read_text().replace('make(&next, 19)',f'make(&next, {n+1})').replace('make(&next, 18)',f'make(&next, {n})').replace('depth <= 18',f'depth <= {n}').replace('22 - depth',f'{n+4} - depth')
    want=('\n'.join(map(str,[2**(n+2)-1]+[(2**(d+1)-1)*2**(n+4-d) for d in range(4,n+1,2)]+[2**(n+1)-1]))+'\n').encode()
   images,sources=build(kind+str(n),sov,c)
   def check(size,tail,want=want):assert tail==want,(kind,size,tail[:100],want[:100])
   measure(kind,[n],domains,images,sources,lambda n:None,check,'Retained same-algorithm Sovren/C application at explicit size; whole process lifecycle; independent Python oracle',clock='wall')
 # Actual HTTP serialization at two request counts.
 from agent2_domain_audit import sources as http_sources
 sov,c,expected,_,scope=http_sources('http-serialize')
 for count in [100,1000]:
  if any(r['name']=='http-serialization' and r.get('size')==count for r in result['rows']):continue
  ss=sov.replace('1000',str(count)).replace(str(len(expected)),str(len(expected)//1000*count))
  cs=c.replace('1000',str(count)).replace(str(len(expected)),str(len(expected)//1000*count))
  images,sources=build('http-serialize'+str(count),ss,cs,flags=['--unsafe'])
  def check(size,tail,want=expected[:len(expected)//1000*count]):assert tail==want
  # Existing serializer emits an eight-byte binary clock.
  for image in images.values():pass
  samples={k:[] for k in images}
  for i in range(a.repeat):
   for lane in list(images)[::1 if i%2==0 else -1]:
    data,wall=run([images[lane]]);ns=struct.unpack('<Q',data[:8])[0];assert 0<ns<=wall;check(count,data[8:]);samples[lane].append(ns)
  med={k:statistics.median(v) for k,v in samples.items()}
  result['rows'].append(dict(name='http-serialization',domains=['techempower'],size=count,samples_ns=samples,median_ns=med,ratio=med['sov']/med['gcc'],correct=True,sources=sources,output_sha256=sha(expected[:len(expected)//1000*count]),scope=scope+'; framework/database paths remain open'));save()
 # Format-aware regex/LZ4 differentials at multiple sizes.
 import agent2_regex as regex,agent2_lz4 as lz4
 lib=ctypes.CDLL('liblz4.so.1')
 lib.LZ4_compressBound.argtypes=[ctypes.c_int];lib.LZ4_compress_default.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int];lib.LZ4_decompress_safe.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
 for kind,module,sizes,domains in [('regex',regex,[1024,65536],['regex']),('lz4',lz4,[16384,1048576],['compression'])]:
  images,sources=build(kind,module.SOV,module.C,cflags=['-Wl,-l:liblz4.so.1'] if kind=='lz4' else [])
  for n in sizes:
   if any(r['name']==kind and r.get('size')==n for r in result['rows']):continue
   if kind=='regex':
    pat=b'needle$';data=b'x'*(n-6)+b'needle';payload=struct.pack('<qqq',len(pat),n,8)+pat+data
   else:
    data=(b'abcd'*((n+3)//4))[:n];cap=lib.LZ4_compressBound(n);packed=ctypes.create_string_buffer(cap);z=lib.LZ4_compress_default(data,packed,n,cap);cp=packed.raw[:z];payload=struct.pack('<qq',n,z)+data+cp
   samples={k:[] for k in images}
   for i in range(a.repeat):
    for lane in list(images)[::1 if i%2==0 else -1]:
     out,wall=run([images[lane]],payload);ns=struct.unpack('<q',out[:8])[0];assert 0<ns<=wall
     if kind=='regex':assert struct.unpack('<qq',out[8:])==(8,1) and re.search(pat,data)
     else:
      z,d,cross=struct.unpack('<qqq',out[8:32]);raw=out[32:];assert d==cross==n and raw[z:]==data*2
      decoded=ctypes.create_string_buffer(n+1);got=lib.LZ4_decompress_safe(raw[:z],decoded,z,n);assert got==n and decoded.raw[:n]==data
     samples[lane].append(ns)
   med={k:statistics.median(v) for k,v in samples.items()}
   result['rows'].append(dict(name=kind,domains=domains,size=n,samples_ns=samples,median_ns=med,ratio=med['sov']/med['gcc'],correct=True,sources=sources,input_sha256=sha(data),scope='Full byte output/cross-decoder oracle for LZ4, Python/POSIX literal suffix match for regex; only measured format/pattern scope'));save();print(kind,n,med,flush=True)
 # Native filesystem create, write, fsync and complete readback.
 for n in [1024,1048576]:
  path=str(w.resolve()/('io-'+str(n)+'.dat'))
  setup=f'p: _sov_alloc(n)\nout: _sov_alloc(n)\ni: 0\nas long as i < n\n    poke_byte(p,i,i % 251)\n    i: i + 1'
  body=f'fd: syscall(257,0 - 100,"{path}",578,384,0,0)\nif fd < 0\n    return 3\nat: 0\nas long as at < n\n    k: syscall(1,fd,p + at,n - at,0,0,0)\n    if k <= 0\n        return 4\n    at: at + k\nif syscall(74,fd,0,0,0,0,0) is not 0\n    return 5\nif syscall(8,fd,0,0,0,0,0) < 0\n    return 6\nat: 0\nas long as at < n\n    k: syscall(0,fd,out + at,n - at,0,0,0)\n    if k <= 0\n        return 7\n    at: at + k\nsyscall(3,fd,0,0,0,0,0)'
  sov,c=wrap(setup,body,'send(out,n)','char*p=malloc(n),*out=malloc(n);for(long i=0;i<n;i++)p[i]=i%251;',f'int fd=open("{path}",O_CREAT|O_TRUNC|O_RDWR,0600);if(fd<0)return 3;for(long at=0;at<n;){{long k=write(fd,p+at,n-at);if(k<=0)return 4;at+=k;}}if(fsync(fd)||lseek(fd,0,SEEK_SET)<0)return 5;for(long at=0;at<n;){{long k=read(fd,out+at,n-at);if(k<=0)return 6;at+=k;}}close(fd);','wr(out,n);')
  images,sources=build('storage'+str(n),sov,c,flags=['--allow-fs'])
  def check(size,tail):assert tail==bytes(i%251 for i in range(size))
  measure('storage',[n],['io-storage'],images,sources,lambda n:struct.pack('<qq',n,1),check,'Native /var/tmp filesystem create/truncate/write/fsync/readback/close; page-cache and virtual-disk effects included')
 # Source scaling: cold output and exact program oracle at both function counts.
 for n in [16,256]:
  if any(r['name']=='compiler-scaling' and r.get('size')==n for r in result['rows']):continue
  sov=''.join(f'task_{i} x:\n    return x + {i}\n' for i in range(n))+'main:\n    total: 0\n'+''.join(f'    total: total + task_{i}(1)\n' for i in range(n))+'    print total\n'
  ss=w/f'scaling-{n}.sov';ss.write_text(sov);image=w/f'scaling-{n}'
  samples=[];rss=[]
  for i in range(a.repeat):
   image.unlink(missing_ok=True);receipt=w/f'scaling-{n}-{i}.time';_,wall=run(['/usr/bin/time','-f','%M','-o',receipt,cc,ss,'-o',image]);samples.append(wall);rss.append(int(receipt.read_text()))
   data,_=run([image]);assert data==(str(n*(n+1)//2)+'\n').encode()
  result['rows'].append(dict(name='compiler-scaling',domains=['compiler-scaling'],size=n,source_bytes=ss.stat().st_size,source_sha256=sha(ss),samples_ns={'sov':samples},median_ns={'sov':statistics.median(samples)},compile_peak_rss_KiB=rss,output_image_bytes=image.stat().st_size,output_sha256=sha(image),correct=True,scope='Cold output generated application functions/calls; compiler process tree maximum RSS via GNU time; no incremental/result cache'));save()
 # Startup sizes, with fixed outputs.
 for name,ss,want in [('minimal282B','main:\n    return 0\n',b''),('hello4104B',(R/'tests/hello.sov').read_text(),b'Hello, world!\n')]:
  images,sources=build(name,ss,None)
  # hello wording is pinned to the actual checked-in source, not guessed.
  if name=='hello4104B':
   assert "x: 10" in ss and "y: 20" in ss
   want=b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n'
  def check(size,tail,want=want):assert tail==want
  measure('startup-'+name,[images['sov'].stat().st_size],['startup-size'],images,sources,lambda n:None,check,'Fresh process spawn-to-reap; file bytes are size axis; kernel/loader/parent costs included',clock='wall')
 # Actual default-denied operations with two touched working-set sizes.
 for n in [1024,1048576]:
  sov=SIO+f'''main:
    unsafe:
        p: _sov_alloc({n})
        _sov_mem_set(p,90,{n})
        fd: syscall(257,0 - 100,"/tmp/sovren-m23-denied-{n}",577,384,0,0)
        sock: syscall(41,2,1,0,0,0,0)
        print fd
        print sock
        print peek_byte(p,{n-1})
        return 0
'''
  images,sources=build('privacy'+str(n),sov,None)
  def check(size,tail):assert tail==b'-1\n-1\n90\n',tail
  measure('default-denied-capabilities',[n],['privacy-security'],images,sources,lambda n:None,check,'Fresh sandbox process: file creation and network socket must both return EPERM; last byte of touched working set verified',clock='wall')
 # Full existing transport and real pthread contention fixtures, freshly generated here.
 # Affinity must be restored so server/worker placement can use all permitted CPUs.
 os.sched_setaffinity(0,set(result['original_affinity']) if 'original_affinity' in result else original_affinity)
 for family,script,domains in [('transport','agent2_transport.py',['network-tls','distributed']),('contention','agent2_contention.py',['contention'])]:
  target=w/(family+'.json');log=w/(family+'.log')
  cmd=['python3','-B',R/'tools/fast'/script,'--compiler',cc,'--repeat',str(a.repeat),'--output',target]
  out,_=run(cmd);log.write_bytes(out);doc=json.loads(target.read_text());assert doc['passed'] and doc['compiler_sha256']==result['compiler_sha256']
  for row in doc['rows']:
   result['rows'].append(dict(**row,domains=domains,evidence=str(target),scope=doc['scope']+'; '+doc.get('thread_lifecycle','single localhost peer; multi-host replication/fault tolerance remains open'),correct=True))
  save()
 for item in inv['domains']:
  domain=item['id'];measured=[i for i,r in enumerate(result['rows']) if domain in r.get('domains',[])]
  result['domains'].append(dict(id=domain,name=item['name'],basis=['MEASURED','CITED'] if measured else ['CITED','OPEN'],
   measured_row_indices=measured,representative_sizes=[result['rows'][i].get('size',result['rows'][i].get('body_bytes',result['rows'][i].get('threads'))) for i in measured],
   suite_scope='Local representative kernels/applications only; no official complete suite qualification or universal ranking',
   cited_inventory=item.get('external_evidence',[]),
   open_status='Licensed SPEC CPU2017 path unavailable; no execution score' if domain=='spec-cpu' else 'Official named suites and unmeasured subdomains remain open; local measured scope is explicit',
   reproduction=item.get('validation_procedure'),all_original_inventory_retained=True))
 result['domain_count']=len(result['domains']);assert result['domain_count']==24
 result['all_measured_representatives_correct']=all(r.get('correct') for r in result['rows'])
 result['complete_official_suites']=False;result['spec_status']='LICENSED-PATH OPEN'
 result['inventory_accounted']=all(d['measured_row_indices'] or 'OPEN' in d['basis'] for d in result['domains'])
 save();print('domains',len(result['domains']),'representative rows',len(result['rows']),flush=True)
if __name__=='__main__':
 original_affinity=os.sched_getaffinity(0)
 main()
