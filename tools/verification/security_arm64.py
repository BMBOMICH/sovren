#!/usr/bin/env python3
"""Fresh ARM64 hardening corpus; emulation never qualifies kernel or hardware CFI."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import re
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from arm64_guest import _cap_child, run_guest
from security_common import ROOT, elf, file_at, floor, pin, receipt, run, sha

FIXTURE = ROOT/'tests/gates/fixtures/security/arm64_runtime.sov'
DEFAULT_COMPILER = ROOT/'compilers/linux/arm64/compiler.arm64'
MODES = (('none', [], False, False), ('fs', ['--allow-fs'], False, True),
         ('net', ['--allow-net'], True, False),
         ('both', ['--allow-net','--allow-fs'], True, True))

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

def prepare_dudect(d):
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
    source=d/'aes.sov'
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
    return source, adapted

def dudect(d, cc, native, source, adapted, image, delta):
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

def guest_runtime(d, a, cc, source):
    inputs={str(p.relative_to(ROOT)):p for p in (ROOT/'library').rglob('*.sov')}
    for rel in ('tools/fast/rt_arm64.sov', 'tests/gates/fixtures/security/arm64_runtime.sov'):
        inputs[rel]=ROOT/rel
    inputs['aes.sov']=source
    compiler='compiler'
    if cc==DEFAULT_COMPILER:
        compiler=str(cc.relative_to(ROOT))
        for rel in ('compilers/linux/arm64/compiler.arm64',):
            inputs[rel]=ROOT/rel
    inputs[compiler]=cc
    args=[];exports=[]
    for sample in range(1,4):
        for mode,flags,net,fs in MODES:
            name=f'runtime{sample}-{mode}'
            exports.append(name)
            args.extend(([f'/job/{compiler}', str(FIXTURE.relative_to(ROOT)), '-o', name, *flags],
                         [f'/job/{name}'], [f'/job/{name}', '--allow-net', '--allow-fs']))
    args.extend(([f'/job/{compiler}', 'aes.sov', '-o', 'aes'], ['/job/aes']))
    result, blobs=run_guest(kernel=a.kernel,inputs=inputs,commands=args,exports=[*exports,'aes'],
                           evidence=a.output.with_suffix('.guest'))
    for i,row in enumerate(result):
        if row['rc'] or row['status']!='exit' or row['stderr']:
            raise AssertionError((args[i], row))
    assert len(blobs)==len(exports)+1 and all(blobs), 'guest must return every emitted image'
    results=[]
    for index, raw in enumerate(blobs[:-1]):
        image=d/exports[index];image.write_bytes(raw);image.chmod(0o755)
        _,_,net,fs=MODES[index % len(MODES)]
        results.append((image,[result[3*index+j]['stdout'] for j in (1,2)],net,fs))
    aes=d/'aes';aes.write_bytes(blobs[-1]);aes.chmod(0o755)
    return results, aes, int(result[-1]['stdout'])

def check_runtime(d, image, observed, native, net_allowed, fs_allowed):
    proof=inspect(image)
    raw=d/'text.bin';data,info=elf(image)
    segment=next(s for s in info['segments'] if s['type']==1 and s['flags']&1)
    raw.write_bytes(data[segment['off']:segment['off']+segment['size']])
    dis=run(['objdump' if native else 'aarch64-linux-gnu-objdump','-D','-b','binary','-m','aarch64',raw]).stdout
    assert b'bti\tc' in dis
    rows=[]
    assert len(observed)==2
    for runtime_flags,stdout in zip((False,True),observed):
        values=list(map(int,stdout.split()))
        assert len(values)==11,values
        sock,fd,locked,unlocked,dump,nnp,sec,addr,wiped,net,fs=values
        assert net==int(net_allowed) and fs==int(fs_allowed),values
        assert (sock>=0 if net_allowed else sock==-1),values
        assert (fd>=0 if fs_allowed else fd==-1),values
        assert locked==unlocked==dump==wiped==0,values
        assert nnp==1 and sec==2,values
        rows.append((addr,dict(name='runtime',baked_net=net_allowed,baked_fs=fs_allowed,
                               runtime_flags=runtime_flags,values=values,**proof)))
    return rows

def qemu_user_refusal(d, image):
    argv=['qemu-aarch64','-strace',str(image)]
    result=subprocess.run(argv, capture_output=True, timeout=15,
                          preexec_fn=lambda: _cap_child(1 << 30, 16 << 20))
    data=result.stderr.decode(errors='replace')
    assert result.returncode==79 and not result.stdout and re.search(r'prctl\(22,2,.*= -1 errno=22',data),data[-1200:]
    assert re.search(r'exit_group\(79\)', data),data[-1200:]
    return dict(name='qemu-user-refuses-unsupported-kernel-policy', argv=argv, exit_status=result.returncode,
                image_sha256=sha(image), trace=data, kernel_qualified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['qemu','native'],default='qemu')
    p.add_argument('--kernel',type=Path,default=os.environ.get('SOVREN_ARM64_KERNEL'),
                   help='AArch64 Linux boot image for --mode qemu')
    p.add_argument('--compiler',type=Path,default=DEFAULT_COMPILER)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--runtime-only',action='store_true',help='Qualify kernel/runtime controls; native BTI remains a separate mandatory hardware gate')
    a=p.parse_args();native=a.mode=='native'
    if native and (platform.system()!='Linux' or platform.machine() not in ('aarch64','arm64')):
        p.error('native Linux ARM64 required')
    if not native and (not a.kernel or not a.kernel.is_file()):
        p.error('--mode qemu requires a full-system Linux AArch64 image via --kernel or SOVREN_ARM64_KERNEL')
    cpu=pin();cc=a.compiler.resolve(strict=True);rows=[];addresses=[]
    # Both existing P5 lanes now require the sandbox installation fault gate.
    from security_arm64_startup import qualify
    startup=a.output.with_suffix('.startup').resolve()
    startup_proof=qualify('native' if native else 'guest',cc,startup,a.kernel)
    if not startup_proof['passed']:
        raise AssertionError(f'ARM64 sandbox startup failed: {startup}/result.json')
    rows.append(dict(name='sandbox-failure-propagation', report_sha256=sha(startup/'result.json'),
                     guest=not native,evidence=startup_proof))
    with tempfile.TemporaryDirectory(prefix='sovren-p5-',dir='/tmp') as td:
        d=Path(td)
        source, adaptation=prepare_dudect(d)
        if native:
            results=[]
            for sample in range(1,4):
                for mode,flags,net,fs in MODES:
                    image=d/f'runtime{sample}-{mode}'
                    run([cc,FIXTURE,'-o',image,*flags],timeout=15)
                    results.append((image,[run([image,*runtime_flags],timeout=15).stdout
                                           for runtime_flags in ([], ['--allow-net','--allow-fs'])],net,fs))
            aes=d/'aes'
            run([cc,source,'-o',aes],timeout=15)
            delta=int(run([aes],timeout=15).stdout)
        else:
            results,aes,delta=guest_runtime(d,a,cc,source)
            rows.append(qemu_user_refusal(d,results[-1][0]))
        for sample,(image,values,net,fs) in enumerate(results,1):
            for addr, row in check_runtime(d,image,values,native,net,fs):
                addresses.append(addr)
                rows.append(dict(sample=sample,**row))
        if native:
            assert len(set(addresses))>=3, 'PIE virtual addresses did not vary across fresh processes'
            assert int(Path('/proc/sys/kernel/randomize_va_space').read_text())==2
        rows.append(dict(name='ASLR',qualified=native,distinct_addresses=len(set(addresses)),samples=len(addresses)))
        rows.append(dudect(d,cc,native,source,adaptation,aes,delta))
        # Negative controls must fail the exact structural gate used above.
        good=image.read_bytes();_,info=elf(image)
        prop=next(s for s in info['segments'] if s['type']==0x6474e553)
        for name,at,value in [('missing-BTI-note',prop['off']+24,0),('missing-BTI-entry',file_at(info,info['entry']),0xd503201f)]:
            bad=bytearray(good);struct.pack_into('<I',bad,at,value);image.write_bytes(bad)
            try:inspect(image)
            except AssertionError:pass
            else:raise AssertionError(('accepted mutant',name))
            rows.append(dict(name=name,rejected=True))
        if native and not a.runtime_only:
            run([sys.executable,ROOT/'tools/verification/arm64_host.py','--case','bti','--output',d/'bti.json'])
            rows.append(dict(name='hardware-BTI-control',evidence=json.loads((d/'bti.json').read_text())))
    receipt('P5-runtime' if a.runtime_only else 'P5',rows,a.output,pinned_cpu=cpu,mode=a.mode,
            hardware_bti_qualified=native and not a.runtime_only,
            required_hardware_bti_gate='tools/verification/arm64_host.py --case bti',
            compiler_sha256=sha(cc),
            fixture_sha256=sha(FIXTURE),native_kernel_qualified=native,
            kernel_sha256=sha(a.kernel) if not native else None,
            limits=['QEMU mode uses a Linux ARM64 guest for seccomp, capability and process checks; it does not qualify native hardware.',
                    'QEMU user mode is used for the explicit fail-closed refusal and the isolated emitted AES timing screen.',
                    'dudect is a bounded statistical screen of the emitted AES bitslice Boolean circuit, excluding allocation and plane packing; not a constant-time proof or coverage of every crypto primitive.'])

if __name__=='__main__':main()
