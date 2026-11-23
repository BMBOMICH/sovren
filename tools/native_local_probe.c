/* Exact read-only local lookup. The caller supplies current epoch state;
 * no assumption about a compiler frame, callee-saved register or home slot. */
#include <stdint.h>
typedef uint64_t U;
static U nhash(const unsigned char *s){
    U h=0;
    while (*s){h=((h*33)^*s++)&72057594037927935ULL;}
    h&=4294967295ULL;h*=73244475ULL;h^=h>>15;
    h&=4294967295ULL;h*=73244475ULL;h^=h>>15;
    return h&72057594037927935ULL;
}
U local_probe_native(U name,U locals,U *keys,U *tags,U slots,U epoch){
    if (!locals) return (U)-1;
    if (!keys){
        if (!*(U*)(locals+8)) return (U)-1;
        return (U)-2;
    }
    U mask=slots-1,i=nhash((const unsigned char*)name)&mask;
    for (U n=0;n<slots;n++){
        U key=keys[i];
        if (!key) return (U)-1;
        U tag=tags[i];
        if ((tag>>32)!=epoch) return (U)-1;
        if (key==name) return (tag&4294967295ULL)-1;
        const unsigned char *a=(const unsigned char*)key,*b=(const unsigned char*)name;
        while (*a && *a==*b){a++;b++;}
        if (*a==*b) return (tag&4294967295ULL)-1;
        i=(i+1)&mask;
    }
    return (U)-1;
}
