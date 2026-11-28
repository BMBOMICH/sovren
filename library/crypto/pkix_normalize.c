/* RFC 4518 / Unicode 3.2 DirectoryString preparation. Public certificate data.
 * Source tables are rebuilt from Python's pinned ucd_3_2_0 / RFC 3454 tables.
 * No locale, shared state, external calls or persistent allocation. */
#include <stdint.h>
#include <stddef.h>
#include "pkix_unicode.h"
static unsigned lookup(const unsigned *tab,unsigned entries,unsigned stride,unsigned cp) {
    unsigned lo=0,hi=entries;
    while(lo<hi){unsigned mid=(lo+hi)/2,v=tab[mid*stride];if(v<cp)lo=mid+1;else hi=mid;}
    return lo<entries&&tab[lo*stride]==cp?lo:entries;
}
static int prohibited(unsigned cp){
    unsigned lo=0,hi=PROHIBIT_N;
    while(lo<hi){unsigned m=(lo+hi)/2;if(prohibit[m*2+1]<cp)lo=m+1;else hi=m;}
    return lo<PROHIBIT_N&&prohibit[lo*2]<=cp;
}
static unsigned combining(unsigned cp){unsigned i=lookup(ccc,CCC_N,2,cp);return i<CCC_N?ccc[i*2+1]:0;}
static unsigned compose(unsigned a,unsigned b){
    if(a>=0x1100&&a<0x1113&&b>=0x1161&&b<0x1176)return 0xac00+((a-0x1100)*21+b-0x1161)*28;
    if(a>=0xac00&&a<0xd7a4&&(a-0xac00)%28==0&&b>0x11a7&&b<0x11c3)return a+b-0x11a7;
    unsigned lo=0,hi=COMPOSE_N;
    while(lo<hi){unsigned m=(lo+hi)/2;unsigned x=compositions[m*3],y=compositions[m*3+1];if(x<a||(x==a&&y<b))lo=m+1;else hi=m;}
    return lo<COMPOSE_N&&compositions[lo*3]==a&&compositions[lo*3+1]==b?compositions[lo*3+2]:0;
}
static int next(const unsigned char *p,size_t n,size_t *at,unsigned tag,unsigned *out){
    if(*at>=n)return 0;
    unsigned c=p[(*at)++];
    if(tag==30){if(n-*at<1)return -1;c=(c<<8)|p[(*at)++];}
    else if(tag==28){if(n-*at<3)return -1;c=(c<<24)|((unsigned)p[*at]<<16)|((unsigned)p[*at+1]<<8)|p[*at+2];*at+=3;}
    else if(tag==12&&c>=128){unsigned more,min;
        if(c>=0xc2&&c<0xe0){more=1;min=0x80;c&=31;}
        else if(c>=0xe0&&c<0xf0){more=2;min=0x800;c&=15;}
        else if(c>=0xf0&&c<0xf5){more=3;min=0x10000;c&=7;}else return -1;
        if(n-*at<more)return -1;for(unsigned i=0;i<more;i++){unsigned b=p[(*at)++];if((b&192)!=128)return -1;c=(c<<6)|(b&63);}if(c<min)return -1;
    }else if(tag==19||tag==22){if(c>=128)return -1;}
    if(c>0x10ffff||(c>=0xd800&&c<=0xdfff))return -1;*out=c;return 1;
}
static int normalize(const unsigned char *p,size_t n,unsigned tag,unsigned *out){
    if(n>4096)return -1;unsigned chars[4096];size_t at=0;unsigned used=0,cp;int rc;
    while((rc=next(p,n,&at,tag,&cp))>0){
        unsigned mi=lookup(mapping,MAPPING_N,3,cp),len=1,hangul[3];const unsigned *data=&cp;
        if(mi<MAPPING_N){len=mapping[mi*3+2];data=mapdata+mapping[mi*3+1];}
        else if(cp>=0xac00&&cp<0xd7a4){unsigned v=cp-0xac00;hangul[0]=0x1100+v/588;hangul[1]=0x1161+(v%588)/28;hangul[2]=0x11a7+v%28;len=v%28?3:2;data=hangul;}
        if(len>4096-used)return -1;
        for(unsigned i=0;i<len;i++){
            unsigned c=data[i];if(prohibited(c))return -1;
            unsigned j=used++,cc=combining(c);
            while(cc&&j&&combining(chars[j-1])>cc){chars[j]=chars[j-1];j--;}chars[j]=c;
        }
    }if(rc<0)return -1;
    unsigned len=0,starter=0,last=0;
    for(unsigned i=0;i<used;i++){
        unsigned c=chars[i],cc=combining(c),v=len?compose(out[starter],c):0;
        if(v&&(last<cc||last==0)){out[starter]=v;continue;}
        if(cc==0)starter=len;out[len++]=c;last=cc;
    }
    /* Spaces followed by combining marks remain significant, RFC 4518 2.6.1. */
    unsigned dest=0,pending=0;
    for(unsigned i=0;i<len;i++){
        unsigned c=out[i];if(c==32&&(i+1==len||combining(out[i+1])==0)){pending=dest!=0;continue;}
        if(pending){out[dest++]=32;pending=0;}out[dest++]=c;
    }return (int)dest;
}
__attribute__((section(".text.pk_entry"),visibility("hidden")))
long pk_entry(const unsigned char *a,size_t an,unsigned at,const unsigned char *b,size_t bn,unsigned bt){
    unsigned av[4096],bv[4096];int ac=normalize(a,an,at,av),bc=normalize(b,bn,bt,bv);
    if(ac<0||ac!=bc)return 0;for(int i=0;i<ac;i++)if(av[i]!=bv[i])return 0;return 1;
}
