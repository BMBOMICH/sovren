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
  if(st==0){lno=0;p3_index_count=0;}
  p3_index_ready=0;
  for(I lo=0;lo<=n;){
    int sugar=0;
    le=compiler_line_marks(p,lo,n,&sugar);
    I f=lo;
    while(f+8<=le&&r64(p,f)==2314885530818453536UL)f+=8;
    while(f<le&&r8(p,f)==32)++f;
    if(f<le){
      B c=r8(p,f);
      if(f==lo||c==35||c==9||c==13)compiler_inline_p3_index_line(lno+1);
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
      /* Match every retained line-head feature. Omitting these facts skips
       * the exception, borrow, secret or type analyses for otherwise valid input. */
      if(c==9||c==13)p3_scan_features|=31;
      if(c==116||c==114||c==97){
        U a=0x797274,b=0x6573696172,c_async=0x636e797361;
        if(compiler_inline_kw_at(p,f,(I)&a,3)==1||
           compiler_inline_kw_at(p,f,(I)&b,5)==1||
           compiler_inline_kw_at(p,f,(I)&c_async,5)==1)p3_scan_features|=1;
      }
      if(c==98){U word=0x6465776f72726f62UL;
        if(compiler_inline_kw_at(p,f,(I)&word,8)==1)p3_scan_features|=2;}
      if(c==115||c==100){U a=0x746572636573UL,b=0x7265666564UL;
        if(compiler_inline_kw_at(p,f,(I)&a,6)==1||
           compiler_inline_kw_at(p,f,(I)&b,5)==1)p3_scan_features|=4;}
      if(f==lo&&(c==112||c==115||c==101)){
        U a=0x65746176697270UL,b=0x746375727473UL,e=0x6d756e65;
        if(compiler_inline_kw_at(p,f,(I)&a,7)==1||
           compiler_inline_kw_at(p,f,(I)&b,6)==1||
           compiler_inline_kw_at(p,f,(I)&e,4)==1)p3_scan_features|=16;
      }
      if(bad==0&&(c!=35||paren_state!=0))paren_state=sov_source_parens(p,f,le,st,paren_state);
      if(sug_n==0&&c!=35&&sugar)sov_source_sugar(p,f,le,st);
    }
    compiler_inline_p3_line_room();
    if(lno<LINE_MAX){
      I indent=f-lo;if(indent>255)indent=255;
      w32(arena+LINE_AT,lno*4,st+le);
      *(B*)(arena+LINE_ID+lno)=indent;
      ++lno;
    }
    lo=le+1;
    if(p3_source_n>0&&p==src)compiler_inline_p3_source_discard(lo);
  }
  p3_index_ready=1;
  return st+n+1;
}
