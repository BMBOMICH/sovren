#!/usr/bin/env python3
"""Allocation closure against independent reverse BFS, including long chains."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import run
from keyword_ids import function
ROOT=Path(__file__).resolve().parents[2]
NAMES=['_sov_arena_task_begin','_sov_arena_task_end','_sov_arena_save','_sov_arena_restore','_sov_keep','_sov_keep_if_heap','_sov_alloc','_sov_bump_alloc','_sov_class_alloc','_sov_arena_alloc']

def fixture(core):
    rng=random.Random(0xA210C)
    cases=[]
    for n in (12,64,128,512,4095):
        edges=[(i,i-1) for i in range(11,n+1)]+[(11,7)]
        cases.append((n,1023,edges))
        cases.append((n,1023,edges+[(7,n)]))
    for case in range(96):
        n=rng.choice((12,31,127,511,4095))
        edges=[(rng.randrange(n+4),rng.randrange(n+4)) for _ in range(rng.choice((0,1,32,256,8192)))]
        cases.append((n,rng.choice((1023,1020,1022,1021)),edges))
    cases.append((4095,1023,[(i % 4085 + 11,7) for i in range(131072)]))
    max_edges=max(len(edges) for _,_,edges in cases)
    payload=bytearray();expected=bytearray()
    for n,mask,edges in cases:
        payload+=struct.pack('<3Q',n,mask,len(edges))
        payload+=b''.join(struct.pack('<2Q',f,t) for f,t in edges)
        may=bytearray(n+1)
        if mask&3:
            rev=collections.defaultdict(list)
            for f,t in edges:
                if 0<f<=n and 0<t<=n:rev[t].append(f)
            queue=collections.deque()
            for t in range(7,11):
                if mask&(1<<(t-1)):may[t]=1;queue.append(t)
            while queue:
                t=queue.popleft()
                if t<=6 and mask&(1<<(t-1)):continue
                for f in rev[t]:
                    if not may[f]:may[f]=1;queue.append(f)
        expected+=may
    offsets=dict(ARL_MAY=0,ARL_XS=8192,ARL_BUF=8300,NAME_AT=8400,ARL_HEAD=12288,ARL_NEXT=45056,ARL_FROM=77824,ARL_QUEUE=110592)
    cap=int(__import__('re').search(r'P3_SYMCAP: (\d+)',core).group(1))
    source=f'P3_SYMCAP: {cap}\n'
    source+='arena: 0\nnsym: 0\ncf_n: 0\ncf_id: 0\ncf_from: 0\nmask: 0\narl_b: 0\narl_e: 0\n'
    source+=''.join(f'{k}: {v}\n' for k,v in offsets.items())
    source+=''.join(function(core,name) for name in ('cpyn','str_eq','arl_seed','arl_skip','arl_closure'))
    source+='sym_find p n:\n'
    for i,name in enumerate(NAMES,1):
        source+=f'  if n is {len(name)} and band(mask,{1<<(i-1)}) is not 0\n    if str_eq(p,"{name}",{len(name)}) is 1\n      return {i}\n'
    source+='  return 0\nread_all p n:\n  i: 0\n  as long as i < n\n    got: syscall(0,0,p + i,n - i,0,0,0)\n    if got <= 0\n      syscall(60,5,0,0,0,0,0)\n    i: i + got\n  return 0\nmain:\n  arena: _sov_alloc(3000000)\n  cf_from: arena + 180224\n  cf_id: arena + 1228800\n  input: arena + 2277376\n'
    source+='  dummy: cpyn("_sov_arena_task_begin",arena + NAME_AT,32)\n  dummy: cpyn("_sov_arena_task_end",arena + NAME_AT + 32,32)\n'
    source+=f'  case: 0\n  as long as case < {len(cases)}\n'
    source+='    dummy: read_all(input,24)\n    nsym: peek_i64(input,0)\n    mask: peek_i64(input,8)\n    cf_n: peek_i64(input,16)\n    i: 0\n    as long as i < cf_n\n      dummy: read_all(input,16)\n      poke_i64(cf_from,i * 8,peek_i64(input,0))\n      poke_i64(cf_id,i * 8,peek_i64(input,8))\n      i: i + 1\n    i: 0\n    as long as i <= nsym\n      poke_byte(arena + ARL_MAY,i,0)\n      i: i + 1\n    dummy: arl_closure()\n    dummy: syscall(1,1,arena + ARL_MAY,nsym + 1,0,0,0)\n    case: case + 1\n  return 0\n'
    return source,bytes(payload),bytes(expected),len(cases),max_edges

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/'compilers/linux/compiler';core=(ROOT/'tools/fast/native_core.sov').read_text()
    source,payload,expected,count,max_edges=fixture(core)
    with tempfile.TemporaryDirectory(prefix='sov-arena-worklist-') as td:
        src,out=Path(td)/'probe.sov',Path(td)/'probe';src.write_text(source)
        run([cc,src,'-o',out,'--unsafe','--allow-fs'])
        actual=run([out],payload).stdout
        assert actual==expected, next(((i,x,y) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),('length',len(actual),len(expected)))
    report=dict(passed=True,cases=count,answers=len(expected),maximum_edges=max_edges,maximum_chain=4085,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(count,'independent allocation-closure graphs; long chains, cycles, skip roots and invalid ids')
if __name__=='__main__':main()
