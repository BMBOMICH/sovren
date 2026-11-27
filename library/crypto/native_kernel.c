/* Library-local, position-independent crypto kernels. No external calls,
 * writable globals, lazy initialisation, system calls, or secret table indices.
 * The source is assembled fresh by the accompanying gate and compared with
 * the library's embedded code. Mapping is RW during copying, then RX only.
 *
 * GHASH multiplication/reduction follows BearSSL ghash_ctmul64.c, commit
 * 7bea48e5e850ab4cafbe68d3765cdaba13a86d6f (MIT, Thomas Pornin, 2016).
 * The original notice is reproduced below.
 * Copyright (c) 2016 Thomas Pornin <pornin@bolet.org>
 *
 * Permission is hereby granted, free of charge, to any person obtaining
 * a copy of this software and associated documentation files (the
 * "Software"), to deal in the Software without restriction, including
 * without limitation the rights to use, copy, modify, merge, publish,
 * distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to
 * the following conditions:
 *
 * The above copyright notice and this permission notice shall be
 * included in all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
 * EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
 * MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
 * NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS
 * BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
 * ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
 * CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.

 * X25519 follows the fixed Montgomery ladder in RFC 7748, using radix 2^51.
 */
#include <stdint.h>
#include <stddef.h>
typedef uint64_t u64;
typedef __uint128_t u128;

static u64 load64(const unsigned char *p) {
    u64 x=0;for(unsigned i=0;i<8;i++)x|=(u64)p[i]<<(i*8);return x;
}
static void store64(unsigned char *p,u64 x) {
    for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(i*8));
}
#if defined(__x86_64__)
#include <wmmintrin.h>
#include <tmmintrin.h>
static int have_poly(void) {
    unsigned a=1,b,c,d;
    __asm__ volatile("cpuid":"+a"(a),"=b"(b),"=c"(c),"=d"(d));
    return (c&514)==514;
}
static void poly_product(u64 x0,u64 x1,u64 h0,u64 h1,u64 out[4]) {
    __m128i x=_mm_set_epi64x(x1,x0),h=_mm_set_epi64x(h1,h0);
    __m128i a=_mm_clmulepi64_si128(x,h,0),b=_mm_clmulepi64_si128(x,h,17);
    __m128i t=_mm_clmulepi64_si128(_mm_xor_si128(x,_mm_shuffle_epi32(x,78)),_mm_xor_si128(h,_mm_shuffle_epi32(h,78)),0);
    t=_mm_xor_si128(t,_mm_xor_si128(a,b));
    out[0]=(u64)_mm_cvtsi128_si64(a);
    out[1]=(u64)_mm_cvtsi128_si64(_mm_srli_si128(a,8))^(u64)_mm_cvtsi128_si64(t);
    out[2]=(u64)_mm_cvtsi128_si64(b)^(u64)_mm_cvtsi128_si64(_mm_srli_si128(t,8));
    out[3]=(u64)_mm_cvtsi128_si64(_mm_srli_si128(b,8));
}
#else
#include <arm_neon.h>
static int have_poly(void) {
    u64 v;__asm__ volatile("mrs %0,id_aa64isar0_el1":"=r"(v));return ((v>>4)&15)>=2;
}
static void poly_product(u64 x0,u64 x1,u64 h0,u64 h1,u64 out[4]) {
    poly128_t a=vmull_p64(x0,h0),b=vmull_p64(x1,h1),t=vmull_p64(x0^x1,h0^h1)^a^b;
    out[0]=(u64)a;out[1]=(u64)(a>>64)^(u64)t;
    out[2]=(u64)b^(u64)(t>>64);out[3]=(u64)(b>>64);
}
#endif

