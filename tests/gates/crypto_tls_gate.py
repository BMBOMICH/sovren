#!/usr/bin/env python3
"""Cold crypto regression gate; no cache, bounded fresh compiler/test processes.

Run inside: flock -w 300 /tmp/sovren_wsl.lock bash -lc 'ulimit -v 1048576;
PYTHONDONTWRITEBYTECODE=1 timeout -k 2s 15s python3 tests/gates/crypto_tls_gate.py PROFILE'
Each child also has a 15-second timeout. All artifacts use TemporaryDirectory.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
from fixture_source import unsafe_tasks
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
V=ROOT/'tests/gates/fixtures/crypto'
ARM=False
START=0
COUNT=16
PINS={'ecdsa_secp256r1_sha256_test.json': '96b1007d5fc3ae7338bd7cb242401f03a919adde95be60864619f0a64e2c3575', 'aes_gcm_test.json': '985e5ecc172e181eaf49e89508b9470dcf478002eb7e8559c707eb42dc97dfe7', 'x25519_test.json': '7ff5b090d53b20429232c9f3a20bcceae6b0a3803205fc8473774022116e1d0f', 'ed25519_test.json': '70471c053c711731f2195ef4875b60ea7f5d6793939d99058ac12da810cb8e00', 'chacha20_poly1305_test.json': 'fe61d25f90e1bde4461d00eafe61049e5f29bd999f36b766df9cda90906ad53d', 'dudect.h': '3fb3b2bd7f9e17ae34b7c92518c1311c67342c56facc80da925d85f121b649da'}
def run(argv, data=None):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,argv)],input=data,
                     capture_output=True,cwd=ROOT,timeout=18)
    assert p.returncode==0,(list(map(str,argv)),p.returncode,p.stderr.decode(errors='replace'),p.stdout[:200])
    return p.stdout
def sov(source, network=False, filesystem=False):
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-') as td:
        src=Path(td)/'gate.sov'; out=Path(td)/'gate'
        src.write_text(unsafe_tasks(source))
        cc=ROOT/('compilers/linux/arm64/compiler.arm64' if ARM else 'compilers/linux/compiler')
        runner=['qemu-aarch64'] if ARM else []
        run([*runner,cc,src,'-o',out,*(['--allow-net'] if network else []),*(['--allow-fs'] if filesystem else [])])
        return run([*runner,out])
PRE="""use hex
send p n:
    sn: 1
    if arch_arm64() is 1
        sn: 64
    syscall(sn, 1, p, n, 0, 0, 0)
    return 0
