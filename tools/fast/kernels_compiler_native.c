/* Dense compiler passes. The retained Sovren entries are independent references.
 * No source translations, caches, runtime dependencies, vector overreads or REP.
 * ELF relocations are resolved by the compiler's ordinary data/call fixups. */
extern unsigned long __stack_chk_guard __attribute__((visibility("hidden")));
typedef long I;
typedef unsigned long U;
typedef unsigned int W;
typedef unsigned char B;
/* Byte-addressed Sovren memory permits unaligned, overlapping word access. */
typedef long AI __attribute__((aligned(1),may_alias));
typedef unsigned long AU __attribute__((aligned(1),may_alias));
typedef unsigned int AW __attribute__((aligned(1),may_alias));
typedef unsigned short AH __attribute__((aligned(1),may_alias));
#define G(name) extern I name __attribute__((visibility("hidden")))
/* Host Linux ABI for exact retained compiler helpers. Operands were already
 * evaluated in authored order by the generator; no libc or ambient state. */
static inline __attribute__((always_inline)) I compiler_host_syscall(I n,I a,I b,I c,I d,I e,I f){
  register I r10 __asm__("r10")=d;
  register I r8 __asm__("r8")=e;
  register I r9 __asm__("r9")=f;
  I result;
  __asm__ volatile("syscall" : "=a"(result) : "a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9) : "rcx","r11","memory","cc");
  return result;
}
G(P3_CFG_24576);
G(P3_CFG_32768);
G(P3_CFG_557056);
G(P3_CFG_819200);
G(P3_CFG_843776);
G(arena); G(ir_base); G(ir_vn); G(IR_VMAX); G(lir_iv_ok); G(loc_n); G(loc_t);
G(IR_LROW_AT); G(IR_SFORWARD_AT); G(IPS_TMP); G(IPS_FACT); G(IR_KNOWN_AT); G(CONST_PASS);
G(cfg_base); G(cfg_n); G(NONE32); G(task_id); G(ir_fn_start); G(ir_n);
G(ir_fail); G(IROP_MAX); G(ir_lab_base); G(ir_side_n); G(ir_fn_clen); G(ir_over);
G(IR_VDEF_AT); G(IR_VLU_AT); G(IR_ARG_AT); G(IR_ARG_PV); G(CFG_MAX);
G(lir_iv_t); G(lir_iv_f); G(lir_iv_n); G(lir_iv_v);
G(IR_VLOC_AT); G(IR_ROCC_AT); G(LIR_REGN); G(lcr_mask); G(lcr_pad);
G(lir_ip_home); G(lir_ip_hold);
G(lir_cost_ready); G(lir_cost_first); G(lir_cost_limit); G(lir_task_atomic);
extern I sov_lir_x_cnst(I,I);
extern I sov_lir_x_ivals(I,I);
extern I sov_lir_x_sr1(I,I,I);
extern I sov_lir_x_argscan(I,I);
extern I sov_lir_x_lprom(I,I,I);
extern I sov_lir_x_pprom(I,I);
extern I sov_lir_x_atomic_pprom(I,I);
extern I sov_lir_x_atomic_iprom(I,I);
extern I sov_lir_x_atomic_callrow(I);
extern I sov_lir_x_fvals(I,I);
extern I sov_lir_x_take(I,I,I,I,I);
extern I sov_lir_x_iprom(I,I);
static inline __attribute__((always_inline)) U r64(I p,I o){return *(AU*)(p+o);}
static inline __attribute__((always_inline)) W r32(I p,I o){return *(AW*)(p+o);}
static inline __attribute__((always_inline)) B r8(I p,I o){return *(B*)(p+o);}
static inline __attribute__((always_inline)) void w64(I p,I o,U v){*(AU*)(p+o)=v;}
static inline __attribute__((always_inline)) void w32(I p,I o,W v){*(AW*)(p+o)=v;}
static inline __attribute__((always_inline)) I dest(U a,U b){return (a>>48)+((b&255)<<16);}
static inline __attribute__((always_inline)) I u0(U b){return (b>>8)&16777215;}
static inline __attribute__((always_inline)) I u1(U b){return (b>>32)&16777215;}
static inline __attribute__((always_inline)) I minimum(I a,I b){return a<b?a:b;}
static inline __attribute__((always_inline)) int dominates(I a,I b){
  /* Same bounded immediate-dominator walk as lir_x_dominates. */
  if(a<0||a>=cfg_n||b<0||b>=cfg_n)return 0;
  if(r32(arena+P3_CFG_843776,a*4)!=1||r32(arena+P3_CFG_843776,b*4)!=1)return 0;
  if(a==0||a==b)return 1;
  for(I guard=0;guard<cfg_n;++guard){
    if(a==b)return 1;
    if(b==0||b==NONE32)return 0;
    b=r32(arena+P3_CFG_819200,b*4);
  }
  return 0;
}
I k_compiler_sforward(I f,I n){
  I table=arena+IR_SFORWARD_AT,top=minimum(loc_n,4096);
  for(I i=0;i<top;++i)w64(table,i*8,0);
  for(I i=f;i<n;++i){
    I p=ir_base+i*16;U a=r64(p,0),b=r64(p,8);I op=a&255;
    if(op==34)return 0;
    if(op==30||op==26){
      I slot=dest(a,b)-1;
      if(slot>=0&&slot<top){
        if(op==30)w64(table,slot*8,-1);
        else w64(table,slot*8,r64(table,slot*8)==0?i+1:(U)-1);
      }
    }
  }
  I count=0;
  for(I i=f;i<n;++i){
    I p=ir_base+i*16;U a=r64(p,0),b=r64(p,8);
    if((a&255)!=27)continue;
    I slot=u0(b)-1;
    if(slot<0||slot>=top||(r8(loc_t,slot)&8))continue;
    I st=(I)r64(table,slot*8)-1;
    if(st<f||st>=i)continue;
    I q=ir_base+st*16;
    I sb=(r64(q,0)>>24)&16777215,lb=(a>>24)&16777215;
    if(dominates(sb,lb)){
      w64(p,0,a-27+36);
      w64(p,8,(b&255)+(u0(r64(q,8))<<8));
      ++count;
    }
  }
  if(count){lir_iv_ok=0;if(CONST_PASS==1)sov_lir_x_cnst(f,n);}
  return count;
}
I k_compiler_bforward(I f,I n){
  I top=minimum(loc_n,4096),tags=arena+IPS_TMP,vals=tags+16384;
  for(I i=0;i<top;++i)w32(tags,i*4,0);
  for(I i=f;i<n;++i)if((r64(ir_base+i*16,0)&255)==34)return 0;
  I gen=1,prev=-1,count=0;
  for(I i=f;i<n;++i){
    I p=ir_base+i*16;U a=r64(p,0),b=r64(p,8);I op=a&255,block=(a>>24)&16777215;
    if(op==1){
      int keep=0;
      if(block>=0&&block<cfg_n){
        I edge=r32(arena+P3_CFG_24576,block*4);
        if(edge!=NONE32&&r32(arena+P3_CFG_557056,edge*4)==(U)NONE32&&r32(arena+P3_CFG_32768,edge*4)==prev)keep=1;
      }
      if(!keep)++gen;
    }
    if(op==26||op==30){
      I slot=dest(a,b)-1;
      if(slot>=0&&slot<top){w32(tags,slot*4,gen);w32(vals,slot*4,op==26?u0(b):0);}
    }
    if(op==27){
      I slot=u0(b)-1;
      if(slot>=0&&slot<top&&!(r8(loc_t,slot)&8)&&r32(tags,slot*4)==gen){
        I value=r32(vals,slot*4);
        if(value>0){w64(p,0,a-27+36);w64(p,8,(b&255)+(value<<8));++count;}
      }
    }
    prev=block;
  }
  if(count){lir_iv_ok=0;if(CONST_PASS==1)sov_lir_x_cnst(f,n);}
  return count;
}
I k_compiler_sr(I f,I n);
G(lir_sr_slot); G(lir_sr_scale); G(lir_sr_guard);
I k_compiler_sr(I f,I n){
  if(n<=f)return 0;
  sov_lir_x_ivals(f,n);
  lir_sr_slot=-1;lir_sr_scale=0;lir_sr_guard=0;
  for(I i=f;i<n;++i){
    I p=ir_base+i*16,op=r64(p,0)&255;
    if(op==1||op==39||op==40||op==41||op==26){lir_sr_slot=-1;lir_sr_guard=0;}
    if(op==46)sov_lir_x_sr1(i,r64(p,8),2);
    if(op==47)sov_lir_x_sr1(i,r64(p,8),3);
  }
  return 0;
}
static inline __attribute__((always_inline)) int iscall(I op){
  return op>=0&&op<64&&(((U)2017614832353673216>>op)&1);
}
static inline __attribute__((always_inline)) int defs(I op){
  return op<64&&(((U)288057151161630712>>op)&1);
}
I k_compiler_alloc(I f,I n,I features){
  lir_cost_ready=0;lir_cost_first=f;lir_cost_limit=n;
  lcr_mask=0;lcr_pad=0;
  sov_lir_x_ivals(f,ir_n);sov_lir_x_argscan(f,n);
  I top=minimum(ir_vn+1,IR_VMAX);
  for(I i=0;i<=top;++i)w32(arena+IR_VLOC_AT,i*4,0);
  for(I r=0;r<LIR_REGN;++r)w64(arena+IR_ROCC_AT,r*8,0);
  sov_lir_x_lprom(f,n,features);
  if(lir_task_atomic==1)sov_lir_x_atomic_pprom(f,n);else sov_lir_x_pprom(f,n);
  if(lir_task_atomic==1){for(I promoted=0;promoted<5;++promoted)if(!sov_lir_x_atomic_iprom(f,n))break;}
  sov_lir_x_fvals(f,n);
  I nc=f;
  while(nc<n&&!(lir_task_atomic?sov_lir_x_atomic_callrow(nc):iscall(r64(ir_base+nc*16,0)&255)))++nc;
  I expire=f;
  for(I i=f;i<n;++i){
    while(nc<i){++nc;while(nc<n&&!(lir_task_atomic?sov_lir_x_atomic_callrow(nc):iscall(r64(ir_base+nc*16,0)&255)))++nc;}
    I p=ir_base+i*16;U a=r64(p,0),b=r64(p,8);I op=a&255;
    if(i>=expire){
      expire=n;
      for(I r=0;r<LIR_REGN;++r){
        I o=r64(arena+IR_ROCC_AT,r*8);
        if(o>0){
          I until=((I)r32(arena+IR_VLU_AT,o*4)-1)+1;
          if(until<=i)w64(arena+IR_ROCC_AT,r*8,0);
          else if(until<expire)expire=until;
        }
      }
    }
    I d=dest(a,b);
    if(d>0&&d<=top&&op!=30&&defs(op)){
      I end=((I)r32(arena+IR_VLU_AT,d*4)-1);
      if(end>i){
        sov_lir_x_take(i,d,end,n,nc);
        if(end+1<expire)expire=end+1;
      }
    }
  }
  lir_ip_home=0;lir_ip_hold=0;
  if(((U)features&((U)1<<61))&&lir_task_atomic==0&&!((U)features&((U)1<<34)))sov_lir_x_iprom(f,n);
  return 0;
}

/* Front-end scalar hot paths. Exact source bounds, bit patterns and metadata. */
G(src);G(cls);G(slen);G(ep);G(eend);G(epos);G(ex_k);G(bad);
G(code);G(clen);G(dbuf);G(id_t);G(psn);G(psn_n);G(unres_n);G(unres_p);G(unres_id);G(bad_at);
G(ir_cur);G(cfg_cur);G(TW_I64);G(TW_F64);G(F_SIDE);G(F_WRAP);G(F_SIGN);
G(dm0);G(dm1);G(dm2);G(dm3);G(spill_hi);
extern I sov_skip_space(I,I);
extern I sov_expr_lvl(I);
extern I sov_unary_expr(void);
extern I sov_apply_op(I,I);
extern I sov_quote_end(I,I);
extern I sov_dstrz(I,I);
extern I sov_lea_data(I);
extern I sov_num_scan(I,I);
extern I sov_fnum_len(I,I);
extern I sov_fnum_at(I,I);
extern I sov_mov_imm(I);
extern I sov_word_len(I,I);
extern I sov_addr_name(I,I);
extern I sov_do_call(I,I);
extern I sov_load_name(I,I);
extern I sov_primary(void);
extern I sov_p3_loc_find(I,I);
extern I sov_ld_lod(I);
extern I sov_sym_find(I,I);
extern I sov_kind_of(I);
extern I sov_val_of(I);
extern I sov_ld_abs(I);
extern I sov_p3_ir_row(I,I,I,I,I,I,I);
extern I sov_ir_const_i(I);
extern I sov_ir_const_f(I);
extern I sov_ir_side_add(I);
extern I sov_ir_rec_un(I,I);
static inline __attribute__((always_inline)) void space(void){
  if(r8(cls,r8(src,ep))==3)ep=sov_skip_space(ep,eend);
}
static inline __attribute__((always_inline)) int word2(I q,unsigned v){
  return q>=0&&q+2<=slen&&*(unsigned short*)(src+q)==v&&r8(cls,r8(src,q+2))!=1;
}
static inline __attribute__((always_inline)) int word3(I q,unsigned v){
  return q>=0&&q+3<=slen&&(*(unsigned short*)(src+q)|(r8(src,q+2)<<16))==v&&r8(cls,r8(src,q+3))!=1;
}
static inline __attribute__((always_inline)) int word4(I q,unsigned v){
  return q>=0&&q+4<=slen&&r32(src,q)==v&&r8(cls,r8(src,q+4))!=1;
}
static inline __attribute__((always_inline)) int word5(I q,U v){
  return q>=0&&q+5<=slen&&(r32(src,q)|((U)r8(src,q+4)<<32))==v&&r8(cls,r8(src,q+5))!=1;
}
static inline __attribute__((always_inline)) int word7(I q,U v){
  return q>=0&&q+7<=slen&&(r32(src,q)|((U)*(unsigned short*)(src+q+4)<<32)|((U)r8(src,q+6)<<48))==v&&r8(cls,r8(src,q+7))!=1;
}
static inline __attribute__((always_inline)) I probe_op(void){
  I c=r8(src,ep);
  switch(c){
  case 43:return 432;
  case 45:return r8(src,ep+1)==62?0:433;
  case 42:return 498;
  case 47:return 499;
  case 37:return 500;
  case 38:return 461;
  case 124:return 395;
  case 94:return 396;
  case 60:return r8(src,ep+1)==61?615:r8(src,ep+1)==60?750:361;
  case 62:return r8(src,ep+1)==61?616:r8(src,ep+1)==62?751:362;
  case 61:return r8(src,ep+1)==61?614:356;
  case 33:return r8(src,ep+1)==61?613:0;
  case 111:return word2(ep,0x726f)?545:0;
  case 97:return word3(ep,0x646e61)?834:0;
  case 105:if(word2(ep,0x7369))return word3(ep+3,0x746f6e)?1635:612;
  }
  return 0;
}
I k_compiler_exprevel(I level){
  if(level>7)return sov_unary_expr();
  space();epos=ep;sov_unary_expr();
  for(;;){
    space();
    if(ep>=eend)return 0;
    I value=probe_op();
    if(value==0||((value>>5)&7)<level)return 0;
    ep+=(value>>8)&7;
    sov_apply_op(value&31,(value>>5)&7);
  }
}
I k_compiler_primary(void){
  ex_k=0;space();
  while(word2(ep,0x7361)){
    ep+=2;space();
    if(word4(ep,0x74786574))ep+=4;
    if(word3(ep,0x727470))ep+=3;
    space();
  }
  I c=r8(src,ep);
  if(c==40){
    ++ep;sov_expr_lvl(1);space();
    if(r8(src,ep)==41)++ep;
    return 0;
  }
  if(c==39||c==34){
    I end=sov_quote_end(ep,eend);
    I off=sov_dstrz(ep+1,end-ep-1);
    ep=end+1;sov_lea_data(off);return 0;
  }
  if(c>=48&&c<=57){
    I start=ep,value=sov_num_scan(ep,eend),floating=0;
    if(ep<eend){c=r8(src,ep);if(c==46||c==101||c==69)floating=sov_fnum_len(start,eend);}
    if(floating>0){value=sov_fnum_at(start,eend);ep=start+floating;ex_k=1;}
    sov_mov_imm(value);return 0;
  }
  if(r8(cls,c)!=1){bad=1;sov_mov_imm(0);return 0;}
  I start=ep,length=sov_word_len(ep,eend);
  ep+=length;epos=start;
  if(word7(start,0x666f5f72646461UL)){
    space();I n=sov_word_len(ep,eend);sov_addr_name(ep,n);ep+=n;return 0;
  }
  if(word5(start,0x6b6e616c62UL)){sov_lea_data(sov_dstrz(ep,0));return 0;}
  space();
  return r8(src,ep)==40?sov_do_call(start,length):sov_load_name(start,length);
}
I k_compiler_unary(void){
  space();
  if(r8(src,ep)==45&&r8(src,ep+1)!=62){
    ++ep;sov_unary_expr();
    if(ex_k&1){
      I fv=ir_cur,fs=sov_ir_const_i((I)((U)1<<63));
      sov_p3_ir_row(12,TW_I64,0,-2,fv,fs,cfg_cur);
      *(B*)(code+clen)=72;*(B*)(code+clen+1)=186;
      w64(code,clen+2,(U)1<<63);clen+=10;
      *(B*)(code+clen)=72;*(B*)(code+clen+1)=49;*(B*)(code+clen+2)=208;clen+=3;
      return 0;
    }
    sov_ir_rec_un(37,TW_I64);w32(code,clen,14219080);clen+=3;return 0;
  }
  return sov_primary();
}
I k_compiler_loadname(I start,I length){
  I slot=sov_p3_loc_find(src+start,length);
  if(slot>=0){
    sov_ld_lod(slot);
    I b=r8(loc_t,slot);ex_k=((b>>1)&1)+(b&240);return 0;
  }
  I id=sov_sym_find(src+start,length);
  if(id>0&&sov_kind_of(id)==3){
    if(r8(id_t,id)==1){sov_lea_data(r64(dbuf,sov_val_of(id)));ex_k=0;return 0;}
    sov_ld_abs(sov_val_of(id));
    I b=r8(id_t,id);ex_k=((b>>1)&1)+(b&240);return 0;
  }
  if(task_id>0){
    if(unres_n==0){unres_p=src+start;unres_n=length;unres_id=id;}
    if(bad_at==0)bad_at=epos;
    if(psn_n<255){w64(psn,psn_n*8,task_id);++psn_n;}
  }
  if(task_id==0)bad=1;
  sov_mov_imm(0);return 0;
}
I k_compiler_movimm(I value){
  if(ex_k==1)sov_ir_const_f(value);else sov_ir_const_i(value);
  if(value>=0&&value<2147483647){
    w64(code,clen,12633928|((U)value<<24));clen+=7;return 0;
  }
  w32(code,clen,47176);clen+=2;w64(code,clen,value);clen+=8;return 0;
}
extern I sov_ir_const_seen(I);
extern I sov_ir_const_note(I,I);
I k_compiler_consti(I value){
  I v=sov_ir_const_seen(value);
  if(v>=0)return v;
  if(value>=0&&value<16777214)v=sov_p3_ir_row(31,TW_I64,0,-2,value,-1,cfg_cur);
  if(v<0){I side=sov_ir_side_add(value);v=sov_p3_ir_row(31,TW_I64,F_SIDE,-2,-1,side,cfg_cur);}
  if(v>=0&&v+1<=IR_VMAX&&value>=0&&value<16777214)w64(arena+IR_KNOWN_AT,(v+1)*8,value);
  return sov_ir_const_note(value,v);
}
I k_compiler_constf(I value){
  I side=sov_ir_side_add(value);
  return sov_p3_ir_row(32,TW_F64,F_SIDE,-2,-1,side,cfg_cur);
}
I k_compiler_ldlod(I slot){
  I tw=(r8(loc_t,slot)&2)?TW_F64:TW_I64;
  sov_p3_ir_row(27,tw,0,-2,slot,-1,cfg_cur);
  I d=-(slot+1)*8;
  if(slot==0&&dm0==0){w32(code,clen,14190920);clen+=3;return 0;}
  if(slot==1&&dm1==0){w32(code,clen,14715212);clen+=3;return 0;}
  if(slot==2&&dm2==0){w32(code,clen,15239500);clen+=3;return 0;}
  if(slot==3&&dm3==0){w32(code,clen,15763788);clen+=3;return 0;}
  if(slot>spill_hi)spill_hi=slot;
  if(slot<16){w64(code,clen,4557640|((U)(d&255)<<24));clen+=4;return 0;}
  w64(code,clen,8751944|((U)d<<24));clen+=7;return 0;
}

/* Body identity only selects a maintained native algorithm. Mutants, traces
 * and unrelated same-name tasks keep their actual source implementation. */
G(n_dpos);G(LINE_AT);G(LINE_MAX);
extern I sov_native_spanok(I,I,I);
I k_compiler_bodyok(I id,I count,I expected){
  I line=r32(n_dpos,id*4);
  if(line<1||line>=LINE_MAX)return 0;
  return sov_native_spanok(r32(arena+LINE_AT,(line-1)*4)+1,count,expected);
}
/* Bounded baseline-SSE2 scans inline into maintained frontend walks.
 * Exact retained scanner bodies remain transitive dependency guards. */
typedef char V16 __attribute__((vector_size(16),aligned(1),may_alias));
static inline __attribute__((always_inline)) I compiler_source_maybe_sugar(I p,I q,I z){
  const V16 semi={59,59,59,59,59,59,59,59,59,59,59,59,59,59,59,59};
  const V16 arrow={62,62,62,62,62,62,62,62,62,62,62,62,62,62,62,62};
  for(;q+16<=z;q+=16){
    V16 v=*(const V16*)(p+q);
    if(__builtin_ia32_pmovmskb128((v==semi)|(v==arrow)))return 1;
  }
  for(;q<z;++q)if(r8(p,q)==59||r8(p,q)==62)return 1;
  return 0;
}
static inline __attribute__((always_inline)) I compiler_source_lf(I p,I lo,I n){
  const V16 lf={10,10,10,10,10,10,10,10,10,10,10,10,10,10,10,10};
  for(;lo+16<=n;lo+=16){
    unsigned bits=(unsigned)__builtin_ia32_pmovmskb128(*(const V16*)(p+lo)==lf);
    if(bits)return lo+__builtin_ctz(bits);
  }
  for(;lo<n;++lo)if(r8(p,lo)==10)return lo;
  return n;
}
static inline __attribute__((always_inline)) I compiler_quote_span(I p,I a,I n,I stopline){
  B quote=r8(p,a);
  I i=a+1;
  const V16 q={quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote,quote};
  const V16 slash={92,92,92,92,92,92,92,92,92,92,92,92,92,92,92,92};
  const V16 lf={10,10,10,10,10,10,10,10,10,10,10,10,10,10,10,10};
  while(i<n){
    if(i+16<=n){
      V16 v=*(const V16*)(p+i),hit=(v==q)|(v==slash);
      if(stopline==1)hit|=(v==lf);
      unsigned bits=(unsigned)__builtin_ia32_pmovmskb128(hit);
      if(!bits){i+=16;continue;}
      i+=__builtin_ctz(bits);
    }
    B c=r8(p,i);
    if(stopline==1&&c==10)return i;
    if(c==92){
      if(stopline==1&&(i+1>=n||r8(p,i+1)==10))return i+1;
      i+=2;
    }else{
      if(c==quote)return i;
      ++i;
    }
  }
  return i;
}
/* Maintained literal instruction bytes need no hexadecimal decode at run
 * time. Exact emit_hex body guards protect every specialized literal call. */
static inline __attribute__((always_inline)) I compiler_emit_raw(I p,I n){
  I i=0;
  for(;i+4<=n;i+=4){w32(code,clen,r32(p,i));clen+=4;}
  for(;i<n;++i){*(B*)(code+clen)=r8(p,i);++clen;}
  return 0;
}
/* Check the actual class table once before using the packed ASCII extent
 * scan. Nonstandard user-defined class tables retain exact byte lookup. */
static inline __attribute__((always_inline)) int compiler_ascii_words(void){
  for(unsigned c=0;c<256;++c){
    unsigned lower=c|32;
    int word=(lower>=97&&lower<=122)||(c>=48&&c<=57)||c==95;
    if((r8(cls,c)==1)!=word)return 0;
  }
  return 1;
}
static inline __attribute__((always_inline))
I compiler_word_end(I p,I k,I n,int standard){
  if(standard){
    const V16 fold={32,32,32,32,32,32,32,32,32,32,32,32,32,32,32,32};
    const V16 alow={96,96,96,96,96,96,96,96,96,96,96,96,96,96,96,96};
    const V16 ahigh={123,123,123,123,123,123,123,123,123,123,123,123,123,123,123,123};
    const V16 dlow={47,47,47,47,47,47,47,47,47,47,47,47,47,47,47,47};
    const V16 dhigh={58,58,58,58,58,58,58,58,58,58,58,58,58,58,58,58};
    const V16 under={95,95,95,95,95,95,95,95,95,95,95,95,95,95,95,95};
    while(k+16<=n){
      V16 v=*(const V16*)(p+k),lower=v|fold;
      V16 word=((lower>alow)&(lower<ahigh))|((v>dlow)&(v<dhigh))|(v==under);
      unsigned invalid=(~(unsigned)__builtin_ia32_pmovmskb128(word))&65535;
      if(invalid)return k+__builtin_ctz(invalid);
      k+=16;
    }
  }
  while(k<n&&r8(cls,r8(p,k))==1)++k;
  return k;
}
/* Decode only complete, guarded AVX2 groups. The generated scalar tail
 * retains exact invalid-alphabet, short-capacity and canonical-tail behavior. */
extern I source_avx;
static inline __attribute__((always_inline)) I compiler_b64_bulk(I p,I n,I out,I cap){
  if(source_avx!=1 || n<32 || cap<24)return 0;
  if((U)out-(U)p<(U)n || (U)p-(U)out<(U)cap)return 0;
  I groups=n/32;if(groups>cap/24)groups=cap/24;
  I consumed;
  __asm__ volatile(
    ".intel_syntax noprefix\n\t"
    "xor eax,eax\n\t"
    "mov ecx,64\n\tvmovd xmm8,ecx\n\tvpbroadcastb ymm8,xmm8\n\t"
    "mov ecx,91\n\tvmovd xmm9,ecx\n\tvpbroadcastb ymm9,xmm9\n\t"
    "mov ecx,96\n\tvmovd xmm10,ecx\n\tvpbroadcastb ymm10,xmm10\n\t"
    "mov ecx,123\n\tvmovd xmm11,ecx\n\tvpbroadcastb ymm11,xmm11\n\t"
    "mov ecx,47\n\tvmovd xmm12,ecx\n\tvpbroadcastb ymm12,xmm12\n\t"
    "mov ecx,58\n\tvmovd xmm13,ecx\n\tvpbroadcastb ymm13,xmm13\n\t"
    "mov ecx,43\n\tvmovd xmm14,ecx\n\tvpbroadcastb ymm14,xmm14\n\t"
    "1:\n\tvmovdqu ymm0,[rdi]\n\t"
    "vpcmpgtb ymm1,ymm0,ymm8\n\tvpcmpgtb ymm7,ymm9,ymm0\n\tvpand ymm1,ymm1,ymm7\n\t"
    "vpcmpgtb ymm2,ymm0,ymm10\n\tvpcmpgtb ymm7,ymm11,ymm0\n\tvpand ymm2,ymm2,ymm7\n\t"
    "vpcmpgtb ymm3,ymm0,ymm12\n\tvpcmpgtb ymm7,ymm13,ymm0\n\tvpand ymm3,ymm3,ymm7\n\t"
    "vpcmpeqb ymm4,ymm0,ymm14\n\tvpcmpeqb ymm5,ymm0,ymm12\n\t"
    "vpor ymm6,ymm1,ymm2\n\tvpor ymm6,ymm6,ymm3\n\tvpor ymm6,ymm6,ymm4\n\tvpor ymm6,ymm6,ymm5\n\t"
    "vpmovmskb ecx,ymm6\n\tcmp ecx,-1\n\tjne 3f\n\t"
    "mov ecx,65\n\tvmovd xmm7,ecx\n\tvpbroadcastb ymm7,xmm7\n\tvpsubb ymm6,ymm0,ymm7\n\tvpand ymm6,ymm6,ymm1\n\t"
    "mov ecx,71\n\tvmovd xmm7,ecx\n\tvpbroadcastb ymm7,xmm7\n\tvpsubb ymm7,ymm0,ymm7\n\tvpand ymm2,ymm2,ymm7\n\tvpor ymm6,ymm6,ymm2\n\t"
    "mov ecx,4\n\tvmovd xmm7,ecx\n\tvpbroadcastb ymm7,xmm7\n\tvpaddb ymm7,ymm0,ymm7\n\tvpand ymm7,ymm7,ymm3\n\tvpor ymm6,ymm6,ymm7\n\t"
    "mov ecx,62\n\tvmovd xmm7,ecx\n\tvpbroadcastb ymm7,xmm7\n\tvpand ymm4,ymm4,ymm7\n\tvpor ymm6,ymm6,ymm4\n\t"
    "mov ecx,63\n\tvmovd xmm7,ecx\n\tvpbroadcastb ymm7,xmm7\n\tvpand ymm5,ymm5,ymm7\n\tvpor ymm6,ymm6,ymm5\n\t"
    "mov ecx,0x01400140\n\tvmovd xmm7,ecx\n\tvpbroadcastd ymm7,xmm7\n\tvpmaddubsw ymm6,ymm6,ymm7\n\t"
    "mov ecx,0x00011000\n\tvmovd xmm7,ecx\n\tvpbroadcastd ymm7,xmm7\n\tvpmaddwd ymm6,ymm6,ymm7\n\t"
    "vbroadcasti128 ymm7,[rip+4f]\n\tvpshufb ymm6,ymm6,ymm7\n\t"
    "vmovq [rsi],xmm6\n\tvpextrd [rsi+8],xmm6,2\n\tvextracti128 xmm7,ymm6,1\n\t"
    "vmovq [rsi+12],xmm7\n\tvpextrd [rsi+20],xmm7,2\n\t"
    "add rdi,32\n\tadd rsi,24\n\tadd rax,32\n\tdec rdx\n\tjnz 1b\n\tjmp 2f\n\t"
    "3:\n\t"
    "2:\n\tvzeroupper\n\tjmp 5f\n\t"
    "4:\n\t.byte 2,1,0,6,5,4,10,9,8,14,13,12,255,255,255,255\n\t"
    "5:\n\t.att_syntax prefix\n\t"
    : "=a"(consumed),"+D"(p),"+S"(out),"+d"(groups)
    : : "rcx","cc","memory","ymm0","ymm1","ymm2","ymm3","ymm4","ymm5","ymm6","ymm7","ymm8","ymm9","ymm10","ymm11","ymm12","ymm13","ymm14");
  return consumed;
}


/* Keep syscall evaluation at the language's ordered call boundary. */
static inline __attribute__((always_inline)) I compiler_syscall(I nr,I a,I b,I c,I d,I e,I f){
  register I x10 __asm__("r10")=d;
  register I x8 __asm__("r8")=e;
  register I x9 __asm__("r9")=f;
  I result;
  __asm__ volatile("syscall" : "=a"(result) : "0"(nr),"D"(a),"S"(b),"d"(c),"r"(x10),"r"(x8),"r"(x9) : "rcx","r11","cc","memory");
  return result;
}
/* Candidate scanning needs only baseline SSE2, including on the scalar/AVX-off
 * lane. Extra candidates are harmless; exact word boundaries and retained
 * predicates make the final decision. Every load stays within the input. */
G(psc); G(cls); G(lno); G(LINE_MAX);
extern I sov_source_lf(I,I,I),sov_quote_span(I,I,I,I),sov_intrinsic_id(I,I);
static inline __attribute__((always_inline)) I compiler_mark_next(I p,I i,I n){
  const V16 hash={35,35,35,35,35,35,35,35,35,35,35,35,35,35,35,35};
  const V16 quote={34,34,34,34,34,34,34,34,34,34,34,34,34,34,34,34};
  const V16 single={39,39,39,39,39,39,39,39,39,39,39,39,39,39,39,39};
  const V16 a={97,97,97,97,97,97,97,97,97,97,97,97,97,97,97,97};
  const V16 c={99,99,99,99,99,99,99,99,99,99,99,99,99,99,99,99};
  const V16 e={101,101,101,101,101,101,101,101,101,101,101,101,101,101,101,101};
  const V16 r={114,114,114,114,114,114,114,114,114,114,114,114,114,114,114,114};
  const V16 s={115,115,115,115,115,115,115,115,115,115,115,115,115,115,115,115};
  const V16 t={116,116,116,116,116,116,116,116,116,116,116,116,116,116,116,116};
  const V16 w={119,119,119,119,119,119,119,119,119,119,119,119,119,119,119,119};
  const V16 under={95,95,95,95,95,95,95,95,95,95,95,95,95,95,95,95};
  /* A second byte rejects unrelated identifier heads. Retain all quote and
   * comment events; exact token boundaries and full spellings still decide.
   * The shifted load needs seventeen available bytes, including at a guard. */
  for(;i+17<=n;i+=16){
    V16 v=*(const V16*)(p+i),next=*(const V16*)(p+i+1);
    V16 hit=(v==hash)|(v==quote)|(v==single)|
      ((v==under)&((next==s)|(next==r)))|
      ((v==s)&((next==c)|(next==e)))|
      ((v==w)&(next==r))|((v==a)&(next==t));
    unsigned bits=(unsigned)__builtin_ia32_pmovmskb128(hit);
    if(bits)return i+__builtin_ctz(bits);
  }
  for(;i<n;++i){
    B c=r8(p,i);
    if((c&171)==35||c==34||c==97||c==95)return i;
  }
  return n;
}
static inline __attribute__((always_inline)) I compiler_sov_mark(I p,I n){
  I i=0;
  while((i=compiler_mark_next(p,i,n))<n){
    B c=r8(p,i);
    if(c==35){i=compiler_source_lf(p,i,n);continue;}
    if(c==34||c==39){
      I q=c;i=compiler_quote_span(p,i,n,1);
      if(i<n&&r8(p,i)==q)++i;
      continue;
    }
    if((c==95||c==115||c==119||c==97)&&(i==0||r8(cls,r8(p,i-1))!=1)){
      I k=i+1;
      while(k<n&&r8(cls,r8(p,k))==1)++k;
      I w=k-i,keep=0,id;
      if(c==95&&w>=4){
        if(w>=5&&r32(p,i)==1987015519U&&r8(p,i+4)==95)keep=1;
        if(r32(p,i)==2002874975U)keep=1;
      }
      if(c==115&&w==6&&r32(p,i)==1919116659U&&r8(p,i+4)==101&&r8(p,i+5)==116)keep=1;
      if(c==115&&w==6&&r32(p,i)==1886348147U&&r8(p,i+4)==101&&r8(p,i+5)==100)keep=1;
      if(c==119&&w>=5&&r32(p,i)==1885434487U&&r8(p,i+4)==95){
        id=sov_intrinsic_id(i,w);if(id<40||id>42)keep=1;
      }
      if(c==97&&w>=7&&r32(p,i)==1836020833U&&r8(p,i+4)==105&&r8(p,i+5)==99&&r8(p,i+6)==95){
        id=sov_intrinsic_id(i,w);if(id<30||id>35)keep=1;
      }
      if(keep){psc|=2;return 0;}
      i=k;
    }else{
      ++i;
      if(r8(cls,c)==1)while(i<n&&r8(cls,r8(p,i))==1)++i;
    }
  }
  return 0;
}

/* The seed retains the full portable decoder. In an installed compiler the
 * exact guarded initializer consumes a bounded table sharing immutable text.
 * Relocations are reapplied on every emission; no translated input is cached. */
extern I sov_native_installed(void);
extern I sov_native_init_installed(I);
I k_compiler_installedinit(void){
  return sov_native_init_installed(sov_native_installed());
}

#include "kernels_compiler_algorithms.inc"