static u64 swap64(u64 x) { return __builtin_bswap64(x); }
static int ghash(unsigned char *cx,const unsigned char *p,size_t n) {
    if((n&15)||n>16777216||!have_poly())return 0;
    u64 y1=load64(cx+280),y0=load64(cx+288);
    u64 h0=load64(cx+296),h1=load64(cx+304);
    for(size_t i=0;i<n;i+=16) {
        u64 z[4];poly_product(y0^swap64(load64(p+i+8)),y1^swap64(load64(p+i)),h0,h1,z);
        u64 v0=z[0],v1=z[1],v2=z[2],v3=z[3];
        v3=(v3<<1)|(v2>>63);v2=(v2<<1)|(v1>>63);v1=(v1<<1)|(v0>>63);v0<<=1;
        v2^=v0^(v0>>1)^(v0>>2)^(v0>>7);
        v1^=(v0<<63)^(v0<<62)^(v0<<57);
        v3^=v1^(v1>>1)^(v1>>2)^(v1>>7);
        v2^=(v1<<63)^(v1<<62)^(v1<<57);
        y0=v2;y1=v3;
    }
    store64(cx+280,y1);store64(cx+288,y0);return 1;
}

typedef u64 fe[5];
#define M ((1ULL<<51)-1)
static void fcopy(fe o,const fe a) {for(int i=0;i<5;i++)o[i]=a[i];}
static void freduce(fe o) {
    for(int k=0;k<3;k++) {
        for(int i=0;i<4;i++){o[i+1]+=o[i]>>51;o[i]&=M;}
        u64 c=o[4]>>51;o[4]&=M;o[0]+=19*c;
    }
}
static void fadd(fe o,const fe a,const fe b) {
    for(int i=0;i<5;i++)o[i]=a[i]+b[i];
}
static void fsub(fe o,const fe a,const fe b) {
    o[0]=a[0]+4*(M-18)-b[0];for(int i=1;i<5;i++)o[i]=a[i]+4*M-b[i];
}
static __attribute__((always_inline)) inline void fmul(fe o,const fe a,const fe b) {
    u128 t[5];
    u64 b1=19*b[1],b2=19*b[2],b3=19*b[3],b4=19*b[4];
    t[0]=(u128)a[0]*b[0]+(u128)a[1]*b4+(u128)a[2]*b3+(u128)a[3]*b2+(u128)a[4]*b1;
    t[1]=(u128)a[0]*b[1]+(u128)a[1]*b[0]+(u128)a[2]*b4+(u128)a[3]*b3+(u128)a[4]*b2;
    t[2]=(u128)a[0]*b[2]+(u128)a[1]*b[1]+(u128)a[2]*b[0]+(u128)a[3]*b4+(u128)a[4]*b3;
    t[3]=(u128)a[0]*b[3]+(u128)a[1]*b[2]+(u128)a[2]*b[1]+(u128)a[3]*b[0]+(u128)a[4]*b4;
    t[4]=(u128)a[0]*b[4]+(u128)a[1]*b[3]+(u128)a[2]*b[2]+(u128)a[3]*b[1]+(u128)a[4]*b[0];
    for(int i=0;i<4;i++){t[i+1]+=t[i]>>51;o[i]=(u64)t[i]&M;}
    o[4]=(u64)t[4]&M;o[0]+=19*(u64)(t[4]>>51);
    o[1]+=o[0]>>51;o[0]&=M;
}
static __attribute__((always_inline)) inline void fsqr(fe o,const fe a) {
    u128 t[5];u64 a1=38*a[1],a2=38*a[2],a3=38*a[3],a4=19*a[4];
    t[0]=(u128)a[0]*a[0]+(u128)a1*a[4]+(u128)a2*a[3];
    t[1]=(u128)(2*a[0])*a[1]+(u128)a2*a[4]+(u128)(19*a[3])*a[3];
    t[2]=(u128)(2*a[0])*a[2]+(u128)a[1]*a[1]+(u128)a3*a[4];
    t[3]=(u128)(2*a[0])*a[3]+(u128)(2*a[1])*a[2]+(u128)a4*a[4];
    t[4]=(u128)(2*a[0])*a[4]+(u128)(2*a[1])*a[3]+(u128)a[2]*a[2];
    for(int i=0;i<4;i++){t[i+1]+=t[i]>>51;o[i]=(u64)t[i]&M;}
    o[4]=(u64)t[4]&M;o[0]+=19*(u64)(t[4]>>51);o[1]+=o[0]>>51;o[0]&=M;
}
static __attribute__((always_inline)) inline void fsmall(fe o,const fe a,u64 b) {
    u128 t[5];for(int i=0;i<5;i++)t[i]=(u128)a[i]*b;
    for(int i=0;i<4;i++){t[i+1]+=t[i]>>51;o[i]=(u64)t[i]&M;}
    o[4]=(u64)t[4]&M;o[0]+=19*(u64)(t[4]>>51);o[1]+=o[0]>>51;o[0]&=M;
}
static __attribute__((always_inline)) inline void fswap(fe a,fe b,u64 bit) {
    u64 m=0-bit;for(int i=0;i<5;i++){u64 t=m&(a[i]^b[i]);a[i]^=t;b[i]^=t;}
}
/* Inversion uses public repeat counts. Keep one copy of its arithmetic while
 * allowing the ladder's hot operations to inline; no shared code mapping. */
