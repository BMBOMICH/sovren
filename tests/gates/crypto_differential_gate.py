#!/usr/bin/env python3
"""Exercise production portable fallbacks against independent pinned answers."""
import argparse, hashlib, json
import crypto_tls_gate as base
from crypto_tls_gate import ROOT, V, PRE, val, sov
def xportable(start,count):
    cases=json.loads((V/'x25519_test.json').read_text())['testGroups'][0]['tests'][start:start+count]
    assert cases
    text='use crypto/x25519\n'+PRE+'main:\n';expected=b''
    for t in cases:
        text+=val('key',t['private'])+val('point',t['public'])+'    out: _sov_heap_alloc(32)\n    x19_portable(out, key, point)\n    send(out, 32)\n    _sov_free(out)\n'
        expected+=bytes.fromhex(t['shared'])
    assert sov(text+'    return 0\n')==expected,('portable X25519',start)
    print('portable X25519 Wycheproof',start,start+len(cases)-1,'all output bytes match')
def ghash(start=0,count=None):
    cases=[t for g in json.loads((V/'aes_gcm_test.json').read_text())['testGroups'] if g['ivSize']==96 and g['tagSize']==128 for t in g['tests']]
    if count is None:
        stop=len(cases)
    else:
        assert 0 <= start < len(cases) and 1 <= count <= len(cases)-start
        stop=start+count
    for first in range(start,stop,12):
        text='use crypto/gcm\n'+PRE+'main:\n';expected=b''
        for t in cases[first:first+12]:
            text+=val('key',t['key'])+val('nonce',t['iv'])+val('aad',t['aad'])+val('ct',t['ct'])+val('answer',t['tag'])
            text+=f'    cx: gi_begin(key, {len(bytes.fromhex(t["key"]))}, nonce)\n    cn_close(peek_i64(cx, 624))\n    poke_i64(cx, 624, 0)\n'
            text+=f'    tag: gi_tag(cx, aad, {len(bytes.fromhex(t["aad"]))}, ct, {len(bytes.fromhex(t["ct"]))})\n    print ct_eq(tag, answer, 16)\n    _sov_free(tag)\n    gi_drop(cx)\n'
            expected+=b'1\n' if t['result']=='valid' else b'0\n'
        assert sov(text+'    return 0\n')==expected,('portable GHASH',first)
    print('portable table-free GHASH:',stop-start,'Wycheproof positive/negative tags passed',f'[{start}:{stop}]')
def p256(start,count):
    order=int('ffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551',16)
    scalars=[0,1,2,order-1,order,order+1,(1<<256)-1]+[int.from_bytes(hashlib.sha256(bytes([i])).digest(),'little') for i in range(9)]
    chosen=scalars[start:start+count];assert chosen
    for value in chosen:
        text='use crypto/p256\n'+PRE+'main:\n    cx: p2_init()\n    key: _sov_heap_alloc(64)\n    a: _sov_heap_alloc(192)\n    b: _sov_heap_alloc(192)\n'
        for j in range(8):text+=f'    poke_i64(key, {j*8}, {(value>>(j*32))&0xffffffff})\n'
        text+='    p2_pt_mul(cx, a, cx + 320, key)\n    p2_pt_mul_portable(cx, b, cx + 320, key)\n    print p2_ct_eq(a, b, 24)\n    return 0\n'
        assert sov(text)==b'1\n',('native/portable P256',hex(value))
    print('native/portable P256 identical projective limbs: scalar cases',start,start+len(chosen)-1)
def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['xportable','ghash','p256']);p.add_argument('--arm64',action='store_true');p.add_argument('--start',type=int,default=0);p.add_argument('--count',type=int,default=None);a=p.parse_args();base.ARM=a.arm64
    count=16 if a.count is None and a.profile != 'ghash' else a.count
    if a.profile != 'ghash':
        assert a.start>=0 and 1<=count<=518
    for name,digest in base.PINS.items():assert hashlib.sha256((V/name).read_bytes()).hexdigest()==digest
    if a.profile=='ghash':ghash(a.start,count)
    elif a.profile=='xportable':xportable(a.start,count)
    else:p256(a.start,count)
if __name__=='__main__':main()
