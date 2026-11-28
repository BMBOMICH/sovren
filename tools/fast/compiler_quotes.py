#!/usr/bin/env python3
"""Guarded scalar/AVX2 quote offsets versus an independent byte interpreter."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import support,run
from compact_emitters import instruction_bytes
from keyword_ids import function

ROOT=Path(__file__).resolve().parents[2]

def expected(body,quote,stopline):
    i=0
    while i<len(body):
        c=body[i]
        if stopline and c==10:return i+1
        if c==92:
            if stopline and (i+1>=len(body) or body[i+1]==10):return i+2
            i+=2
        else:
            if c==quote:return i+1
            i+=1
    return i+1

def cases():
    rows=[]
    for quote in (34,39,92,10,0,255):
        for n in range(161):
            for tail in (b'',bytes([quote]),b'\\',b'\\'+bytes([quote]),b'\\\n',b'\n',b'\\\\',b'\\\\\\'+bytes([quote])):
                rows.append((quote,b'A'*n+tail))
    for quote in range(256):rows.append((quote,bytes(range(256))))
    rng=random.Random(0x51554f54)
    for _ in range(1024):
        rows.append((rng.randrange(256),bytes(rng.randrange(256) for _ in range(rng.randrange(513)))))
    return rows

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/'tools/fast/native_core.sov').read_text();cc=ROOT/'compilers/linux/compiler'
    records=bytearray();wanted=bytearray();samples=cases()
    for quote,body in samples:
        data=bytes([quote])+body
        records+=struct.pack('<Q',len(data))+data
        x,y=expected(body,quote,False),expected(body,quote,True)
        wanted+=struct.pack('<3q',x,y,x)
    text=support(core)+function(core,'quote_span')+function(core,'quote_end')
    text+=f"""main:
  dummy: oracle_init()
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 3
    got: got + part
  area: syscall(9,0,8192,3,34,0 - 1,0)
  if area < 0
    return 4
  if syscall(10,area + 4096,4096,0,0,0,0) is not 0
    return 5
  src: area
  output: _sov_alloc(24)
  mode: 0
  as long as mode < 2
    source_avx: 0
    if mode is 1
      source_avx: hw_avx2_have()
    at: 0
    as long as at < {len(records)}
      count: peek_i64(input,at)
      start: 4096 - count
      dummy: simd_copy(area + start,input + at + 8,count)
      poke_i64(output,0,quote_span(area,start,4096,0) - start)
      poke_i64(output,8,quote_span(area,start,4096,1) - start)
      poke_i64(output,16,quote_end(start,4096) - start)
      dummy: syscall(1,1,output,24,0,0,0)
      at: at + 8 + count
    mode: mode + 1
  return 0
"""
    data=instruction_bytes(function(core,'emit_compiler_quotespan'))
    marker=(0x7f06001a).to_bytes(4,'little');at=data.index(marker)
    signature=max((data[:at],data[at+4:]),key=len)
    lanes=[]
    with tempfile.TemporaryDirectory(prefix='sov-compiler-quotes-') as td:
        t=Path(td)
        for lane in ('source','native','mutant'):
            src,image=t/'probe.sov',t/'probe'
            lane_text = text if lane != 'source' else text.replace('compile_src','probe_compile')
            if lane == 'mutant':
                lane_text = lane_text.replace('quote_span p a lim stopline:\n', 'quote_span p a lim stopline:\n  return a\n')
            src.write_text(lane_text)
            run([cc,src,'-o',image,'--unsafe','--allow-fs'])
            assert (signature in image.read_bytes())==(lane=='native'),(lane,'native selection')
            actual=run([image],bytes(records)).stdout
            lane_wanted = bytes(len(wanted)*2) if lane == 'mutant' else bytes(wanted)*2
            assert actual==lane_wanted,(lane,'quote offsets',len(actual),len(lane_wanted),next((i for i,(x,y) in enumerate(zip(actual,lane_wanted)) if x!=y),None))
            lanes.append(dict(lane=lane,cases=len(samples),answers=len(samples)*6,stdout_sha256=hashlib.sha256(actual).hexdigest()))
    report=dict(passed=True,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest(),guard='each span ends at PROT_NONE',modes=['scalar','CPUID/XGETBV verdict'],lanes=lanes)
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(len(samples),'guarded quote cases per source/native lane; scalar and CPU-checked AVX2; exact escapes/newlines/EOF')
if __name__=='__main__':main()
