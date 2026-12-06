/* The exact retained source_parens body guards this implementation.
 * Every SIMD read is wholly inside [q,z). Escapes, comments, feature words
 * and error positions use the same scalar state transitions as the source. */
static inline __attribute__((always_inline))
int compiler_parens_word(I p,I q,I z,const char *word,I length){
  if(q+length>z)return 0;
  for(I i=0;i<length;++i)if(r8(p,q+i)!=(B)word[i])return 0;
  return q+length==z||!compiler_inline_is_wordc(r8(p,q+length));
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
    if(q+16<=z && !esc){
      V16 v=*(const V16*)(p+q);
      V16 hit=(v==hash)|(v==dq)|(v==sq)|(v==lp)|(v==rp)|(v==slash);
      if(!(p3_scan_features&8))hit|=(v==ss)|(v==cc);
      unsigned bits=(unsigned)__builtin_ia32_pmovmskb128(hit);
      I block=q;q+=16;
      /* Consume every event in the loaded block. Quote transitions select
       * its meaning; an escaped byte is removed even when it is an event.
       * No byte beyond the validated 16-byte span is loaded here. */
      while(bits){
        unsigned at=__builtin_ctz(bits);bits&=bits-1;
        I pos=block+at;B c=r8(p,pos);
        if(quote){
          if(c==92){
            if(at==15)esc=1;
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
