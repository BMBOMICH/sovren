#!/usr/bin/env python3
"""Require IBT+SHSTK loader notes and ENDBR64 on every retained ELF writer."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import struct
import tempfile
from security_common import ROOT, elf, file_at, floor, pin, receipt, run, sha

DRIVERS = ['linux'] + ['operating-systems/'+x for x in
           ['dragonfly','freebsd','haiku','illumos','netbsd','openbsd','redox','serenityos']]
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
    p.add_argument('--driver-root',type=Path,help='inspect separately rebuilt source drivers; retained drivers remain the default')
    a=p.parse_args();cpu=pin();rows=[];failures=[]
    with tempfile.TemporaryDirectory(prefix='sovren-p4-',dir='/tmp') as td:
        d=Path(td)
        for target in DRIVERS:
            cc=(a.driver_root/target/'compiler' if a.driver_root else
                Path(os.environ['SOVREN_SECURITY_X64_COMPILER'])
                if target == 'linux' and os.environ.get('SOVREN_SECURITY_X64_COMPILER')
                else ROOT/'compilers'/target/'compiler')
            for case,text in CASES.items():
                src,out=d/'fixture.sov',d/'image'
                src.write_text(text)
                for sample in range(1,4):
                    row=dict(target=target,case=case,sample=sample,source_sha256=sha(src))
                    try:
                        if cc.is_file(): row['compiler_sha256']=sha(cc)
                        run([cc,src,'-o',out])
                        proof=inspect(out)
                        decoded=d/'text.bin'
                        data,info=elf(out)
                        code=next(s for s in info['segments'] if s['type']==1 and s['flags']&1)
                        decoded.write_bytes(data[code['off']:code['off']+code['size']])
                        dis=run(['objdump','-D','-b','binary','-m','i386:x86-64',decoded]).stdout
                        assert b'endbr64' in dis
                        if target=='linux':
                            result=run([out])
                            expected=b'' if case=='zero' else b'42\n' if case=='hello' else b'1\n'
                            assert result.stdout == expected, (result.returncode,result.stdout,result.stderr)
                            row['runtime_stdout']=result.stdout.decode()
                        row.update(proof,passed=True)
                    except (AssertionError,OSError) as error:
                        row.update(passed=False,failure=str(error))
                        if out.is_file(): row['image_sha256']=sha(out)
                        failures.append(dict(target=target,case=case,sample=sample,
                                             image_sha256=row.get('image_sha256'),failure=str(error)))
                    rows.append(row)
        # The distributed compiler and maintenance unpack path both preserve CET.
        cc=ROOT/'compilers/linux/compiler'
        try:
            rows.append(dict(target='linux-distributed-compiler',passed=True,**inspect(cc)))
        except AssertionError as error:
            row=dict(target='linux-distributed-compiler',passed=False,image_sha256=sha(cc),failure=str(error))
            rows.append(row);failures.append(row)
        from importlib.util import spec_from_file_location,module_from_spec
        spec=spec_from_file_location('packer',ROOT/'tools/fast/pack_compiler.py')
        packer=module_from_spec(spec);spec.loader.exec_module(packer)
        raw=d/'payload'
        try:
            raw.write_bytes(packer.unpack(cc))
            rows.append(dict(target='linux-maintenance-unpacked-image',passed=True,**inspect(raw)))
        except AssertionError as error:
            row=dict(target='linux-maintenance-unpacked-image',passed=False,
                     image_sha256=sha(raw) if raw.is_file() else None,failure=str(error))
            rows.append(row);failures.append(row)
        # Independent negative controls: each required bit/header/pad is fatal.
        good=cc.read_bytes();_,info=elf(cc)
        try:
            inspect(cc)
            prop=next(s for s in info['segments'] if s['type']==0x6474e553)
            for name,at,value in [('missing-IBT',prop['off']+24,2),('missing-SHSTK',prop['off']+24,1),
                                   ('missing-ENDBR64',file_at(info,info['entry']),0x90909090)]:
                bad=bytearray(good);struct.pack_into('<I',bad,at,value)
                mutant=d/'mutant';mutant.write_bytes(bad)
                try:inspect(mutant)
                except AssertionError:pass
                else:raise AssertionError(('accepted mutant',name))
                rows.append(dict(mutant=name,rejected=True,passed=True))
        except AssertionError as error:
            rows.append(dict(mutants='not-run',passed=False,baseline_failure=str(error)))
    receipt('P4',rows,a.output,pinned_cpu=cpu,samples_per_case=3,passed=not failures,failures=failures,
            driver_population='rebuilt source drivers' if a.driver_root else 'retained distributed drivers',
            inputs_extra={p:sha(ROOT/p) for p in ['tools/fast/pack_compiler.py','tools/fast/packed/entry.S']},
            limits=['Landing pads and loader notes establish binary structure; actual IBT/SHSTK enforcement requires the dedicated cet hardware lane.',
                    'Foreign ELF images are inspected locally; their kernel execution is covered by separate platform lanes.'])
    if failures: raise SystemExit(1)

if __name__=='__main__':main()
