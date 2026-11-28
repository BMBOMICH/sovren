#!/usr/bin/env python3
"""Additional cold crypto/TLS acceptance gates; no build/result cache.

Run under the shared WSL flock, 1 GiB virtual-memory limit and 15 s timeout.
"""
import argparse, hashlib, os, socket, subprocess, tempfile, time
from pathlib import Path
import crypto_tls_gate as base
from crypto_tls_gate import ROOT, PRE, val, run, sov
from fixture_source import unsafe_tasks

def certificates(td):
    def ossl(*args):return run(['openssl',*args])
    ossl('req','-x509','-newkey','rsa:2048','-nodes','-sha256','-days','2','-subj','/CN=WT5 closeout root','-keyout',td/'root.key','-out',td/'root.pem','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign')
    ossl('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout',td/'leaf.key','-out',td/'leaf.csr')
    (td/'ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n')
    ossl('x509','-req','-in',td/'leaf.csr','-CA',td/'root.pem','-CAkey',td/'root.key','-CAcreateserial','-days','1','-sha256','-extfile',td/'ext','-out',td/'leaf.pem')
    return ossl('x509','-in',td/'root.pem','-outform','DER')

def live(version):
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-live-') as temp:
        td=Path(temp);root=certificates(td)
        # Keep the port reserved while all fresh client fixtures compile. The
        # server's bounded lifetime should measure live I/O, not compiler time.
        clients=[]
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            runner=['qemu-aarch64'] if base.ARM else []
            cc=ROOT/('compilers/linux/arm64/compiler.arm64' if base.ARM else 'compilers/linux/compiler')
            for index,(host,trusted) in enumerate([('localhost',True),('wrong.example',True),('localhost',False)]):
                text='use tls\n'+PRE+'main:\n'+val('root',root.hex())+'    tc: tl_context_new()\n'
                if trusted:text+=f'    tl_trust_add(tc, root, {len(root)})\n'
                text+=f'    fd: sock_connect(127, 0, 0, 1, {port})\n    out: _sov_heap_alloc(65536)\n'
                api='tl_client_ctx' if version==12 else 'tl13_client_ctx'
                text+=f'    n: {api}(tc, fd, "{host}", "GET / HTTP/1.0\\r\\n\\r\\n", out, 65536)\n'
                text+='    print n\n    if n > 0\n        send(out, n)\n    sock_close(fd)\n    tl_context_free(tc)\n    return 0\n'
                src=td/f'client-{index}.sov';binary=td/f'client-{index}'
                src.write_text(unsafe_tasks(text))
                run([*runner,cc,src,'-o',binary,'--allow-net'])
                clients.append((host,trusted,binary))
        opts=['-tls1_2','-cipher','ECDHE-RSA-AES128-GCM-SHA256','-no_ticket'] if version==12 else ['-tls1_3','-ciphersuites','TLS_AES_128_GCM_SHA256']
        server=subprocess.Popen(['timeout','-k','2s','15s','openssl','s_server','-accept',f'127.0.0.1:{port}','-cert',str(td/'leaf.pem'),'-key',str(td/'leaf.key'),'-www','-groups','X25519','-max_send_frag','512',*opts],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            time.sleep(.1)
            for host,trusted,binary in clients:
                output=run([*runner,binary]);n=int(output.splitlines()[0])
                assert (n>0)==(host=='localhost' and trusted),(version,host,trusted,output[:100])
                if n>0:assert b'HTTP/1.0 200 ok' in output
        finally:
            server.terminate()
            try:logs=server.communicate(timeout=2)[1]
            except subprocess.TimeoutExpired:server.kill();logs=server.communicate()[1]
    print(f'TLS {version/10:.1f}: live OpenSSL, 512-byte record fragmentation, positive GET and negative hostname/trust passed')

def stream():
    # Force a header across records, then two messages coalesced in one record.
    data=bytes.fromhex('020000036162630e000000')
    records=[data[:1],data[1:3],data[3:]]
    text='use tls\n'+PRE+'main:\n    tc: tl_context_new()\n    pair: _sov_heap_alloc(8)\n    sn: 53\n    if arch_arm64() is 1\n        sn: 199\n    if syscall(sn, 1, 1, 0, pair, 0, 0) is not 0\n        return 1\n    rd: peek_i32(pair, 0)\n    wr: peek_i32(pair, 4)\n'
    for part in records:
        wire=b'\x16\x03\x03'+len(part).to_bytes(2,'big')+part
        text+=val('wire',wire.hex())+f'    sock_send_raw(wr, wire, {len(wire)})\n'
    text+='    sock_close(wr)\n'
    for n in [7,4]:text+=f'    print tl_hs_recv(tc, rd)\n    send(peek_i64(tc, 360), {n})\n'
    text+='    print tl_hs_recv(tc, rd)\n    sock_close(rd)\n    tl_context_free(tc)\n    return 0\n'
    assert sov(text,network=True)==b'1\n'+data[:7]+b'1\n'+data[7:]+b'0\n'
    print('TLS clear handshake stream: split header/body, coalesced messages, EOF rejection passed')

def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['tls12live','tls13fragment','stream']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    {'tls12live':lambda:live(12),'tls13fragment':lambda:live(13),'stream':stream}[a.profile]()

if __name__=='__main__':main()
