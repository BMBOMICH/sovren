#!/usr/bin/env python3
"""Guarded delimiter/feature/error-state oracle for scalar, SSE2 and AVX2 lanes."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile

from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function

ROOT=Path(__file__).resolve().parents[2]
WORD=set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789')

def oracle(row,q,st,state,features):
    depth,quote,escape=state>>16,(state>>8)&255,state&1
    error,where=71,97
    while q<len(row):
        c=row[q]
        if not quote:
            if c==35:break
            if c in (115,99) and (q==0 or row[q-1] not in WORD):
                token=b'spawn' if c==115 else b'chan'
                end=q+len(token)
                if row[q:end]==token and (end>=len(row) or row[end] not in WORD):features|=8
            if c in (34,39):quote=c
            if c==40:depth+=1
            if c==41:
                depth-=1
                if depth<0:return (0,1,st+q,features)
        elif escape==1:escape=0
        else:
            if c==92:escape=1
            if c==quote:quote=0
        q+=1
    if not quote and depth:error,where=209,st+q
    return ((depth<<16)|(quote<<8)|escape,error,where,features)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(Path(__file__).resolve().parent/'native_core.sov').read_text()
    cc=args.compiler.resolve()
    rows=[b'',b'(',b')',b'()#)',b'spawn',b'chan',b'spawner',b'xspawn',b'chan_',
          b'"spawn ()" chan',b"'escape\\' ()'",b'"\\',b'#spawn )',b'("x")']
    for n in range(97):
        rows.extend(b'a'*n+tail for tail in (b'() spawn',b'"long plain text"',b'"\\"()"',b'chan ',b')',b'\\'))
    for byte in range(256):
        rows.extend((bytes([byte])+b'spawn',b'chan'+bytes([byte]),b'"'+bytes([byte])+b'()"'))
    rows.extend((b'"'+b'x'*n+b'"' for n in (31,32,33,63,64,65,127,1024,4093)))
    rng=random.Random(0x50415245)
    pieces=[b'normal',b' ',b'\0',b'\n',b'\t',b'(',b')',b'"',b"'",b'\\',b'#',b'spawn',b'chan',b'_chan',b'chan_']
    rows.extend(b''.join(rng.choice(pieces) for _ in range(rng.randrange(1,70))) for _ in range(1024))
    # Cover every byte in every AVX2 lane; later exact tokens expose any
    # false comment, quote, escape, delimiter or thread-candidate transition.
    for byte in range(256):
        for offset in range(32):
            rows.append(b' '*offset+bytes([byte])+b' chan() "x#()" spawn '+b' '*33)
    cases=[]
    for row in rows:
        for depth,quote,escape in ((0,0,0),(2,0,0),(0,34,0),(1,39,1)):
            cases.append((row,rng.randrange(min(len(row),4)+1),rng.randrange(1000),depth<<16|quote<<8|escape,rng.randrange(32)))
    records=b''.join(struct.pack('<5I',len(row),q,st,state,features)+row for row,q,st,state,features in cases)
    expected=b''.join(struct.pack('<4q',*oracle(*case)) for case in cases)*2
    text=support(core)+'bad: 0\nbad_at: 0\np3_scan_features: 0\n'
    text+=''.join(function(core,name) for name in ('kw_at','quote_span','source_parens'))
    text+=f'''main:
  dummy: oracle_init()
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  mapping: syscall(9,0,8192,3,34,0 - 1,0)
  if mapping < 0
    return 5
  if syscall(10,mapping + 4096,4096,0,0,0,0) is not 0
    return 6
  output: _sov_alloc(32)
  mode: 0
  as long as mode < 2
    source_avx: 0
    if mode is 1
      source_avx: hw_avx2_have()
    at: 0
    as long as at < {len(records)}
      size: peek_i32(input,at)
      q: peek_i32(input,at + 4)
      st: peek_i32(input,at + 8)
      state: peek_i32(input,at + 12)
      p3_scan_features: peek_i32(input,at + 16)
      src: mapping + 4095 - size
      i: 0
      as long as i < size
        poke_byte(src,i,peek_byte(input,at + 20 + i))
        i: i + 1
      poke_byte(src,size,0)
      bad: 71
      bad_at: 97
      result: source_parens(src,q,size,st,state)
      poke_i64(output,0,result)
      poke_i64(output,8,bad)
      poke_i64(output,16,bad_at)
      poke_i64(output,24,p3_scan_features)
      dummy: syscall(1,1,output,32,0,0,0)
      at: at + 20 + size
    mode: mode + 1
  return 0
'''
    data,relocs=compile_kernels()['auto_source_parens']
    signature=longest_signature(data,relocs)
    lanes={}
    with tempfile.TemporaryDirectory(prefix='sov-parens-') as td:
        t=Path(td)
        for lane in ('source','native'):
            source,out=t/'probe.sov',t/'probe'
            source.write_text(text if lane=='native' else text.replace('compile_src','probe_compile'))
            run([cc,source,'-o',out,'--unsafe','--allow-fs'])
            assert (signature in out.read_bytes())==(lane=='native'),('selection',lane)
            actual=run([out],records).stdout
            assert len(actual)==len(expected),(lane,len(actual),len(expected))
            for index in range(len(actual)//32):
                assert actual[index*32:index*32+32]==expected[index*32:index*32+32],(lane,index, cases[index%len(cases)],struct.unpack_from('<4q',actual,index*32),struct.unpack_from('<4q',expected,index*32))
            lanes[lane]=dict(cases=len(cases)*2,sha256=hashlib.sha256(actual).hexdigest())
    report=dict(passed=True,lanes=lanes,guard='reserved EOF byte immediately before PROT_NONE; AVX disabled and CPU-selected',compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest())
    if args.output:args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(len(cases)*2,'delimiter/feature/error cases in each source/native lane')

if __name__=='__main__':
    import gen_compiler_native as gen,gen_compiler_algorithms as alg
    gen.ROOT=Path(__file__).resolve().parent
    alg.ROOT=gen.ROOT
    main()
