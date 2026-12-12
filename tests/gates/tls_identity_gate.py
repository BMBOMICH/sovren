#!/usr/bin/env python3
"""RFC 9525 IP bytes and RFC 6066 ClientHello DNS-only SNI boundaries."""
import argparse, ipaddress, struct
import crypto_tls_gate as base
from crypto_tls_gate import PRE,sov,val

def addresses():
    valid=['::','::1','1::','2001:db8::abcd:1','1:2:3:4:5:6:7:8',
           '::ffff:192.0.2.1','2001:db8::192.0.2.10','1:2:3:4:5:6:192.0.2.1',
           'ffff:ffff:ffff:ffff:ffff:ffff:255.255.255.255']
    invalid=['',':','1:',':1',':::','1:::2','1::2::3','1:2:3:4:5:6:7','1:2:3:4:5:6:7:8:9',
             '::ffff:192.0.2.01','::ffff:256.1.1.1','1:2:3:4:5:6:7:192.0.2.1',
             '::ffff:192.0.2.1:2','1:2:3:4:5:192.0.2.1','[::1]','fe80::1%eth0','gggg::1',
             '12345::1','::ffff:192.0.2','::ffff:192.0.2.1.2']
    text='use x509\n'+PRE+'main:\n    out: _sov_heap_alloc(16)\n';want=b''
    for value in valid:
        text+=f'    print tl_ip6_parse("{value}", out)\n    send(out, 16)\n'
        want+=b'1\n'+ipaddress.ip_address(value).packed
    for value in invalid:text+=f'    print tl_ip6_parse("{value}", out)\n';want+=b'0\n'
    assert sov(text+'    return 0\n')==want
    print('IP reference parsing:',len(valid),'independent IPv6 answers including embedded IPv4;',len(invalid),'malformed/ambiguous strings rejected')

def hello(version):
    longest='a'*63+'.'+'b'*63+'.'+'c'*63+'.'+'d'*61
    assert len(longest)==253
    text='use tls\n'+PRE+'main:\n';expected=[]
    for host in ['example.test',longest,'127.0.0.1','::1','::ffff:192.0.2.1','bad_name','127.0.0.01','a'*64+'.test','']:
        valid=host not in ['bad_name','127.0.0.01','a'*64+'.test','']
        text+='    tc: tl_context_new()\n    pair: _sov_heap_alloc(8)\n    hs: _sov_heap_alloc(20000)\n    pub: _sov_heap_alloc(32)\n    priv: _sov_heap_alloc(32)\n    random: _sov_heap_alloc(32)\n    mem_zero(random, 32)\n    sn: 53\n    if arch_arm64() is 1\n        sn: 199\n    if syscall(sn, 1, 1, 0, pair, 0, 0) is not 0\n        return 2\n    rd: peek_i32(pair, 0)\n    wr: peek_i32(pair, 4)\n'
        text+=f'    poke_i64(tc, 16, "{host}")\n'
        call='tl_step_ch(tc, wr, random, hs)' if version==12 else f'tl13_step_ch(tc, wr, "{host}", hs, priv, pub)'
        text+=f'    print {call}\n'
        text+='    sock_close(wr)\n    wire: _sov_heap_alloc(600)\n    n: sock_recv_raw(rd, wire, 600)\n    print n\n    if n > 0\n        send(wire, n)\n    sock_close(rd)\n    _sov_free(wire)\n    _sov_free(pair)\n    _sov_free(hs)\n    _sov_free(pub)\n    _sov_free(priv)\n    _sov_free(random)\n    tl_context_free(tc)\n'
        expected.append((host,valid))
    data=sov(text+'    return 0\n',network=True)
    def number():
        nonlocal data
        value,data=data.split(b'\n',1);return int(value)
    for host,valid in expected:
        ok=number();n=number();assert ok==int(valid),(version,host,ok)
        assert (n>0)==valid,(host,n)
        if not valid:continue
        record,data=data[:n],data[n:]
        assert record[:3]==b'\x16\x03\x03' and int.from_bytes(record[3:5],'big')==n-5
        hs=record[5:];assert hs[0]==1 and int.from_bytes(hs[1:4],'big')==len(hs)-4
        body=hs[4:];at=35+body[34];suites=int.from_bytes(body[at:at+2],'big');at+=2+suites;at+=1+body[at]
        total=int.from_bytes(body[at:at+2],'big');at+=2;assert at+total==len(body)
        extensions={}
        while at<len(body):
            kind,size=struct.unpack_from('>HH',body,at);at+=4
            assert kind not in extensions and at+size<=len(body)
            extensions[kind]=body[at:at+size];at+=size
        if host in ['example.test',longest]:
            dns=host.encode();want=struct.pack('>H',len(dns)+3)+b'\0'+struct.pack('>H',len(dns))+dns
            assert extensions[0]==want,(version,host[:12])
        else:assert 0 not in extensions,(version,host,'IP literal SNI')
    assert not data
    print('TLS',version/10,'ClientHello: exact short/253-byte DNS SNI, IPv4/IPv6 SNI omission, invalid references emit no record')
def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['ip','tls12','tls13']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    addresses() if a.profile=='ip' else hello(12 if a.profile=='tls12' else 13)
if __name__=='__main__':main()
