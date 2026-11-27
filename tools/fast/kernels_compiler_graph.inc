/* Whole-source reachability over the already validated line index.
 * The retained dce_scan is the independent byte-walk reference. Every token,
 * definition, edge, owner stamp and conservative runtime exit stays live work.
 * No input, graph, body verdict or target survives the compiler process.
 */
I k_compiler_auto_dce_scan(I n){
  I forced=need_rt;
  if(sov_tx_has_struct(n)==1){forced=1;need_rt=1;}
  pre_p=1;pre_v=3;pre_h=1;pre_r=1;pre_f=1;
  if(sov_has_sov(src,n)==1)need_rt=1;
  if(!need_rt&&compiler_inline_has_rt_word(src,n)==1)need_rt=1;
  if(NOOPT==1)return 0;
  int ascii_words=compiler_ascii_words();
  I base=arena+DCE_HASH;
  I used=r32(arena+DCE_IDS,0);
  for(I i=0;i<used;++i){
    I slot=r32(arena+DCE_IDS,4+i*4);
    w64(base,slot*32+8,0);
    w32(arena+DCE_QUEUE+65536,slot*4,0);
  }
  w32(arena+DCE_IDS,0,0);
  /* Globals already defined in source order are the only bare-word reads
   * the reference may link. A length/first-byte filter has no false negatives
   * and keeps ordinary local names, numbers and keywords out of the hash walk.
   * Hashes themselves are still the retained exact rotate/XOR algorithm. */
  volatile U global_lengths[256];
  for(I i=0;i<256;++i)global_lengths[i]=0;
  I cur=0,ent=0,roots=0,first=-1,en=0,line=0;
  for(p=0;p<n;++line){
    /* A missing/overflowed row uses the same bounded scanner as the reference.
     * Verify each row's start too: callers with a partial line table cannot
     * accidentally lend a later line end to this walk.
     */
    I le=n,k=p;
    if(line<lno&&line<LINE_MAX&&
       (line==0||r32(arena+LINE_AT,(line-1)*4)+1==(U)p)){
      I end=r32(arena+LINE_AT,line*4);
      if(end>=p&&end<n)le=end;
    }
    if(le==n)le=sov_line_end(p,n);
    I fl=r8(src,p),hs=-1,fq=-1,fe=-1,colon=-1,pq=0;
    I pend=0,ps=0,pl=0,ph=0,po=0,op=0,facts=0;
    if(fl==112&&p+7<n&&r32(src,p)==0x76697270U&&
       *(const unsigned short*)(src+p+4)==0x7461&&r8(src,p+6)==101&&
       r8(cls,r8(src,p+7))!=1)k=sov_skip_space(p+7,le);
    if(compiler_inline_kw_at(src,k,(I)"async",5)==1)k=sov_skip_space(k+5,le);
    while(k<le){
      I c=r8(src,k);
      if(r8(cls,c)==1){
        pq=1;ps=k;
        if(fq<0)fq=k;
        k=compiler_word_end(src,k+1,le,ascii_words);
        ep=k;pl=k-ps;ph=-1;
        c=k<le?r8(src,k):32;
        if(c==35)hs=k;
        pend=1;po=0;
        if(fl==32||fl==9){
          facts|=compiler_inline_dce_fact(ps,pl,n);
          if(fl==32&&fq==ps&&pl==2&&ps+10<=n&&
             r64(src,ps)==0x20676e6f6c207361UL&&
             *(const unsigned short*)(src+ps+8)==0x7361)facts|=1024;
        }
        if(fe<0)fe=k;
        if(pl==7&&r32(src,ps)==0x72646461U&&
           *(const unsigned short*)(src+ps+4)==0x6f5f&&
           r8(src,ps+6)==102)po=1;
        if((pl==7&&r32(src,ps)==0x736f6c63U&&
            *(const unsigned short*)(src+ps+4)==0x7275&&r8(src,ps+6)==101)||
           (pl==2&&*(const unsigned short*)(src+ps)==0x6e66)||
           (pl==3&&*(const unsigned short*)(src+ps)==0x6663&&r8(src,ps+2)==110)||
           (pl==5&&r32(src,ps)==0x77617073U&&r8(src,ps+4)==110))po=1;
        if(fl==32&&((global_lengths[r8(src,ps)]>>(pl&63))&1)){
          ph=compiler_inline_dce_slot(src+ps,pl);
          I node=compiler_inline_dce_findat(ph,src+ps,pl);
          if(node>=0&&r8(base,node*32+27)==1){
            en=compiler_inline_dce_add(cur,node,en);
            if(en<0)return 0;
          }
        }
        if(op==1){
          op=0;
          if(ph<0)ph=compiler_inline_dce_slot(src+ps,pl);
          I node=compiler_inline_dce_putat(ph,src+ps,pl);
          if(node<0)return 0;
          en=compiler_inline_dce_add(cur,node,en);
          if(en<0)return 0;
        }
        /* A bare address/function operand is an edge before its delimiter,
         * including addr_of(name), addr_of name, closures and spawn. */
        if(po==1)op=1;
        if(pl>4&&r32(src,ps)==1987015519U&&r8(src,ps+4)==95){
          if(ph<0)ph=compiler_inline_dce_slot(src+ps,pl);
          I node=compiler_inline_dce_putat(ph,src+ps,pl);
          if(node<0)return 0;
          *(B*)(base+node*32+24)=1;
        }
      }
      if(c==35){
        hs=k;
        if(pq==0&&k+1<n&&r8(src,k+1)==126)ent=1;
      }
      if(c!=32&&c!=9){
        pq=1;
        if(pend==1){
          pend=0;
          if(c==40){
            if(ph<0)ph=compiler_inline_dce_slot(src+ps,pl);
            I node=compiler_inline_dce_putat(ph,src+ps,pl);
            if(node<0)return 0;
            en=compiler_inline_dce_add(cur,node,en);
            if(en<0)return 0;
          }else if(po==1)op=1;
        }
      }
      if(c==58)colon=k;
      if(c==35)break;
      if(c==34||c==39){
        k=compiler_quote_span(src,k,n,1);
        if(k<n&&(r8(src,k)==34||r8(src,k)==39))++k;
      }else ++k;
    }
    if(colon>0&&fq>=0&&fe>=0&&fl!=32&&fl!=9){
      I limit=hs<0?le:hs;
      I hash=compiler_inline_dce_slot(src+fq,fe-fq);
      I node=compiler_inline_dce_putat(hash,src+fq,fe-fq);
      if(node<0)return 0;
      cur=node;
      *(B*)(base+cur*32+25)=1;
      w32(base,cur*32+28,le+1);
      if(compiler_inline_dce_spaces(src,colon+1,limit)==1){
        if(!roots){roots=1;first=cur;}
        if(ent==1){*(B*)(base+cur*32+16)=1;ent=0;}
      }else{
        *(B*)(base+cur*32+27)=1;
        global_lengths[r8(src,fq)]|=(U)1<<((fe-fq)&63);
        for(I q=colon+1;q<limit;){
          if(r8(cls,r8(src,q))==1){
            I length=compiler_word_end(src,q,limit,ascii_words)-q;
            I dep=-1;
            if((global_lengths[r8(src,q)]>>(length&63))&1)
              dep=compiler_inline_dce_findat(
                compiler_inline_dce_slot(src+q,length),src+q,length);
            if(dep>=0&&r8(base,dep*32+27)==1){
              en=compiler_inline_dce_add(cur,dep,en);
              if(en<0)return 0;
            }
            q+=length;
          }else ++q;
        }
      }
    }
    if(fl==32||fl==9){
      I old=r8(base,cur*32+17)+r8(base,cur*32+18)*256;
      old|=facts;
      *(B*)(base+cur*32+17)=old;
      *(B*)(base+cur*32+18)=old>>8;
    }
    p=le+1;
  }
  sov_gp_dce(n);
  if(!roots)return 0;
  used=r32(arena+DCE_IDS,0);
  for(I i=0;i<used;++i){
    I slot=r32(arena+DCE_IDS,4+i*4);
    if(r64(base,slot*32+8)&&r8(base,slot*32+24)==1&&
       r8(base,slot*32+25)==0)return 0;
  }
  need_rt=forced;pre_p=0;pre_v=0;pre_h=0;pre_r=0;
  U main_word=0x6e69616d;
  I main_node=compiler_inline_dce_findat(
    compiler_inline_dce_slot((I)&main_word,4),(I)&main_word,4);
  if(main_node>=0)*(B*)(base+main_node*32+16)=1;
  else if(first>=0)*(B*)(base+first*32+16)=1;
  if(saw_use==2){
    sov_dce_seed(arena+NAME_AT,21);
    sov_dce_seed(arena+NAME_AT+32,19);
    sov_dce_seed(arena+NAME_AT+64,15);
    sov_dce_seed(arena+NAME_AT+96,18);
    sov_dce_seed(arena+NAME_AT+128,9);
    sov_dce_seed(arena+NAME_AT+160,17);
    sov_dce_seed(arena+NAME_AT+192,16);
  }
  I edges=arena+DCE_EDGE;
  for(I i=0;i<en;++i){
    I from=r64(edges,i*16);
    w64(edges,i*16,r32(base,from*32+20));
    w32(base,from*32+20,i+1);
  }
  sov_dce_flood();
  sov_dce_live_scan(n);
  for(I i=0;i<used;++i){
    I slot=r32(arena+DCE_IDS,4+i*4);
    if(r64(base,slot*32+8)&&r8(base,slot*32+16)==1&&
       r8(base,slot*32+24)==1)need_rt=1;
  }
  sov_dce_runtime_roots();
  sov_dce_live_scan(n);
  psc|=8;
  return 0;
}