static __attribute__((noinline,noclone)) void fsqr_repeat(fe out,const fe in,unsigned count) {
    fsqr(out,in);for(unsigned i=1;i<count;i++)fsqr(out,out);
}
static __attribute__((noinline,noclone)) void fmul_invert(fe out,const fe a,const fe b) {
    fmul(out,a,b);
}
static void fpow(fe out,const fe z) {
    fe t0,t1,t2,t3;
    fsqr_repeat(t0,z,1);fsqr_repeat(t1,t0,2);fmul_invert(t1,z,t1);
    fmul_invert(t0,t0,t1);fsqr_repeat(t2,t0,1);fmul_invert(t1,t1,t2);
    fsqr_repeat(t2,t1,5);fmul_invert(t1,t2,t1);
    fsqr_repeat(t2,t1,10);fmul_invert(t2,t2,t1);
    fsqr_repeat(t3,t2,20);fmul_invert(t2,t3,t2);
    fsqr_repeat(t2,t2,10);fmul_invert(t1,t2,t1);
    fsqr_repeat(t2,t1,50);fmul_invert(t2,t2,t1);
    fsqr_repeat(t3,t2,100);fmul_invert(t2,t3,t2);
    fsqr_repeat(t2,t2,50);fmul_invert(t1,t2,t1);
    fsqr_repeat(t1,t1,5);fmul_invert(out,t1,t0);
    volatile unsigned char *w=(volatile unsigned char*)t0;for(size_t i=0;i<sizeof t0;i++)w[i]=0;
    w=(volatile unsigned char*)t1;for(size_t i=0;i<sizeof t1;i++)w[i]=0;
    w=(volatile unsigned char*)t2;for(size_t i=0;i<sizeof t2;i++)w[i]=0;
    w=(volatile unsigned char*)t3;for(size_t i=0;i<sizeof t3;i++)w[i]=0;
}
static int x25519(unsigned char *out,const unsigned char *scalar,const unsigned char *u) {
    struct {unsigned char key[32];fe x1,x2,z2,x3,z3,a,aa,b,bb,e,c,d,da,cb,t;} s;
    volatile unsigned char *init=(volatile unsigned char*)&s;
    for(size_t i=0;i<sizeof s;i++)init[i]=0;
    for(int i=0;i<32;i++)s.key[i]=scalar[i];s.key[0]&=248;s.key[31]=(s.key[31]&127)|64;
    s.x1[0]=load64(u)&M;s.x1[1]=(load64(u+6)>>3)&M;s.x1[2]=(load64(u+12)>>6)&M;
    s.x1[3]=(load64(u+19)>>1)&M;s.x1[4]=(load64(u+24)>>12)&M;
    s.x2[0]=1;fcopy(s.x3,s.x1);s.z3[0]=1;u64 swap=0;
    for(int pos=254;pos>=0;pos--) {
        u64 bit=(s.key[pos/8]>>(pos&7))&1;swap^=bit;fswap(s.x2,s.x3,swap);fswap(s.z2,s.z3,swap);swap=bit;
        fadd(s.a,s.x2,s.z2);fsqr(s.aa,s.a);fsub(s.b,s.x2,s.z2);fsqr(s.bb,s.b);fsub(s.e,s.aa,s.bb);
        fadd(s.c,s.x3,s.z3);fsub(s.d,s.x3,s.z3);fmul(s.da,s.d,s.a);fmul(s.cb,s.c,s.b);
        fadd(s.t,s.da,s.cb);fsqr(s.x3,s.t);fsub(s.t,s.da,s.cb);fsqr(s.t,s.t);fmul(s.z3,s.x1,s.t);
        fmul(s.x2,s.aa,s.bb);fsmall(s.t,s.e,121665);fadd(s.t,s.aa,s.t);fmul(s.z2,s.e,s.t);
    }
    fswap(s.x2,s.x3,swap);fswap(s.z2,s.z3,swap);fpow(s.z2,s.z2);fmul(s.x2,s.x2,s.z2);freduce(s.x2);
    u64 q=(s.x2[0]+19)>>51;for(int i=1;i<5;i++)q=(s.x2[i]+q)>>51;
    s.x2[0]+=19*q;
    for(int i=0;i<4;i++){s.x2[i+1]+=s.x2[i]>>51;s.x2[i]&=M;}s.x2[4]&=M;
    store64(out,s.x2[0]|(s.x2[1]<<51));store64(out+8,(s.x2[1]>>13)|(s.x2[2]<<38));
    store64(out+16,(s.x2[2]>>26)|(s.x2[3]<<25));store64(out+24,(s.x2[3]>>39)|(s.x2[4]<<12));
    volatile unsigned char *w=(volatile unsigned char*)&s;for(size_t i=0;i<sizeof s;i++)w[i]=0;
    return 1;
}

