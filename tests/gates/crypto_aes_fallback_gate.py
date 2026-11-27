#!/usr/bin/env python3
"""Wycheproof through unchanged AES/GHASH fallback bodies on both targets.

The test translation alone forces public hardware dispatch off. All round,
key-schedule, GHASH and AEAD bodies come from the current production sources.
No product flag, alternate arithmetic, instruction cache or binary is retained.
"""
import argparse, hashlib
import crypto_tls_gate as base
from crypto_tls_gate import ROOT,V

def main():
    p=argparse.ArgumentParser();p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    aes=(ROOT/'library/crypto/aes.sov').read_text()
    gcm=(ROOT/'library/crypto/gcm.sov').read_text()
    assert aes.count('if hw_have() is 1')==3
    assert gcm.count('if hw_have() is 1')==1 and gcm.count('cn_open()')==1
    aes=aes.replace('if hw_have() is 1','if 0 is 1')
    gcm=gcm.replace('use aes\n','').replace('if hw_have() is 1','if 0 is 1').replace('cn_open()','0')
    original=base.sov
    def portable(source,**kwargs):
        assert source.count('use crypto/gcm\n')==1
        source=source.replace('use crypto/gcm\n',aes+'\n'+gcm+'\n')
        return original(source,**kwargs)
    base.sov=portable
    for name,digest in base.PINS.items():assert hashlib.sha256((V/name).read_bytes()).hexdigest()==digest
    base.aead('gcm')
    print('AES/GHASH software fallback: every supported Wycheproof GCM vector, atomic rejection and AES-128 plaintext bytes passed')
if __name__=='__main__':main()
