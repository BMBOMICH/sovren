/* Count runtime/library source lines and sugar expansion in one traversal.
 * The input stays immutable. Only lines requiring the semantic callback are
 * copied into temporary storage; no full-source copy or line list is built. */
#include <stdint.h>
typedef uint64_t U;
typedef U (*F1)(U);
enum { T_STRIP=1,T_SG_EXTRA=2,T_ALLOC=3 };
static inline U call1(U *t,U slot,U a){return ((F1)t[slot])(a);}
U base_scan_native(U text,U tbl){
    if ((int64_t)text<4096) return 0;
    const unsigned char *s=(const unsigned char*)text;
    U *t=(U*)tbl,lines=0,extra=0,ins=0,st=0;
    unsigned char small[256],*scratch=small;
    U cap=sizeof(small);
    while (s[st]){
        U incoming=ins,mk=0,cols=0,arrow=0,end=st;
        int skipped=0;
        while (s[end] && s[end]!=10){
            unsigned c=s[end];
            if (c==62) mk|=2;
            if (c==59 && s[end+1]==59) mk|=1;
            if (c==58 && s[end+1]==32) cols++;
            if (c==32 && s[end+1]==45 && s[end+2]==62 && s[end+3]==32) arrow=1;
            if (skipped) skipped=0;
            else if (c==92) skipped=1;
            else if (c==34) ins=1-ins;
            end++;
        }
        lines++;
        if (!incoming){
            U need=(mk&3)!=0;
            if (!need && cols){
                U nb=st;
                while (s[nb]==32 || s[nb]==9) nb++;
                need=(s[nb]>47 && s[nb]<58) || cols>1;
            }
            if (need && ((mk&1)||cols||arrow)){
                U n=end-st;
                if (n+1>cap){
                    while (cap<n+1) cap*=2;
                    scratch=(unsigned char*)call1(t,T_ALLOC,cap);
                }
                for (U i=0;i<n;i++) scratch[i]=s[st+i];
                scratch[n]=0;
                extra+=call1(t,T_SG_EXTRA,call1(t,T_STRIP,(U)scratch));
            }
        }
        if (!s[end]) break;
        st=end+1;
    }
    return (extra<<32)|lines;
}
