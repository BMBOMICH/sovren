#!/usr/bin/env python3
"""Public bigint modular powers: independent Python oracle on both ISAs."""
from pathlib import Path
import hashlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/fast'))
from agent2_lz4 import IO
from rehost_arm64 import rehost

SOURCE='use bigint\n'+IO+'''main:
    unsafe:
        h: _sov_alloc(24)
        as long as readn(h,24) is 1
            mn: peek_i64(h,0)
            nn: peek_i64(h,8)
            en: peek_i64(h,16)
            m: _sov_alloc(mn + 1)
            n: _sov_alloc(nn + 1)
            e: _sov_alloc(en + 1)
            out: _sov_alloc(nn + 1)
            readn(m,mn)
            readn(n,nn)
            readn(e,en)
            bi_mont_pow(m,mn,out,n,nn,e,en)
            send(out,nn)
        return 0
'''
def main():
    os.chdir(ROOT)
    compiler=Path(os.environ.get('SOVREN_TEST_COMPILER',str(ROOT/'compilers/linux/compiler'))).resolve()
    rng=random.Random(20261207)
    cases=[]
    for nbytes in [1,2,3,4,5,7,8,15,16,31,32,63,64,127,128,255,256,257,511,512]:
        for top in [1,127,128,255]:
            raw=bytearray(rng.randbytes(nbytes));raw[0]=top;raw[-1]|=1
            n=int.from_bytes(raw,'big')
            for exponent in [0,1,3,65537]:
                m=rng.randrange(n)
                mb=m.to_bytes(nbytes,'big')
                eb=exponent.to_bytes(4,'big') if exponent else b''
                expected=pow(m,exponent,n).to_bytes(nbytes,'big')
                cases.append((mb,bytes(raw),eb,expected))
    # Leading exponent zero bytes must preserve zero and nonzero exponents.
    for exponent in [b'\0',b'\0\0\0',b'\0\0\x01',b'\0\x01\0\x01']:
        n=(1<<2048)-159
        m=n-1
        cases.append((m.to_bytes(256,'big'),n.to_bytes(256,'big'),exponent,
                      pow(m,int.from_bytes(exponent,'big'),n).to_bytes(256,'big')))
    payload=b''.join(struct.pack('<3q',len(m),len(n),len(e))+m+n+e for m,n,e,_ in cases)
    expected=b''.join(want for *_,want in cases)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-public-mont-') as td:
        tmp=Path(td);src=tmp/'compiler.sov';src.write_text(rehost((ROOT/'tools/fast/native_core_arm64.sov').read_text()));arm=tmp/'compiler'
        subprocess.run([compiler,src,'-o',arm,'--unsafe','--allow-fs'],check=True,capture_output=True,timeout=30)
        for lane,cc,runner in [('x86',compiler,[]),('arm64',arm,['qemu-aarch64'])]:
            source=SOURCE
            if lane=='arm64':
                source=source.replace('syscall(0,0,','syscall(63,0,').replace('syscall(1,1,','syscall(64,1,')
            src=tmp/(lane+'.sov');src.write_text(source);out=tmp/lane
            build=subprocess.run([cc,src,'-o',out],capture_output=True,timeout=30)
            assert build.returncode==0,(lane,build.returncode,build.stderr)
            result=subprocess.run([*runner,out],input=payload,capture_output=True,timeout=60)
            assert result.returncode==0,(lane,result.returncode,result.stderr)
            assert result.stdout==expected,(lane,'independent modular-power output')
            rows.append(dict(lane=lane,checks=len(cases),passed=True,
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                             image_sha256=hashlib.sha256(out.read_bytes()).hexdigest()))
            print(lane,len(cases),'public modular-power checks',flush=True)
    print(json.dumps(dict(schema=1,rows=rows,passed=True,oracle='Python pow(m,e,n)',
                          library_sha256=hashlib.sha256((ROOT/'library/collections/bigint.sov').read_bytes()).hexdigest())))
if __name__=='__main__':
    main()
