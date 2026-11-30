#!/usr/bin/env python3
"""Fresh ARM64 hardening corpus; emulation never qualifies kernel or hardware CFI."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import struct
import sys
import tempfile
from security_common import ROOT, elf, file_at, floor, pin, receipt, run, sha

FIXTURE = ROOT/'tests/gates/fixtures/security/arm64_runtime.sov'
HEADER_SHA = '3fb3b2bd7f9e17ae34b7c92518c1311c67342c56facc80da925d85f121b649da'

def inspect(path):
    info=floor(path);data=path.read_bytes()
    assert info['machine']==183
    notes=[s for s in info['segments'] if s['type']==0x6474e553]
    assert len(notes)==1
    note=notes[0];at=note['off']
    assert (note['flags'],note['align'],note['size'])==(4,8,32)
    assert struct.unpack_from('<III4sIIII',data,at)==(4,16,5,b'GNU\0',0xc0000000,4,1,0)
    assert data[file_at(info,info['entry']):][:4]==bytes.fromhex('5f2403d5'), 'BTI c entry required'
    pads=sum(data[s['off']:s['off']+s['size']].count(bytes.fromhex('5f2403d5'))
             for s in info['segments'] if s['type']==1 and s['flags']&1)
    assert pads>0
    return dict(sha256=sha(path),bytes=len(data),bti_c_count=pads,bti_property=True,pie=True,nx_stack=True,wx=True)

def dudect(d, runner, cc, native):
    # Only the architecture-specific includes/counter change in this local copy.
    # The pinned vendor header and every statistical operation remain intact.
    header=ROOT/'tests/gates/fixtures/crypto/dudect.h'
    assert sha(header)==HEADER_SHA
    text=header.read_text().replace('#include <emmintrin.h>\n#include <x86intrin.h>\n','')
    before='  _mm_mfence();\n  return (int64_t)__rdtsc();'
    assert text.count(before)==1
    text=text.replace(before,'  uint64_t ticks;\n  __asm__ volatile("dsb sy; isb; mrs %0, cntvct_el0; isb" : "=r"(ticks) :: "memory");\n  return (int64_t)ticks;')
    adapted=d/'dudect.h';adapted.write_text(text)
    sys.path.insert(0,str(ROOT/'tests/gates'))
    from fixture_source import unsafe_tasks
    source=d/'aes.sov';image=d/'aes'
    source.write_text(unsafe_tasks((ROOT/'library/crypto/aes.sov').read_text()+'''
DUDECT_ANCHOR: "SOVREN_DUDECT_BASE_ANCHOR_0241"
main:
    unsafe:
        state: _sov_heap_alloc(64)
        mem_zero(state, 64)
        ae_bs_sbox(state)
        target: addr_of ae_bs_sbox
        print target - DUDECT_ANCHOR
        return 0
'''))
    run([*runner,cc,source,'-o',image])
    delta=int(run([*runner,image]).stdout)
    data,info=elf(image);mark=data.index(b'SOVREN_DUDECT_BASE_ANCHOR_0241')
    anchor=next(s['addr']+mark-s['off'] for s in info['segments'] if s['type']==1 and s['off']<=mark<s['off']+s['size'])
    harness=d/'dudect';compiler='cc' if native else 'aarch64-linux-gnu-gcc'
    run([compiler,'-O2','-fPIE','-pie','-I',d,ROOT/'tests/gates/dudect_arm64.c','-lm','-o',harness])
    prefix=[] if native else ['qemu-aarch64','-L','/usr/aarch64-linux-gnu']
    result=run([*prefix,harness,image,str(anchor+delta)],timeout=120)
    stats=json.loads(result.stdout.decode().split('SOVREN_DUDECT=')[-1])
    assert stats['measurements']>=10000 and abs(stats['max_abs_t'])<=4.5
    return dict(name='dudect-emitted-AES-bitslice-circuit',scope='native timing screen' if native else 'QEMU diagnostic timing screen',
                vendor_sha256=HEADER_SHA,adapted_header_sha256=sha(adapted),harness_sha256=sha(ROOT/'tests/gates/dudect_arm64.c'),
                source_sha256=sha(source),image_sha256=sha(image),threshold_abs_t=4.5,**stats)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['qemu','native'],default='qemu')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();cpu=pin();native=a.mode=='native'
    if native:assert platform.system()=='Linux' and platform.machine() in ('aarch64','arm64'), 'native Linux ARM64 required'
    runner=[] if native else ['qemu-aarch64']
    cc=Path(os.environ.get('SOVREN_SECURITY_ARM64_COMPILER',
                          str(ROOT/'compilers/linux/arm64/compiler.arm64')))
    rows=[];addresses=[]
    with tempfile.TemporaryDirectory(prefix='sovren-p5-',dir='/tmp') as td:
        d=Path(td);image=d/'runtime'
        for sample in range(1,4):
            run([*runner,cc,FIXTURE,'-o',image])
            proof=inspect(image)
            raw=d/'text.bin';data,info=elf(image)
            segment=next(s for s in info['segments'] if s['type']==1 and s['flags']&1)
            raw.write_bytes(data[segment['off']:segment['off']+segment['size']])
            dis=run(['objdump' if native else 'aarch64-linux-gnu-objdump','-D','-b','binary','-m','aarch64',raw]).stdout
            assert b'bti\tc' in dis
            for allowed in (False,True):
                values=list(map(int,run([*runner,image,*(['--allow-net','--allow-fs'] if allowed else [])]).stdout.split()))
                assert len(values)==11,values
                sock,fd,locked,unlocked,dump,nnp,sec,addr,wiped,net,fs=values
                assert net==fs==int(allowed),values
                if native:
                    assert ((sock>=0 and fd>=0) if allowed else (sock==-1 and fd==-1)),values
                assert locked==unlocked==dump==wiped==0,values
                if native:assert nnp==1 and sec==2,values
                addresses.append(addr)
                rows.append(dict(name='runtime',sample=sample,capabilities=allowed,values=values,**proof))
        if native:
            assert len(set(addresses))>=3, 'PIE virtual addresses did not vary across fresh processes'
            assert int(Path('/proc/sys/kernel/randomize_va_space').read_text())==2
        rows.append(dict(name='ASLR',qualified=native,distinct_addresses=len(set(addresses)),samples=len(addresses)))
        rows.append(dudect(d,runner,cc,native))
        # Negative controls must fail the exact structural gate used above.
        good=image.read_bytes();_,info=elf(image)
        prop=next(s for s in info['segments'] if s['type']==0x6474e553)
        for name,at,value in [('missing-BTI-note',prop['off']+24,0),('missing-BTI-entry',file_at(info,info['entry']),0xd503201f)]:
            bad=bytearray(good);struct.pack_into('<I',bad,at,value);image.write_bytes(bad)
            try:inspect(image)
            except AssertionError:pass
            else:raise AssertionError(('accepted mutant',name))
            rows.append(dict(name=name,rejected=True))
        if native:
            run([sys.executable,ROOT/'tools/verification/arm64_host.py','--case','bti','--output',d/'bti.json'])
            rows.append(dict(name='hardware-BTI-control',evidence=json.loads((d/'bti.json').read_text())))
    receipt('P5',rows,a.output,pinned_cpu=cpu,mode=a.mode,compiler_sha256=sha(cc),
            fixture_sha256=sha(FIXTURE),native_kernel_qualified=native,
            limits=['QEMU user mode does not qualify kernel seccomp, actual locked pages, ASLR, or hardware BTI.',
                    'Raw socket/openat results under QEMU are recorded, not treated as kernel capability enforcement; native mode requires denial by default and success after opt-in.',
                    'dudect is a bounded statistical screen of the emitted AES bitslice Boolean circuit, excluding allocation and plane packing; not a constant-time proof or coverage of every crypto primitive.',
                    'Native mode fails unless kernel seccomp/no_new_privs, mlock, full ASLR and guarded-page hardware BTI all pass.'])

if __name__=='__main__':main()
