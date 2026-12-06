#!/usr/bin/env python3
"""Strict <=2x fresh-process crypto timing with complete byte differentials.

Each invocation compiles both lanes fresh, interleaves seven independent
process samples pinned to one allowed CPU and checks every output byte.
There are no product modes, binary caches, result reuse or retained artifacts.
"""
import argparse, hashlib, json, os, statistics, struct, sys, tempfile
from pathlib import Path
from crypto_tls_gate import ROOT, run, PRE, val
from fixture_source import unsafe_tasks
sys.path.insert(0,str(ROOT/'tools/fast'))
import roofline_audit as roof

def x_sources(warm):
    scalar=bytes.fromhex('77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a')
    count=128 if warm else 1
    s='use crypto/x25519\n'+PRE+roof.SOV_CLOCK+'main:\n'+val('key',scalar.hex())+val('point','09'+'00'*31)+'''    out: _sov_heap_alloc(32)
    stamp: _sov_heap_alloc(8)
    i: 0
    start: roofline_now()
'''+f'    as long as i < {count}\n        x19(out, key, point)\n        i: i + 1\n'+'''    poke_i64(stamp, 0, roofline_now() - start)
    send(stamp, 8)
    send(out, 32)
    return 0
'''
    decl='''typedef struct evp_pkey_st EVP_PKEY;
typedef struct evp_pkey_ctx_st EVP_PKEY_CTX;
extern EVP_PKEY *EVP_PKEY_new_raw_private_key(int,ENGINE*,const unsigned char*,size_t);
extern EVP_PKEY *EVP_PKEY_new_raw_public_key(int,ENGINE*,const unsigned char*,size_t);
extern EVP_PKEY_CTX *EVP_PKEY_CTX_new(EVP_PKEY*,ENGINE*);
extern int EVP_PKEY_derive_init(EVP_PKEY_CTX*);
extern int EVP_PKEY_derive_set_peer(EVP_PKEY_CTX*,EVP_PKEY*);
extern int EVP_PKEY_derive(EVP_PKEY_CTX*,unsigned char*,size_t*);
extern void EVP_PKEY_CTX_free(EVP_PKEY_CTX*);
extern void EVP_PKEY_free(EVP_PKEY*);
'''
    c=roof.C_HEAD.replace('int main(void) {',decl+'int main(void) {')
    setup='''  EVP_PKEY *priv=EVP_PKEY_new_raw_private_key(1034,0,key,32),*pub=EVP_PKEY_new_raw_public_key(1034,0,point,32);
  EVP_PKEY_CTX *ctx=EVP_PKEY_CTX_new(priv,0);if(!priv||!pub||!ctx||EVP_PKEY_derive_init(ctx)!=1||EVP_PKEY_derive_set_peer(ctx,pub)!=1)return 2;
'''
    c+='  unsigned char key[32]={'+','.join(map(str,scalar))+'},point[32]={9},out[32];size_t n=32;\n'
    c+=(setup+'  uint64_t t0=now();\n') if warm else ('  uint64_t t0=now();\n'+setup)
    c+=f'  for(int i=0;i<{count};i++){{n=32;if(EVP_PKEY_derive(ctx,out,&n)!=1||n!=32)return 3;}}\n'
    c+='  uint64_t elapsed=now()-t0;send_all(&elapsed,8);send_all(out,32);EVP_PKEY_CTX_free(ctx);EVP_PKEY_free(priv);EVP_PKEY_free(pub);return 0;}\n'
    return s,c,bytes.fromhex('8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a')

