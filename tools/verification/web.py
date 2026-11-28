#!/usr/bin/env python3
"""Independent bounded HTTP framing, DNS wire and loopback client gates."""
import argparse,json,socket,struct,subprocess,tempfile,threading,ssl,time,datetime,ipaddress
from pathlib import Path
from common import ROOT,constrain,pins,report,run
SOURCE=r"""use web
use hex
main argc argv:
    unsafe:
        mode: _sov_atoi(peek_i64(argv, 8))
        if mode is 3
            result: web_get(as text peek_i64(argv, 16))
            if result is 0
                return 9
            syscall(1,1,result,_sov_strlen(result),0,0,0)
            return 0
        if mode is 4
            result: web_post(as text peek_i64(argv, 16),"payload")
            if result is 0
                return 9
            syscall(1,1,result,_sov_strlen(result),0,0,0)
            return 0
        if mode is 5
            result: web_dns_lookup_at("example.test","127.0.0.1",_sov_atoi(peek_i64(argv,16)))
            if result is 0
                return 9
            syscall(1,1,result,_sov_strlen(result),0,0,0)
            return 0
        if mode is 9
            fd: web_tcp_connect("127.0.0.1", _sov_atoi(peek_i64(argv,16)))
            if fd < 0
                return 9
            defer sys_close(fd)
            data: _sov_heap_alloc(32)
            defer _sov_free(data)
            until: web_now_ms() + 200
            count: 0
            as long as count < 32
                take: web_io_until(fd, data + count, 32 - count, 0, until)
                if take < 0
                    return 9
                if take is 0
                    return 8
                count: count + take
            return 0
        if mode is 6 or mode is 7 or mode is 8
            tc: tl_context_new()
            root: hex_to_bytes(as text peek_i64(argv, 24))
            if mode is 6 or mode is 8
                tl_trust_add(tc, root, str_len(as text peek_i64(argv, 24)) / 2)
            result: web_get_ctx(tc, as text peek_i64(argv, 16))
            if result is 0
                tl_context_free(tc)
                return 9
            syscall(1,1,result,_sov_strlen(result),0,0,0)
            tl_context_free(tc)
            return 0
        input: _sov_alloc(1048580)
        got: 0
        as long as got < 1048580
            take: syscall(0,0,input + got,1048580 - got,0,0,0)
            if take <= 0
                leave
            got: got + take
        if mode is 2
            result: web_dns_answer(input,got,16962,"example.test")
            if result is 0
                return 9
            syscall(1,1,result,_sov_strlen(result),0,0,0)
            return 0
        out: _sov_alloc(1048580)
        count: web_decode(input,got,out)
        if count < 0
            return 9
        syscall(1,1,out,count,0,0,0)
        return 0
"""
def execute(binary,mode,data=b"",arg=None):
    cmd=["timeout","-k","2s","15s",str(binary),str(mode)]
    if arg is not None:cmd.extend(map(str,arg if isinstance(arg,list) else [arg]))
    p=subprocess.run(cmd,input=data,capture_output=True,timeout=17)
    return p.returncode,p.stdout,p.stderr
def packet(ident=16962,flags=0x8180,q=b"\x07example\x04test\0",answers=None):
    if answers is None:answers=b"\xc0\x0c"+struct.pack("!HHIH",1,1,60,4)+b"\x7f\0\0\x01"
    return struct.pack("!6H",ident,flags,1,1,0,0)+q+b"\0\x01\0\x01"+answers
