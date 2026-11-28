/* Exact bounded mirror of sg_plain's substring votes. No allocation/state. */
#include <stdint.h>
/* The 16-byte SSE lane was removed: the 8-byte SWAR loop below is the
 * reference mirror (same compact_at calls at the same positions, byte
 * tail unchanged), and the blob must stay integer-only so it executes
 * under the in-tree x86 interpreter and embeds at arbitrary offsets.
 */
typedef uint64_t U;
static inline U word(const unsigned char *p){
    return (U)p[0]|((U)p[1]<<8)|((U)p[2]<<16)|((U)p[3]<<24)|
           ((U)p[4]<<32)|((U)p[5]<<40)|((U)p[6]<<48)|((U)p[7]<<56);
}
static inline U has(U q,unsigned c){
    U x=q^(0x0101010101010101ULL*c);
    return (x-0x0101010101010101ULL)&~x&0x8080808080808080ULL;
}
static inline int compact_at(const unsigned char*s,U n,U i){
    unsigned c=s[i];
    if(c==39)return 1;
    if(c==';')return i+1<n&&s[i+1]==';';
    if(c=='=')return i>0&&i+1<n&&s[i-1]==' '&&s[i+1]==' ';
    if(c=='>')return i>=2&&i+1<n&&s[i-2]==' '&&s[i-1]=='-'&&s[i+1]==' ';
    if(c=='i')return i>0&&i+4<n&&s[i-1]==' '&&s[i+1]=='s'&&s[i+2]=='n'&&s[i+3]=='t'&&s[i+4]==' ';
    if(c!=':')return 0;
    if(i+1<n&&s[i+1]==' ')return 1;
    if(i>0&&((s[i-1]>='0'&&s[i-1]<='9')||s[i-1]==')'))return 1;
    if(i>=3&&s[i-3]=='u'&&s[i-2]=='s'&&s[i-1]=='e')return 1;
    if(i>=4&&s[i-4]=='e'&&s[i-3]=='m'&&s[i-2]=='i'&&s[i-1]=='t')return 1;
    if(i>=5){
        if(s[i-5]=='b'&&s[i-4]=='l'&&s[i-3]=='a'&&s[i-2]=='n'&&s[i-1]=='k')return 1;
        if(s[i-5]=='p'&&s[i-4]=='r'&&s[i-3]=='i'&&s[i-2]=='n'&&s[i-1]=='t')return 1;
    }
    return 0;
}
static __attribute__((always_inline)) inline U plaincheck_native(U src,U n){
    if((int64_t)src<4096)return 1;
    const unsigned char*s=(const unsigned char*)src;
    U i=0;
    for(;i+8<=n;i+=8){
        U q=word(s+i);
        U mi=has(q,'i')&(has(q>>8,'s')|0x8000000000000000ULL);
        U m=has(q,':')|has(q,';')|has(q,39)|has(q,'=')|has(q,'>')|mi;
        while(m){
            U j=(U)__builtin_ctzll(m)/8;
            if(compact_at(s,n,i+j))return 0;
            m&=m-1;
        }
    }
    for(;i<n;i++)if(compact_at(s,n,i))return 0;
    return 1;
}

/* Every forward test stops at its first mismatching byte, including NUL.
 * Backward tests are bounded by the source position. Aligned word loads
 * cannot straddle an inaccessible page; candidates after NUL are ignored. */
static inline int compact_stream(const unsigned char *s,U i){
    unsigned c=s[i];
    if(c==39)return 1;
    if(c==';')return s[i+1]==';';
    if(c=='=')return i&&s[i-1]==' '&&s[i+1]==' ';
    if(c=='>')return i>=2&&s[i-2]==' '&&s[i-1]=='-'&&s[i+1]==' ';
    if(c=='i')return i&&s[i-1]==' '&&s[i+1]=='s'&&s[i+2]=='n'&&s[i+3]=='t'&&s[i+4]==' ';
    if(c!=':')return 0;
    if(s[i+1]==' ')return 1;
    if(i&&((s[i-1]>='0'&&s[i-1]<='9')||s[i-1]==')'))return 1;
    if(i>=3&&s[i-3]=='u'&&s[i-2]=='s'&&s[i-1]=='e')return 1;
    if(i>=4&&s[i-4]=='e'&&s[i-3]=='m'&&s[i-2]=='i'&&s[i-1]=='t')return 1;
    if(i>=5){
        if(s[i-5]=='b'&&s[i-4]=='l'&&s[i-3]=='a'&&s[i-2]=='n'&&s[i-1]=='k')return 1;
        if(s[i-5]=='p'&&s[i-4]=='r'&&s[i-3]=='i'&&s[i-2]=='n'&&s[i-1]=='t')return 1;
    }
    return 0;
}
U sg_plain_native(U source){
    if((int64_t)source<4096)return 1;
    const unsigned char *s=(const unsigned char*)source;
    U i=0;
    while(((U)(s+i)&7)!=0){
        if(!s[i])return 1;
        if(compact_stream(s,i))return 0;
        i++;
    }
    for(;;i+=8){
        U q=word(s+i),zero=has(q,0);
        U mi=has(q,'i')&(has(q>>8,'s')|0x8000000000000000ULL);
        U m=has(q,':')|has(q,';')|has(q,39)|has(q,'=')|has(q,'>')|mi;
        U end=zero?(U)__builtin_ctzll(zero)/8:8;
        while(m){
            U j=(U)__builtin_ctzll(m)/8;
            if(j>=end)break;
            if(compact_stream(s,i+j))return 0;
            m&=m-1;
        }
        if(zero)return 1;
    }
}