def gcm_sources():
    s='use crypto/gcm\n'+PRE+roof.SOV_CLOCK+'''main:
    key: _sov_heap_alloc(16)
    iv: _sov_heap_alloc(12)
    pt: _sov_heap_alloc(65536)
    out: _sov_heap_alloc(65536)
    stamp: _sov_heap_alloc(8)
    mem_zero(key, 16)
    mem_zero(iv, 12)
    mem_zero(pt, 65536)
    i: 0
    start: roofline_now()
    tag: 0
    as long as i < 16
        _sov_free(tag)
        tag: gm_enc(key, iv, pt, 0, pt, 65536, out)
        i: i + 1
    poke_i64(stamp, 0, roofline_now() - start)
    send(stamp, 8)
    send(out, 65536)
    send(tag, 16)
    return 0
'''
    decl='extern const EVP_CIPHER *EVP_aes_128_gcm(void);\nextern int EVP_CIPHER_CTX_ctrl(EVP_CIPHER_CTX*,int,int,void*);\n'
    c=roof.C_HEAD.replace('int main(void) {',decl+'int main(void) {')+'''  unsigned char key[16]={0},iv[12]={0},tag[16];int got,last;
  unsigned char *in=calloc(65536,1),*out=malloc(65552);EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();
  uint64_t t0=now();
  for(int i=0;i<16;i++){
    if(!EVP_EncryptInit_ex(ctx,EVP_aes_128_gcm(),0,key,iv)||!EVP_EncryptUpdate(ctx,out,&got,in,65536)||!EVP_EncryptFinal_ex(ctx,out+got,&last)||!EVP_CIPHER_CTX_ctrl(ctx,16,16,tag))return 1;
  }
  uint64_t elapsed=now()-t0;send_all(&elapsed,8);send_all(out,65536);send_all(tag,16);EVP_CIPHER_CTX_free(ctx);free(in);free(out);return 0;
}
'''
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return s,c,AESGCM(bytes(16)).encrypt(bytes(12),bytes(65536),b'')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('profile',choices=['sha256','aes128ecb','chacha20','x25519','gcm'])
    p.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler',
                   help='compiler under qualification (defaults to the shipped Linux driver)')
    a=p.parse_args()
    compiler=a.compiler.resolve()
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    for mode in ([16] if a.profile=='gcm' else [0,8]):
        if a.profile=='gcm':s,c,expected=gcm_sources()
        elif a.profile=='x25519':s,c,expected=x_sources(mode)
        else:s,c,expected=roof.sources(a.profile,mode)
        with tempfile.TemporaryDirectory(prefix='sovren-wt5-speed-') as temp:
            s=unsafe_tasks(s)
            td=Path(temp);ss=td/'case.sov';cs=td/'case.c';sb=td/'sov';cb=td/'c';ss.write_text(s);cs.write_text(c)
            sov_command=[compiler,ss,'-o',sb]
            c_command=['gcc','-O3','-march=native',cs,'-o',cb,'-l:libcrypto.so.3']
            run(sov_command);run(c_command)
            print('provenance',json.dumps({
                'profile':a.profile,'mode':'repeated' if mode else 'cold',
                'compiler_sha256':hashlib.sha256(compiler.read_bytes()).hexdigest(),
                'sov_source_sha256':hashlib.sha256(s.encode()).hexdigest(),
                'c_source_sha256':hashlib.sha256(c.encode()).hexdigest(),
                'sov_image_sha256':hashlib.sha256(sb.read_bytes()).hexdigest(),
                'c_image_sha256':hashlib.sha256(cb.read_bytes()).hexdigest(),
                'sov_command':list(map(str,sov_command)),
                'c_command':list(map(str,c_command)),
                'child_timeout_seconds':15,'independent_process_samples':7,
                'allowed_cpu':sorted(os.sched_getaffinity(0))
            },sort_keys=True),flush=True)
            samples=[[],[]];reference=None
            for i in range(7):
                for lane in ([0,1] if i%2==0 else [1,0]):
                    out=run([sb if lane==0 else cb]);assert len(out)>=8
                    elapsed=struct.unpack_from('<Q',out)[0];data=out[8:];assert elapsed>0
                    if expected is not None:assert data==expected,(a.profile,'oracle bytes')
                    if reference is None:reference=data
                    assert data==reference,(a.profile,'complete output differential')
                    samples[lane].append(elapsed)
            med=[int(statistics.median(lane)) for lane in samples];ratio=med[0]/med[1]
            print(a.profile,'warm' if mode else 'cold','Sovren_ns',med[0],'OpenSSL_ns',med[1],'ratio',round(ratio,3),'bytes',len(reference),'sha256',hashlib.sha256(reference).hexdigest(),'samples_ns',samples,flush=True)
            assert ratio<=2,(a.profile,'<=2x throughput target missed',ratio)
if __name__=='__main__':main()
