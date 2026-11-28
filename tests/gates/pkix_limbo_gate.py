#!/usr/bin/env python3
"""Pinned x509-limbo name-constraint, policy-control and path-length corpus.

All 64 selected source cases execute without feature or result-based skips.
Each source case is freshly compiled. Use small --count slices under QEMU.
"""
import argparse, datetime, hashlib, json, time
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
import crypto_tls_gate as base
from crypto_tls_gate import V, PRE, val, sov
PIN='22b16b6603320a674d2f41c7ffcdd54370b3a28d2f005cf5971513626061befc'

def check(c):
    assert c['validation_kind'] in ('SERVER','CLIENT')
    peer=c['expected_peer_name'];assert peer is None or peer['kind'] in ('DNS','IP')
    assert not c['signature_algorithms'] and not c['key_usage'] and not c['crls']
    assert not c['extended_key_usage'] or c['extended_key_usage']==['clientAuth'] and c['validation_kind']=='CLIENT'
    when=c['validation_time']
    stamp=int(datetime.datetime.fromisoformat(when.replace('Z','+00:00')).timestamp()) if when else int(time.time())
    ders=[x509.load_pem_x509_certificate(p.encode()).public_bytes(Encoding.DER) for p in [c['peer_certificate'],*c['untrusted_intermediates']]]
    roots=[x509.load_pem_x509_certificate(p.encode()).public_bytes(Encoding.DER) for p in c['trusted_certs']]
    assert 1<=len(ders)<=8 and len(roots)<=8
    text='use x509\n'+PRE+'main:\n    tc: tl_context_new()\n    path: _sov_heap_alloc(64)\n'
    for der in roots:text+=val('root',der.hex())+f'    tl_trust_add(tc, root, {len(der)})\n'
    text+='    poke_i64(tc, 232, 0)\n    count: 0\n    leafok: 0\n'
    for i,der in enumerate(ders):
        text+=val('der',der.hex())+f'    registered: tl_cert_register(tc, der, {len(der)})\n'
        if i==0:text+='    leafok: registered\n'
        text+='    if registered is 1\n        poke_i64(path, count * 8, der)\n        count: count + 1\n    poke_i64(tc, 232, 0)\n'
    purpose=2 if c['validation_kind']=='CLIENT' else 1
    call=f'tl_path_check_at(tc, path, count, {stamp}, {purpose})'
    if peer is not None:
        text+='    leaf: peek_i64(path, 0)\n'
        call=f'({call} and tl_cert_host_ok(tc, leaf, "{peer["value"]}"))'
    text+=f'    ok: 0\n    if leafok is 1\n        ok: {call}\n    print ok\n    tl_context_free(tc)\n    _sov_free(path)\n    return 0\n'
    got=sov(text)
    assert got==(b'1\n' if c['expected_result']=='SUCCESS' else b'0\n'),(c['id'],c['expected_result'],got)
    print(c['id'],c['expected_result'],'PASS',flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=0);p.add_argument('--count',type=int,default=2);p.add_argument('--arm64',action='store_true');p.add_argument('--corpus',choices=('default','aki'),default='default');a=p.parse_args();base.ARM=a.arm64
    name, pin = ('x509_limbo.json', PIN) if a.corpus=='default' else ('x509_limbo_aki.json', '834470cc0f862485a54bd55d417f7820114b31215f6b6ae478e83981db2e7a11')
    data=(V/name).read_bytes();assert hashlib.sha256(data).hexdigest()==pin
    cases=json.loads(data)['testcases'][a.start:a.start+a.count];assert cases and a.start>=0 and 1<=a.count<=64
    for case in cases:check(case)
if __name__=='__main__':main()
