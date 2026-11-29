#!/usr/bin/env python3
"""Exact runtime-reference marks at guarded boundaries, including every byte."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import support,run
from keyword_ids import function,INTRINSICS
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels

ROOT=Path(__file__).resolve().parents[2]
# A period belongs to a qualified identifier, so ._sov_x is one word.
WORD=set(b'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789.')

def oracle(row):
    i=0
    while i<len(row):
        c=row[i]
        if c==35:
            i=row.find(b'\n',i)
            if i<0:return 0
        elif c in (34,39):
            q=c;i+=1
            while i<len(row):
                c=row[i]
                if c==10:break
                if c==92:
                    if i+1>=len(row) or row[i+1]==10:
                        i+=1;break
                    i+=2
                else:
                    if c==q:break
                    i+=1
            if i<len(row) and row[i]==q:i+=1
        elif c in WORD:
            k=i+1
            while k<len(row) and row[k] in WORD:k+=1
            word=row[i:k]
            if word.startswith((b'_sov_',b'_raw')) or word in (b'secret',b'scoped'):return 2
            if word.startswith(b'wrap_') and word not in (b'wrap_add',b'wrap_sub',b'wrap_mul'):return 2
            if word.startswith(b'atomic_') and word.decode('ascii') not in INTRINSICS[29:35]:return 2
            i=k
        else:i+=1
    return 0

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/'tools/fast/native_core.sov').read_text();cc=ROOT/'compilers/linux/compiler'
    rows=[b'',b'_',b'_raw',b'secret',b'wrap_add',b'atomic_add',b'atomic_unknown',b'_sov_alloc',b'scoped',
          b'"_raw" secret',b"'secret' _raw",b'# secret\n_raw',b'"escape\\\nsecret',b"'escape\\' secret'"]
    for c in range(256):
        for token in (b'_sov_alloc',b'_raw',b'secret',b'wrap_x',b'atomic_x',b'scoped'):
            rows += [bytes([c])+token,token+bytes([c]),b'ordinary_'+bytes([c])+token]
    rng=random.Random(67239)
    pieces=[b' ',b'\n',b'\t',b'#',b'"',b"'",b'\\',b'normal',b'normal_',b'secret',b'_raw',b'_sov_x',
            b'wrap_add',b'wrap_unknown',b'atomic_load',b'atomic_unknown',b'123',b'\0']
    rows += [b''.join(rng.choice(pieces) for _ in range(rng.randrange(1,32))) for _ in range(1024)]
    rows += [b'a'*n+b' secret' for n in range(65)]
    payload=b''.join(struct.pack('<I',len(row))+row for row in rows)
    expected=[oracle(row) for row in rows]
    text=support(core)+'psc: 0\n'+''.join(function(core,name) for name in ('str_eq','is_sov','intrinsic_id','source_lf','quote_span','sov_mark'))
    text+=f"""main:
  dummy: oracle_init()
  input: _sov_alloc({len(payload)})
  got: 0
  as long as got < {len(payload)}
    part: syscall(0,0,input + got,{len(payload)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  mapping: syscall(9,0,8192,3,34,0 - 1,0)
  if mapping < 0
    return 5
  if syscall(10,mapping + 4096,4096,0,0,0,0) is not 0
    return 6
  at: 0
  as long as at < {len(payload)}
    size: peek_i32(input,at)
    src: mapping + 4096 - size
    i: 0
    as long as i < size
      poke_byte(src,i,peek_byte(input,at + 4 + i))
      i: i + 1
    psc: 0
    dummy: sov_mark(src,size)
    print psc
    at: at + 4 + size
  return 0
"""
    data,relocs=compile_kernels()['auto_sov_mark'];signature=longest_signature(data,relocs)
    lanes={}
    with tempfile.TemporaryDirectory(prefix='sov-source-marks-') as td:
        t=Path(td)
        for lane in ('source','native'):
            src,out=t/'probe.sov',t/'probe'
            src.write_text(text if lane=='native' else text.replace('compile_src','probe_compile'))
            run([cc,src,'-o',out,'--unsafe','--allow-fs'])
            assert (signature in out.read_bytes())==(lane=='native'),('native selection',lane)
            result=run([out],payload);actual=list(map(int,result.stdout.split()))
            assert actual==expected,(lane,next(((i,x,y,rows[i]) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),('length',len(actual))))
            lanes[lane]=dict(cases=len(rows),stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    report=dict(passed=True,lanes=lanes,guard='each exact input span ends at PROT_NONE',compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'guarded runtime-reference cases in each source/native lane')
if __name__=='__main__':main()
