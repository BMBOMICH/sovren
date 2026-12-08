/* Fused exact runtime-tail predicate. kw_at tests suffix boundaries, including
 * inside identifiers; preserve that conservative behavior in comments/literals.
 * Every read stays within [p,p+n), unlike speculative keyword probes. */
static inline __attribute__((always_inline))
int compiler_runtime_suffix(I p,I begin,I end,const char *text,I length){
  if(end-begin<length)return 0;
  I at=end-length;
  for(I j=0;j<length;++j)if(r8(p,at+j)!=(B)text[j])return 0;
  return 1;
}
I k_compiler_auto_root_runtime_words(I p,I n){
  I i=0;
  while(i<n){
    if(!compiler_inline_is_wordc(r8(p,i))){++i;continue;}
    I begin=i;
    do {++i;} while(i<n&&compiler_inline_is_wordc(r8(p,i)));
    I width=i-begin;
    B first=r8(p,begin);
    if(width>=3&&(first=='r'||first=='R')&&r8(p,begin+2)=='_'){
      W prefix=(W)r8(p,begin)|((W)r8(p,begin+1)<<8)|((W)r8(p,begin+2)<<16);
      if(prefix==6255730||prefix==6247506)return 1;
    }
    if(width>=5){
      if(first=='h'&&r8(p,begin+1)=='e'&&r8(p,begin+2)=='a'&&r8(p,begin+3)=='p'&&r8(p,begin+4)=='_')return 1;
      if(first=='g'&&r8(p,begin+1)=='_'&&r8(p,begin+2)=='a'&&r8(p,begin+3)=='r'&&r8(p,begin+4)=='g')return 1;
    }
    if(width==5&&compiler_runtime_suffix(p,begin,i,"blank",5))return 1;
    if(width==11&&compiler_runtime_suffix(p,begin,i,"arena_blank",11))return 1;
    if(width==7&&compiler_runtime_suffix(p,begin,i,"SOV_OOM",7))return 1;
    switch(r8(p,i-1)){
    case '4':
      if(compiler_runtime_suffix(p,begin,i,"bounds_i64",10))return 1;
      break;
    case '8':
      if(compiler_runtime_suffix(p,begin,i,"utf8",4))return 1;
      break;
    case 'c':
      if(compiler_runtime_suffix(p,begin,i,"async",5))return 1;
      break;
    case 'd':
      if(compiler_runtime_suffix(p,begin,i,"scoped",6))return 1;
      break;
    case 'e':
      if(compiler_runtime_suffix(p,begin,i,"bounds_byte",11)||compiler_runtime_suffix(p,begin,i,"bounds_poke",11)||compiler_runtime_suffix(p,begin,i,"bounds_poke_byte",16)||compiler_runtime_suffix(p,begin,i,"closure",7)||compiler_runtime_suffix(p,begin,i,"raise",5)||compiler_runtime_suffix(p,begin,i,"slice",5)||compiler_runtime_suffix(p,begin,i,"wipe",4))return 1;
      break;
    case 'h':
      if(compiler_runtime_suffix(p,begin,i,"match",5))return 1;
      break;
    case 'l':
      if(compiler_runtime_suffix(p,begin,i,"poll",4)||compiler_runtime_suffix(p,begin,i,"syscall",7))return 1;
      break;
    case 'n':
      if(compiler_runtime_suffix(p,begin,i,"chan",4)||compiler_runtime_suffix(p,begin,i,"spawn",5))return 1;
      break;
    case 'p':
      if(compiler_runtime_suffix(p,begin,i,"keep",4))return 1;
      break;
    case 'r':
      if(compiler_runtime_suffix(p,begin,i,"iter",4))return 1;
      break;
    case 't':
      if(compiler_runtime_suffix(p,begin,i,"await",5)||compiler_runtime_suffix(p,begin,i,"struct",6)||compiler_runtime_suffix(p,begin,i,"secret",6))return 1;
      break;
    case 'y':
      if(compiler_runtime_suffix(p,begin,i,"array",5)||compiler_runtime_suffix(p,begin,i,"try",3))return 1;
      break;
    }
  }
  return 0;
}
