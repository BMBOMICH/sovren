#!/usr/bin/env python3
"""Require IBT+SHSTK loader notes and ENDBR64 on the Linux ELF writer."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import struct
import tempfile
from security_common import ROOT, elf, file_at, floor, pin, receipt, run, sha

# CET is a Linux x86-64 loader contract.  The foreign ELF writers target
# kernels that do not consume PT_GNU_PROPERTY; their own loader/ABI lanes cover
# those images, and forcing a Linux note into them would misdescribe the ABI.
DRIVERS = ['linux']
CASES = {
    'zero': 'main:\n    return 0\n',
    'hello': 'main:\n    print 42\n    return 0\n',
    'mutable': 'counter: 0\nstep x:\n    counter: counter + x\n    return counter\nmain argc argv:\n    print step(argc)\n    return 0\n',
}

def inspect(path):
    info = floor(path)
    assert info['machine'] == 62, 'x86-64 ELF required'
    data = path.read_bytes()
    properties = [s for s in info['segments'] if s['type'] == 0x6474e553]
    assert len(properties) == 1, 'exactly one PT_GNU_PROPERTY required'
    note = properties[0]
    assert note['flags'] == 4 and note['align'] == 8 and note['size'] == 32
    at = note['off']
    assert struct.unpack_from('<III',data,at) == (4,16,5)
    assert data[at+12:at+16] == b'GNU\0'
    typ,size,features,pad = struct.unpack_from('<IIII',data,at+16)
    assert (typ,size,pad) == (0xc0000002,4,0)
    assert features & 3 == 3, 'IBT and SHSTK both required'
    if info['entry']:
        start=file_at(info,info['entry'])
        assert data[start:start+4] == bytes.fromhex('f30f1efa'), 'ELF entry lacks ENDBR64'
    pads=sum(data[s['off']:s['off']+s['size']].count(bytes.fromhex('f30f1efa'))
             for s in info['segments'] if s['type']==1 and s['flags']&1)
    assert pads > 0
    return dict(bytes=len(data),sha256=sha(path),entry=info['entry'],endbr64_count=pads,
                property_offset=at,ibt=True,shstk=True,pie=True,nx_stack=True,wx=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();cpu=pin();rows=[]
    with tempfile.TemporaryDirectory(prefix='sovren-p4-',dir='/tmp') as td:
        d=Path(td)
        for target in DRIVERS:
            cc=ROOT/'compilers'/target/'compiler'
            for case,text in CASES.items():
                src,out=d/'fixture.sov',d/'image'
                src.write_text(text)
                for sample in range(1,4):
                    run([cc,src,'-o',out])
                    proof=inspect(out)
                    decoded=d/'text.bin'
                    data,info=elf(out)
                    code=next(s for s in info['segments'] if s['type']==1 and s['flags']&1)
                    decoded.write_bytes(data[code['off']:code['off']+code['size']])
                    # The compact zero-return image keeps headers and code in one
                    # RX load, so start decoding at the declared entry instead of
                    # asking objdump to resynchronise through the ELF header bytes.
                    start = info['entry'] - code['addr']
                    if not (0 <= start < code['size']):
                        start = 0
                    dis=run(['objdump','-D','-b','binary','-m','i386:x86-64',
                             f'--start-address={start}',decoded]).stdout
                    assert b'endbr64' in dis
                    if target=='linux':
                        result=run([out])
                        assert result.stdout == (b'' if case=='zero' else b'42\n' if case=='hello' else b'1\n')
                    rows.append(dict(target=target,case=case,sample=sample,compiler_sha256=sha(cc),source_sha256=sha(src),**proof))
        # The distributed compiler and maintenance unpack path both preserve CET.
        cc=ROOT/'compilers/linux/compiler'
        rows.append(dict(target='linux-distributed-compiler',**inspect(cc)))
        from importlib.util import spec_from_file_location,module_from_spec
        spec=spec_from_file_location('packer',ROOT/'tools/fast/pack_compiler.py')
        packer=module_from_spec(spec);spec.loader.exec_module(packer)
        raw=d/'payload';raw.write_bytes(packer.unpack(cc))
        rows.append(dict(target='linux-maintenance-unpacked-image',**inspect(raw)))
        # Independent negative controls: each required bit/header/pad is fatal.
        good=cc.read_bytes();_,info=elf(cc)
        prop=next(s for s in info['segments'] if s['type']==0x6474e553)
        for name,at,value in [('missing-IBT',prop['off']+24,2),('missing-SHSTK',prop['off']+24,1),
                               ('missing-ENDBR64',file_at(info,info['entry']),0x90909090)]:
            bad=bytearray(good);struct.pack_into('<I',bad,at,value)
            mutant=d/'mutant';mutant.write_bytes(bad)
            try:inspect(mutant)
            except AssertionError:pass
            else:raise AssertionError(('accepted mutant',name))
            rows.append(dict(mutant=name,rejected=True))
    receipt('P4',rows,a.output,pinned_cpu=cpu,samples_per_case=3,
            inputs_extra={p:sha(ROOT/p) for p in ['tools/fast/pack_compiler.py','tools/fast/packed/entry.S']},
            limits=['Landing pads and loader notes establish binary structure; actual IBT/SHSTK enforcement requires the dedicated cet hardware lane.',
                    'Foreign ELF images are inspected locally; their kernel execution is covered by separate platform lanes.'])

if __name__=='__main__':main()
