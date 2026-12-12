#!/usr/bin/env python3
"""Agent 4: actual output faults, inode aliases and concurrent atomic writes."""
import argparse, concurrent.futures, hashlib, json, mmap, os, re, resource, subprocess, tempfile
from pathlib import Path
from trace_capability import qualify_fault_injector
ROOT=Path(__file__).resolve().parents[2]
def run(cmd, **kwargs):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18,**kwargs)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',required=True)
    ap.add_argument('--lane',choices=['x86','arm'],required=True)
    ap.add_argument('--output',type=Path)
    a=ap.parse_args();resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=(ROOT/a.compiler).resolve();prefix=[] if a.lane=='x86' else ['qemu-aarch64'];rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-agent4-output-',dir=os.environ.get('TMPDIR')) as td:
        td=Path(td);src=td/'input.sov';out=td/'image';src.write_text('main:\n    print 42\n')
        cmd=[*prefix,cc,src,'-o',out]
        p=run(cmd);assert p.returncode==0,p.stderr
        gold=out.read_bytes()
        # Identity checks cover same pathname, ./ aliases, hardlinks and symlinks.
        for name in ['same-path','dot-alias','hardlink','symlink']:
            target=src
            if name in ['hardlink','symlink']:
                target=td/name
                if name=='hardlink':os.link(src,target)
                else:target.symlink_to(src)
            if name=='dot-alias':target=str(td)+'/./input.sov'
            before=src.read_bytes();p=run([*prefix,cc,src,'-o',target])
            assert p.returncode==2 and src.read_bytes()==before,(name,p.returncode,p.stderr)
            rows.append(dict(id=name,passed=True))
        # Never remove an unowned EEXIST temporary, including a symlink.
        victim=td/'victim';victim.write_text('safe')
        unowned=td/'image.sovtmp.0';unowned.symlink_to(victim)
        p=run(cmd)
        assert p.returncode==0 and out.read_bytes()==gold and victim.read_text()=='safe' and unowned.is_symlink(),p.stderr
        unowned.unlink();rows.append(dict(id='unowned-temp-preserved',passed=True))
        inject=td/'inject'
        p=run(['gcc','-O2','-Wall','-Wextra','-Werror',ROOT/'tools/fast/agent4_output_fault.c','-o',inject])
        assert p.returncode==0,p.stderr
        qualify_fault_injector(inject)
        # Host ptrace also sees QEMU's translated guest stdout writes. Shared
        # memory proves wiping happened before the exit, rather than relying
        # on process teardown or an in-child diagnostic.
        fd=os.memfd_create('sov-agent4-observation',0)
        try:
            os.ftruncate(fd,4096)
            with mmap.mmap(fd,4096) as shared:
                nr=9 if a.lane=='x86' else 222
                for style,body,want in [
                    ('direct','    print 42\n',b'42\n'),
                    ('buffered','    i: 0\n    as long as i < 3\n        print i\n        i: i + 1\n',b'0\n1\n2\n'),
                    ('long-direct','    i: 0\n    as long as i < 1\n        print i\n        i: i + 1\n    print "'+'z'*18000+'"\n',b'0\n' + b'z'*18000+b'\n')]:
                    probe=td/(style+'.sov');image=td/style
                    probe.write_text(f'main:\n    unsafe:\n        p: syscall({nr},0,4096,3,1,{fd},0)\n        if p < 0\n            return 91\n        _sov_secret_lockdown(p,8)\n'+body+'    return 0\n')
                    p=run([*prefix,cc,probe,'-o',image]);assert p.returncode==0,(style,p.stderr)
                    p=run([*prefix,image],pass_fds=(fd,))
                    assert (p.returncode,p.stdout)==(0,want),(style,'baseline',p.returncode,p.stdout[:100],p.stderr)
                    for mode in ['short','eintr','io']:
                        shared[:8]=(165).to_bytes(8,'little')
                        p=run([inject,'stdout-'+mode,*prefix,image],pass_fds=(fd,))
                        if mode=='io':
                            assert p.returncode==76 and want.startswith(p.stdout),(style,mode,p.returncode,p.stdout[:100],p.stderr)
                        else:
                            assert (p.returncode,p.stdout)==(0,want),(style,mode,p.returncode,p.stdout[:100],p.stderr)
                        assert shared[:8]==bytes(8),(style,mode,'shared secret not wiped')
                        rows.append(dict(id='stdout-'+style+'-'+mode+'-wipe',passed=True))
        finally:
            os.close(fd)
        if a.lane=='x86':
            for mode in ['short','eintr','io']:
                out.write_bytes(gold)
                p=run([inject,mode,cc,src,'-o',out])
                assert p.returncode==(2 if mode=='io' else 0),(mode,p.returncode,p.stderr)
                assert (not out.exists() if mode=='io' else out.read_bytes()==gold) and not list(td.glob('image.sovtmp.*'))
                rows.append(dict(id='actual-writev-'+mode,passed=True))
            trace=td/'trace'
            p=run(['strace','-qq','-o',trace,'-e','trace=all',*cmd])
            assert p.returncode==0,p.stderr
            log=trace.read_text();closes=len(re.findall(r'^close\(',log,re.M))
            for name,inject_rule in [('fchmod','fchmod:error=EPERM:when=1'),
                                     ('close',f'close:error=EIO:when={closes}'),
                                     ('rename','rename:error=EXDEV:when=1')]:
                p=run(['strace','-qq','-o',trace,'-e','inject='+inject_rule,*cmd])
                assert p.returncode==2,(name,p.returncode,p.stderr,trace.read_text()[-1000:])
                assert (not out.exists() if mode=='io' else out.read_bytes()==gold) and not list(td.glob('image.sovtmp.*'))
                rows.append(dict(id='compiler-'+name+'-failure',passed=True))
        # Every child still has the same per-process cap and timeout, under
        # the caller's one shared WSL lock. No compile artifacts are reused.
        sources=[];allowed=set()
        for i in range(16):
            s=td/f'writer-{i}.sov';s.write_text(f'main:\n    print {i}\n')
            p=run([*prefix,cc,s,'-o',out]);assert p.returncode==0,p.stderr
            allowed.add(hashlib.sha256(out.read_bytes()).hexdigest());sources.append(s)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda s:run([*prefix,cc,s,'-o',out]),sources))
        assert all(p.returncode==0 for p in results),[(p.returncode,p.stderr) for p in results]
        assert hashlib.sha256(out.read_bytes()).hexdigest() in allowed and not list(td.glob('image.sovtmp.*'))
        rows.append(dict(id='sixteen-concurrent-atomic-writers',passed=True))
    result=dict(lane=a.lane,passed=True,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),checks=rows)
    if a.output:a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
