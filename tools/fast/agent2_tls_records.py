#!/usr/bin/env python3
"""TLS 1.2 authenticated records and RFC 5869 HKDF with independent oracles."""
import argparse,ctypes,hashlib,hmac,json,random,resource,struct,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
IO='''readn p n:
    i: 0
    as long as i < n
        r: syscall(0,0,p + i,n - i,0,0,0)
        if r <= 0
            return 0
        i: i + r
    return 1
send p n:
    i: 0
    as long as i < n
        r: syscall(1,1,p + i,n - i,0,0,0)
        if r <= 0
            return 0
        i: i + r
    return 1
'''
RECORD='use tls\n'+IO+'''main:
    h: _sov_alloc(32)
    readn(h,32)
    n: peek_i64(h,0)
    cap: peek_i64(h,8)
    seq: peek_i64(h,16)
    typ: peek_i64(h,24)
    if n < 0 or n > 20000 or cap < 0 or cap > 20000
        return 2
    p: _sov_alloc(n + 1)
    readn(p,n)
    key: _sov_alloc(16)
    iv: _sov_alloc(4)
    i: 0
    as long as i < 16
        poke_byte(key,i,i)
        i: i + 1
    i: 0
    as long as i < 4
        poke_byte(iv,i,i + 16)
        i: i + 1
    out: _sov_alloc(cap + 1)
    _sov_mem_set(out,165,cap)
    tc: _sov_alloc(264)
    _sov_mem_set(tc,0,264)
    poke_i64(tc,256,seq)
    ok: tl_rec_dec(tc,p,n,typ,out,key,iv)
    poke_i64(h,0,ok)
    poke_i64(h,8,peek_i64(tc,256))
    send(h,16)
    send(out,cap)
'''
HKDF='use hkdf\n'+IO+'''main:
    h: _sov_alloc(32)
    readn(h,32)
    sn: peek_i64(h,0)
    kn: peek_i64(h,8)
    infon: peek_i64(h,16)
    n: peek_i64(h,24)
    if sn < 0 or sn > 256 or kn < 0 or kn > 256 or infon < 0 or infon > 256
        return 2
    p: _sov_alloc(sn + kn + infon + 1)
    readn(p,sn + kn + infon)
    prk: _sov_alloc(32)
    out: _sov_alloc(8160)
    _sov_mem_set(out,165,8160)
    hkdf_extract(p,sn,p + sn,kn,prk)
    ok: hkdf_expand(prk,p + sn + kn,infon,n,out)
    poke_i64(h,0,ok)
    send(h,8)
    send(prk,32)
    if n >= 0 and n <= 8160
        send(out,n)
    if not
        send(out,8160)
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,data=None):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,input=data,capture_output=True,timeout=18)
def encrypt(data,seq,typ):
    lib=ctypes.CDLL('libcrypto.so.3');P=ctypes.c_void_p;I=ctypes.c_int
    lib.EVP_CIPHER_CTX_new.restype=P;lib.EVP_aes_128_gcm.restype=P
    lib.EVP_EncryptInit_ex.argtypes=[P,P,P,P,P];lib.EVP_EncryptUpdate.argtypes=[P,P,ctypes.POINTER(I),P,I];lib.EVP_EncryptFinal_ex.argtypes=[P,P,ctypes.POINTER(I)];lib.EVP_CIPHER_CTX_ctrl.argtypes=[P,I,I,P];lib.EVP_CIPHER_CTX_free.argtypes=[P]
    ctx=lib.EVP_CIPHER_CTX_new();assert ctx
    try:
        key=bytes(range(16));explicit=seq.to_bytes(8,'big');nonce=bytes(range(16,20))+explicit
        aad=explicit+bytes([typ,3,3])+len(data).to_bytes(2,'big');out=ctypes.create_string_buffer(len(data)+16);tag=ctypes.create_string_buffer(16);n=I();last=I()
        assert lib.EVP_EncryptInit_ex(ctx,lib.EVP_aes_128_gcm(),None,key,nonce)==1
        assert lib.EVP_EncryptUpdate(ctx,None,ctypes.byref(n),aad,len(aad))==1
        assert lib.EVP_EncryptUpdate(ctx,out,ctypes.byref(n),data,len(data))==1 and n.value==len(data)
        assert lib.EVP_EncryptFinal_ex(ctx,ctypes.byref(out,n.value),ctypes.byref(last))==1 and last.value==0
        assert lib.EVP_CIPHER_CTX_ctrl(ctx,0x10,16,tag)==1
        return explicit+out.raw[:len(data)]+tag.raw
    finally:lib.EVP_CIPHER_CTX_free(ctx)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;rng=random.Random(20261127);rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-tls-records-') as td:
        t=Path(td);images={}
        for name,source in [('record',RECORD),('hkdf',HKDF)]:
            src=t/(name+'.sov');src.write_text(source);out=t/name;p=run([cc,src,'-o',out,'--unsafe']);assert p.returncode==0,(name,p.returncode,p.stderr);images[name]=out
        def record(name,encoded,plain,seq=0,typ=23,valid=True):
            p=run([images['record']],struct.pack('<qqqq',len(encoded),len(plain),seq,typ)+encoded)
            assert p.returncode==0 and len(p.stdout)==16+len(plain),(name,p.returncode,len(p.stdout),p.stderr)
            ok,after=struct.unpack('<qq',p.stdout[:16])
            assert ok==int(valid) and after==seq+int(valid) and p.stdout[16:]==(plain if valid else b'\xa5'*len(plain)),(name,ok,after,seq)
            rows.append(dict(name=name,valid=valid,input_sha256=sha(encoded),output_sha256=sha(p.stdout),passed=True))
        for n in [0,1,15,16,17,31,32,255,1024,16384]:
            plain=rng.randbytes(n);seq=17;encoded=encrypt(plain,seq,23)
            record('valid-'+str(n),encoded,plain,seq)
            for at in sorted({0,7,8,len(encoded)-17,len(encoded)-1}):
                bad=bytearray(encoded);bad[at]^=1;record(f'tamper-{n}-{at}',bytes(bad),plain,seq,valid=False)
            record('wrong-sequence-'+str(n),encoded,plain,seq+1,valid=False)
            record('wrong-type-'+str(n),encoded,plain,seq,22,False)
            record('truncated-'+str(n),encoded[:-1],plain,seq,valid=False)
        for n in [0,1,7,8,15,16,23,16409]:
            record('invalid-length-'+str(n),bytes(n),bytes(16),valid=False)
        cases=[(bytes(range(13)),b'\x0b'*22,bytes(range(0xf0,0xfa)),42),(b'',b'\x0b'*22,b'',42),(bytes(range(80)),bytes(range(80)),bytes(range(80)),82),(b'salt',b'input',b'info',0),(b'salt',b'input',b'info',8160),(b'',b'',b'',32)]
        for sn in range(8):
            cases.append((rng.randbytes(sn*17),rng.randbytes(sn*19),rng.randbytes(sn*23),sn*31+1))
        for salt,ikm,info,n in cases:
            prk=hmac.digest(salt,ikm,'sha256');out=b'';prev=b''
            for i in range(1,(n+31)//32+1):
                prev=hmac.digest(prk,prev+info+bytes([i]),'sha256');out+=prev
            payload=struct.pack('<qqqq',len(salt),len(ikm),len(info),n)+salt+ikm+info;p=run([images['hkdf']],payload)
            assert p.returncode==0 and p.stdout==struct.pack('<q',1)+prk+out[:n],('hkdf',n,p.returncode,p.stdout[:50])
            rows.append(dict(name='hkdf-'+str(n),input_sha256=sha(payload),output_sha256=sha(p.stdout),passed=True))
        for n in [-1,8161]:
            p=run([images['hkdf']],struct.pack('<qqqq',0,0,0,n));assert p.returncode==0 and p.stdout[:8]==bytes(8) and p.stdout[40:]==b'\xa5'*8160,('invalid-hkdf',n,p.returncode);rows.append(dict(name='hkdf-reject-'+str(n),passed=True))
    report=dict(compiler_sha256=sha(cc.read_bytes()),library_sha256={str(p):sha((ROOT/p).read_bytes()) for p in ['library/net/tls.sov','library/crypto/hkdf.sov','library/crypto/x509.sov']},source_sha256={'record':sha(RECORD.encode()),'hkdf':sha(HKDF.encode())},oracle='system OpenSSL AES-128-GCM; independent Python HMAC SHA-256 RFC 5869 expansion',checks=len(rows),cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'TLS authenticated-record and HKDF cases; rejection leaves output and sequence unchanged')
if __name__=='__main__':main()
