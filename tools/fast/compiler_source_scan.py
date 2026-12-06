#!/usr/bin/env python3
"""Compare bounded native scanners with generated retained source bodies."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from gen_compiler_algorithms import Lower
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
NAMES = ('is_wordc', 'str_eq', 'kw_at', 'has_rt_word', 'root_runtime_words', 'source_parens')
PRELUDE = r"""
#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
typedef long I;typedef unsigned long U;typedef unsigned int W;typedef unsigned char B;
typedef long AI __attribute__((aligned(1),may_alias));
typedef unsigned int AW __attribute__((aligned(1),may_alias));
typedef unsigned long AU __attribute__((aligned(1),may_alias));
typedef char V16 __attribute__((vector_size(16),aligned(1)));
static I cls,bad,bad_at,p3_scan_features,source_avx;
static B classes[256];
static inline B r8(I p,I q){return *(B*)(p+q);}
static inline W r32(I p,I q){return *(AW*)(p+q);}
"""
HARNESS = r"""
static unsigned seed=1729;
static unsigned rnd(void){seed^=seed<<13;seed^=seed>>17;return seed^=seed<<5;}
static unsigned long cases;
static void check(const B *bytes,I n,B *edge){
 B padded[8192];memset(padded,0,sizeof padded);memcpy(padded,bytes,n);
 B *p=edge-n;memcpy(p,bytes,n);
 I want=sov_reference_root_runtime_words((I)padded,n);
 I got=k_compiler_auto_root_runtime_words((I)p,n);
 if(got!=want){fprintf(stderr,"runtime n=%ld got=%ld want=%ld\n",n,got,want);exit(1);}++cases;
 for(I q=0;q<=n;q+=n/7+1)for(I mode=0;mode<8;++mode){
  I state=((mode&1)<<16)|(((mode&2)?34:((mode&4)?39:0))<<8)|((mode>>2)&1);
  I before=(mode&1)?2:10;
  bad=0;bad_at=0;p3_scan_features=before;
  I a=sov_reference_source_parens((I)padded,q,n,73,state),ab=bad,aa=bad_at,af=p3_scan_features;
  bad=0;bad_at=0;p3_scan_features=before;
  I b=k_compiler_auto_source_parens((I)p,q,n,73,state);
  if(a!=b||ab!=bad||aa!=bad_at||af!=p3_scan_features){
   fprintf(stderr,"parens n=%ld q=%ld mode=%ld state %ld/%ld bad %ld/%ld at %ld/%ld feature %ld/%ld\n",n,q,mode,a,b,ab,bad,aa,bad_at,af,p3_scan_features);exit(1);
  }++cases;
 }
}
int main(void){
 cls=(I)classes;
 for(I c=0;c<256;++c)classes[c]=((c>=48&&c<=57)||(c>=65&&c<=90)||(c>=97&&c<=122)||c==95||c==46)?1:0;
 B *mapping=mmap(0,12288,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(mapping==MAP_FAILED||mprotect(mapping,4096,PROT_NONE)||mprotect(mapping+8192,4096,PROT_NONE))return 2;
 B bytes[4096];const char *words[]={"rt_","RT_","heap_","g_arg","blank","arena_blank","SOV_OOM","bounds_i64","bounds_byte","bounds_poke","bounds_poke_byte","keep","match","async","await","array","poll","iter","utf8","closure","chan","try","raise","slice","spawn","struct","scoped","secret","syscall","wipe"};
 for(unsigned lane=0;lane<2;++lane){
  if(lane&&!__builtin_cpu_supports("avx2"))continue;source_avx=lane;
  for(unsigned w=0;w<sizeof(words)/sizeof(*words);++w)for(I offset=0;offset<35;++offset)for(unsigned wrap=0;wrap<6;++wrap){
   memset(bytes,' ',sizeof bytes);I n=offset;
   if(wrap&1)bytes[n++]='x';if(wrap&2)bytes[n++]='"';
   I length=strlen(words[w]);memcpy(bytes+n,words[w],length);n+=length;
   if(wrap&4)bytes[n++]='x';
   check(bytes,n,mapping+8192);
  }
  const char alphabet[]="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ .,#'\"\\\n\t()[]";
  for(unsigned i=0;i<12000;++i){
   I n=rnd()%513;for(I j=0;j<n;++j)bytes[j]=alphabet[rnd()%(sizeof alphabet-1)];
   if(i%3==0&&n>10){I pos=rnd()%(n-5);memcpy(bytes+pos,i&1?"spawn":"chan ",5);}
   check(bytes,n,mapping+8192);
  }
 }
 /* Every byte at either boundary and long cross-block words extend the
  * original retained state comparisons without changing their controls. */
 for(unsigned code=0;code<256;++code){
  for(unsigned w=0;w<sizeof(words)/sizeof(*words);++w){
   I length=strlen(words[w]);
   for(I offset=112;offset<145;offset+=16){
    memset(bytes,' ',sizeof bytes);memcpy(bytes+offset,words[w],length);
    bytes[offset-1]=(B)code;bytes[offset+length]=(B)code;
    check(bytes,offset+length+1,mapping+8192);
   }
  }
 }
 for(I length=0;length<=4096;length+=31){
  memset(bytes,'q',length);
  if(length>40)memcpy(bytes+length-36,"bounds_poke_byte",16);
  check(bytes,length,mapping+8192);
 }
 printf("%lu bounded root/delimiter state comparisons; zero native guard-page overreads\n",cases);
 return 0;
}
"""

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    core=(ROOT/'tools/fast/native_core.sov').read_text()
    reference='\n'.join(function(core,name) for name in NAMES)
    for name in NAMES:
        reference=re.sub(r'\b'+name+r'\b','reference_'+name,reference)
    signatures={m[1]:len((m[2] or '').split()) for m in re.finditer(r'^(\w+)(?: ([A-Za-z_0-9 ]+))?:$',reference,re.M)}
    lower=Lower({'cls','bad','bad_at','p3_scan_features'},signatures)
    lower.function_sources={name:function(reference,name) for name in signatures}
    bodies='\n'.join(lower.task(reference,'reference_'+name) for name in NAMES)
    declarations='\n'.join('I sov_'+name+'('+(','.join(['I']*arity) or 'void')+');' for name,arity in signatures.items())
    bodies=bodies.replace('k_compiler_auto_reference_','sov_reference_')
    helpers='static inline I compiler_inline_is_wordc(I c){return sov_reference_is_wordc(c);}\n'
    native='\n'.join((ROOT/'tools/fast'/name).read_text() for name in ('kernels_compiler_runtime_words.inc','kernels_compiler_parens.inc'))
    with tempfile.TemporaryDirectory(prefix='sov-source-scanners-') as td:
        source,image=Path(td)/'probe.c',Path(td)/'probe'
        source.write_text(PRELUDE+declarations+bodies+helpers+native+HARNESS)
        subprocess.run(['gcc','-Os','-fno-strict-aliasing','-fwrapv',source,'-o',image],check=True)
        result=subprocess.run([image],text=True,capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError((result.returncode,result.stdout,result.stderr))
    print(result.stdout,end='')
    report={'passed':True,'comparisons':int(result.stdout.split()[0]),'reference':'Generated exact retained Sovren bodies, independent state for each call','bounds':'Leading/trailing PROT_NONE pages; native root and delimiter scans end at trailing guard','source_sha256':hashlib.sha256(core.encode()).hexdigest(),'all_256_root_boundary_bytes':True,'long_cross_block_words':True}
    if args.output:args.output.write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
