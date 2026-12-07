#!/usr/bin/env python3
"""Inspect fresh desktop binaries and qualify exact artifacts on native hosts."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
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
    dll=struct.unpack_from('<H',b,opt+70)[0];assert dll==0x4160, 'DEP, ASLR, high entropy and CFG required'
    base=struct.unpack_from('<Q',b,opt+24)[0];entry=struct.unpack_from('<I',b,opt+16)[0]
    sections=[];at=opt+struct.unpack_from('<H',b,hdr+20)[0]
    for i in range(n):
        s=at+i*40;vs,va,size,off=struct.unpack_from('<4I',b,s+8);flags=struct.unpack_from('<I',b,s+36)[0]
        assert off+size<=len(b) and flags&0xa0000000!=0xa0000000, 'W^X section floor'
        assert va%4096==0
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
    flags=struct.unpack_from('<I',b,cfg+144)[0];assert flags==0x500 and count>0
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
                dep=True,aslr=True,high_entropy_va=True,wx=True,imports=imports,
                cfg_scope='Sovren source cfunc and typed callable dispatch; handwritten bridges and imported API calls have a separate trust boundary')

def macho(path,arch):
    from agent8_macho_gate import inspect
    from build_macho import TARGETS
    return inspect(Path(path).read_bytes(),TARGETS['macos-arm64' if arch=='arm64' else 'macos'])

CASES={
 'hello':'main:\n    print 42\n    return 0\n',
 'mutable':'value: 40\nmain:\n    value: value + 2\n    print value\n    return 0\n',
 'callable':'callee x:\n    return x + 1\nmain:\n    unsafe:\n        p: addr_of callee\n        print cfunc(p,41)\n        return 0\n',
 'cfg-invalid':'callee x:\n    return x + 1\nmain:\n    unsafe:\n        p: addr_of main\n        p: band(p + 256,0 - 16)\n        print cfunc(p,41)\n        return 0\n',
}

def cross(d):
    rows=[];manifest={}
    for arch,target in [('x86_64','macos'),('arm64','macos-arm64')]:
        cc=ROOT/f'compilers/apple/{target}/compiler'
        for name in ('hello','mutable'):
            src=d/(name+'.sov');src.write_text(CASES[name]);image=d/f'macos-{arch}-{name}'
            for sample in range(1,4):
                run([cc,src,'-o',image]);proof=macho(image,arch)
                rows.append(dict(target=target,case=name,sample=sample,compiler_sha256=sha(cc),**proof))
            manifest[image.name]=dict(kind='macho',arch=arch,case=name,sha256=sha(image))
    cc=ROOT/'compilers/windows/compiler'
    for name in [*CASES,'entropy']:
        src=d/(name+'.sov');src.write_text((ROOT/'tools/fast/fixtures/windows_entropy.sov').read_text() if name=='entropy' else CASES[name])
        image=d/f'windows-{name}.exe'
        for sample in range(1,4):
            run([cc,src,'-o',image]);proof=pe(image)
            if name in ('callable','cfg-invalid'):assert proof['cfg_dispatch_calls']>0
            rows.append(dict(target='windows-x64',case=name,sample=sample,compiler_sha256=sha(cc),**proof))
        manifest[image.name]=dict(kind='pe',case=name,sha256=sha(image))
    rows.append(dict(target='windows-native-compiler',**pe(ROOT/'compilers/windows/compiler.exe')))
    # The promoted engine is built from this maintained derived frontend.
    # native_backend.sov is a retired snapshot and cannot qualify its bytes.
    backend_source=ROOT/'compilers/windows/compiler.sov'
    shutil.copyfile(backend_source,d/'windows-backend.sov')
    manifest['windows-backend.sov']=dict(kind='source',sha256=sha(backend_source))
    # Mutations fail the same production inspectors.
    image=d/'windows-callable.exe';good=image.read_bytes();h=struct.unpack_from('<I',good,60)[0]+24
    for name,at,value in [('DEP-cleared',h+70,0x4060),('CFG-cleared',h+70,0x160)]:
        bad=bytearray(good);struct.pack_into('<H',bad,at,value);p=d/'mutant.exe';p.write_bytes(bad)
        try:pe(p)
        except AssertionError:pass
        else:raise AssertionError(('accepted mutant',name))
        rows.append(dict(mutant=name,rejected=True))
    image=d/'macos-arm64-hello';bad=bytearray(image.read_bytes());bad[4096]^=1;p=d/'mutant-macho';p.write_bytes(bad)
    try:macho(p,'arm64')
    except AssertionError:pass
    else:raise AssertionError('accepted stale code signature')
    rows.append(dict(mutant='macOS-code-page-changed',rejected=True))
    (d/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return rows

def windows(d):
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
            else:
                assert rc==0,(name,hex(rc),p.stderr)
                if desc['case']=='entropy':
                    values=list(map(int,out.split()));assert len(values)==4 and values[0]==32
                    entropy.append(tuple(values[1:3]));addresses.append(values[3])
                else:assert out=='42\n',(name,out)
            rows.append(dict(case=desc['case'],sample=sample,rc=hex(rc),stdout=out,**proof))
    assert len(set(entropy))==3 and len(set(addresses))>=2
    rows.append(dict(name='native-CSPRNG-and-ASLR',unique_entropy=len(set(entropy)),distinct_addresses=len(set(addresses)),samples=3))
    source=d/'windows-backend.sov'
    assert sha(source)==manifest['windows-backend.sov']['sha256']
    # Bootstrap the maintained engine actually shipped inside the modular
    # driver, rather than the retired per-target compiler.sov frontend.
    seed=ROOT/'compilers/drivers/sovren-backend-win-x64.pack';expected=sha(seed)
    with tempfile.TemporaryDirectory(prefix='sovren-p6-bootstrap-') as td:
        for generation in (1,2,3):
            out=Path(td)/f'gen-{generation}.exe'
            run([seed,source,'-o',out,'--unsafe','--allow-fs'])
            digest=sha(out)
            if expected is not None:assert digest==expected, (generation, str(source), digest, expected)
            expected=digest
            rows.append(dict(name='native-Windows-fixed-point',generation=generation,sha256=digest,source_sha256=sha(source)))
            seed=out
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
    a=p.parse_args()
    if a.mode=='cross':
        from security_common import pin
        cpu=pin()
        if a.artifacts:a.artifacts.mkdir(parents=True,exist_ok=True);rows=cross(a.artifacts)
        else:
            with tempfile.TemporaryDirectory(prefix='sovren-p6-',dir='/tmp') as td:rows=cross(Path(td))
    else:
        assert a.artifacts and a.artifacts.is_dir()
        rows=windows(a.artifacts) if a.mode=='windows' else macos(a.artifacts,a.arch);cpu=None
    result=dict(schema=1,item='P6',date='2026-11-28',mode=a.mode,host=platform.platform(),pinned_cpu=cpu,
                passed=True,native_qualified=a.mode!='cross',checks=rows,
                inputs={str(f.relative_to(ROOT)):sha(f) for f in [Path(__file__),ROOT/'tools/fast/windows_cfg.py',ROOT/'tools/fast/build_windows_full.py',ROOT/'tools/fast/agent8_macho_gate.py']},
                limits=['Cross inspection does not qualify Apple loader or Windows kernel enforcement; native modes consume SHA-pinned unchanged artifacts.',
                        'Windows 0x160 is the DEP/ASLR/high-entropy baseline. Real CFG additionally requires 0x4000, load configuration, relocatable guard slots, a sorted target table and instrumented source indirect calls.',
                        'CFG instrumentation covers cfunc and typed Sovren callable dispatch; handwritten runtime bridges and compiler-native kernels remain separate trusted code.',
                        'Mach-O signatures are ad-hoc hardened-runtime signatures, not Developer ID signatures or notarization.'])
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(passed=True,checks=len(rows),mode=a.mode)))

if __name__=='__main__':main()
