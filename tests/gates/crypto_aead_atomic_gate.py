#!/usr/bin/env python3
"""Independent AEAD bytes and atomic in-place authentication boundaries."""
import argparse
from cryptography.hazmat.primitives.ciphers.aead import AESGCM,ChaCha20Poly1305
import crypto_tls_gate as base
from crypto_tls_gate import sov,PRE,val

def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['gcm','chacha']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    gcm=a.profile=='gcm';opening='gm_open' if gcm else 'cp_open';module='gcm' if gcm else 'chachapoly'
    key=bytes(range(16 if gcm else 32));nonce=bytes(range(12));aad=b'authenticated header'
    cipher=AESGCM(key) if gcm else ChaCha20Poly1305(key)
    lengths=[0,1,15,16,17,31,32,33,63,64,65,255,256]
    for start in range(0,len(lengths),4):
        text='use crypto/'+module+'\n'+PRE+f"""exercise key iv aad box n plain:
    out: _sov_heap_alloc(n + 16)
    mem_copy(out, box, n + 16)
    print {opening}(key, iv, aad, 20, out, n, out)
    print ct_eq(out, plain, n)
    j: 0
    as long as j < 16
        mem_copy(out, box, n + 16)
        poke_byte(out, n + j, bxor(peek_byte(out, n + j), 1))
        expected: _sov_heap_alloc(n + 16)
        mem_copy(expected, out, n + 16)
        print {opening}(key, iv, aad, 20, out, n, out)
        print ct_eq(out, expected, n + 16)
        _sov_free(expected)
        j: j + 1
    mem_copy(out, box, n + 16)
    poke_byte(key, 0, bxor(peek_byte(key, 0), 1))
    print {opening}(key, iv, aad, 20, out, n, out)
    print ct_eq(out, box, n + 16)
    poke_byte(key, 0, bxor(peek_byte(key, 0), 1))
    poke_byte(iv, 0, bxor(peek_byte(iv, 0), 1))
    print {opening}(key, iv, aad, 20, out, n, out)
    print ct_eq(out, box, n + 16)
    poke_byte(iv, 0, bxor(peek_byte(iv, 0), 1))
    poke_byte(aad, 0, bxor(peek_byte(aad, 0), 1))
    print {opening}(key, iv, aad, 20, out, n, out)
    print ct_eq(out, box, n + 16)
    poke_byte(aad, 0, bxor(peek_byte(aad, 0), 1))
    if n > 0
        poke_byte(out, 0, bxor(peek_byte(out, 0), 1))
        print {opening}(key, iv, aad, 20, out, n, out)
        poke_byte(out, 0, bxor(peek_byte(out, 0), 1))
        print ct_eq(out, box, n + 16)
    print {opening}(key, iv, aad, 0 - 1, out, n, out)
    print {opening}(key, iv, aad, 20, out, 16777217, out)
    print ct_eq(out, box, n + 16)
    _sov_free(out)
    return 0
main:
""";want=b''
        for n in lengths[start:start+4]:
            plain=bytes((i*17+3)%256 for i in range(n));box=cipher.encrypt(nonce,plain,aad)
            text+=val('key',key.hex())+val('iv',nonce.hex())+val('aad',aad.hex())+val('box',box.hex())+val('plain',plain.hex())
            text+=f'    exercise(key, iv, aad, box, {n}, plain)\n'
            want+=b'1\n1\n'+b'0\n1\n'*19+(b'0\n1\n' if n else b'')+b'0\n0\n1\n'
        assert sov(text+'    return 0\n')==want,(a.profile,start)
    print(a.profile,': independent valid in-place opens; every bad tag byte, key, nonce, AAD, ciphertext and length rejection leaves all destination bytes untouched;',len(lengths),'boundary sizes')
if __name__=='__main__':main()