"""
def val(n,h):
    return f'    {n}: hex_to_bytes("{h}")\n'
def aead(which):
    fn='aes_gcm_test.json' if which=='gcm' else 'chacha20_poly1305_test.json'
    groups=json.loads((V/fn).read_text())['testGroups']
    cases=[t for g in groups if g['ivSize']==96 and g['tagSize']==128
           and (which=='gcm' or g['keySize']==256) for t in g['tests']]
    chosen=cases[START:START+COUNT]
    assert chosen, "empty vector slice"
    done=0
    for offset in range(0,len(chosen),16):
        base=START+offset
        text=f'use crypto/{"gcm" if which=="gcm" else "chachapoly"}\n'+PRE+'main:\n'
        expected=bytearray()
        for t in chosen[offset:offset+16]:
            text+=val('key',t['key'])+val('iv',t['iv'])+val('aad',t['aad'])+val('ct',t['ct']+t['tag'])
            n=len(bytes.fromhex(t['ct'])); an=len(bytes.fromhex(t['aad'])); kl=len(bytes.fromhex(t['key']))
            text+=f'    pt: _sov_alloc({max(1,n)})\n    _sov_mem_set(pt, 165, {max(1,n)})\n'
            if which=='gcm':
                text+=f'    have: gm_tag_of_k(key, {kl}, iv, aad, {an}, ct, {n})\n'
                text+=f'    ok: ct_eq(have, ct + {n}, 16)\n'
                # gm_open is AES-128; exercise atomic output with every AES-128 case.
                if kl==16:
                    text+=f'    atom: gm_open(key, iv, aad, {an}, ct, {n}, pt)\n'
                    text+='    print atom\n'
                    expected+=b'1\n' if t['result']=='valid' else b'0\n'
                    expected+=bytes.fromhex(t['msg']) if t['result']=='valid' else bytes([165])*n
                    text+=f'    send(pt, {n})\n'
            else:
                text+=f'    ok: cp_open(key, iv, aad, {an}, ct, {n}, pt)\n'
                text+=f'    send(pt, {n})\n'
                expected+=bytes.fromhex(t['msg']) if t['result']=='valid' else bytes([165])*n
            text+='    print ok\n'
            expected+=b'1\n' if t['result']=='valid' else b'0\n'
            done+=1
        text+='    return 0\n'
        out=sov(text)
        assert out==expected,(which,base,out[:80].hex(),expected[:80].hex())
    print(f'{which}: {done} Wycheproof cases {START}..{START+done-1} / {len(cases)} passed')
def sha():
    text='use crypto/sha256\nuse crypto/hmac\n'+PRE+'main:\n'
    expect=b''
    for n in [0,1,3,55,56,63,64,65,127,128,129,1024]:
        msg=bytes((i*17+3)%256 for i in range(n))
        text+=val('msg',msg.hex())+'    out: _sov_alloc(32)\n'
        text+=f'    sha256_bytes(msg, {n}, out)\n    send(out, 32)\n'
        expect+=hashlib.sha256(msg).digest()
    text+='    return 0\n'
    assert sov(text)==expect
    print('sha256: 12 padding/endian boundary vectors passed')
def x25519():
    # RFC 7748 section 6.1, then Wycheproof valid/acceptable Montgomery inputs.
    a='77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a'
    b='de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f'
    shared='4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742'
    text='use crypto/x25519\n'+PRE+'main:\n'+val('a',a)+val('b',b)
    text+='    out: _sov_alloc(32)\n    x19(out, a, b)\n    send(out, 32)\n    return 0\n'
    out=sov(text)
    assert out.hex()==shared,out.hex()
    print('x25519: RFC 7748 shared-secret vector passed')
def tls13_advanced():
    import hashlib
    import hmac
    import tempfile

    random = bytes.fromhex('cf21ad74e59a6111be1d8c021e65b891c2a211167abb8c5e079e09e2c8a8339c')
    exts = bytes.fromhex('002b00020304002c00080006636f6f6b6965')
    body = bytes.fromhex('0303') + random + b'\0' + bytes.fromhex('130100') + len(exts).to_bytes(2, 'big') + exts
    hrr = b'\x02' + len(body).to_bytes(3, 'big') + body
    malformed = bytearray(hrr)
    malformed[6] ^= 1
    nonce = b'\x07'
    ticket = b'resume'
    lifetime = 600
    age_add = 0x10203040
    new_ticket = (lifetime.to_bytes(4, 'big') + age_add.to_bytes(4, 'big') +
                  bytes([len(nonce)]) + nonce + len(ticket).to_bytes(2, 'big') + ticket + b'\0\0')
    rms = bytes(range(32))
    text = 'use tls\nuse crypto/ed25519\n' + PRE + 'main:\n'
    text += val('hrr', hrr.hex()) + val('bad_hrr', bytes(malformed).hex())
    text += f'    fields: _sov_heap_alloc(4112)\n    print tl13_hrr_parse(hrr, {len(hrr)}, fields)\n'
    text += '    print peek_i64(fields, 0)\n    print peek_i64(fields, 8)\n    send(fields + 16, peek_i64(fields, 8))\n'
    text += f'    print tl13_hrr_parse(bad_hrr, {len(hrr)}, fields)\n'
    text += val('rms', rms.hex()) + val('new_ticket', new_ticket.hex())
    text += '    tc: tl_context_new()\n'
    text += f'    print tl13_ticket_cache(tc, rms, new_ticket, {len(new_ticket)})\n'
    text += '    identity: _sov_heap_alloc(256)\n    psk: _sov_heap_alloc(32)\n'
    text += '    identity_len: tl13_session_export(tc, identity, 256, psk)\n    print identity_len\n'
    text += '    send(identity, identity_len)\n    send(psk, 32)\n'
    bad_ticket = bytearray(new_ticket)
    bad_ticket[0:4] = (604801).to_bytes(4, 'big')
    text += val('bad_ticket', bytes(bad_ticket).hex())
    text += f'    print tl13_ticket_cache(tc, rms, bad_ticket, {len(new_ticket)})\n'
    expected = b'1\n0\n6\ncookie0\n1\n6\nresume'
    label = b'tls13 resumption'
    info = len(rms).to_bytes(2, 'big') + bytes([len(label)]) + label + bytes([len(nonce)]) + nonce
    prk = rms
    prev = b''
    okm = b''
    for i in range(1, 2):
        prev = hmac.digest(prk, prev + info + bytes([i]), 'sha256')
        okm += prev
    expected += okm + b'0\n'
    with tempfile.TemporaryDirectory(prefix='sovren-tls13-auth-') as td:
        td = Path(td)
        run(['openssl', 'genpkey', '-algorithm', 'ED25519', '-out', td/'client.key'])
        run(['openssl', 'req', '-new', '-x509', '-key', td/'client.key', '-out', td/'client.pem',
             '-days', '2', '-subj', '/CN=sovren client'])
        cert = run(['openssl', 'x509', '-in', td/'client.pem', '-outform', 'DER'])
        key = run(['openssl', 'pkey', '-in', td/'client.key', '-outform', 'DER'])
        seed = key[-32:]
        wrong_seed = bytes([seed[0] ^ 1]) + seed[1:]
        text += val('cert', cert.hex()) + val('seed', seed.hex()) + val('wrong_seed', wrong_seed.hex())
        text += f'    print tl_client_auth_set(tc, cert, {len(cert)}, seed)\n'
        text += '    print tl_client_auth_ready(tc)\n'
        text += f'    print tl_client_auth_set(tc, cert, {len(cert)}, wrong_seed)\n'
        text += '    print tl_client_auth_ready(tc)\n'
        text += val('request', '01520008000d000400020807')
        text += '    print tl13_cert_request(tc, request, 12)\n    hs: _sov_heap_alloc(20000)\n'
        text += '    hlen: tl13_client_auth_append(tc, hs, 0)\n    print hlen\n'
        text += '    cert_end: peek_byte(hs, 1) * 65536 + peek_byte(hs, 2) * 256 + peek_byte(hs, 3) + 4\n'
        text += '    print peek_byte(hs, 0)\n    print peek_byte(hs, 4)\n    print peek_byte(hs, 5)\n'
        text += '    cv: cert_end\n    print peek_byte(hs, cv)\n'
        text += '    print peek_byte(hs, cv + 4) * 256 + peek_byte(hs, cv + 5)\n'
        text += '    print peek_byte(hs, cv + 6) * 256 + peek_byte(hs, cv + 7)\n'
        text += '    rawhash: _sov_heap_alloc(64)\n    th: _sov_heap_alloc(32)\n    content: _sov_heap_alloc(130)\n'
        text += '    sha256_bytes(hs, cert_end, rawhash)\n    tl13_pack32(rawhash, th)\n    mem_zero(content, 130)\n'
        text += '    i: 0\n    as long as i < 64\n        poke_byte(content, i, 32)\n        i: i + 1\n'
        text += '    cvlabel: "TLS 1.3, client CertificateVerify"\n    i: 0\n'
        text += '    as long as i < 33\n        poke_byte(content, 64 + i, peek_byte(cvlabel, i))\n        i: i + 1\n'
        text += '    poke_byte(content, 97, 0)\n    mem_copy(content + 98, th, 32)\n'
        text += '    pub: ed_pub(seed)\n    print ed_verify(pub, content, 130, hs + cv + 8)\n'
        text += '    print tl_client_auth_clear(tc)\n'
        text += '    print tl_client_auth_ready(tc)\n    tl_context_free(tc)\n    return 0\n'
        expected += b'1\n1\n0\n1\n1\n'
        expected += f'{len(cert) + 86}\n11\n1\n82\n15\n2055\n64\n1\n1\n0\n'.encode()
        actual = sov(text)
        assert actual == expected, ('TLS 1.3 advanced state', actual[:160], expected[:160])
    print('TLS 1.3: HRR parsing, ticket PSK derivation/cache, and Ed25519 client identity passed')


def main():
    global ARM, START, COUNT
    ap=argparse.ArgumentParser(); ap.add_argument('profile',choices=['aes','gcm','chacha','sha','x25519','ed25519','p256','p256vectors','rsa','handshake','integration','vaultfile','authfile','aeadtiming','tls12','tls','interop','timing','dudect','dudectfull','throughput','assembly','state','advanced']); ap.add_argument('--arm64',action='store_true')
    ap.add_argument('--start',type=int,default=0); ap.add_argument('--count',type=int,default=16)
    a=ap.parse_args(); ARM=a.arm64; START=a.start; COUNT=a.count
    if START < 0 or COUNT < 1 or COUNT > 1024:ap.error("invalid vector slice")
    for name,digest in PINS.items():assert hashlib.sha256((V/name).read_bytes()).hexdigest()==digest,(name,"fixture changed")
    if a.profile=='aes':
        run(['python3',ROOT/'tools/fast/aes_portable.py',*(['--arm64'] if ARM else [])])
        print('AES-128/192/256 portable and hardware KATs passed')
    elif a.profile in ['gcm','chacha']: aead(a.profile)
    elif a.profile=='sha': sha()
    elif a.profile=='x25519': x_vectors()
    elif a.profile=='ed25519': ed_vectors()
    elif a.profile=='p256': p256()
    elif a.profile=='p256vectors': p256vectors()
    elif a.profile=='rsa': rsa_vectors()
    elif a.profile=='tls': tls_bounds()
    elif a.profile=='tls12': tls12_vectors()
    elif a.profile=='handshake': handshake()
    elif a.profile=='integration': integration()
    elif a.profile in ['vaultfile','authfile']: file_integration(a.profile)
    elif a.profile=='aeadtiming': aead_timing()
    elif a.profile=='interop': interop()
    elif a.profile=='timing': timing()
    elif a.profile in ['dudect','dudectfull']: dudect(a.profile=='dudectfull')
    elif a.profile=='throughput': throughput()
    elif a.profile=='assembly': assembly()
    elif a.profile=='state': state()
    elif a.profile=='advanced': tls13_advanced()


def x_vectors():
    x25519()
    cases=json.loads((V/'x25519_test.json').read_text())['testGroups'][0]['tests']
    chosen=cases[START:START+COUNT]
    assert chosen,"empty vector slice"
    text='use crypto/x25519\n'+PRE+'main:\n'; expected=b''
    for t in chosen:
        text+=val('sk',t['private'])+val('pk',t['public'])
        text+='    out: _sov_alloc(32)\n    ok: x19_shared(out, sk, pk)\n    send(out, 32)\n    print ok\n'
        shared=bytes.fromhex(t['shared']);expected+=shared+(b'1\n' if any(shared) else b'0\n')
    assert sov(text+'    return 0\n')==expected,('x25519',START)
    print(f'x25519: Wycheproof {START}..{START+len(chosen)-1} / {len(cases)} passed')
def ed_vectors():
    seed='9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60'
    pub='d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
    sig='e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'
    text='use crypto/ed25519\n'+PRE+'main:\n'+val('seed',seed)
    text+='    pub: ed_pub(seed)\n    send(pub, 32)\n    sig: ed_sign(seed, pub, "", 0)\n    send(sig, 64)\n    print ed_verify(pub, "", 0, sig)\n'
    prefix=bytes.fromhex(pub+sig)+b'1\n'
    groups=json.loads((V/'ed25519_test.json').read_text())['testGroups']
    cases=[(g['publicKey']['pk'],t) for g in groups for t in g['tests']]
    chosen=cases[START:START+COUNT]
    assert chosen,"empty vector slice"
    # Pack every vector and its lengths into data, rather than emitting 150
    # repeated statement groups. The public length-aware API and all oracles
    # remain the same, while the ARM64 compiler emits one bounded loop.
    import struct
    packed=bytearray();table=bytearray()
    for pub,t in chosen:
        offsets=[]
        for value in (pub,t['sig'],t['msg']):
            offsets.append(len(packed));packed.extend(bytes.fromhex(value))
        table.extend(struct.pack('<5Q',*offsets,len(bytes.fromhex(t['msg'])),len(bytes.fromhex(t['sig']))))
    text+=val('vectors',packed.hex())+val('table',table.hex())+'    i: 0\n'
    text+=f'    as long as i < {len(chosen)}\n'
    text+='''        row: table + i * 40
        pk: vectors + peek_i64(row, 0)
        signature: vectors + peek_i64(row, 8)
        message: vectors + peek_i64(row, 16)
        print ed_verify_n(pk, message, peek_i64(row, 24), signature, peek_i64(row, 32))
        i: i + 1
'''
    output=sov(text+'    return 0\n')
    assert output.startswith(prefix),('RFC 8032 sign/public/verify',output[:len(prefix)].hex())
    answers=output[len(prefix):].splitlines()
    assert len(answers)==len(chosen)
    for answer,(_,t) in zip(answers,chosen):
        assert answer in [b'0',b'1']
        if t['result']!='acceptable': assert answer==(b'1' if t['result']=='valid' else b'0'),(t['tcId'],t['comment'],answer)
    print(f'ed25519: RFC 8032 sign/public/verify and Wycheproof {START}..{START+len(chosen)-1} / {len(cases)} passed')
def p256():
    text='use crypto/p256\n'+PRE+'main:\n    cx: p2_init()\n    out: _sov_alloc(192)\n    k: _sov_alloc(64)\n    p2_zero(k, 8)\n    poke_i64(k, 0, 1)\n    p2_pt_mul(cx, out, cx + 320, k)\n    print p2_ct_eq(out, cx + 320, 24)\n'
    # Compare/select, carry, and DER rejection use independent expected values.
    for h in ['','3000','3006020101020101','300702020001020101','3006020180020101','308106020101020101','300602010102010100','3006020100020101']:
        text+=val('der',h)+f'    print p2_sig_parse(der, {len(bytes.fromhex(h))}, out, out + 64)\n'
    assert sov(text+'    return 0\n')==b'1\n0\n0\n1\n0\n0\n0\n0\n0\n'
    print('p256: scalar-one generator and strict DER positive/negative boundaries passed')
def tls_bounds():
    text='use tls\n'+PRE+'main:\n    tc: tl_context_new()\n    other: tl_context_new()\n'
    expected=b''
    for h in ['','30','3080','308100','30820001','3000','3003020101','3003020201','300402020001']:
        text+=val('der',h)+f'    print tl_der_tree(der, {len(bytes.fromhex(h))}, 0)\n'
        expected+=b'1\n' if h in ['3000','3003020101'] else b'0\n'
    # Empty/short/truncated certificate lists, nonempty request context and
    # list lengths beyond the explicit caller slice must reject before parsing.
    for h in ['','000000','00000000','00000005000002','01000000','000000050000023000']:
        text+=val('body',h)+f'    print tl_chain13(tc, body, {len(bytes.fromhex(h))})\n';expected+=b'0\n'
    text+='    key: _sov_alloc(16)\n    iv: _sov_alloc(12)\n    out: _sov_alloc(32)\n    mem_zero(key, 16)\n    mem_zero(iv, 12)\n'
    text+='    print tl13_dec(tc, out, 0, key, iv, 0, out)\n    print tl_rec_dec(tc, out, 23, 23, out, key, iv)\n';expected+=b'0\n0\n'
    text+='    print tl10_client(0, 0, 0, 0, 0, 1)\n    print tl13_sh_parse(tc, out, 0, out)\n';expected+=b'0\n0\n'
    # ServerHello PSK selection is valid only when this connection offered
    # its one cached identity; malformed, unsolicited, and non-final
    # selections must clear any prior selection state.
    text+='    ticket: _sov_heap_alloc(1)\n    saved_psk: _sov_heap_alloc(32)\n'
    text+='    poke_i64(tc, 440, ticket)\n    poke_i64(tc, 448, 1)\n    poke_i64(tc, 456, saved_psk)\n'
    sh_base=bytes.fromhex('002b0002030400330024001d0020')+bytes(range(32))
    psk_ext=bytes.fromhex('002900020000')
    def sh_packet(ext):
        body=(b'\x03\x03'+bytes(32)+b'\x00\x13\x01\x00'+len(ext).to_bytes(2,'big')+ext)
        return b'\x02'+len(body).to_bytes(3,'big')+body
    def check_sh(ext,offered,want,selected):
        nonlocal text,expected
        packet=sh_packet(ext)
        text+=val('sh_packet',packet.hex())
        text+=f'    poke_i64(tc, 592, {offered})\n    print tl13_sh_parse(tc, sh_packet, {len(packet)}, out)\n'
        text+='    print peek_i64(tc, 584)\n'
        expected+=f'{want}\n{selected}\n'.encode()
    check_sh(sh_base,0,1,0)
    check_sh(sh_base+psk_ext,1,1,1)
    check_sh(sh_base+psk_ext,0,0,0)
    check_sh(sh_base+bytes.fromhex('002900020001'),1,0,0)
    check_sh(sh_base+bytes.fromhex('0029000100'),1,0,0)
    check_sh(sh_base+psk_ext+bytes.fromhex('002b00020304'),1,0,0)
    check_sh(sh_base+psk_ext+psk_ext,1,0,0)
    text+='    poke_i64(tc, 440, 0)\n'
    check_sh(sh_base+psk_ext,1,0,0)
    text+='    poke_i64(tc, 440, ticket)\n'
    text+='    tl_context_free(tc)\n    tl_context_free(other)\n    return 0\n'
    out=sov(text);assert out==expected,(out,expected)
    print('TLS: DER, certificate-list, PSK selection, short-record, ServerHello and disabled legacy boundaries passed')
def interop():
    import socket,time
    if ARM: raise SystemExit('live interop uses the native socket-capability lane')
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-interop-') as td:
        td=Path(td)
        def ossl(*args):return run(['openssl',*args])
        ossl('req','-x509','-newkey','rsa:2048','-nodes','-sha256','-days','2','-subj','/CN=WT5 test root','-keyout',td/'root.key','-out',td/'root.pem','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign')
        ossl('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout',td/'leaf.key','-out',td/'leaf.csr')
        (td/'ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,DNS:*.example.test,IP:127.0.0.1,IP:::1\n')
        ossl('x509','-req','-in',td/'leaf.csr','-CA',td/'root.pem','-CAkey',td/'root.key','-CAcreateserial','-days','1','-sha256','-extfile',td/'ext','-out',td/'leaf.pem')
        root=ossl('x509','-in',td/'root.pem','-outform','DER')
        leaf=ossl('x509','-in',td/'leaf.pem','-outform','DER')
        # Validate trust, signature, extensions and hostname without the wire.
        text='use tls\n'+PRE+'main:\n'+val('root',root.hex())+val('leaf',leaf.hex())
        text+='    tc: tl_context_new()\n'
        text+=f'    print tl_trust_add(tc, root, {len(root)})\n    print tl_cert_register(tc, leaf, {len(leaf)})\n'
        text+='    offs: _sov_alloc(8)\n    poke_i64(offs, 0, leaf)\n    print tl_chain_check(tc, offs, 1, "localhost")\n    print tl_chain_check(tc, offs, 1, "wrong.example")\n    return 0\n'
        expected=b'1\n1\n1\n0\n'
        for host,ok in [('127.0.0.1',1),('::1',1),('0:0:0:0:0:0:0:1',1),('a.example.test',1),('a.b.example.test',0),('example.test',0),('127.0.0.01',0),('127.0.0.2',0),('2001::1',0),('local_host',0)]:
            text=text.replace('    return 0\n',f'    print tl_cert_host_ok(tc, leaf, "{host}")\n    return 0\n')
            expected+=f'{ok}\n'.encode()
        out=sov(text);assert out==expected,('PKIX preflight',out,expected)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=subprocess.Popen(['timeout','-k','2s','15s','openssl','s_server','-accept',f'127.0.0.1:{port}','-cert',str(td/'leaf.pem'),'-key',str(td/'leaf.key'),'-www','-tls1_3','-groups','X25519','-ciphersuites','TLS_AES_128_GCM_SHA256','-num_tickets','2'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            time.sleep(.15)
            for host,trusted in [('localhost',True),('wrong.example',True),('localhost',False)]:
                text='use tls\n'+PRE+'main:\n'+val('root',root.hex())+'    tc: tl_context_new()\n'
                if trusted:text+=f'    tl_trust_add(tc, root, {len(root)})\n'
                text+=f'    fd: sock_connect(127, 0, 0, 1, {port})\n    out: _sov_alloc(65536)\n'
                text+=f'    n: tl13_client_ctx(tc, fd, "{host}", "GET / HTTP/1.0\\r\\n\\r\\n", out, 65536)\n'
                text+='    print n\n    if n > 0\n        send(out, n)\n    sock_close(fd)\n    tl_context_free(tc)\n    return 0\n'
                src=td/'client.sov';exe=td/'client';src.write_text(unsafe_tasks(text))
                run([ROOT/'compilers/linux/compiler',src,'-o',exe,'--allow-net'])
                out=run([exe]);size=int(out.splitlines()[0])
                assert (size>0)==(host=='localhost' and trusted),(host,trusted,out[:100])
            # Reuse the same opaque client context so ticket ingestion,
            # PSK/binder construction, ServerHello selection, and resumed
            # application traffic all run against a live OpenSSL endpoint.
            text='use tls\n'+PRE+'main:\n'+val('root',root.hex())+'    tc: tl_context_new()\n'
            text+=f'    print tl_trust_add(tc, root, {len(root)})\n'
            text+='    first: sock_connect(127, 0, 0, 1, '+str(port)+')\n    out1: _sov_alloc(65536)\n'
            text+='    n1: tl13_client_ctx(tc, first, "localhost", "GET / HTTP/1.0\\r\\n\\r\\n", out1, 65536)\n'
            text+='    print peek_i64(tc, 560)\n    identity: _sov_heap_alloc(16384)\n    session_psk: _sov_heap_alloc(32)\n'
            text+='    identity_len: tl13_session_export(tc, identity, 16384, session_psk)\n'
            text+='    sock_close(first)\n    second: sock_connect(127, 0, 0, 1, '+str(port)+')\n    out2: _sov_alloc(65536)\n'
            text+='    n2: tl13_client_ctx(tc, second, "localhost", "GET / HTTP/1.0\\r\\n\\r\\n", out2, 65536)\n'
            text+='    print n1\n    print peek_i64(tc, 560)\n    print identity_len\n    print n2\n    print peek_i64(tc, 584)\n'
            text+='    sock_close(second)\n    tl_context_free(tc)\n    return 0\n'
            src=td/'resume.sov';exe=td/'resume';src.write_text(unsafe_tasks(text))
            run([ROOT/'compilers/linux/compiler',src,'-o',exe,'--allow-net'])
            resumed=run([exe]);numbers=[int(x) for x in resumed.split()]
            # The probe reports trust setup, the first handshake's resumption
            # master secret, first response length, the second handshake's
            # master secret, exported identity length, resumed response length,
            # and the authenticated ServerHello PSK-selection flag. Keep every
            # observation covered so a shortened probe cannot hide a failure.
            assert len(numbers)==7 and numbers[0]==1 and numbers[1]>0 and numbers[2]>0 and numbers[3]>0 and numbers[4]>0 and numbers[5]>0 and numbers[6]==1,('TLS 1.3 PSK resumption',numbers)
        finally:
            server.terminate()
            try:server.communicate(timeout=2)
            except subprocess.TimeoutExpired:server.kill();server.communicate()
    print('PKIX + live OpenSSL TLS 1.3: valid/mismatched/untrusted identities and PSK session resumption passed')
def timing():
    import math,struct
    samples=4000
    text='use crypto/aes\nuse rand\n'+PRE+r'''clock_ns ts:
    sn: 228
    if arch_arm64() is 1
        sn: 113
    syscall(sn, 4, ts, 0, 0, 0, 0)
    return peek_i64(ts, 0) * 1000000000 + peek_i64(ts, 8)
main:
    random: rand_bytes(68000)
    st: _sov_alloc(16)
    ts: _sov_alloc(16)
    times: _sov_alloc(36000)
    i: 0
    as long as i < 4000
        cls: band(peek_byte(random, i * 17), 1)
        j: 0
        as long as j < 16
            poke_byte(st, j, peek_byte(random, i * 17 + 1 + j) * cls)
            j: j + 1
        start: clock_ns(ts)
        ae_sub(st)
        endtime: clock_ns(ts)
        poke_i64(times, i * 9, endtime - start)
        poke_byte(times, i * 9 + 8, cls)
        i: i + 1
    send(times, 36000)
    return 0
'''
    data=sov(text);assert len(data)==samples*9
    groups=[[],[]]
    for i in range(samples):
        elapsed,cls=struct.unpack_from('<QB',data,i*9);groups[cls].append(elapsed)
    # dudect's core statistic: Welch's t for fixed-vs-random classes. This is
    # a bounded smoke experiment, not a proof or upstream dudect certification.
    import statistics
    t=(statistics.mean(groups[0])-statistics.mean(groups[1]))/math.sqrt(sum(statistics.variance(g)/len(g) for g in groups))
    print(f'AES bitslice fixed/random Welch t={t:.3f}, n={list(map(len,groups))}; smoke only')
    assert abs(t)<4.5,('timing leakage/noise detected; investigate rather than waive',t)
def assembly():
    import re,struct
    # Put the unchanged curve task bodies in one module: the pinned compiler's
    # addr_of cannot resolve task names across an imported module boundary.
    modules=['x25519','ed25519','p256']
    source='';names=[]
    for module in modules:
        body=(ROOT/f'library/crypto/{module}.sov').read_text()
        body=re.sub(r'^use (?:x25519|ed25519|p256)\n','',body,flags=re.M)
        source+=body+'\n'
        names += [(m[1],len(m[2].split())) for m in re.finditer(r'^(\w+)((?: \w+)*)\s*:',body,re.M)]
    marker=b'SOVREN_CURVE_ASSEMBLY_ANCHOR_5521'
    source+='AUDIT_ANCHOR: "'+marker.decode()+'"\nmain argc argv:\n    if argc is 0\n'
    for name,arity in names:source+='        '+name+'('+', '.join(['0']*arity)+')\n'
    for name,_ in names:source+=f'    address: addr_of {name}\n    print address - AUDIT_ANCHOR\n'
    source+='    address: addr_of main\n    print address - AUDIT_ANCHOR\n    return 0\n'
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-asm-') as td:
        src=Path(td)/'ct.sov';out=Path(td)/'ct';src.write_text(unsafe_tasks(source))
        runner=['qemu-aarch64'] if ARM else []
        cc=ROOT/('compilers/linux/arm64/compiler.arm64' if ARM else 'compilers/linux/compiler')
        run([*runner,cc,src,'-o',out]);deltas=list(map(int,run([*runner,out]).splitlines()))
        assert len(deltas)==len(names)+1
        blob=out.read_bytes();phoff=struct.unpack_from('<Q',blob,32)[0];size,count=struct.unpack_from('<HH',blob,54)
        chunks=[];anchor=None;mark=blob.index(marker)
        for i in range(count):
            typ,flags,off,addr,_,filesz,_,_=struct.unpack_from('<IIQQQQQQ',blob,phoff+i*size)
            if typ==1 and off<=mark<off+filesz:anchor=addr+mark-off
            if typ==1 and flags&1:chunks.append((off,addr,filesz))
        assert chunks and anchor is not None
        off,addr,length=chunks[0];raw=Path(td)/'text.bin';raw.write_bytes(blob[off:off+length])
        cmd=['aarch64-linux-gnu-objdump','-D','-b','binary','-m','aarch64'] if ARM else ['objdump','-D','-b','binary','-m','i386:x86-64']
        dis=run([*cmd,f'--adjust-vma={addr}',raw]).decode()
        points=sorted((anchor+d,name) for d,(name,_) in zip(deltas,names+[('main',2)]));sections={name:[] for _,name in points}
        for line in dis.splitlines():
            m=re.match(r'\s*([0-9a-f]+):\s+(?:[0-9a-f]{2,8}\s+)+(.+)',line)
            if not m:continue
            pc=int(m[1],16)
            for i,(start,name) in enumerate(points):
                end=points[i+1][0] if i+1<len(points) else addr+length
                if start<=pc<end:sections[name].append(m[2])
        for name in ['x_cswap','ed_psel','p2_ct_sel','p2_ct_seln','x19','ed_pmul','p2_pt_mul']:
            inst=sections[name];assert inst,(name,'missing emitted body')
            jumps=[x for x in inst if re.match(r'(?:j(?!mp)\w+|b\.\w+|cbn?z|tbn?z)\b',x)]
            divides=[x for x in inst if re.match(r'(?:i?div|[su]div)\b',x)]
            print(f'{name}: {len(inst)} emitted instructions, {len(jumps)} conditional branches, {len(divides)} divides')
            if name in ['x_cswap','ed_psel','p2_ct_sel','p2_ct_seln']:
                assert any(re.search(r'\b(?:and|eor|xor)\b',x) for x in inst)
        print(f'{"ARM64" if ARM else "x86-64"}: {len(names)} curve task entry ranges resolved; ELF sha256={hashlib.sha256(blob).hexdigest()}')
        print('Branch inventory and selector checks are bounded audit evidence, not a whole-program constant-time proof.')
def state():
    import re
    files=sorted((ROOT/'library/crypto').glob('*.sov'))+sorted((ROOT/'library/net').glob('tls*.sov'))+[ROOT/'library/net/web.sov',ROOT/'library/rsa.sov']
    for p in files:
        text=p.read_text()
        # No module-level value cells: immutable constants are constructed
        # inside private operation contexts or embedded as string literals.
        assert not re.search(r'^\w+:[^\n]+',text,re.M),(p,'module-level value cell')
        for i,line in enumerate(text.splitlines(),1):
            if not line.lstrip().startswith('#'):assert ';;' not in line and '->' not in line and not line.startswith('use:') and line.strip()!='private',(p,i)
    print('crypto/TLS: no assigned shared globals; removed-sugar source check passed')


def p256vectors():
    groups=json.loads((V/'ecdsa_secp256r1_sha256_test.json').read_text())['testGroups']
    cases=[(g['publicKey']['uncompressed'],t) for g in groups for t in g['tests']]
    chosen=cases[START:START+COUNT]
    assert chosen,"empty vector slice"
    text='use crypto/p256\n'+PRE+'main:\n'
    for pub,t in chosen:
        text+=val('pub',pub)+val('sig',t['sig'])+val('dg',hashlib.sha256(bytes.fromhex(t['msg'])).hexdigest())
        text+='    rl: _sov_heap_alloc(64)\n    sl: _sov_heap_alloc(64)\n    rb: _sov_heap_alloc(32)\n    sb: _sov_heap_alloc(32)\n'
        text+=f'    ok: p2_sig_parse(sig, {len(bytes.fromhex(t["sig"]))}, rl, sl)\n    if ok is 1\n'
        for src,dst in [('rl','rb'),('sl','sb')]:
            text+='        j: 0\n        as long as j < 32\n'
            text+=f'            poke_byte({dst}, j, band(bshr(peek_i64({src}, (7 - j / 4) * 8), (3 - j % 4) * 8), 255))\n            j: j + 1\n'
        text+='        ok: p2_check(pub, rb, sb, dg)\n    print ok\n'
    answers=sov(text+'    return 0\n').splitlines()
    assert len(answers)==len(chosen),(len(answers),len(chosen))
    for answer,(_,t) in zip(answers,chosen):
        if t['result']!='acceptable':assert answer==(b'1' if t['result']=='valid' else b'0'),(t['tcId'],t['comment'],answer)
    print(f'P256: Wycheproof {START}..{START+len(chosen)-1} / {len(cases)} passed')


def dudect(full=False):
    if ARM:raise SystemExit('Upstream dudect uses x86 cycle counters; ARM timing requires native hardware.')
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-dudect-') as td:
        td=Path(td);src=td/'aes.sov';elf=td/'aes';exe=td/'dudect'
        extra=''
        target='ae_sub'
        if full:
            target='audit_aes'
            extra='\naudit_aes state:\n    key: _sov_heap_alloc(240)\n    zero: _sov_heap_alloc(16)\n    mem_zero(zero, 16)\n    ae_expand_k(state, 16, key)\n    ae_enc_block_n(key, 10, zero, state)\n    _sov_wipe(key, 240)\n    _sov_free(key)\n    _sov_free(zero)\n    return 0\n'
        src.write_text(unsafe_tasks((ROOT/'library/crypto/aes.sov').read_text()+extra+'\nDUDECT_ANCHOR: "SOVREN_DUDECT_BASE_ANCHOR_0241"\nmain:\n    state: _sov_heap_alloc(16)\n    mem_zero(state, 16)\n    '+target+'(state)\n    target: addr_of '+target+'\n    print target - DUDECT_ANCHOR\n    return 0\n'))
        run([ROOT/'compilers/linux/compiler',src,'-o',elf])
        import struct
        delta=int(run([elf]).strip());blob=elf.read_bytes();mark=blob.index(b'SOVREN_DUDECT_BASE_ANCHOR_0241')
        phoff=struct.unpack_from('<Q',blob,32)[0];phsize,count=struct.unpack_from('<HH',blob,54)
        anchor=None
        for i in range(count):
            typ,flags,off,va,_,fs,_,_=struct.unpack_from('<IIQQQQQQ',blob,phoff+i*phsize)
            if typ==1 and off<=mark<off+fs:anchor=va+mark-off
        assert anchor is not None
        addr=anchor+delta
        run(['cc','-O2','-fPIE','-pie',ROOT/'tests/gates/dudect_sovren.c','-lm','-o',exe])
        print(run([exe,elf,addr,*(['aes'] if full else [])]).decode(),end='')
        print(f'Upstream dudect: {32000 if full else 160000} emitted AES {"key expansion + portable encryption" if full else "bitslice S-box"} measurements, no leakage evidence in this bounded run')


def throughput():
    if ARM:raise SystemExit('Throughput requires native hardware; QEMU is not a valid performance comparison.')
    # The canonical profile includes seven fresh interleaved processes and
    # complete independent byte oracles, including ciphertext and GCM tag.
    print(run(['python3','-B',ROOT/'tests/gates/crypto_performance_gate.py','gcm']).decode(),end='')


def handshake():
    # Authenticated records containing forbidden handshake sequences. Even a
    # syntactically correct Finished cannot skip server authentication.
    text='use tls\n'+PRE+'main:\n'
    messages=['14000020'+'00'*32,'08000002000014000020'+'00'*32,'0f0000040804000014000020'+'00'*32,'0800000200000b00000400000000']
    # RFC 9846 forbids CertificateRequest in a PSK main handshake. It cannot
    # authorize an otherwise certificate-less Finished. Use a valid Finished
    # MAC so this negative case tests the state transition, not MAC rejection.
    ee=bytes.fromhex('080000020000')
    cert_request=bytes.fromhex('0d00000b000008000d000400020804')
    transcript=ee+cert_request
    label=b'tls13 finished'
    info=(32).to_bytes(2,'big')+bytes([len(label)])+label+b'\x00'
    t=b'';finished_key=b'';counter=1
    while len(finished_key)<32:
        t=hmac.new(bytes(32),t+info+bytes([counter]),hashlib.sha256).digest()
        finished_key+=t;counter+=1
    valid_finished=hmac.new(finished_key[:32],hashlib.sha256(transcript).digest(),hashlib.sha256).digest()
    messages.append((transcript+b'\x14\x00\x00\x20'+valid_finished).hex())
    psk_transcript=ee
    psk_finished=hmac.new(finished_key[:32],hashlib.sha256(psk_transcript).digest(),hashlib.sha256).digest()
    messages.append((psk_transcript+b'\x14\x00\x00\x20'+psk_finished).hex())
    for case_index,message_hex in enumerate(messages):
        text+=val('msg',message_hex)
        n=len(bytes.fromhex(message_hex))
        text+='    tc: tl_context_new()\n    pair: _sov_heap_alloc(8)\n    key: _sov_heap_alloc(16)\n    iv: _sov_heap_alloc(12)\n    sts: _sov_heap_alloc(32)\n    wire: _sov_heap_alloc(512)\n    hs: _sov_heap_alloc(20000)\n    mb: _sov_heap_alloc(528)\n    eb: _sov_heap_alloc(8)\n    mem_zero(sts, 32)\n    tl13_key(tc, sts, key)\n    tl13_iv(tc, sts, iv)\n'
        if case_index>=4:
            # In the old implementation this meant "offered a PSK". The
            # test models that state and catches its use as a substitute for
            # an authenticated server PSK selection.
            text+='    poke_i64(tc, 584, 1)\n'
        text+='    sn: 53\n    if arch_arm64() is 1\n        sn: 199\n    print syscall(sn, 1, 1, 0, pair, 0, 0)\n    rd: peek_i32(pair, 0)\n    wr: peek_i32(pair, 4)\n'
        text+=f'    wl: tl13_enc(wire, msg, {n}, key, iv, 0, 22)\n'
        text+='    sock_send_raw(wr, wire, wl)\n    sock_close(wr)\n    print tl13_flight(tc, rd, hs, 0, sts, mb, eb)\n    sock_close(rd)\n    tl_context_free(tc)\n'
    output=sov(text+'    return 0\n',network=True)
    assert output==b'0\n0\n'*5+b'0\n1\n'
    print('TLS 1.3: certificate-authenticated omissions and PSK CertificateRequest bypass rejected; valid PSK Finished accepted')
def integration():
    import hmac
    text='use crypto/vault\nuse crypto/auth\n'+PRE+'main:\n'
    text+='    key: _sov_heap_alloc(32)\n    mem_zero(key, 32)\n    box: secret_seal("secret message", 14, key)\n    pt: secret_open(box, 14, key)\n    send(pt, 14)\n    poke_byte(box, 30, bxor(peek_byte(box, 30), 1))\n    print secret_open(box, 14, key)\n'
    text+='    print auth_num("100000")\n    print auth_num("999999999")\n    print vault_save("unused", "x", "p", 1)\n    print auth_add_iters("unused", "u", "p", 1)\n'
    text+='    mixed: auth_mix("salt", "password", 1)\n    send(mixed, 64)\n    return 0\n'
    expected=b'secret message0\n100000\n0\n0\n0\n'+hashlib.pbkdf2_hmac('sha256',b'password',b'salt',1,32).hex().encode()
    assert sov(text,filesystem=True)==expected
    print('vault/auth/secret: seal/open, tamper rejection, work-factor rejection and PBKDF2 integration passed')


def file_integration(which):
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-secret-') as td:
        path=str(Path(td)/'secret.db')
        if which=='vaultfile':
            text='use crypto/vault\n'+PRE+f'main:\n    print vault_save("{path}", "secret message", "password", 100000)\n    plain: vault_load("{path}", "password")\n    send(plain, 14)\n    return 0\n'
            expected=b'1\nsecret message'
        else:
            text='use crypto/auth\n'+PRE+f'main:\n    print auth_add("{path}", "user", "password")\n    print auth_check("{path}", "user", "password")\n    return 0\n'
            expected=b'1\n1\n'
        out=sov(text,filesystem=True);assert out==expected,(which,out)
        assert (Path(path).stat().st_mode&0o077)==0
    print(f'{which}: positive persisted-secret roundtrip, work factor 100000 and private file mode passed')
def aead_timing():
    import math,statistics,struct
    for module,seal,opening in [('gcm','gm_enc','gm_open'),('chachapoly','cp_seal','cp_open')]:
        text=f'use crypto/{module}\nuse rand\n'+PRE+"""clock_ns ts:
    sn: 228
    if arch_arm64() is 1
        sn: 113
    syscall(sn, 4, ts, 0, 0, 0, 0)
    return peek_i64(ts, 0) * 1000000000 + peek_i64(ts, 8)
