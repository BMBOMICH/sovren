#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
uint8_t *src, *cls, *syms, *id_sov;
uint64_t nsym, bad, bad_at, epos, TAB_MASK = 4095;
extern uint64_t call_hash(void *, int64_t);
extern uint64_t call_eq(void *, void *, int64_t);
extern int64_t call_lf(void *, int64_t, int64_t);
extern uint64_t call_word(int64_t, int64_t);
extern uint64_t call_kw(int64_t, void *, int64_t);
extern uint64_t call_sym(void *, int64_t, uint64_t);
static uint64_t hash(const uint8_t *p, int64_t n) {
    uint64_t h = 5381; int64_t i = 0;
    for (; i + 8 <= n; i += 8) {
        uint64_t v; memcpy(&v, p+i, 8);
        h = (h ^ v) * UINT64_C(11400714819323198485);
    }
    for (; i < n; ++i) h = h * 33 + p[i];
    h ^= h >> 33;
    h *= UINT64_C(14029467366897019727);
    return (h ^ (h >> 29)) & TAB_MASK;
}
static uint32_t random32(void) {
    static uint32_t x = 42;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}
int main(void) {
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    uint8_t *mem = mmap(0, page*3, PROT_NONE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
    assert(mem != MAP_FAILED && mprotect(mem+page, page, PROT_READ|PROT_WRITE) == 0);
    uint8_t *end = mem+2*page, mirror[512], classes[256] = {0};
    cls = classes; syms = calloc(4096,16); id_sov = calloc(4096,1);
    assert(syms && id_sov);
    for (unsigned c=0;c<256;c++) classes[c]=(c=='_' || (c>='a'&&c<='z') || (c>='A'&&c<='Z') || (c>='0'&&c<='9'))?1:0;
    unsigned checks=0;
    for (int n=0;n<=255;n++) {
        uint8_t *p=end-n;
        for (int i=0;i<n;i++) p[i]=mirror[i]=(uint8_t)random32();
        assert(call_hash(p,n)==hash(p,n)); checks++;
        assert(call_eq(p,mirror,n)==1); checks++;
        for (int i=0;i<n;i++) {
            mirror[i]^=1; assert(call_eq(p,mirror,n)==0); mirror[i]^=1; checks++;
        }
        memset(p,'x',n);
        assert(call_lf(p,0,n)==n); checks++;
        for (int i=0;i<n;i++) {
            p[i]=10; assert(call_lf(p,0,n)==i);
            assert(call_lf(p,i,n)==i);
            p[i]='x'; checks+=2;
        }
    }
    uint8_t text[]="abc_09!", literal[]="abc_09";
    src=text;
    assert(call_word(0,7)==6 && call_word(3,5)==2 && call_word(7,7)==0);
    assert(call_kw(0,literal,6)==1 && call_kw(0,literal,3)==0);
    cls['!']=1;
    assert(call_word(0,7)==7 && call_kw(0,literal,6)==0);
    cls['!']=0;
    assert(call_word(-1,7)==UINT64_MAX && call_kw(0,literal,-1)==UINT64_MAX);
    assert(call_lf(text,-1,7)==-1);
    char (*names)[64]=calloc(4096,64); assert(names);
    unsigned occupied[4096]={0}, collisions=0;
    for(unsigned i=1;i<=4095;i++) {
        snprintf(names[i],64,"%s%u_%u",i%3==0?"_sov_":"identifier",i,random32());
        size_t n=strlen(names[i]);
        uint64_t h=hash((uint8_t *)names[i],(int64_t)n);
        if(occupied[h]++)collisions++;
        assert(call_sym(names[i],(int64_t)n,0)==0);
        assert(call_sym(names[i],(int64_t)n,1)==i);
        assert(id_sov[i]==(i%3==0));
        checks+=3;
    }
    for(unsigned i=1;i<=4095;i++) {
        assert(call_sym(names[i],(int64_t)strlen(names[i]),0)==i);
        checks++;
    }
    assert(collisions>1000 && nsym==4095);
    assert(call_sym("absent",6,0)==0 && !bad);
    epos=1234;
    assert(call_sym("overflow",8,1)==0 && bad==65 && bad_at==1234);
    TAB_MASK=7;
    assert(call_hash(text,6)==hash(text,6));
    assert(call_sym("absent",6,0)==UINT64_MAX);
    printf("PASS %u checks; %u initial bucket collisions; guarded vector tails; mutable classes; bounded table\n", checks,collisions);
    free(names); free(syms); free(id_sov);
    assert(munmap(mem,page*3)==0);
}
