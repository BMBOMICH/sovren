/* The retained skip_parens counts only '(' and ')' in [q,lim). This is
 * the expression lookahead, distinct from the quote-aware source scanner. */
I k_compiler_auto_skip_parens(I q,I lim){
  const V16 lp={40,40,40,40,40,40,40,40,40,40,40,40,40,40,40,40};
  const V16 rp={41,41,41,41,41,41,41,41,41,41,41,41,41,41,41,41};
  I depth=0;
  while(q+16<=lim){
    V16 v=*(const V16*)(src+q);
    unsigned bits=(unsigned)__builtin_ia32_pmovmskb128((v==lp)|(v==rp));
    while(bits){
      I at=q+__builtin_ctz(bits);bits&=bits-1;
      if(r8(src,at)=='(')++depth;
      else if(--depth==0)return at+1;
    }
    q+=16;
  }
  for(;q<lim;++q){
    B c=r8(src,q);
    if(c=='(')++depth;
    if(c==')' && --depth==0)return q+1;
  }
  return q;
}