def check_parser(binary):
    cases=[
      (b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello",b"hello"),
      (b"HTTP/1.0 200 OK\r\n\r\nclose",b"close"),
      (b"HTTP/1.1 204 Empty\r\n\r\n",b""),
      (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nhe\r\n3\r\nllo\r\n0\r\n\r\n",b"hello"),
      (b"HTTP/1.1 200 OK\r\nCoNtEnT-LeNgTh:\t0 \r\n\r\n",b""),
    ]
    bad=[
      b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\nContent-Length: 1\r\n\r\nx",
      b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\nTransfer-Encoding: chunked\r\n\r\nx",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Length: 1\r\n\r\nx",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: gzip, chunked\r\n\r\n0\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nContent-Length: +1\r\n\r\nx",
      b"HTTP/1.1 200 OK\r\nContent-Length: 100000000000000000000000000000000000\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\nextra",
      b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhi",
      b"HTTP/1.1 200 OK\r\n folded: x\r\n\r\n",
      b"HTTP/1.1 200 OK\n\nx",b"HTTP/1.2 200 OK\r\n\r\n",
      b"HTTP/1.1 100 Continue\r\n\r\n",
      b"HTTP/1.1 204 Empty\r\n\r\nx",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n0\r\nx: y\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nf\r\nx\r\n0\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n-1\r\nx\r\n0\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n1;x=y\r\nx\r\n0\r\n\r\n",
      b"HTTP/1.1 200 OK\r\nX: "+b"a"*8192+b"\r\n\r\n",
    ]
    bad += [b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"+x+b"\r\nx\r\n0\r\n\r\n" for x in (b":",b"G",b"/")]
    for body,expected in cases:
        rc,out,err=execute(binary,1,body);assert (rc,out)==(0,expected),(body[:100],rc,out,err)
    for body in bad:
        rc,out,err=execute(binary,1,body);assert rc==9,(body[:100],rc,out,err)
    good=packet()
    dns=[(good,b"127.0.0.1")]
    for offset in range(len(good)):
        dns.append((good[:offset],None))
    # Independent CNAME chain plus an owner-mismatched poisoned A record.
    cname=b"\x05alias\x04test\0"
    records=(b"\xc0\x0c"+struct.pack("!HHIH",5,1,60,len(cname))+cname+
             cname+struct.pack("!HHIH",1,1,60,4)+b"\xc0\x00\x02\x09")
    chain=bytearray(packet(answers=records));struct.pack_into("!H",chain,6,2)
    dns += [(bytes(chain),b"192.0.2.9"),
            (packet(answers=b"\x05other\x04test\0"+struct.pack("!HHIH",1,1,60,4)+b"\x7f\0\0\x01"),None)]
    dns += [(packet(ident=1),None),(packet(flags=0x8380),None),(packet(flags=0x8183),None),
        (packet(q=b"\x07another\x04test\0"),None),
        (packet(answers=b"\xc0\xff"+good[-14:]),None),
        (packet(answers=b"\xc0\x1e"+good[-14:]),None)]
    for body,expected in dns:
        rc,out,err=execute(binary,2,body)
        assert (rc==0 and out==expected) if expected is not None else rc==9,(body.hex(),rc,out,err)
    return {"http_valid":len(cases),"http_invalid":len(bad),"dns_cases":len(dns)}
def serve_http(listener,expected,response,errors):
    try:
        listener.settimeout(3)
        fd,_=listener.accept()
        with fd:
            fd.settimeout(2);request=b""
            while b"\r\n\r\n" not in request:request+=fd.recv(4096)
            if expected.startswith(b"POST "):
                while not request.endswith(b"payload"):request+=fd.recv(4096)
            assert request.startswith(expected),request
            assert b"\r\nConnection: close\r\n" in request,request
            for part in response:fd.sendall(part)
    except BaseException as e:errors.append(repr(e))
    finally:listener.close()
def check_transport(binary):
    rows=[]
    for mode,prefix,response,expected in [
       (3,b"GET /path?q=1 HTTP/1.1\r\n",[b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nh",b"ell",b"o"],b"hello"),
       (3,b"GET /path?q=1 HTTP/1.1\r\n",[b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nhe\r\n3\r\nllo\r\n0\r\n\r\n"],b"hello"),
       (4,b"POST /path?q=1 HTTP/1.1\r\n",[b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"],b"ok")]:
        listener=socket.socket();listener.bind(("127.0.0.1",0));listener.listen(1);port=listener.getsockname()[1]
        errors=[];thread=threading.Thread(target=serve_http,args=(listener,prefix,response,errors),daemon=True);thread.start()
        result=execute(binary,mode,arg=f"http://127.0.0.1:{port}/path?q=1")
        thread.join(3);assert result[:2]==(0,expected) and not errors,(result,errors)
        rows.append({"mode":mode,"expected":expected.decode(),"passed":True})
    listener=socket.socket(type=socket.SOCK_DGRAM);listener.bind(("127.0.0.1",0));listener.settimeout(2)
    port=listener.getsockname()[1];errors=[]
    def dns_server():
        try:
            query,peer=listener.recvfrom(512)
            assert query[12:]==b"\x07example\x04test\0\0\x01\0\x01",query
            ident=struct.unpack_from("!H",query)[0]
            listener.sendto(packet(ident=ident),peer)
        except BaseException as e:errors.append(repr(e))
        finally:listener.close()
    thread=threading.Thread(target=dns_server,daemon=True);thread.start()
    result=execute(binary,5,arg=port);thread.join(3)
    assert result[:2]==(0,b"127.0.0.1") and not errors,(result,errors)
    for url in ["http://user@127.0.0.1/","ftp://127.0.0.1/","http://127.0.0.1:0/","http://127.0.0.1/a\r\nInjected: x","http://[::1]/"]:
        result=execute(binary,3,arg=url);assert result[0]==9,(url,result)
    return {"loopback_http":rows,"connected_udp_dns":True,"invalid_urls":5}
def check_https(binary):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
    now=datetime.datetime.now(datetime.timezone.utc)
    with tempfile.TemporaryDirectory(prefix="sov-web-tls-") as td:
        d=Path(td);key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        rootname=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Sovren HTTP loopback root")])
        leafname=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"127.0.0.1")])
        def cert(name,ca):
            b=x509.CertificateBuilder().subject_name(name).issuer_name(rootname).public_key(key.public_key()).serial_number(1 if ca else 2).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=1))
            b=b.add_extension(x509.BasicConstraints(ca,None),critical=True)
            b=b.add_extension(x509.KeyUsage(True,False,False,False,False,ca,ca,False,False),critical=True)
            if not ca:
                b=b.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False)
                b=b.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
            return b.sign(key,hashes.SHA256())
        root=cert(rootname,True).public_bytes(serialization.Encoding.DER).hex()
        (d/"leaf.pem").write_bytes(cert(leafname,False).public_bytes(serialization.Encoding.PEM))
        (d/"leaf.key").write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.TraditionalOpenSSL,serialization.NoEncryption()))
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=context.maximum_version=ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(d/"leaf.pem",d/"leaf.key")
        rows=[]
        for mode in (6,7,3,8):
            listener=socket.socket();listener.bind(("127.0.0.1",0));listener.listen(1)
            port=listener.getsockname()[1];observed=[];errors=[]
            def server():
                try:
                    listener.settimeout(3);fd,_=listener.accept();fd.settimeout(5)
                    with fd:
                        with context.wrap_socket(fd,server_side=True) as tls:
                            data=tls.recv(20000);observed.append(data)
                            if data:
                                tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\nsecure")
                                try:
                                    if mode!=8:tls.unwrap()
                                except (ssl.SSLError,ConnectionError,TimeoutError):pass
                except (ssl.SSLError,ConnectionError,TimeoutError):pass
                except BaseException as e:errors.append(repr(e))
                finally:listener.close()
            thread=threading.Thread(target=server,daemon=True);thread.start()
            result=execute(binary,mode,arg=[f"https://127.0.0.1:{port}/",root] if mode in (6,7,8) else f"https://127.0.0.1:{port}/")
            thread.join(6)
            assert not thread.is_alive() and not errors,(errors,result)
            if mode==6:
                assert result[:2]==(0,b"secure") and observed and observed[0].startswith(b"GET / HTTP/1.1"),(result,observed)
            else:
                assert result[0]==9 and (mode==8 or not any(observed)),(mode,result,observed)
            rows.append(dict(mode=mode,trusted=mode==6,passed=True))
        return dict(tls13_loopback=rows,plaintext_fallback=False)
def check_deadlines(binary):
    rows=[]
    # A connected UDP query must time out even if the resolver never replies.
    udp=socket.socket(type=socket.SOCK_DGRAM);udp.bind(("127.0.0.1",0))
    started=time.monotonic()
    try:result=execute(binary,5,arg=udp.getsockname()[1])
    finally:udp.close()
    elapsed=time.monotonic()-started
    assert result[0]==9 and 0.7<elapsed<2.5,(result,elapsed)
    rows.append(dict(case="silent-dns",seconds=elapsed,passed=True))
    for mode,drip,bound in [(3,False,6.0),(9,True,0.8)]:
        listener=socket.socket();listener.bind(("127.0.0.1",0));listener.listen(1)
        port=listener.getsockname()[1];stopped=threading.Event();errors=[]
        def server():
            try:
                listener.settimeout(2)
                fd,_=listener.accept()
                with fd:
                    while not stopped.wait(0.04):
                        if drip:fd.sendall(b"x")
            except (BrokenPipeError,ConnectionResetError):pass
            except BaseException as exc:errors.append(repr(exc))
            finally:listener.close()
        thread=threading.Thread(target=server,daemon=True);thread.start()
        started=time.monotonic()
        try:result=execute(binary,mode,arg=port if mode==9 else f"http://127.0.0.1:{port}/")
        finally:stopped.set();thread.join(1)
        elapsed=time.monotonic()-started
        minimum=4.5 if mode==3 else 0.15
        assert result[0]==9 and minimum<elapsed<bound and not errors,(mode,result,elapsed,errors)
        rows.append(dict(case="slow-drip" if drip else "silent-http",seconds=elapsed,passed=True))
    return dict(deadlines=rows,clock="CLOCK_MONOTONIC",nonblocking_io=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--case",choices=["parser","transport","https","deadlines"],required=True);ap.add_argument("--output",type=Path);a=ap.parse_args()
    constrain();before=pins();rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-web-") as td:
        d=Path(td);src=d/"main.sov";binary=d/"main";src.write_text(SOURCE)
        built=run([ROOT/"compilers/linux/compiler",src,"-o",binary,"--unsafe","--allow-net","--allow-fs"])
        if built["rc"]!=0:raise AssertionError(built)
        try:result={"parser":check_parser,"transport":check_transport,"https":check_https,"deadlines":check_deadlines}[a.case](binary);rows.append(dict(id=a.case,passed=True,details=result))
        except Exception as exc:rows.append(dict(id=a.case,passed=False,error=repr(exc)))
    raise SystemExit(report("web-"+a.case,rows,a.output,before))
if __name__=="__main__":main()
