#!/usr/bin/env python3
"""Dynamic machine-code secret taint of exact freshly emitted crypto bodies.

Valgrind marks 32 input bytes undefined and fails on any undefined conditional
branch or memory address. Public inputs and lengths remain defined. Each
profile executes two independently chosen secrets; this is executable evidence,
not a proof for all possible inputs. ELF segment protections are preserved.
"""
import argparse, re, struct, tempfile, subprocess
from pathlib import Path
from crypto_tls_gate import ROOT, run
from fixture_source import unsafe_tasks

WRAPPERS={
'aes':("aes", """    rk: _sov_heap_alloc(240)
    out: _sov_heap_alloc(16)
    ae_expand_k(data, 16, rk)
    ae_enc_block_n(rk, 10, data + 16, out)
    _sov_free(out)
    _sov_free(rk)
"""),
'x25519':('x25519',"""    out: _sov_heap_alloc(32)
    base: _sov_heap_alloc(32)
    mem_zero(base, 32)
    poke_byte(base, 0, 9)
    x19(out, data, base)
    _sov_free(base)
    _sov_free(out)
"""),
'xportable':('x25519',"""    out: _sov_heap_alloc(32)
    base: _sov_heap_alloc(32)
    mem_zero(base, 32)
    poke_byte(base, 0, 9)
    x19_portable(out, data, base)
    _sov_free(base)
    _sov_free(out)
"""),
'ed25519':('ed25519',"""    pub: ed_pub(data)
    sig: ed_sign(data, pub, "public message", 14)
    _sov_free(sig)
    _sov_free(pub)
"""),
'p256':('p256',"""    cx: p2_init()
    key: _sov_heap_alloc(64)
    out: _sov_heap_alloc(192)
    i: 0
    as long as i < 8
        poke_i64(key, i * 8, peek_i32(data, i * 4))
        i: i + 1
    p2_pt_mul(cx, out, cx + 320, key)
    _sov_free(out)
    _sov_free(key)
    _sov_free(cx)
"""),
'gcm':('gcm',"""    iv: _sov_heap_alloc(12)
    text: _sov_heap_alloc(64)
    out: _sov_heap_alloc(64)
    mem_zero(iv, 12)
    mem_zero(text, 64)
    tag: gm_enc(data, iv, text, 16, text, 64, out)
    _sov_free(tag)
    _sov_free(out)
    _sov_free(text)
    _sov_free(iv)
"""),
'chacha':('chachapoly',"""    iv: _sov_heap_alloc(12)
    text: _sov_heap_alloc(32)
    out: _sov_heap_alloc(32)
    mem_zero(iv, 12)
    mem_zero(text, 32)
    tag: cp_seal(data, iv, text, 16, text, 32, out)
    _sov_free(tag)
    _sov_free(out)
    _sov_free(text)
    _sov_free(iv)
""")}

WRAPPERS['hmac-raw']=('hmac',"""    out: _sov_heap_alloc(32)
    hmac_raw(data, 32, "public transcript", 17, out)
    _sov_free(out)
""")
WRAPPERS['poly1305']=('poly1305',"""    tag: _sov_heap_alloc(16)
    p1305(data, "non-aligned public message", 26, tag)
    _sov_free(tag)
""")

WRAPPERS['aesdecrypt']=('aes',"""    rk: _sov_heap_alloc(240)
    out: _sov_heap_alloc(16)
    ae_expand_k(data, 16, rk)
    ae_dec_block_n(rk, 10, data + 16, out)
    _sov_free(out)
    _sov_free(rk)
""")
WRAPPERS['pportable']=('p256',"""    cx: p2_init()
    point: _sov_heap_alloc(192)
    out: _sov_heap_alloc(192)
    i: 0
    as long as i < 24
        poke_i64(point, i * 8, peek_i32(data, (i % 8) * 4))
        i: i + 1
    p2_pt_double(cx, point, out)
    p2_pt_add(cx, point, out, out)
    _sov_free(out)
    _sov_free(point)
    _sov_free(cx)
""")
WRAPPERS['ppow']=('p256',"""    cx: p2_init()
    key: _sov_heap_alloc(64)
    out: _sov_heap_alloc(64)
    i: 0
    as long as i < 8
        poke_i64(key, i * 8, peek_i32(data, i * 4))
        i: i + 1
    p2_pow(key, key, cx, out)
    _sov_free(out)
    _sov_free(key)
    _sov_free(cx)
""")

WRAPPERS['pbkdf2']=('pbkdf2',"""    out: _sov_heap_alloc(32)
    pbkdf2_sha256(data, 32, "public salt", 11, 2, 32, out)
    _sov_free(out)
""")
WRAPPERS['pbportable']=('pbkdf2',"""    out: _sov_heap_alloc(32)
    cfg: _sov_heap_alloc(32)
    poke_i64(cfg, 0, 32)
    poke_i64(cfg, 8, 11)
    poke_i64(cfg, 16, 2)
    poke_i64(cfg, 24, 32)
    pbkdf2_core(cfg, data, "public salt", out, 0)
    _sov_free(cfg)
    _sov_free(out)
""")

def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=WRAPPERS);a=p.parse_args()
    module,body=WRAPPERS[a.profile]
    source=f'use crypto/{module}\n'+"""audit data:
"""+body+"""    return 0
ANCHOR: "WT5_EMITTED_SECRET_TAINT_ANCHOR"
main:
    data: _sov_heap_alloc(32)
    mem_zero(data, 32)
    audit(data)
    target: addr_of audit
    print target - ANCHOR
    return 0
"""
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-taint-') as temp:
        td=Path(temp);src=td/'taint.sov';elf=td/'taint';exe=td/'ctgrind';src.write_text(unsafe_tasks(source))
        run([ROOT/'compilers/linux/compiler',src,'-o',elf])
        delta=int(run([elf]));blob=elf.read_bytes();mark=blob.index(b'WT5_EMITTED_SECRET_TAINT_ANCHOR');phoff=struct.unpack_from('<Q',blob,32)[0];size,count=struct.unpack_from('<HH',blob,54)
        addr=None
        for i in range(count):
            typ,flags,off,va,_,fs,_,_=struct.unpack_from('<IIQQQQQQ',blob,phoff+i*size)
            if typ==1 and off<=mark<off+fs:addr=va+mark-off+delta
        assert addr is not None
        run(['cc','-O2','-fPIE','-pie',ROOT/'tests/gates/ctgrind_sovren.c','-o',exe])
        result=subprocess.run(['valgrind','--tool=memcheck','--quiet','--exit-on-first-error=yes','--error-exitcode=99','--undef-value-errors=yes',str(exe),str(elf),str(addr)],capture_output=True,timeout=12)
        if result.returncode:
            err=result.stderr.decode();print(err[:4000])
            m=re.search(r'at 0x6000([0-9A-F]+)',err)
            if m:
                pc=int(m[1],16)
                raw=td/'raw';raw.write_bytes(blob)
                print(run(['objdump','-D','-b','binary','-m','i386:x86-64',f'--start-address={pc-48}',f'--stop-address={pc+48}',raw]).decode())
            raise AssertionError((a.profile,result.returncode))
    print(f'{a.profile}: exact emitted x86-64 call graph, two secret inputs, no tainted branch or address reported')
if __name__=='__main__':main()
