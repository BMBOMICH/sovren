#!/usr/bin/env python3
"""Serial ChaCha20 oracle, bulk/tails/unaligned/in-place and CPU-state gate.

Python's independent RFC quarter-round oracle checks every byte, including
guards. A private source constant forces the portable lane without a mode.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
MASK=(1<<32)-1

def block(key,nonce,counter):
    initial=list(struct.unpack('<4I',b'expand 32-byte k'))+list(struct.unpack('<8I',key))+[counter&MASK]+list(struct.unpack('<3I',nonce))
    x=initial.copy()
    def rot(v,n):return ((v<<n)|(v>>(32-n)))&MASK
    def qr(a,b,c,d):
        x[a]=(x[a]+x[b])&MASK;x[d]=rot(x[d]^x[a],16)
        x[c]=(x[c]+x[d])&MASK;x[b]=rot(x[b]^x[c],12)
        x[a]=(x[a]+x[b])&MASK;x[d]=rot(x[d]^x[a],8)
        x[c]=(x[c]+x[d])&MASK;x[b]=rot(x[b]^x[c],7)
    for _ in range(10):
        for q in [(0,4,8,12),(1,5,9,13),(2,6,10,14),(3,7,11,15),(0,5,10,15),(1,6,11,12),(2,7,8,13),(3,4,9,14)]:qr(*q)
    return struct.pack('<16I',*((a+b)&MASK for a,b in zip(initial,x)))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    cc=ROOT/a.compiler
    key=bytes(range(32));nonce=bytes((i*13+7)%256 for i in range(12))
    # RFC 8439 section 2.3.2 anchors the independent oracle before random-ish
    # byte patterns, offsets, tails and counter rollover stress it.
    rfc=block(key,bytes.fromhex('000000090000004a00000000'),1)
    assert rfc.hex()=='10f1e7e4d13b5915500fdd1fa32071c4c7d1f4c733c068030422aa9ac3d46c4ed2826446079faa0914c2d705d98b02a2b5129cd1de164eb9cbd083e8a2503c4e'
    lengths=[0,1,2,15,31,32,63,64,65,127,128,129,191,192,255,256,257,319,383,384,385,511,512,513,769,1023,1024,1025,4097]
    cases=[(n,(j*7)%16,1 if j%2 else 4294967294,j%2) for j,n in enumerate(lengths)]
    cases += [(n,off,4294967295,ip) for n in (128,256,384,512,513) for off in (0,1,15) for ip in (0,1)]
    expected=bytearray()
    for n,off,counter,inplace in cases:
        original=bytes((i*37+11)%256 for i in range(n+64))
        out=bytearray(original if inplace else bytes([165])*(n+64))
        stream=b''.join(block(key,nonce,counter+j//64) for j in range(0,n,64))
        start=16+off
        out[start:start+n]=bytes(x^y for x,y in zip(original[start:start+n],stream))
        expected.extend(out)
    source='''use crypto/chacha20
run_case n off counter inplace:
    key: _sov_heap_alloc(32)
    nonce: _sov_heap_alloc(12)
    p: _sov_heap_alloc(n + 64)
    out: p
    if inplace is 0
        out: _sov_heap_alloc(n + 64)
    i: 0
    as long as i < 32
        poke_byte(key, i, i)
        i: i + 1
    i: 0
    as long as i < 12
        poke_byte(nonce, i, i * 13 + 7)
        i: i + 1
    i: 0
    as long as i < n + 64
        poke_byte(p, i, (i * 37 + 11) % 256)
        if inplace is 0
            poke_byte(out, i, 165)
        i: i + 1
    start: 16 + off
    src: p + start
    dst: out + start
    cc_crypt(key, nonce, counter, src, n, dst)
    length: n + 64
    syscall(1, 1, out, length, 0, 0, 0)
    if inplace is 0
        _sov_free(out)
    _sov_free(p)
    _sov_free(nonce)
    _sov_free(key)
    return 0
main:
'''+''.join('    run_case('+', '.join(map(str,row))+')\n' for row in cases)
    def run(cmd):
        p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)
        assert p.returncode==0,(cmd,p.returncode,p.stdout[:160],p.stderr[:300])
        return p.stdout
    run(['python3',ROOT/'tools/fast/gen_kernels_c3.py','--check'])
    with tempfile.TemporaryDirectory(prefix='sov-cha-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td)
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        assert core.count('simd_off: 0')==2
        forced_src=tmp/'forced.sov';forced_src.write_text(core.replace('simd_off: 0','simd_off: 1'))
        forced=tmp/'forced';run([cc,forced_src,'-o',forced,'--unsafe','--allow-fs'])
        src=tmp/'cases.sov';src.write_text(unsafe_tasks(source))
        rows={}
        for lane,compiler in [('native',cc),('forced-portable',forced)]:
            out=tmp/lane;run([compiler,src,'-o',out])
            data=run([out]);assert data==expected,(lane,len(data),len(expected),next((i for i,(x,y) in enumerate(zip(data,expected)) if x!=y),None))
            rows[lane]={'cases':len(cases),'bytes':len(data),'output_sha256':hashlib.sha256(data).hexdigest()}
            print(lane,len(cases),'ChaCha20 cases, all bytes and guards match',flush=True)
        capsrc=tmp/'cap.sov';capsrc.write_text(unsafe_tasks('main:\n    print hw_avx2_have()\n'))
        capout=tmp/'cap';run([cc,capsrc,'-o',capout])
        assert run([capout]).strip() in (b'0',b'1')
        cpu_rows={}
        if shutil.which('qemu-x86_64'):
            for cpu,want in [('Nehalem',b'0'),('SandyBridge',b'0'),('Haswell',b'1'),('Haswell,-xsave',b'0')]:
                assert run(['qemu-x86_64','-cpu',cpu,capout]).strip()==want,cpu
                cpu_rows[cpu]=int(want)
        result={'compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'reference':'independent RFC quarter-round Python, RFC 8439 2.3.2 anchor','lanes':rows,'capability_emulated_cpu':cpu_rows,'qemu_present':bool(cpu_rows)}
        print(json.dumps(result,indent=2))
        if a.output:Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
