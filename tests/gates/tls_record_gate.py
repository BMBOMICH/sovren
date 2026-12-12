#!/usr/bin/env python3
"""Fresh socketpair TLS record differential, closure, update and resource gates."""
import argparse, hashlib, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import crypto_tls_gate as base
from crypto_tls_gate import PRE, val, sov

CHECKS=[]

def flush_checks():
    # Each case owns a new TLS context and socket pair. Compile the independent
    # case tasks together so ARM64/QEMU compilation fits the bounded gate.
    if not CHECKS:return
    source='use tls\n'+PRE
    for i,(text,want,label) in enumerate(CHECKS):
        source+=f'record_case_{i}:\n'+text.partition('main:\n')[2]
    source+='main:\n'+''.join(f'    record_case_{i}()\n' for i in range(len(CHECKS)))+'    return 0\n'
    output=sov(source,network=True)
    cursor=0
    for text,want,label in CHECKS:
        actual=output[cursor:cursor+len(want)]
        assert actual==want,(label,actual[:100],want[:100])
        cursor+=len(want)
    assert cursor==len(output),('unexpected trailing bytes',output[cursor:])

def expand(secret,label,n):
    label=b'tls13 '+label
    info=n.to_bytes(2,'big')+bytes([len(label)])+label+b'\0'
    return hmac.new(secret,info+b'\1',hashlib.sha256).digest()[:n]
def wire13(secret,seq,kind,msg):
    key=expand(secret,b'key',16);iv=bytearray(expand(secret,b'iv',12))
    for i,b in enumerate(seq.to_bytes(8,'big')):iv[4+i]^=b
    pt=msg+bytes([kind]);header=b'\x17\x03\x03'+(len(pt)+16).to_bytes(2,'big')
    return header+AESGCM(key).encrypt(bytes(iv),pt,header)
def wire12(seq,kind,msg):
    explicit=seq.to_bytes(8,'big');aad=explicit+bytes([kind])+b'\x03\x03'+len(msg).to_bytes(2,'big')
    ct=AESGCM(bytes(16)).encrypt(b'\x01\x02\x03\x04'+explicit,msg,aad)
    return bytes([kind])+b'\x03\x03'+(len(ct)+8).to_bytes(2,'big')+explicit+ct
def check(records,expected,version=13,cap=100,response=None):
    text='use tls\n'+PRE+'''main:
    tc: tl_context_new()
    pair: _sov_heap_alloc(8)
    sn: 53
    if arch_arm64() is 1
        sn: 199
    if syscall(sn, 1, 1, 0, pair, 0, 0) is not 0
        return 1
    rd: peek_i32(pair, 0)
    wr: peek_i32(pair, 4)
    web_socket_limits(rd, 100)
    web_socket_limits(wr, 100)
    traffic: _sov_heap_alloc(32)
    mem_zero(traffic, 32)
    capsecret: _sov_heap_alloc(32)
    mem_zero(capsecret, 32)
    key: _sov_heap_alloc(16)
    mem_zero(key, 16)
    out: _sov_heap_alloc(200)
    poke_i64(tc, 392, 3)
'''+val('iv','01020304')
    data=b''.join(records)
    text+=val('wire',data.hex())+f'    print tl_send_all(tc, wr, wire, {len(data)})\n'
    text+='    sn: 48\n    if arch_arm64() is 1\n        sn: 210\n    syscall(sn, wr, 1, 0, 0, 0, 0)\n'
    if version==13:text+=f'    print tl13_step_read_ctx(tc, rd, traffic, capsecret, out, {cap})\n'
    else:text+=f'    print tl_step_read(tc, rd, key, iv, out, {cap})\n'
    text+='    print peek_i64(tc, 264)\n'
    if expected:
        text+=f'    send(out, {len(expected)})\n'
    if response is not None:
        text+=f'    print sock_recv_raw(wr, out, {len(response)})\n    send(out, {len(response)})\n'
    text+='    sock_close(rd)\n    sock_close(wr)\n    tl_context_free(tc)\n    return 0\n'
    good=expected is not None
    want=b'1\n'+(b'1\n' if good else b'0\n')+str(len(expected) if good else 0).encode()+b'\n'+(expected or b'')
    if response is not None:want+=str(len(response)).encode()+b'\n'+response
    CHECKS.append((text,want,(version,len(data),cap)))
def records(version):
    secret=bytes(32)
    wire=(lambda seq,kind,msg:wire13(secret,seq,kind,msg)) if version==13 else wire12
    app=wire(0,23,b'hello');close=wire(1,21,b'\x01\0')
    check([app,close],b'hello',version)
    check([app],None,version)
    check([app,close[:-1]],None,version)
    check([app,close[:-1]+bytes([close[-1]^1])],None,version)
    check([app[:-1]+bytes([app[-1]^1]),close],None,version)
    check([wire(0,21,b'\x02\x28')],None,version)
    check([app,close],None,version,cap=4)
    check([b'\x14\x03\x03\x00\x01\x01'],None,version)
    print(f'TLS {version/10}: authenticated close, raw/truncated EOF, tag/alert/type rejection and output cap passed')