/* Fixed-work P-256 Jacobian arithmetic. Internal field values are canonical
 * 4x64 integers; input/output retain Sovren's 8x32-in-i64 representation. */
typedef u64 pf[4];
typedef struct {pf x,y,z;} pp;
static const u64 prime[4]={0xffffffffffffffffULL,0x00000000ffffffffULL,0,0xffffffff00000001ULL};
static void erase(void *p,size_t n){volatile unsigned char *v=p;for(size_t i=0;i<n;i++)v[i]=0;}
static void pcopy(pf o,const pf a){for(int i=0;i<4;i++)o[i]=a[i];}
static u64 pzero(const pf a){u64 z=a[0]|a[1]|a[2]|a[3];return 1^((z|(0-z))>>63);}
static u64 peq(const pf a,const pf b){pf t;for(int i=0;i<4;i++)t[i]=a[i]^b[i];return pzero(t);}
static void psel(pf o,const pf a,const pf b,u64 bit){u64 m=0-bit;for(int i=0;i<4;i++)o[i]=(a[i]&m)|(b[i]&~m);}
static void psub(pf o,const pf a,const pf b){
    pf d;u64 borrow=0;for(int i=0;i<4;i++){u128 t=(u128)a[i]-b[i]-borrow;d[i]=(u64)t;borrow=(u64)(t>>127);}
    u64 carry=0,m=0-borrow;for(int i=0;i<4;i++){u128 t=(u128)d[i]+(prime[i]&m)+carry;o[i]=(u64)t;carry=(u64)(t>>64);}
}
static void padd(pf o,const pf a,const pf b){
    pf s,d;u64 carry=0,borrow=0;for(int i=0;i<4;i++){u128 t=(u128)a[i]+b[i]+carry;s[i]=(u64)t;carry=(u64)(t>>64);}
    for(int i=0;i<4;i++){u128 t=(u128)s[i]-prime[i]-borrow;d[i]=(u64)t;borrow=(u64)(t>>127);}psel(o,d,s,carry|(1^borrow));
}
static void pmul(pf o,const pf a,const pf b){
    u64 t[8];for(int i=0;i<8;i++)t[i]=0;
    for(int i=0;i<4;i++){u64 carry=0;for(int j=0;j<4;j++){u128 v=(u128)a[i]*b[j]+t[i+j]+carry;t[i+j]=(u64)v;carry=(u64)(v>>64);}t[i+4]=carry;}
    pf r={0,0,0,0},d;
    for(int bit=511;bit>=0;bit--){
        u64 carry=(t[bit/64]>>(bit&63))&1;
        for(int j=0;j<4;j++){u64 next=r[j]>>63;r[j]=(r[j]<<1)|carry;carry=next;}
        u64 borrow=0;for(int j=0;j<4;j++){u128 v=(u128)r[j]-prime[j]-borrow;d[j]=(u64)v;borrow=(u64)(v>>127);}
        psel(r,d,r,carry|(1^borrow));
    }
    pcopy(o,r);erase(t,sizeof t);erase(r,sizeof r);erase(d,sizeof d);
}
static void ppselect(pp *o,const pp *a,const pp *b,u64 bit){psel(o->x,a->x,b->x,bit);psel(o->y,a->y,b->y,bit);psel(o->z,a->z,b->z,bit);}
static void ppdouble(pp *o,const pp *p){
    struct {pf y2,s,z2,m1,m2,m,x3,y4,y8,t,yy,z3;} s;
    pmul(s.y2,p->y,p->y);pmul(s.s,p->x,s.y2);padd(s.s,s.s,s.s);padd(s.s,s.s,s.s);
    pmul(s.z2,p->z,p->z);psub(s.m1,p->x,s.z2);padd(s.m2,p->x,s.z2);pmul(s.m,s.m1,s.m2);
    padd(s.t,s.m,s.m);padd(s.m,s.t,s.m);pmul(s.x3,s.m,s.m);padd(s.t,s.s,s.s);psub(s.x3,s.x3,s.t);
    pmul(s.y4,s.y2,s.y2);padd(s.y8,s.y4,s.y4);padd(s.y8,s.y8,s.y8);padd(s.y8,s.y8,s.y8);
    psub(s.t,s.s,s.x3);pmul(s.yy,s.m,s.t);psub(s.yy,s.yy,s.y8);pmul(s.z3,p->y,p->z);padd(s.z3,s.z3,s.z3);
    u64 mask=0-(1^(pzero(p->z)|pzero(p->y)));
    for(int i=0;i<4;i++){o->x[i]=s.x3[i]&mask;o->y[i]=s.yy[i]&mask;o->z[i]=s.z3[i]&mask;}erase(&s,sizeof s);
}
static void ppadd(pp *o,const pp *p,const pp *q){
    struct {pf zz1,zz2,u1,u2,s1,s2,t,h,r,h2,h3,u1h2;pp result,doubled,inf;} s;
    pmul(s.zz1,p->z,p->z);pmul(s.zz2,q->z,q->z);pmul(s.u1,p->x,s.zz2);pmul(s.u2,q->x,s.zz1);
    pmul(s.t,p->y,q->z);pmul(s.s1,s.t,s.zz2);pmul(s.t,q->y,p->z);pmul(s.s2,s.t,s.zz1);
    u64 same=peq(s.u1,s.u2)&peq(s.s1,s.s2),opp=peq(s.u1,s.u2)&(1^peq(s.s1,s.s2));
    psub(s.h,s.u2,s.u1);psub(s.r,s.s2,s.s1);pmul(s.h2,s.h,s.h);pmul(s.h3,s.h2,s.h);pmul(s.u1h2,s.u1,s.h2);
    pmul(s.result.x,s.r,s.r);psub(s.result.x,s.result.x,s.h3);padd(s.t,s.u1h2,s.u1h2);psub(s.result.x,s.result.x,s.t);
    psub(s.result.y,s.u1h2,s.result.x);pmul(s.result.y,s.r,s.result.y);pmul(s.t,s.s1,s.h3);psub(s.result.y,s.result.y,s.t);
    pmul(s.result.z,s.h,p->z);pmul(s.result.z,s.result.z,q->z);ppdouble(&s.doubled,p);erase(&s.inf,sizeof s.inf);
    ppselect(&s.result,&s.inf,&s.result,opp);ppselect(&s.result,&s.doubled,&s.result,same);
    ppselect(&s.result,p,&s.result,pzero(q->z));ppselect(o,q,&s.result,pzero(p->z));erase(&s,sizeof s);
}
static int p256_mul(u64 *out,const u64 *base,const u64 *scalar){
    struct {pp acc,point,tmp,sum;} s;erase(&s,sizeof s);
    for(int i=0;i<4;i++){s.point.x[i]=base[2*i]|(base[2*i+1]<<32);s.point.y[i]=base[8+2*i]|(base[9+2*i]<<32);s.point.z[i]=base[16+2*i]|(base[17+2*i]<<32);}
    for(int bit=255;bit>=0;bit--){ppdouble(&s.tmp,&s.acc);ppadd(&s.sum,&s.tmp,&s.point);ppselect(&s.acc,&s.sum,&s.tmp,(scalar[bit/32]>>(bit&31))&1);}
    for(int i=0;i<4;i++){out[2*i]=(uint32_t)s.acc.x[i];out[2*i+1]=s.acc.x[i]>>32;out[8+2*i]=(uint32_t)s.acc.y[i];out[9+2*i]=s.acc.y[i]>>32;out[16+2*i]=(uint32_t)s.acc.z[i];out[17+2*i]=s.acc.z[i]>>32;}
    erase(&s,sizeof s);return 1;
}

