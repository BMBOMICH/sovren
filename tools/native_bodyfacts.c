/* Invocation-owned lexical records. No static state, allocation, callbacks,
 * external references or source-selected results. The caller owns records
 * and keeps their source strings alive through the analysis consumers. */
#include <stdint.h>
typedef uint64_t U;
typedef struct { U text,len,indent,quote,colon,equal,flags,head; } Fact;
#define MISS ((U)-1)
static inline U zero(U q){return (q-UINT64_C(0x0101010101010101))&~q&UINT64_C(0x8080808080808080);}
static inline U eq(U q,U c){return zero(q^(c*UINT64_C(0x0101010101010101)));}
U bodyfacts_native(U body,U result,U validate){
 U *ls=(U*)body,*out=(U*)result;U n=ls?ls[1]:0;Fact *f=(Fact*)(out+2);
 if(validate){
  if(out[0]!=body||out[1]!=n)return 0;
  for(U i=0;i<n;i++)if(f[i].text!=ls[2+i])return 0;
  return 1;
 }
 out[0]=body;out[1]=n;
 for(U k=0;k<n;k++){
  U text=ls[k+2],i=0,indent=0,qpos=MISS,col=MISS,equal=MISS,flags=0;
  if(text>=4096){
   const unsigned char *s=(void*)text;int leading=1,quoted=0;
   while(s[i]){
    if(((text+i)&4095)<=4088){
     U q=*(const U*)(s+i);
     if(leading&&q==UINT64_C(0x2020202020202020)){i+=8;indent+=8;continue;}
     if(!leading){
      U special=zero(q)|eq(q,34);
      if(quoted)special|=eq(q,92);
      else special|=eq(q,58)|eq(q,61)|eq(q,9);
      if(!special){i+=8;continue;}
     }
    }
    unsigned c=s[i];
    if(leading){if(c==32)indent++;else leading=0;}
    if(quoted){
     if(c==92&&s[i+1])i++;
     else if(c==34)quoted=0;
    }else if(c==34){quoted=1;if(qpos==MISS)qpos=i;}
    else if(c==58){if(col==MISS)col=i;}
    else if(c==61){if(equal==MISS)equal=i;}
    else if(c==9)flags|=1;
    i++;
   }
   if(i&&s[i-1]<33)flags|=2;
  }
  U head=indent;
  if(text>=4096){const unsigned char *s=(void*)text;while(head<i&&s[head]>32&&s[head]!=58&&s[head]!=40)head++;}
  f[k].text=text;f[k].len=i;f[k].indent=indent;f[k].quote=qpos;
  f[k].colon=col;f[k].equal=equal;f[k].flags=flags;f[k].head=head;
 }
 return result;
}
