#!/usr/bin/env python3
"""Independent PBKDF2-HMAC-SHA256 vectors, aliasing and invalid-input bounds."""
import argparse, hashlib
import crypto_tls_gate as base
from crypto_tls_gate import PRE, sov, val

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--arm64',action='store_true')
    p.add_argument('--portable',action='store_true')
    a=p.parse_args();base.ARM=a.arm64
    cases=[(b'password',b'salt',1,32),(b'password',b'salt',2,32),
           (b'password',b'salt',4096,32),(b'pass\x00word',b'sa\x00lt',4096,40),
           (b'password',b'salt',100000,32)]
    for i in [0,1,31,32,55,56,60,61,63,64,65,80,127,128]:
        cases.append((bytes((j*13+7)%256 for j in range(i)),
                      bytes((j*17+3)%256 for j in range(i)),2,1+i%65))
    src='use crypto/pbkdf2\n'+PRE+'main:\n';want=b''
    for pw,salt,iters,n in cases:
        src+=val('pw',pw.hex())+val('salt',salt.hex())
        src+=f'    out: _sov_heap_alloc({max(n,len(pw),1)})\n'
        if a.portable:
            src+='    cfg: _sov_heap_alloc(32)\n'
            for off,value in [(0,len(pw)),(8,len(salt)),(16,iters),(24,n)]:
                src+=f'    poke_i64(cfg, {off}, {value})\n'
            src+='    print pbkdf2_core(cfg, pw, salt, out, 0)\n    _sov_free(cfg)\n'
        else:
            src+=f'    print pbkdf2_sha256(pw, {len(pw)}, salt, {len(salt)}, {iters}, {n}, out)\n'
        src+=f'    send(out, {n})\n    _sov_free(out)\n'
        want+=b'1\n'+hashlib.pbkdf2_hmac('sha256',pw,salt,iters,n)
    # Derivation consumes both inputs before publishing output, including aliases.
    for alias in ['pw','salt']:
        pw=bytes(range(80));salt=bytes(range(16));n=33
        src+=val('pw',pw.hex())+val('salt',salt.hex())
        if alias=='salt':
            src+='    alias: _sov_heap_alloc(64)\n    mem_copy(alias, salt, 16)\n'
            src+='    print pbkdf2_sha256(pw, 80, alias, 16, 2, 33, alias)\n    send(alias, 33)\n    _sov_free(alias)\n'
        else:
            src+='    print pbkdf2_sha256(pw, 80, salt, 16, 2, 33, pw)\n    send(pw, 33)\n'
        want+=b'1\n'+hashlib.pbkdf2_hmac('sha256',pw,salt,2,n)
    src+='    out: _sov_heap_alloc(32)\n    _sov_mem_set(out, 165, 32)\n'
    bad=[('0, 1, "s", 1, 2, 32, out'),('"p", 1, 0, 1, 2, 32, out'),
         ('"p", 0 - 1, "s", 1, 2, 32, out'),('"p", 1, "s", 0 - 1, 2, 32, out'),
         ('"p", 1, "s", 1, 0, 32, out'),('"p", 1, "s", 1, 2, 0, out'),
         ('"p", 1, "s", 1, 2, 137438953441, out'),
         ('"p", 1, "s", 1, 2, 32, 0'),
         ('"p", 1, "s", 2305843009213693884, 2, 32, out')]
    for args in bad:src+=f'    print pbkdf2_sha256({args})\n';want+=b'0\n'
    src+='    send(out, 32)\n    _sov_free(out)\n    return 0\n';want+=bytes([165])*32
    assert sov(src)==want
    print('PBKDF2:',len(cases),'independent hashlib vectors,',len(bad),'bounds; ',
          'portable' if a.portable else 'automatic CPU dispatch','passed')
if __name__=='__main__':main()
