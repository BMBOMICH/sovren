#!/usr/bin/env python3
"""Fresh instruction pages: RW then RX, released after each public operation."""
import argparse, re, subprocess, tempfile
from pathlib import Path
from crypto_tls_gate import ROOT, run
from fixture_source import unsafe_tasks

SOURCE="""use crypto/x25519
use crypto/gcm
use crypto/p256
main:
    key: _sov_heap_alloc(64)
    point: _sov_heap_alloc(32)
    out: _sov_heap_alloc(192)
    iv: _sov_heap_alloc(12)
    mem_zero(key, 64)
    mem_zero(point, 32)
    mem_zero(iv, 12)
    poke_byte(key, 0, 1)
    poke_byte(point, 0, 9)
    print x19_shared(out, key, point)
    tag: gm_enc(key, iv, point, 0, point, 32, out)
    _sov_free(tag)
    cx: p2_init()
    p2_pt_mul(cx, out, cx + 320, key)
    print p2_ct_eq(out, cx + 320, 24)
    _sov_free(cx)
    _sov_free(iv)
    _sov_free(out)
    _sov_free(point)
    _sov_free(key)
    return 0
"""
def main():
    p=argparse.ArgumentParser();p.add_argument('--arm64',action='store_true');a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-pages-') as temp:
        td=Path(temp);src=td/'pages.sov';exe=td/'pages';src.write_text(unsafe_tasks(SOURCE))
        cc=ROOT/('compilers/linux/arm64/compiler.arm64' if a.arm64 else 'compilers/linux/compiler')
        run([*(['qemu-aarch64'] if a.arm64 else []),cc,src,'-o',exe])
        command=['qemu-aarch64','-strace',str(exe)] if a.arm64 else ['strace','-e','trace=mmap,mprotect,munmap',str(exe)]
        result=subprocess.run(command,capture_output=True,timeout=12)
        assert result.returncode==0 and result.stdout==b'1\n1\n',(result.returncode,result.stdout,result.stderr[-1000:])
        active={};opened=closed=0
        for line in result.stderr.decode().splitlines():
            assert not ('PROT_WRITE' in line and 'PROT_EXEC' in line),line
            m=re.search(r'mmap\(NULL,\s*36864,.*\)\s*=\s*(0x[0-9a-fA-F]+)',line)
            if m:
                addr=int(m[1],16);assert addr not in active
                active[addr]=0;opened+=1
                assert 'PROT_READ|PROT_WRITE' in line,line
            m=re.search(r'mprotect\((0x[0-9a-fA-F]+),\s*(4096|32768),.*\)\s*=\s*0',line)
            if m:
                addr,size=int(m[1],16),int(m[2]);base=addr if size==4096 else addr-4096
                if base in active:
                    assert 'PROT_EXEC' in line and 'PROT_READ' in line and 'PROT_WRITE' not in line,line
                    assert active[base]==(0 if size==4096 else 1),line
                    active[base]+=1
            m=re.search(r'munmap\((0x[0-9a-fA-F]+),\s*36864\)\s*=\s*0',line)
            if m:
                addr=int(m[1],16);assert active.pop(addr)==2,line
                closed+=1
        assert opened==closed==3 and not active,(opened,closed,active,result.stderr.decode())
    print('Native pages: X25519/GCM/P256 each mapped fresh, separate decoder/kernel pages RW then RX, all released; no W+X')
if __name__=='__main__':main()
