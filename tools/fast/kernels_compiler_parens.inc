/* The exact retained source_parens body guards this implementation.
 * Every SIMD read is wholly inside [q,z). Escapes, comments, feature words
 * and error positions use the same scalar state transitions as the source. */
static inline __attribute__((always_inline))
int compiler_parens_word(I p,I q,I z,const char *word,I length){
  if(q+length>z)return 0;
  for(I i=0;i<length;++i)if(r8(p,q+i)!=(B)word[i])return 0;
  return q+length==z||!compiler_inline_is_wordc(r8(p,q+length));
}
/* Nibble tables classify all delimiter bytes in one bounded AVX2 load.
 * Each high-nibble class intersects only its exact low-nibble members. */
static const V16 compiler_parens_low={0,0,1,5,0,0,0,1,1,1,0,0,2,0,0,0};
static const V16 compiler_parens_high={0,0,1,0,0,2,4,4,0,0,0,0,0,0,0,0};
static const V16 compiler_parens_high_done={0,0,1,0,0,2,0,0,0,0,0,0,0,0,0,0};
static inline __attribute__((always_inline))
unsigned compiler_parens_events32(I p){
  unsigned bits;
  I high=(I)((p3_scan_features&8)?&compiler_parens_high_done:&compiler_parens_high);
  __asm__ volatile(
    ".intel_syntax noprefix\n\t"
    "vmovdqu ymm0,[%[p]]\n\t"
    "vbroadcasti128 ymm1,[%[low]]\n\t"
    "vpshufb ymm1,ymm1,ymm0\n\t"
    "vpsrlw ymm0,ymm0,4\n\t"
    "mov %k[bits],15\n\tvmovd xmm2,%k[bits]\n\tvpbroadcastb ymm2,xmm2\n\t"
    "vpand ymm0,ymm0,ymm2\n\t"
    "vbroadcasti128 ymm2,[%[high]]\n\t"
    "vpshufb ymm0,ymm2,ymm0\n\tvpand ymm0,ymm0,ymm1\n\t"
    "vpxor ymm1,ymm1,ymm1\n\tvpcmpeqb ymm0,ymm0,ymm1\n\t"
    "vpmovmskb %k[bits],ymm0\n\tnot %k[bits]\n\tvzeroupper\n\t"
    ".att_syntax prefix\n\t"
    : [bits]"=&r"(bits)
    : [p]"r"(p),[low]"r"(&compiler_parens_low),[high]"r"(high)
    : "cc","memory","ymm0","ymm1","ymm2");
  return bits;
}
I k_compiler_auto_source_parens(I p,I q,I z,I st,I state){
  I depth=(U)state>>16,quote=((U)state>>8)&255,esc=state&1;
  const V16 hash={35,35,35,35,35,35,35,35,35,35,35,35,35,35,35,35};
  const V16 dq={34,34,34,34,34,34,34,34,34,34,34,34,34,34,34,34};
  const V16 sq={39,39,39,39,39,39,39,39,39,39,39,39,39,39,39,39};
  const V16 lp={40,40,40,40,40,40,40,40,40,40,40,40,40,40,40,40};
  const V16 rp={41,41,41,41,41,41,41,41,41,41,41,41,41,41,41,41};
  const V16 ss={115,115,115,115,115,115,115,115,115,115,115,115,115,115,115,115};
  const V16 cc={99,99,99,99,99,99,99,99,99,99,99,99,99,99,99,99};
  const V16 slash={92,92,92,92,92,92,92,92,92,92,92,92,92,92,92,92};
  while(q<z){
    if(quote && !esc && source_avx==1 && z-q>=32){
      I at=p+q,end=p+z-32;
      unsigned bits;
      __asm__ volatile(
        ".intel_syntax noprefix\n\t"
        "vmovd xmm0,%k[quote]\n\tvpbroadcastb ymm0,xmm0\n\t"
        "mov %k[bits],92\n\tvmovd xmm2,%k[bits]\n\tvpbroadcastb ymm2,xmm2\n\t"
        "1:\n\tvmovdqu ymm1,[%[at]]\n\t"
        "vpcmpeqb ymm3,ymm1,ymm0\n\tvpcmpeqb ymm1,ymm1,ymm2\n\tvpor ymm1,ymm1,ymm3\n\t"
        "vpmovmskb %k[bits],ymm1\n\ttest %k[bits],%k[bits]\n\tjnz 2f\n\t"
        "add %[at],32\n\tcmp %[at],%[end]\n\tjbe 1b\n\t"
        "2:\n\tvzeroupper\n\t.att_syntax prefix\n\t"
        : [at]"+&r"(at),[bits]"=&r"(bits)
        : [end]"r"(end),[quote]"r"(quote)
        : "cc","memory","ymm0","ymm1","ymm2","ymm3");
      q=at-p;
      if(bits)q+=__builtin_ctz(bits);
      if(q>=z)break;
    }
    if(q+8<=z && !esc){
      unsigned bits;I width=16;
      if(source_avx==1&&z-q>=32){
        width=32;bits=compiler_parens_events32(p+q);
      }else{
        V16 v;
        if(z-q>=16)v=*(const V16*)(p+q);
        else {
          /* Both reads stay within [q,z). The two eight-byte spans may
           * overlap. Merge the masks before any state transition. */
          width=z-q;
          __asm__("movq %1,%0\n\tmovhps %2,%0" : "=&x"(v)
                  : "m"(*(AU*)(p+q)), "m"(*(AU*)(p+z-8)));
        }
        V16 hit=(v==hash)|(v==dq)|(v==sq)|(v==lp)|(v==rp)|(v==slash);
        if(!(p3_scan_features&8))hit|=(v==ss)|(v==cc);
        bits=(unsigned)__builtin_ia32_pmovmskb128(hit);
        if(width<16)bits=(bits&255U)|((bits>>8)<<(width-8));
      }
      I block=q;q+=width;
      /* Consume every event in the loaded block. Quote transitions select
       * its meaning; an escaped byte is removed even when it is an event.
       * No byte beyond the validated block span is loaded here. */
      while(bits){
        unsigned at=__builtin_ctz(bits);bits&=bits-1;
        I pos=block+at;B c=r8(p,pos);
        if(quote){
          if(c==92){
            if(at==(unsigned)width-1)esc=1;
            else bits&=~(1U<<(at+1));
          }else if(c==quote)quote=0;
        }else{
          if(c==35){q=pos;goto finished;}
          if((c==115||c==99) && (pos==0||!compiler_inline_is_wordc(r8(p,pos-1)))){
            if(c==115 && compiler_parens_word(p,pos,z,"spawn",5))p3_scan_features|=8;
            if(c==99 && compiler_parens_word(p,pos,z,"chan",4))p3_scan_features|=8;
          }
          if(c==34||c==39)quote=c;
          if(c==40)++depth;
          if(c==41 && --depth<0){bad=1;bad_at=st+pos;return 0;}
        }
      }
      continue;
    }
    B c=r8(p,q);
    if(!quote){
      if(c==35)break;
      if((c==115||c==99) && (q==0||!compiler_inline_is_wordc(r8(p,q-1)))){
        if(c==115 && compiler_parens_word(p,q,z,"spawn",5))p3_scan_features|=8;
        if(c==99 && compiler_parens_word(p,q,z,"chan",4))p3_scan_features|=8;
      }
      if(c==34||c==39)quote=c;
      if(c==40)++depth;
      if(c==41 && --depth<0){bad=1;bad_at=st+q;return 0;}
    }else if(esc==1)esc=0;
    else {if(c==92)esc=1;if(c==quote)quote=0;}
    ++q;
  }
finished:
  if(!quote&&depth){bad=209;bad_at=st+q;}
  return (I)(((U)depth<<16)|((U)quote<<8)|(U)esc);
}