__attribute__((section(".text.cn_entry"),visibility("hidden")))
long cn_entry(long op,void *a,void *b,void *c,long d,long e) {
    (void)d;(void)e;
    if(op==0)return ghash(a,b,(size_t)c);
    if(op==2)return p256_mul(a,b,c);
    return 0;
}

/* Separate immutable X25519 image avoids decoding unrelated algorithms. */
__attribute__((section(".text.cn_x_entry"),visibility("hidden")))
long cn_x_entry(long op,void *a,void *b,void *c,long d,long e) {
    (void)op;(void)d;(void)e;
#if defined(__x86_64__)
    /* The compact x86 image uses MULX. Dispatch depends only on public CPU
     * features; the source fallback remains available on older machines. */
    unsigned ca=0,cb,cc,cd;
    __asm__ volatile("cpuid":"+a"(ca),"=b"(cb),"=c"(cc),"=d"(cd));
    if(ca<7)return 0;
    ca=7;cc=0;
    __asm__ volatile("cpuid":"+a"(ca),"=b"(cb),"+c"(cc),"=d"(cd));
    if(!(cb&(1U<<8)))return 0;
#endif
    return x25519(a,b,c);
}

/* Bootstrap decoding of immutable public instruction data, before RX sealing. */
__attribute__((section(".text.cn_decode"),visibility("hidden")))
long cn_decode(unsigned char *out,const unsigned char *hex,size_t n) {
    for(size_t i=0;i<n;i++){
        unsigned a=hex[i*2],b=hex[i*2+1];
        a=(a&15)+9*(a>>6);b=(b&15)+9*(b>>6);
        out[i]=(unsigned char)((a<<4)|b);
    }
    return 1;
}
