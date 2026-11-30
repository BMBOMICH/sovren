#!/usr/bin/env python3
"""Inspect fresh desktop binaries and qualify exact artifacts on native hosts."""
from __future__ import annotations
import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/fast'))

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(args):
    p=subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,timeout=60)
    assert p.returncode==0,(list(map(str,args)),p.returncode,p.stdout[-1000:],p.stderr[-1000:])
    return p.stdout

def pe(path):
    b=Path(path).read_bytes();assert b[:2]==b'MZ'
    hdr=struct.unpack_from('<I',b,60)[0];assert b[hdr:hdr+4]==b'PE\0\0'
    machine,n=struct.unpack_from('<HH',b,hdr+4);opt=hdr+24
    assert machine==0x8664 and struct.unpack_from('<H',b,opt)[0]==0x20b
    dll=struct.unpack_from('<H',b,opt+70)[0]
    required_dll_bits=0x4160
    assert dll & required_dll_bits == required_dll_bits, 'DEP, ASLR, high entropy and CFG required'
    section_alignment,file_alignment=struct.unpack_from('<II',b,opt+32)
    assert (section_alignment,file_alignment)==(0x1000,0x200), 'required PE alignment is 0x1000/0x200'
    base=struct.unpack_from('<Q',b,opt+24)[0];entry=struct.unpack_from('<I',b,opt+16)[0]
    sections=[];at=opt+struct.unpack_from('<H',b,hdr+20)[0]
    for i in range(n):
        s=at+i*40;vs,va,size,off=struct.unpack_from('<4I',b,s+8);flags=struct.unpack_from('<I',b,s+36)[0]
        assert off+size<=len(b) and flags&0xa0000000!=0xa0000000, 'W^X section floor'
        assert va%section_alignment==0 and off%file_alignment==0 and size%file_alignment==0
        sections.append(dict(va=va,size=size,off=off,mem=vs,flags=flags))
    pages={}
    for s in sections:
        for page in range(s['va']//4096,(s['va']+max(s['size'],s['mem'])+4095)//4096):
            pages[page]=pages.get(page,0)|s['flags']
    assert all(v&0xa0000000!=0xa0000000 for v in pages.values()), 'W^X page aliases'
    def off(rva):
        return next(s['off']+rva-s['va'] for s in sections if s['va']<=rva<s['va']+s['size'])
    def ptr(va):return off(va-base)
    assert b[off(entry):][:4]==bytes.fromhex('f30f1efa')
    imp,ilen=struct.unpack_from('<II',b,opt+112+8)
    imports={};index=off(imp)
    while any(b[index:index+20]):
        ilt,_,_,name,iat=struct.unpack_from('<5I',b,index)
        dllname=b[off(name):].split(b'\0',1)[0].decode().lower();names=[]
        at=off(ilt)
        while value:=struct.unpack_from('<Q',b,at)[0]:
            assert value>>63==0
            names.append(b[off(value)+2:].split(b'\0',1)[0].decode());at+=8
        imports[dllname]=names;index+=20
    assert 'SystemFunction036' in imports.get('advapi32.dll',[]), 'Windows CSPRNG import required'
    rva,size=struct.unpack_from('<II',b,opt+112+10*8);assert rva and size>=148
    cfg=off(rva);assert struct.unpack_from('<I',b,cfg)[0]>=148
    check,dispatch,table,count=struct.unpack_from('<4Q',b,cfg+112)
    flags=struct.unpack_from('<I',b,cfg+144)[0];assert flags & 0x500 == 0x500 and count>0
    targets=list(struct.unpack_from('<'+str(count)+'I',b,ptr(table)))
    assert targets==sorted(set(targets))
    assert all(b[off(v):][:4]==bytes.fromhex('f30f1efa') for v in targets)
    for p,code in [(check,bytes.fromhex('f30f1efac3')),(dispatch,bytes.fromhex('f30f1efaffe0'))]:
        slot=struct.unpack_from('<Q',b,ptr(p))[0]
        assert b[ptr(slot):][:len(code)]==code
        assert any(not s['flags']&0x80000000 and s['va']<=p-base<s['va']+s['mem'] for s in sections), 'guard pointer must be read-only'
    rr,rs=struct.unpack_from('<II',b,opt+112+5*8);at=off(rr);end=at+rs;relocs=set()
    while at<end:
        page,length=struct.unpack_from('<II',b,at);assert length>=8 and length%4==0
        for pos in range(at+8,at+length,2):
            word=struct.unpack_from('<H',b,pos)[0]
            assert word>>12 in (0,10)
            if word>>12==10:relocs.add(page+(word&4095))
        at+=length
    assert at==end and {check-base,dispatch-base,rva+112,rva+120,rva+128}<=relocs
    calls=0
    for s in sections:
        if not s['flags']&0x20000000:continue
        for i in range(s['off'],s['off']+s['size']-5):
            if b[i:i+2]==b'\xff\x15':
                dest=s['va']+i-s['off']+6+struct.unpack_from('<i',b,i+2)[0]
                if dest==dispatch-base:calls+=1
    return dict(bytes=len(b),sha256=sha(path),dll_characteristics=hex(dll),baseline_dll_bits='0x160',
                cfg=True,cfg_flags=hex(flags),cfg_targets=targets,cfg_dispatch_calls=calls,
                required_dll_bits=hex(required_dll_bits),section_alignment=section_alignment,file_alignment=file_alignment,
                dep=True,aslr=True,high_entropy_va=True,wx=True,imports=imports,
                cfg_scope='Sovren source cfunc and typed callable dispatch; handwritten bridges and imported API calls have a separate trust boundary')

def pe_random_failure(path, output):
    """Inject a false SystemFunction036 result at the actual target call site."""
    b=bytearray(Path(path).read_bytes())
    hdr=struct.unpack_from('<I',b,60)[0];opt=hdr+24
    n=struct.unpack_from('<H',b,hdr+6)[0]
    section_table=opt+struct.unpack_from('<H',b,hdr+20)[0]
    sections=[]
    for i in range(n):
        at=section_table+i*40
        virtual_size,va,raw_size,raw=struct.unpack_from('<4I',b,at+8)
        flags=struct.unpack_from('<I',b,at+36)[0]
        sections.append(dict(va=va,mem=virtual_size,off=raw,size=raw_size,flags=flags))
    def file_offset(rva):
        if rva < struct.unpack_from('<I',b,opt+60)[0]:return rva
        for s in sections:
            if s['va']<=rva<s['va']+s['size']:return s['off']+rva-s['va']
        raise AssertionError(('unmapped PE RVA',hex(rva)))
    import_rva,import_size=struct.unpack_from('<II',b,opt+112+8)
    assert import_rva and import_size
    first_iat=None;systemfunction_iat=None;at=file_offset(import_rva)
    while any(b[at:at+20]):
        ilt,_,_,name,iat=struct.unpack_from('<5I',b,at)
        dll=b[file_offset(name):].split(b'\0',1)[0].decode().lower()
        if first_iat is None:first_iat=iat
        lookup=file_offset(ilt);index=0
        while value:=struct.unpack_from('<Q',b,lookup)[0]:
            if value>>63==0:
                imported=b[file_offset(value)+2:].split(b'\0',1)[0].decode()
                if dll=='advapi32.dll' and imported=='SystemFunction036':
                    systemfunction_iat=iat+index*8
            lookup+=8;index+=1
        at+=20
    assert first_iat is not None and systemfunction_iat is not None
    source=(ROOT/'tools/native_windows_runtime.c').read_text()
    enum=re.search(r'enum\s*\{(.*?)\};',source,re.S);assert enum
    names=[name.strip() for name in enum.group(1).split(',') if name.strip()]
    random_index=names.index('A_RANDOM')
    assert systemfunction_iat==first_iat+random_index*8, (hex(systemfunction_iat),hex(first_iat),random_index)
    disp=random_index*8
    candidates=[]
    for s in sections:
        if not s['flags']&0x20000000:continue
        start=s['off'];end=start+s['size']-6
        for pos in range(start,end):
            if b[pos]!=0xff:continue
            modrm=b[pos+1]
            if modrm&0xc7 != 0x83 or (modrm>>3)&7 != 2:continue
            if struct.unpack_from('<i',b,pos+2)[0]==disp:
                candidates.append(dict(file_offset=pos,rva=s['va']+pos-start,
                                       bytes=b[pos:pos+6].hex()))
    assert len(candidates)==1, ('ambiguous/absent random API call site',candidates)
    target=Path(output);site=candidates[0]['file_offset']
    # Force the exact BOOL result to FALSE while preserving the production
    # caller's normal cleanup and failure branch after the indirect call.
    b[site:site+6]=bytes.fromhex('31c090909090')
    target.write_bytes(b)
    return dict(source_sha256=sha(path),mutant_sha256=sha(target),original_call=candidates[0],
                patched_hex='31c090909090',systemfunction036_iat_rva=systemfunction_iat,
                api_table_index=random_index,control='The API call is replaced with BOOL FALSE; the target error branch remains unchanged.')

def macho(path,arch):
    from agent8_macho_gate import inspect
    from build_macho import TARGETS
    return inspect(Path(path).read_bytes(),TARGETS['macos-arm64' if arch=='arm64' else 'macos'])

CASES={
 'secret-protection-failure':'main:\n    secret key: 123\n    print 42\n    return 0\n',
 'hello':'main:\n    print 42\n    return 0\n',
 'mutable':'value: 40\nmain:\n    value: value + 2\n    print value\n    return 0\n',
 'callable':'callee x:\n    return x + 1\nmain:\n    unsafe:\n        p: addr_of callee\n        print cfunc(p,41)\n        return 0\n',
 'cfg-invalid':'callee x:\n    return x + 1\nmain:\n    unsafe:\n        p: addr_of main\n        p: band(p + 256,0 - 16)\n        print cfunc(p,41)\n        return 0\n',
 'safe-slice':'use core/slice\nmain:\n    p: slice_new(8)\n    bounds_poke(p,0,1,42)\n    print bounds_i64(p,0,1)\n    slice_free(p)\n    return 0\n',
 'unsafe-memory':'main:\n    unsafe:\n        p: syscall(9,0,4096,3,16418,-1,0)\n        if p <= 0\n            print -1\n            return 1\n        freed: syscall(11,p,4096,0,0,0,0)\n        print freed\n        return 0\n',
}
EXPECTED_STDOUT={'unsafe-memory':'0\n'}

def cross(d, windows_compiler=None):
    rows=[];manifest={}
    for arch,target in [('x86_64','macos'),('arm64','macos-arm64')]:
        cc=ROOT/f'compilers/apple/{target}/compiler'
        for name in ('hello','mutable'):
            src=d/(name+'.sov');src.write_text(CASES[name]);image=d/f'macos-{arch}-{name}'
            hashes=[]
            for sample in range(1,4):
                run([cc,src,'-o',image]);proof=macho(image,arch);hashes.append(proof['sha256'])
                rows.append(dict(target=target,case=name,sample=sample,compiler_sha256=sha(cc),
                                 source_sha256=sha(src),**proof))
            assert len(set(hashes))==1, (target,name,hashes)
            manifest[image.name]=dict(kind='macho',arch=arch,case=name,sha256=sha(image))
    cc=Path(windows_compiler) if windows_compiler else ROOT/'compilers/windows/compiler'
    for name in [*CASES,'entropy']:
        src=d/(name+'.sov');src.write_text((ROOT/'tools/fast/fixtures/windows_entropy.sov').read_text() if name=='entropy' else CASES[name])
        image=d/f'windows-{name}.exe'
        hashes=[]
        for sample in range(1,4):
            run([cc,src,'-o',image]);proof=pe(image)
            if name in ('callable','cfg-invalid'):assert proof['cfg_dispatch_calls']>0
            hashes.append(proof['sha256'])
            rows.append(dict(target='windows-x64',case=name,sample=sample,compiler_sha256=sha(cc),
                             source_sha256=sha(src),**proof))
        assert len(set(hashes))==1, ('windows-x64',name,hashes)
        manifest[image.name]=dict(kind='pe',case=name,sha256=sha(image),
                                  source_sha256=sha(src),expected_stdout=EXPECTED_STDOUT.get(name))
    failure=d/'windows-entropy-failure.exe'
    failure_record=pe_random_failure(d/'windows-entropy.exe',failure)
    manifest[failure.name]=dict(kind='pe',case='entropy-failure',
        sha256=failure_record['mutant_sha256'])
    rows.append(dict(mutant='SystemFunction036-false',**failure_record))
    rows.append(dict(target='windows-native-compiler',**pe(ROOT/'compilers/windows/compiler.exe')))
    # Mutations fail the same production inspectors.
    image=d/'windows-callable.exe';good=image.read_bytes();h=struct.unpack_from('<I',good,60)[0]+24
    original_dll=struct.unpack_from('<H',good,h+70)[0]
    for name,bit in [('NX-cleared',0x0100),('ASLR-cleared',0x0040),
                     ('high-entropy-cleared',0x0020),('CFG-cleared',0x4000)]:
        bad=bytearray(good);struct.pack_into('<H',bad,h+70,original_dll & ~bit);p=d/'mutant.exe';p.write_bytes(bad)
        try:pe(p)
        except AssertionError:pass
        else:raise AssertionError(('accepted mutant',name))
        rows.append(dict(mutant=name,rejected=True))
    extra=d/'windows-extra-no-seh.exe';positive=bytearray(good)
    struct.pack_into('<H',positive,h+70,original_dll | 0x0400)
    extra.write_bytes(positive);extra_proof=pe(extra)
    assert int(extra_proof['dll_characteristics'],16)==(original_dll | 0x0400)
    manifest[extra.name]=dict(kind='pe',case='extra-no-seh',sha256=sha(extra))
    rows.append(dict(positive_control='IMAGE_DLLCHARACTERISTICS_NO_SEH',accepted=True,
                     dll_characteristics=extra_proof['dll_characteristics']))
    image=d/'macos-arm64-hello';bad=bytearray(image.read_bytes());bad[4096]^=1;p=d/'mutant-macho';p.write_bytes(bad)
    try:macho(p,'arm64')
    except AssertionError:pass
    else:raise AssertionError('accepted stale code signature')
    rows.append(dict(mutant='macOS-code-page-changed',rejected=True))
    (d/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return rows

def windows(d, native_compiler=None, native_source=None):
    assert os.name=='nt' and platform.machine().lower() in ('amd64','x86_64')
    from native_windows import memory_job
    job=memory_job();manifest=json.loads((d/'manifest.json').read_text());rows=[];entropy=[];addresses=[]
    for name,desc in manifest.items():
        if desc['kind']!='pe':continue
        image=d/name;assert sha(image)==desc['sha256'];proof=pe(image)
        for sample in range(1,4):
            # Windows shares a randomized image base between processes using
            # the same section object. Fresh file identities test new images.
            execute=image;fresh=None
            if desc['case']=='entropy':
                fd,fresh=tempfile.mkstemp(prefix='sovren-aslr-',suffix='.exe');os.close(fd)
                execute=Path(fresh);shutil.copyfile(image,execute);assert sha(execute)==desc['sha256']
            try:p=subprocess.run([str(execute)],capture_output=True,timeout=15)
            finally:
                if fresh:Path(fresh).unlink()
            rc=p.returncode & 0xffffffff
            out=p.stdout.decode().replace('\r\n','\n')
            if desc['case']=='cfg-invalid':assert rc==0xc0000409, (name,hex(rc),out)
            elif desc['case']=='entropy-failure':assert rc==0xc000001d and not out,(name,hex(rc),out,p.stderr)
            elif desc['case']=='secret-protection-failure':
                assert rc==75 and not out and b'secret protection failed' in p.stderr,(name,hex(rc),out,p.stderr)
            else:
                assert rc==0,(name,hex(rc),p.stderr)
                if desc['case']=='entropy':
                    values=list(map(int,out.split()));assert len(values)==4 and values[0]==32
                    entropy.append(tuple(values[1:3]));addresses.append(values[3])
                else:
                    expected=desc.get('expected_stdout')
                    if expected is None:expected='42\n'
                    assert out==expected,(name,out,desc)
            rows.append(dict(case=desc['case'],sample=sample,rc=hex(rc),stdout=out,passed=True,
                             source_sha256=desc.get('source_sha256'),**proof))
    assert len(set(entropy))==3 and len(set(addresses))>=2
    rows.append(dict(name='native-CSPRNG-and-ASLR',unique_entropy=len(set(entropy)),distinct_addresses=len(set(addresses)),samples=3))
    source=Path(native_source) if native_source else ROOT/'compilers/windows/compiler.sov'
    seed=Path(native_compiler) if native_compiler else ROOT/'compilers/windows/compiler.exe'
    expected=sha(seed)
    with tempfile.TemporaryDirectory(prefix='sovren-p6-bootstrap-') as td:
        for generation in (1,2,3):
            out=Path(td)/f'gen-{generation}.exe'
            p=subprocess.run([str(seed),str(source),'-o',str(out),'--unsafe','--allow-fs'],
                             cwd=ROOT,capture_output=True,timeout=60)
            output_sha=sha(out) if out.is_file() else None
            passed=p.returncode==0 and out.is_file() and (generation==1 or output_sha==expected)
            rows.append(dict(name='native-Windows-fixed-point',generation=generation,passed=passed,
                input_sha256=sha(seed),previous_generation_sha256=expected,
                output_sha256=output_sha,
                output_bytes=out.stat().st_size if out.is_file() else None,
                source_sha256=sha(source),exit_code=p.returncode,
                stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                stderr_sha256=hashlib.sha256(p.stderr).hexdigest()))
            if p.returncode or not out.is_file():break
            seed=out;expected=output_sha
    return rows

def macos(d,arch):
    assert platform.system()=='Darwin' and platform.machine()==arch
    rows=[]
    for name,desc in json.loads((d/'manifest.json').read_text()).items():
        if desc['kind']!='macho' or desc['arch']!=arch:continue
        image=d/name;assert sha(image)==desc['sha256'];proof=macho(image,arch)
        image.chmod(0o755)
        verify=run(['codesign','--verify','--strict','--verbose=2',image])
        display=subprocess.run(['codesign','-d','--verbose=4',str(image)],capture_output=True,timeout=15)
        assert display.returncode==0 and b'runtime' in display.stderr
        for sample in range(1,4):assert run([image])==b'42\n'
        assert sha(image)==desc['sha256'], 'qualification must not rewrite the emitted signature'
        rows.append(dict(name=name,native_execution_samples=3,original_signature_verified=True,codesign_details=display.stderr.decode(),**proof))
    assert len(rows)==2
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=['cross','windows','macos'],default='cross')
    p.add_argument('--arch',choices=['x86_64','arm64']);p.add_argument('--artifacts',type=Path);p.add_argument('--output',required=True,type=Path)
    p.add_argument('--windows-compiler',type=Path,help='Use this Linux-hosted Windows-target compiler for cross checks')
    p.add_argument('--native-compiler',type=Path,help='qualify this exact native Windows compiler through three generations')
    p.add_argument('--native-source',type=Path,help='use this exact source for the native Windows generations')
    a=p.parse_args()
    if a.mode=='cross':
        from security_common import pin
        cpu=pin()
        if a.artifacts:a.artifacts.mkdir(parents=True,exist_ok=True);rows=cross(a.artifacts,a.windows_compiler)
        else:
            with tempfile.TemporaryDirectory(prefix='sovren-p6-',dir='/tmp') as td:rows=cross(Path(td),a.windows_compiler)
    else:
        assert a.artifacts and a.artifacts.is_dir()
        rows=windows(a.artifacts,a.native_compiler,a.native_source) if a.mode=='windows' else macos(a.artifacts,a.arch);cpu=None
    result=dict(schema=1,item='P6',date=datetime.now(timezone.utc).date().isoformat(),mode=a.mode,host=platform.platform(),pinned_cpu=cpu,
                passed=all(row.get('passed',True) for row in rows),native_qualified=a.mode!='cross',checks=rows,
                inputs={str(f.relative_to(ROOT)):sha(f) for f in [Path(__file__),ROOT/'tools/fast/windows_cfg.py',ROOT/'tools/fast/build_windows_full.py',ROOT/'tools/fast/build_windows_direct.py',ROOT/'tools/fast/windows_syscall.S',ROOT/'tools/fast/windows_syscall_minimal.S',ROOT/'tools/fast/agent8_macho_gate.py']},
                limits=['Cross inspection does not qualify Apple loader or Windows kernel enforcement; native modes consume SHA-pinned unchanged artifacts.',
                        'Windows 0x160 is the DEP/ASLR/high-entropy baseline. Real CFG additionally requires 0x4000, load configuration, relocatable guard slots, a sorted target table and instrumented source indirect calls.',
                        'CFG instrumentation covers cfunc and typed Sovren callable dispatch; handwritten runtime bridges and compiler-native kernels remain separate trusted code.',
                        'Mach-O signatures are ad-hoc hardened-runtime signatures, not Developer ID signatures or notarization.'])
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=result['passed'],checks=len(rows),mode=a.mode)))
    return 0 if result['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