main:
    key: _sov_heap_alloc(32)
    iv: _sov_heap_alloc(12)
    data: _sov_heap_alloc(32)
    ct: _sov_heap_alloc(48)
    out: _sov_heap_alloc(32)
    ts: _sov_heap_alloc(16)
    times: _sov_heap_alloc(18000)
    random: rand_bytes(2000)
    mem_zero(key, 32)
    mem_zero(iv, 12)
    mem_zero(data, 32)
"""
        text+=f'    tag: {seal}(key, iv, data, 0, data, 32, ct)\n    mem_copy(ct + 32, tag, 16)\n'
        text+='    i: 0\n    as long as i < 2000\n        cls: band(peek_byte(random, i), 1)\n        off: 32 + cls * 15\n        poke_byte(ct, off, bxor(peek_byte(ct, off), 1))\n        start: clock_ns(ts)\n'
        text+=f'        ok: {opening}(key, iv, data, 0, ct, 32, out)\n'
        text+='        endtime: clock_ns(ts)\n        if ok is not 0\n            return 1\n        poke_i64(times, i * 9, endtime - start)\n        poke_byte(times, i * 9 + 8, cls)\n        poke_byte(ct, off, bxor(peek_byte(ct, off), 1))\n        i: i + 1\n    send(times, 18000)\n    return 0\n'
        blob=sov(text);assert len(blob)==18000
        groups=[[],[]]
        for i in range(2000):
            elapsed,cls=struct.unpack_from('<QB',blob,i*9);groups[cls].append(elapsed)
        t=(statistics.mean(groups[0])-statistics.mean(groups[1]))/math.sqrt(sum(statistics.variance(g)/len(g) for g in groups))
        print(f'{module}: first/last bad tag byte Welch t={t:.3f}; 2000 samples, bounded smoke only')
        assert abs(t)<4.5,(module,t)


def rsa_vectors():
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-rsa-') as td:
        td=Path(td);key=td/'key.pem';msg=td/'message';msg.write_bytes(b'Sovren RSA boundary vector')
        run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',key])
        mod=bytes.fromhex(run(['openssl','rsa','-in',key,'-noout','-modulus']).decode().strip().split('=')[1])
        sigs=[]
        for mode in ['pkcs1','pss']:
            sig=td/(mode+'.sig');opts=[] if mode=='pkcs1' else ['-sigopt','rsa_padding_mode:pss','-sigopt','rsa_pss_saltlen:32']
            run(['openssl','dgst','-sha256','-sign',key,*opts,'-out',sig,msg]);sigs.append((mode,sig.read_bytes()))
        text='use rsa\n'+PRE+'main:\n'+val('mod',mod.hex())+val('exp','010001')+val('dg',hashlib.sha256(msg.read_bytes()).hexdigest())
        expected=b''
        for mode,sig in sigs:
            for value,length,ok in [(sig,256,1),(sig[:-1]+bytes([sig[-1]^1]),256,0),(mod,256,0),(sig,255,0)]:
                text+=val('sig',value.hex())+f'    print rsa_{mode}_sha256(mod, 256, exp, 3, sig, {length}, dg)\n';expected+=f'{ok}\n'.encode()
        assert sov(text+'    return 0\n')==expected
    print('RSA: OpenSSL PKCS1/PSS SHA256 positives, corrupt signature, representative >= modulus and wrong lengths rejected')


def tls12_vectors():
    import hmac
    def prf(secret,label,seed,n):
        data=label+seed;a=data;out=b''
        while len(out)<n:
            a=hmac.digest(secret,a,'sha256');out+=hmac.digest(secret,a+data,'sha256')
        return out[:n]
    premaster=bytes(range(32));randoms=bytes(range(64));master=prf(premaster,b'master secret',randoms,48)
    keys=prf(master,b'key expansion',randoms[32:]+randoms[:32],40)
    text='use tls\n'+PRE+'main:\n'+val('pm',premaster.hex())+val('randoms',randoms.hex())
    for name,n in [('ms',48),('sk',16),('civ',4),('rk',16),('riv',4)]:text+=f'    {name}: _sov_heap_alloc({n})\n'
    text+='    tl_step_keys(randoms, pm, ms, sk, civ, rk, riv)\n    send(ms, 48)\n    send(sk, 16)\n    send(rk, 16)\n    send(civ, 4)\n    send(riv, 4)\n'
    text+='    tc: tl_context_new()\n    poke_i64(tc, 16, "example.test")\n    pair: _sov_heap_alloc(8)\n    hs: _sov_heap_alloc(20000)\n    sn: 53\n    if arch_arm64() is 1\n        sn: 199\n    if syscall(sn, 1, 1, 0, pair, 0, 0) is not 0\n        return 1\n    rd: peek_i32(pair, 0)\n    wr: peek_i32(pair, 4)\n    print tl_step_ch(tc, wr, randoms, hs)\n    record: _sov_heap_alloc(600)\n    n: sock_recv_raw(rd, record, 600)\n    send(record, n)\n    sock_close(rd)\n    sock_close(wr)\n    tl_context_free(tc)\n    return 0\n'
    out=sov(text,network=True);assert out[:88]==master+keys
    assert out[88:90]==b'1\n';record=out[90:]
    assert record[:3]==bytes.fromhex('160303')
    assert int.from_bytes(record[3:5],'big')==len(record)-5
    hs=record[5:];assert hs[0]==1 and int.from_bytes(hs[1:4],'big')==len(hs)-4
    hello=hs[4:];at=37+int.from_bytes(hello[35:37],'big');at+=1+hello[at]
    extlen=int.from_bytes(hello[at:at+2],'big');at+=2;assert at+extlen==len(hello)
    sni=None
    while at<len(hello):
        typ=int.from_bytes(hello[at:at+2],'big');n=int.from_bytes(hello[at+2:at+4],'big');at+=4
        assert n<=len(hello)-at
        if typ==0:sni=hello[at:at+n]
        at+=n
    host=b'example.test';assert sni==(len(host)+3).to_bytes(2,'big')+b'\0'+len(host).to_bytes(2,'big')+host
    print('TLS 1.2: 32-byte X25519 PRF/key-block differential and bounded SNI wire encoding passed')
if __name__=='__main__': main()
