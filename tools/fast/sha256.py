#!/usr/bin/env python3
"""SHA-256 digest/guard-page differential and forced scalar/BMI2 paths.

All children run serially with a four-second deadline and inherited 1 GiB cap.
A lazy zero mapping tests the full 64-bit bit-length field at 512 MiB + 1 B.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
SHA_CAP=bytes.fromhex('c1e81d83e001')
BMI2_CAP=bytes.fromhex('f7c300010000')
SSSE3_CAP=bytes.fromhex('f7c100020000')
AVX2_CAP=bytes.fromhex('f7c320000000')
OS_AVX_CAP=bytes.fromhex('2500000018')
XCR0_CAP=bytes.fromhex('83e00683f806')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    cc=ROOT/a.compiler
    lengths=list(range(130))+[255,256,257,511,512,513,4095,4096,4097,65536,1048576]
    cases=[(n,0) for n in lengths]+[(n,1) for n in (32,55,56,63,64,65,127,128,129,257)]
    expected=bytearray()
    for n,alias in cases:
        data=bytes((i*37+11)%256 for i in range(n))
        digest=hashlib.sha256(data).digest()
        expected.extend(digest if alias else bytes([165])*16+digest+bytes([165])*16)
    source='''use crypto/sha256
run_case n alias:
    pages: (n + 4095) / 4096
    if pages is 0
        pages: 1
    data_bytes: pages * 4096
    span: data_bytes + 4096
    base: syscall(9, 0, span, 3, 34, 0 - 1, 0)
    if base < 0
        return 1
    end: base + data_bytes
    data: end - n
    i: 0
    as long as i < n
        poke_byte(data, i, (i * 37 + 11) % 256)
        i: i + 1
    if syscall(10, end, 4096, 0, 0, 0, 0) is not 0
        return 2
    if alias is 1
        sha256_bytes(data, n, data)
        syscall(1, 1, data, 32, 0, 0, 0)
    if not
        if syscall(10, base, data_bytes, 1, 0, 0, 0) is not 0
            return 3
        out: _sov_heap_alloc(64)
        _sov_mem_set(out, 165, 64)
        dst: out + 16
        sha256_bytes(data, n, dst)
        syscall(1, 1, out, 64, 0, 0, 0)
        _sov_free(out)
    syscall(11, base, span, 0, 0, 0, 0)
    return 0
main:
'''+''.join(f'    if run_case({n}, {alias}) is not 0\n        return 1\n' for n,alias in cases)
    def run(cmd):
        p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)
        assert p.returncode==0,(cmd,p.returncode,p.stdout[:80],p.stderr[:300])
        return p.stdout
    run(['python3',ROOT/'tools/fast/gen_sha256.py','--check'])
    with tempfile.TemporaryDirectory(prefix='sov-sha-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td);src=tmp/'cases.sov';src.write_text(unsafe_tasks(source));out=tmp/'native'
        run([cc,src,'-o',out]);image=out.read_bytes()
        assert image.count(SHA_CAP)==1,image.count(SHA_CAP)
        assert image.count(BMI2_CAP)==1,image.count(BMI2_CAP)
        assert image.count(SSSE3_CAP)==1,image.count(SSSE3_CAP)
        from compact_emitters import instruction_bytes
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        block=core.split('# BEGIN generated portable SHA-256',1)[1].split('# END generated portable SHA-256',1)[0]
        sw_code=instruction_bytes(block)
        assert image.count(sw_code)==1,('software blob selection',image.count(sw_code))
        sw_at=image.index(sw_code)
        def patch_sw(binary,pattern,replacement,count=1):
            part=binary[sw_at:sw_at+len(sw_code)]
            assert part.count(pattern)==count,('software capability',pattern.hex(),part.count(pattern))
            return binary[:sw_at]+part.replace(pattern,replacement)+binary[sw_at+len(sw_code):]
        soft=image.replace(SHA_CAP,SHA_CAP[:-1]+b'\0')
        scalar=soft.replace(BMI2_CAP,bytes.fromhex('f7c300000000'))
        bmi2=soft.replace(SSSE3_CAP,bytes.fromhex('f7c100000000'))
        ssse3=patch_sw(soft,AVX2_CAP,bytes.fromhex('f7c300000000'))
        no_os=patch_sw(soft,OS_AVX_CAP,bytes.fromhex('2500000000'))
        # Both the eight-block entry and pair/scalar fallback guard XCR0.
        no_xcr0=patch_sw(soft,XCR0_CAP,bytes.fromhex('83e00083f806'),count=2)
        results={}
        for lane,data in [('native',image),('forced-software',soft),('forced-ssse3',ssse3),('forced-no-avx-os',no_os),('forced-no-ymm-state',no_xcr0),('forced-bmi2',bmi2),('forced-baseline',scalar)]:
            binary=tmp/lane;binary.write_bytes(data);binary.chmod(0o755)
            got=run([binary])
            assert got==expected,(lane,len(got),len(expected),next((i for i,(x,y) in enumerate(zip(got,expected)) if x!=y),None))
            results[lane]={'cases':len(cases),'bytes':len(got),'output_sha256':hashlib.sha256(got).hexdigest()}
            print(lane,len(cases),'digests and guards match hashlib',flush=True)
        qemu=False
        qemu_observation={"status":"not installed"}
        if shutil.which('qemu-x86_64'):
            capsrc=tmp/'sha-cap.sov';capsrc.write_text(unsafe_tasks('main:\n    print hw_sha_have()\n'))
            capout=tmp/'sha-cap';run([cc,capsrc,'-o',capout])
            cap=run(['qemu-x86_64','-cpu','max',capout]).strip()
            assert cap in (b'0',b'1'),cap
            if cap==b'1':
                probe=subprocess.run(['qemu-x86_64','-cpu','max',out],cwd=ROOT,capture_output=True,timeout=4)
                if probe.returncode==79:
                    # Recent runtime sandboxes fail closed under user-mode QEMU.
                    # Prove the same startup rejection on a CPU without SHA-NI;
                    # never weaken the executable sandbox to force emulation.
                    control=subprocess.run(['qemu-x86_64','-strace','-cpu','Nehalem',out],cwd=ROOT,capture_output=True,timeout=4)
                    trace=control.stderr.decode(errors='replace')
                    assert control.returncode==79 and 'prctl(22,2,' in trace and 'errno=22' in trace and 'exit_group(79)' in trace,trace
                    qemu_observation={"status":"unavailable: QEMU rejects runtime seccomp installation", "sha_cpu_exit":probe.returncode,"no_sha_cpu_exit":control.returncode,"control_trace":trace,"qualified":False}
                else:
                    assert probe.returncode==0 and probe.stdout==expected,('QEMU SHA-NI digest lane',probe.returncode,probe.stderr[:300])
                    qemu=True
                    qemu_observation={"status":"verified","qualified":True}
        # Exercise the length high word with a zero-filled anonymous mapping;
        # it is never copied or dumped. Virtual size stays below the 1 GiB cap.
        large='''use crypto/sha256
main:
    n: 536870913
    data: syscall(9, 0, n, 1, 34, 0 - 1, 0)
    if data < 0
        return 1
    out: _sov_heap_alloc(32)
    sha256_bytes(data, n, out)
    syscall(1, 1, out, 32, 0, 0, 0)
'''
        src=tmp/'large.sov';src.write_text(unsafe_tasks(large));out=tmp/'large';run([cc,src,'-o',out])
        h=hashlib.sha256();chunk=bytes(1048576)
        for _ in range(512):h.update(chunk)
        h.update(b'\0')
        assert run([out])==h.digest(),'length high word'
        print('512 MiB + 1 B zero mapping digest matches hashlib',flush=True)
        src=tmp/'hex.sov';src.write_text(unsafe_tasks('use crypto/sha256\nmain:\n    print sha256_hex("")\n    print sha256_hex("abc")\n'))
        out=tmp/'hex';run([cc,src,'-o',out])
        assert run([out])==b''.join(hashlib.sha256(x).hexdigest().encode()+b'\n' for x in (b'',b'abc'))
        result={'compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'implementation_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['library/crypto/sha256.sov','tools/fast/kernels_sha256.S','tools/fast/kernels_sha256_avx2.S']},'lanes':results,'qemu_sha_ni':qemu,'qemu_observation':qemu_observation,'length_high_word_bytes':536870913,'hex_vectors':2}
        print(json.dumps(result,indent=2))
        if a.output:Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
