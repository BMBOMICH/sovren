/* The Sovren reference owns the rules and the generator retains its complete
 * transitive guards. Fold name length and local hashing into the same bounded
 * walk. Carry the first token through a failed self-update recognition. No
 * lookup survives a line, a declaration, a module change or table growth. */
static inline __attribute__((always_inline)) I refs_local(I p,I n,U h){
  if(!loc_n)return -1;
  U mask=lmsk;
  for(U k=0;k<=mask;k++,h++){
    I entry=lhash+(h&mask)*32;
    if(r64(entry,0)!=(U)loc_gen)return -1;
    if(r64(entry,16)==(U)n && compiler_inline_str_eq(r64(entry,8),p,n))
      return r64(entry,24);
  }
  return -1;
}
static inline __attribute__((always_inline)) I refs_gap(I at,I end){
  while(at<end && r8(cls,r8(src,at))==3)++at;
  return at;
}
static inline __attribute__((always_inline)) I refs_update_rhs(I q,I w,I r,I end){
  while(r<end){
    B c=r8(src,r);
    if(c=='#')return 1;
    if(r8(p3_localops,c)==1){++r;continue;}
    if(r8(cls,c)!=1 || end-r<w || !compiler_inline_str_eq(src+r,src+q,w))return 0;
    r+=w;
    if(r<end && r8(cls,r8(src,r))==1)return 0;
    r=refs_gap(r,end);
    if(r8(src,r)=='(')return 0;
  }
  return 1;
}
I k_compiler_auto_p3_mod_refs(I from,I q,I lim){
  I i=q,worker=from>0 && r8(p3_decl_kind,from)==1,ret=0,fact=0;
  W flags=0;
  if(worker){
    W old=r32(arena+DCE_HASH,from*12),count=(old>>21)&511;
    flags=(old&1048576U)|((count+(q<lim && count<256))<<21);
    if(q<lim){
      B head=r8(src,q);
      if(head=='u' && compiler_inline_kw_is(q,(I)"unsafe",6)){
        flags|=1048576U;p3_raw_pending=1;
      }
      if(head=='i' && compiler_inline_kw_is(q,(I)"if",2))i+=2;
      if(head=='r' && compiler_inline_kw_is(q,(I)"return",6)){i+=6;ret=1;}
      if(head=='l' && compiler_inline_kw_is(q,(I)"leave",5))i+=5;
    }
  }
  /* Dotted names may denote an alias or a shadowed local. Only reuse a
   * head if the update recognizer and value lexer see the very same word. */
  I head_w=0,head_after=0,head_slot=-1;
  if(worker && i==q && q<lim){
    B c=r8(src,q);
    if((unsigned)(c-'0')<=9 || c=='.' || bad){
      if(compiler_inline_p3_local_update(q,lim))goto update;
    }else if(r8(cls,c)==1){
      U h=0;I r=q;int dotted=0;
      do{B z=r8(src,r);dotted|=z=='.';h=h*131+z;++r;}while(r<lim && r8(cls,r8(src,r))==1);
      head_w=r-q;head_after=refs_gap(r,lim);
      head_slot=refs_local(src+q,head_w,h);
      if(head_slot>=0 && head_after<lim && r8(src,head_after)==':' &&
         refs_update_rhs(q,head_w,head_after+1,lim)){
update:
        I row=arena+DCE_HASH+from*12;
        w32(row,0,(r32(row,0)&1048575U)|flags);
        return 0;
      }
      /* Re-enter the qualified-name path on any dot. */
      if(dotted)head_w=0;
    }
  }
  need_rt=pre_p=pre_v=pre_h=pre_r=pre_f=pre_w=0;
  while(i<lim && !bad){
    B c=r8(src,i);
    if(c=='#')break;
    if(c=='"' || c=='\''){
      flags|=1048576U;i=compiler_quote_span(src,i,lim,0)+1;continue;
    }
    if((unsigned)(c-'0')<=9){
      do{
        if((unsigned)(c-'0')>9)flags|=1048576U;
        ++i;
      }while(i<lim && r8(cls,(c=r8(src,i)))==1);
      continue;
    }
    if(c=='.' || r8(cls,c)!=1){++i;continue;}
    I ptr=src+i,w,after,slot;
    if(i==q && head_w){w=head_w;after=head_after;slot=head_slot;}
    else{
      /* lmsk is 2^k-1. Unsigned polynomial arithmetic can be masked once
       * at lookup instead of once per byte. Use the class table throughout. */
      U h=c;I r=i+1;
      while(r<lim){
        B z=r8(src,r);if(r8(cls,z)!=1 || z=='.')break;
        h=h*131+z;++r;
      }
      w=r-i;slot=refs_local(ptr,w,h);
      if(r<lim && r8(src,r)=='.' && r8(cls,'.')==1 && slot<0 && sov_p3_alias_find(ptr,w)>=0){
        w+=compiler_inline_word_len(r,lim);slot=compiler_inline_p3_loc_find(ptr,w);
      }
      after=refs_gap(i+w,lim);
    }
    if(!p3_raw_pending && (compiler_inline_raw_builtin(ptr,w) ||
       compiler_inline_str_eq_n(ptr,w,(I)"unsafe",6) || compiler_inline_str_eq_n(ptr,w,(I)"addr_of",7) ||
       compiler_inline_str_eq_n(ptr,w,(I)"wipe",4) || compiler_inline_str_eq_n(ptr,w,(I)"text",4) ||
       compiler_inline_str_eq_n(ptr,w,(I)"ptr",3)))p3_raw_pending=1;
    if(!fact && compiler_inline_p3_prelude_word(ptr,w)){
      sov_dce_live_words(ptr,lim-i);fact=1;
    }
    I next=after<lim?r8(src,after):0;
    if(worker && next==':' && slot<0){
      I id=sov_p3_assignment_id(ptr,w);
      if(!id || r8(p3_decl_kind,id)!=3)slot=sov_loc_new(ptr,w);
    }
    if(slot<0 || next=='('){
      I id=sov_sym_find(ptr,w);
      if(worker){
        I word=compiler_inline_p3_worker_word(ptr,w);
        if(next=='('){
          if(word==2 && slot<0 && (!id || !r8(p3_decl_kind,id)))id=-1;
          else flags|=1048576U;
        }else if(slot<0 && word!=1)flags|=1048576U;
      }
      I runtime=compiler_inline_is_sov(ptr,w);
      if(!id && slot<0 && (next=='(' || runtime))id=sov_sym_intern(ptr,w);
      if(id>0){
        sov_p3_mod_edge(from,id);
        if(runtime)*(B*)(arena+DCE_HASH+id*12+4)=1;
      }
    }
    i=after;
  }
  if(p3_text_collect==1 && ret)sov_p3_text_return(from,q+6,lim);
  if(worker || fact){
    I row=arena+DCE_HASH+from*12;W bits=r32(row,0);
    if(worker)bits=(bits&1048575U)|flags;
    if(fact)bits|=((U)need_rt<<8)+((U)pre_p<<9)+((U)pre_v<<10)+((U)pre_h<<12)+
                  ((U)pre_r<<13)+((U)pre_f<<14)+((U)pre_w<<18);
    w32(row,0,bits);
  }
  return 0;
}
