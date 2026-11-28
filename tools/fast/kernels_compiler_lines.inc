/* Bounded LF and sugar-candidate collection in one input walk. The original
 * source_lines remains the independent implementation and exact body guard. */
static inline __attribute__((always_inline))
I compiler_line_marks(I p,I lo,I n,int *sugar){
  const V16 lf={10,10,10,10,10,10,10,10,10,10,10,10,10,10,10,10};
  const V16 semi={59,59,59,59,59,59,59,59,59,59,59,59,59,59,59,59};
  const V16 arrow={62,62,62,62,62,62,62,62,62,62,62,62,62,62,62,62};
  unsigned seen=0;
  while(lo+16<=n){
    V16 v=*(const V16*)(p+lo);
    unsigned ends=(unsigned)__builtin_ia32_pmovmskb128(v==lf);
    unsigned marks=(unsigned)__builtin_ia32_pmovmskb128((v==semi)|(v==arrow));
    if(ends){
      unsigned at=__builtin_ctz(ends);
      *sugar=(seen|(marks&((1U<<at)-1)))!=0;
      return lo+at;
    }
    seen|=marks;lo+=16;
  }
  for(;lo<n;++lo){
    B c=r8(p,lo);
    if(c==10)break;
    seen|=(c==59||c==62);
  }
  *sugar=seen!=0;
  return lo;
}
I k_compiler_auto_source_lines(I p,I n,I st,I g){
  I paren_state=0;
  if(p==src)p3_source_at=0;
  if(st==0)lno=0;
  for(I lo=0;lo<=n;){
    int sugar=0;
    le=compiler_line_marks(p,lo,n,&sugar);
    I f=lo;
    while(f+8<=le&&r64(p,f)==2314885530818453536UL)f+=8;
    while(f<le&&r8(p,f)==32)++f;
    if(f<le){
      B c=r8(p,f);
      if(g==1){
        if(c==9&&f==lo){
          psc|=64;
          if(epos_raw==0){epos=lo;epos_raw=1;}
        }
        if(c==105&&f+7<=le){
          U keyword=0x6564756c636e69UL;
          if(compiler_inline_kw_at(p,f,(I)&keyword,7)==1)psc|=1;
        }
        if(c==117&&f+3<=le){
          U keyword=0x657375;
          if(compiler_inline_kw_at(p,f,(I)&keyword,3)==1)psc|=1;
        }
        if(c==109&&f+3<=le){U keyword=0x646f6d;if(compiler_inline_kw_at(p,f,(I)&keyword,3)==1)psc|=1;}
        if(f==lo)sov_line_hdr(p,lo,le);
      }
      if(bad==0&&(c!=35||paren_state!=0))paren_state=sov_source_parens(p,f,le,st,paren_state);
      if(sug_n==0&&c!=35&&sugar)sov_source_sugar(p,f,le,st);
    }
    sov_p3_line_room();
    if(lno<LINE_MAX){
      I indent=f-lo;if(indent>255)indent=255;
      w32(arena+LINE_AT,lno*4,st+le);
      *(B*)(arena+LINE_ID+lno)=indent;
      ++lno;
    }
    lo=le+1;
    if(p3_source_n>0&&p==src)sov_p3_source_discard(lo);
  }
  return st+n+1;
}
