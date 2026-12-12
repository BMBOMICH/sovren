#!/usr/bin/env python3
"""Fresh local HTTP and independently served TLS handshakes and byte throughput.

No remote network, user roots, verification bypass or response-size substitution.
The local CA/leaf/key exist only in private temporary scratch.
"""
import argparse,hashlib,json,os,resource,socket,ssl,statistics,struct,subprocess,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
IO='''readn p n:
    unsafe:
        i: 0
        as long as i < n
            r: syscall(0,0,p + i,n - i,0,0,0)
            if r <= 0
                return 0
            i: i + r
        return 1
transport_write p n:
    unsafe:
        i: 0
        as long as i < n
            r: syscall(1,1,p + i,n - i,0,0,0)
            if r <= 0
                return 0
            i: i + r
        return 1
now p:
    unsafe:
        syscall(228,1,p,0,0,0,0)
        return peek_i64(p,0) * 1000000000 + peek_i64(p,8)
recv_wait_all fd buf n:
    unsafe:
        if cap_enforce(CAP_NET) is 0
            return 0 - 1
        return syscall(45,fd,buf,n,256,0,0)
'''
SOV='use tls\n'+IO+r'''main:
    unsafe:
        h: _sov_alloc(32)
        readn(h,32)
        port: peek_i64(h,0)
        mode: peek_i64(h,8)
        cap: peek_i64(h,16)
        cn: peek_i64(h,24)
        if port < 1 or port > 65535 or cap < 1 or cap > 2097152 or cn < 0 or cn > 16384
            return 2
        cert: _sov_alloc(cn + 1)
        readn(cert,cn)
        tc: 0
        if mode > 0
            tc: tl_context_new()
            if tl_trust_add(tc,cert,cn) is not 1
                return 3
        out: _sov_alloc(cap + 1)
        ts: _sov_alloc(16)
        addr: sock_addr4(127,0,0,1,port)
        start: now(ts)
        fd: sys_socket(2,1,0)
        if fd < 0
            _sov_free(addr)
            return 4
        if sys_connect(fd,addr,16) < 0
            sys_close(fd)
            _sov_free(addr)
            return 4
        req: "GET /audit HTTP/1.0\r\nHost: localhost\r\n\r\n"
        n: 0
        if mode is 0
            sent: 0
            as long as sent < 40
                r: sys_send(fd,req + sent,40 - sent)
                if r <= 0
                    return 5
                sent: sent + r
            as long as n < cap
                r: recv_wait_all(fd,out + n,cap - n)
                if r <= 0
                    leave
                n: n + r
        if mode is 1
            n: tl_client_ctx(tc,fd,"localhost",req,out,cap)
        if mode is 2
            n: tl13_client_ctx(tc,fd,"localhost",req,out,cap)
        sys_close(fd)
        if mode > 0
            tl_context_free(tc)
        elapsed: now(ts) - start
        _sov_free(addr)
        poke_i64(h,0,elapsed)
        poke_i64(h,8,n)
        transport_write(h,16)
        if n > 0 and n <= cap
            transport_write(out,n)
        if n <= 0
            return 6
'''
C=r'''/* Opaque public libssl ABI: the runtime is installed without dev headers. */
typedef struct ssl_ctx_st SSL_CTX;
typedef struct ssl_st SSL;
typedef struct ssl_method_st SSL_METHOD;
extern const SSL_METHOD *TLS_client_method(void);
extern SSL_CTX *SSL_CTX_new(const SSL_METHOD *);
extern void SSL_CTX_free(SSL_CTX *);
extern int SSL_CTX_load_verify_locations(SSL_CTX *,const char *,const char *);
extern void SSL_CTX_set_verify(SSL_CTX *,int,void *);
extern long SSL_CTX_ctrl(SSL_CTX *,int,long,void *);
extern SSL *SSL_new(SSL_CTX *);
extern void SSL_free(SSL *);
extern int SSL_set_fd(SSL *,int);
extern long SSL_ctrl(SSL *,int,long,void *);
extern int SSL_set1_host(SSL *,const char *);
extern int SSL_connect(SSL *);
extern int SSL_write(SSL *,const void *,int);
extern int SSL_read(SSL *,void *,int);
extern void ERR_print_errors_fp(void *);
extern long SSL_get_verify_result(const SSL *);
extern const char *X509_verify_cert_error_string(long);
#define SSL_VERIFY_PEER 1
#define TLS1_2_VERSION 0x0303
#define TLS1_3_VERSION 0x0304
#define SSL_CTX_set_min_proto_version(c,v) SSL_CTX_ctrl(c,123,v,0)
#define SSL_CTX_set_max_proto_version(c,v) SSL_CTX_ctrl(c,124,v,0)
#define SSL_set_tlsext_host_name(s,n) SSL_ctrl(s,55,0,(void *)(n))
#include <arpa/inet.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
static void rd(void*v,int n){char*p=v;while(n){int k=read(0,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static void wr(const void*v,int n){const char*p=v;while(n){int k=write(1,p,n);if(k<=0)exit(2);p+=k;n-=k;}}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
int main(int argc,char**argv){if(argc!=2)return 2;int64_t h[4];rd(h,32);int port=h[0],mode=h[1],cap=h[2],cn=h[3];if(port<1||port>65535||cap<1||cap>2097152||cn<0||cn>16384)return 2;char*cert=malloc(cn+1),*out=malloc(cap+1);rd(cert,cn);SSL_CTX*ctx=0;SSL*s=0;struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(port),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};uint64_t start=now();if(mode){ctx=SSL_CTX_new(TLS_client_method());if(!ctx||!SSL_CTX_load_verify_locations(ctx,argv[1],0))return 3;SSL_CTX_set_verify(ctx,SSL_VERIFY_PEER,0);int v=mode==1?TLS1_2_VERSION:TLS1_3_VERSION;if(!SSL_CTX_set_min_proto_version(ctx,v)||!SSL_CTX_set_max_proto_version(ctx,v))return 3;}int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0||connect(fd,(void*)&a,sizeof a))return 4;if(mode){s=SSL_new(ctx);if(!s||!SSL_set_fd(s,fd)||!SSL_set_tlsext_host_name(s,"localhost")||!SSL_set1_host(s,"localhost")||SSL_connect(s)!=1){ERR_print_errors_fp(stderr);fprintf(stderr,"verify: %s\n",X509_verify_cert_error_string(SSL_get_verify_result(s)));return 5;}}const char req[]="GET /audit HTTP/1.0\r\nHost: localhost\r\n\r\n";int sent=0,r,n=0;while(sent<sizeof(req)-1){r=mode?SSL_write(s,req+sent,sizeof(req)-1-sent):send(fd,req+sent,sizeof(req)-1-sent,0);if(r<=0)return 6;sent+=r;}while(n<cap){r=mode?SSL_read(s,out+n,cap-n):recv(fd,out+n,cap-n,MSG_WAITALL);if(r<=0)break;n+=r;}close(fd);if(s)SSL_free(s);if(ctx)SSL_CTX_free(ctx);h[0]=now()-start;h[1]=n;wr(h,16);wr(out,n);return n?0:7;}
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,data=None):
    start=time.perf_counter_ns()
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,input=data,capture_output=True,timeout=18)
    return p,time.perf_counter_ns()-start
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=3);ap.add_argument('--verify-only',action='store_true');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;rows=[]
    cpus=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpus[0]})
    with tempfile.TemporaryDirectory(prefix='sov-transport-') as td:
        t=Path(td)
        def command(args):
            p,_=run(args);assert p.returncode==0,(args,p.returncode,p.stderr);return p
        command(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',t/'ca.key','-out',t/'ca.pem','-days','2','-subj','/CN=Agent2 ephemeral CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'])
        command(['openssl','req','-newkey','rsa:2048','-nodes','-keyout',t/'leaf.key','-out',t/'leaf.csr','-subj','/CN=localhost'])
        (t/'ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost\n')
        command(['openssl','x509','-req','-in',t/'leaf.csr','-CA',t/'ca.pem','-CAkey',t/'ca.key','-CAcreateserial','-out',t/'leaf.pem','-days','2','-sha256','-extfile',t/'ext'])
        command(['openssl','verify','-CAfile',t/'ca.pem','-verify_hostname','localhost',t/'leaf.pem'])
        command(['openssl','x509','-in',t/'ca.pem','-outform','DER','-out',t/'ca.der'])
        der=(t/'ca.der').read_bytes();images={}
        for lane,source in [('sov',SOV),('gcc',C)]:
            src=t/(lane+('.sov' if lane=='sov' else '.c'));src.write_text(source);out=t/lane
            command([cc,src,'-o',out,'--allow-net'] if lane=='sov' else ['gcc','-O3','-march=native',src,'-Wl,-l:libssl.so.3','-Wl,-l:libcrypto.so.3','-o',out]);images[lane]=out
        for mode,name in [(0,'http-loopback'),(1,'tls12-loopback'),(2,'tls13-loopback')]:
            ctx=None
            if mode:
                ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(t/'leaf.pem',t/'leaf.key')
                v=ssl.TLSVersion.TLSv1_2 if mode==1 else ssl.TLSVersion.TLSv1_3
                ctx.minimum_version=ctx.maximum_version=v;ctx.set_ciphers('ECDHE-RSA-AES128-GCM-SHA256')
            for size in ([64] if a.verify_only else [64,1048576]):
                body=(bytes(range(256))*((size+255)//256))[:size];expected=f'HTTP/1.0 200 OK\r\nContent-Length: {size}\r\n\r\n'.encode()+body
                samples={'sov':[],'gcc':[]};attempts=[]
                for repeat in range(1 if a.verify_only else a.repeat):
                    for lane in list(samples)[::1 if repeat%2==0 else -1]:
                        server=socket.socket();server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);server.bind(('127.0.0.1',0));server.listen(1);server.settimeout(3);port=server.getsockname()[1];detail={}
                        def serve():
                            try:
                                if len(cpus)>1:os.sched_setaffinity(0,{cpus[-1]})
                                conn,_=server.accept();conn.settimeout(3)
                                with conn:
                                    if ctx:conn=ctx.wrap_socket(conn,server_side=True)
                                    with conn:
                                        request=b''
                                        while b'\r\n\r\n' not in request:
                                            b=conn.recv(4096)
                                            if not b:break
                                            request+=b
                                        detail['request_sha256']=sha(request)
                                        assert request==b'GET /audit HTTP/1.0\r\nHost: localhost\r\n\r\n',request
                                        if ctx:detail['tls_version']=conn.version();detail['cipher']=conn.cipher()
                                        conn.sendall(expected)
                                        if ctx:
                                            # Authenticated TLS close_notify is part of the response.
                                            # unwrap sends it before waiting for the client's reply.
                                            try:
                                                conn = conn.unwrap()
                                            except (ssl.SSLEOFError, ConnectionResetError):
                                                pass
                            except Exception as e:detail['server_error']=str(e)
                            finally:server.close()
                        thread=threading.Thread(target=serve);thread.start()
                        p,wall=run([images[lane],t/'ca.pem'] if lane=='gcc' else [images[lane]],struct.pack('<qqqq',port,mode,len(expected)+1,len(der))+der)
                        thread.join(4);assert not thread.is_alive(),'server failed bounded join'
                        record=dict(lane=lane,returncode=p.returncode,wall_ns=wall,stdout_sha256=sha(p.stdout),stderr=p.stderr.decode(errors='replace')[-1000:],**detail)
                        if p.returncode==0 and len(p.stdout)>=16:
                            ns,n=struct.unpack('<qq',p.stdout[:16]);record.update(elapsed_ns=ns,response_bytes=n,response_sha256=sha(p.stdout[16:]),byte_equal=p.stdout[16:]==expected and n==len(expected))
                            if record['byte_equal'] and 0<ns<=wall:samples[lane].append(ns)
                        attempts.append(record)
                verified=all(len(samples[k])==(1 if a.verify_only else a.repeat) for k in samples)
                med={k:statistics.median(v) for k,v in samples.items() if v}
                row=dict(name=name,body_bytes=size,response_bytes=len(expected),expected_sha256=sha(expected),status='verified' if verified else 'failed',samples_ns=samples,median_ns=med,attempts=attempts,historical_row_closed=False)
                if verified:row.update(ratio=med['sov']/med['gcc'],body_bytes_per_second={k:size*1e9/v for k,v in med.items()})
                rows.append(row);print(name,size,row['status'],med,flush=True)
    report=dict(compiler_sha256=sha(cc.read_bytes()),source_sha256=sha(SOV.encode()),twin_sha256=sha(C.encode()),sov_flags=['--allow-net'],flags_note='Existing network capability is required by the seccomp sandbox; no optimizer flags.',gcc_flags=['-O3','-march=native'],host_ssl=ssl.OPENSSL_VERSION,scope='Fresh IPv4 loopback TCP connection, optional verified TLS handshake, HTTP request, full response and close; client timer includes TLS context setup, server work overlaps; allocations/input preparation excluded in Sovren',trust='Ephemeral local RSA-2048 CA and localhost leaf; Sovren tl_trust_add and OpenSSL peer+hostname verification; no trust bypass',canonical_rule='New pinned transport audit; original November 17 fixture is absent and not closed',rows=rows,passed=all(r['status']=='verified' for r in rows))
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(sum(r['status']=='verified' for r in rows),'of',len(rows),'transport rows')
if __name__=='__main__':main()