def updates():
    secret=bytes(32);nextsecret=expand(secret,b'traffic upd',32)
    for requested in [0,1]:
        message=b'\x18\0\0\1'+bytes([requested])
        response=wire13(secret,3,22,b'\x18\0\0\1\0') if requested else None
        check([wire13(secret,0,22,message),wire13(nextsecret,0,23,b'updated'),wire13(nextsecret,1,21,b'\1\0')],b'updated',response=response)
    check([wire13(secret,0,22,b'\x18\0\0\1\2')],None)
    check([wire13(secret,0,22,b'\x18\0\0\2\0\0')],None)
    check([wire13(secret,0,22,b'\x18\0\0\1\0'),wire13(secret,1,23,b'stale')],None)
    ticket=bytes.fromhex('0400000e0000000100000000000001610000')
    assert len(ticket)==18
    chunks=[ticket[:1],ticket[1:3],ticket[3:]]
    check([*[wire13(secret,i,22,c) for i,c in enumerate(chunks)],wire13(secret,3,23,b'ticket'),wire13(secret,4,21,b'\1\0')],b'ticket')
    check([wire13(secret,0,22,ticket[:2]),wire13(secret,1,23,b'interleave')],None)
    check([wire13(secret,0,22,b'\x04\xff\xff\xff')],None)
    print('TLS 1.3: KeyUpdate read/write secrets and sequence reset, stale keys, malformed updates, fragmented ticket and interleaving rejection passed')
def web():
    text='use web\nuse tls\nmain:\n    unsafe:\n        print web_socket_limits(0 - 1, 1)\n        print web_socket_limits(0, 0)\n        print web_socket_limits(0, 30001)\n        print tl13_ticket(0, 0)\n    return 0\n'
    assert sov(text)==b'0\n'*4
    print('web socket limits: invalid descriptors and out-of-range timeouts rejected')
def limits():
    text='use tls\n'+PRE+"""ticks:
    stamp: _sov_heap_alloc(16)
    sn: 228
    if arch_arm64() is 1
        sn: 113
    syscall(sn, 1, stamp, 0, 0, 0, 0)
    result: peek_i64(stamp, 0) * 1000000000 + peek_i64(stamp, 8)
    _sov_free(stamp)
    return result
main:
    tc: tl_context_new()
    now: tl_deadline_clock()
    print now >= 0
    poke_i64(tc, 320, now + 15)
    print tl_deadline_ok(tc)
    print pk_deadline(tc)
    poke_i64(tc, 320, now - 1)
    print tl_deadline_ok(tc)
    print pk_deadline(tc)
    poke_i64(tc, 320, 0)
    pair: _sov_heap_alloc(8)
    sn: 53
    if arch_arm64() is 1
        sn: 199
    if syscall(sn, 1, 1, 0, pair, 0, 0) is not 0
        return 1
    rd: peek_i32(pair, 0)
    wr: peek_i32(pair, 4)
    print web_socket_limits(rd, 100)
    print web_socket_limits(wr, 100)
    start: ticks()
    print tl_recv(tc, rd)
    print ticks() - start
    big: _sov_heap_alloc(32768)
    poke_i32(big, 0, 4096)
    sn: 54
    if arch_arm64() is 1
        sn: 208
    if syscall(sn, wr, 1, 7, big, 4, 0) is not 0
        return 2
    start: ticks()
    print tl_send_all(tc, wr, big, 16384)
    print ticks() - start
    poke_i64(tc, 320, tl_deadline_clock() - 1)
    start: ticks()
    print tl_recv(tc, rd)
    print ticks() - start
    print tl_hs_add(tc, big, 19997, 1, big, 0)
    print tl_hs_add(tc, big, 0, 1, big, 19997)
    print tl13_step_read(tc, rd, big, big, 16777217)
    print tl_step_read(tc, rd, big, big, big, 16777217)
    sock_close(rd)
    sock_close(wr)
    tl_context_free(tc)
    _sov_free(big)
    _sov_free(pair)
    return 0
"""
    out=list(map(int,sov(text,network=True).splitlines()))
    assert out[:5]==[1,1,1,0,0],out
    out=out[5:]
    assert out[:3]==[1,1,-1] and out[4]==0 and out[6]==-1 and out[8:]==[0]*4,out
    assert 50000000<=out[3]<2000000000 and 50000000<=out[5]<2000000000 and out[7]<50000000,out
    print('web/TLS: measured receive/send timeout, immediate expired deadline, transcript and response caps passed',out[3],out[5])

def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['tls12','tls13','updates','web','limits']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    {'tls12':lambda:records(12),'tls13':lambda:records(13),'updates':updates,'web':web,'limits':limits}[a.profile]()
    flush_checks()
if __name__=='__main__':main()
