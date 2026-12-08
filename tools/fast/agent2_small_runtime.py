#!/usr/bin/env python3
"""Guard-page, exact-copy, header, wipe and fallback checks for short text/free."""
import argparse, hashlib, json, resource, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
HARNESS=r"""
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
uint64_t rt_base,rt_last,rt_off,rt_over_count,RT_MAGIC=3544415697643130707ull,RT_MAGIC_DEAD=3472358103605202771ull;
static uint64_t heads[20];static int rejected;static void *owned;
long _sov_block_owned(void *p){return p==owned;}
extern long smallkeep(long);
long smallkeep_slow(long v){(void)v;rejected++;return 77;}
extern char *smallcat(char *,char *);extern int smallfree(void *);
extern long smalllen(char *);extern void *smallalloc(long),*smallnum(long);
extern long dictprobe(uint64_t*,uint64_t*,char*),dictslot(uint64_t*,uint64_t*,char*);
extern void *dictset(uint64_t*,char*,uint64_t);
static void *decimal_out;
void *_sov_class_alloc(long n){if(n<2||n>20)abort();return decimal_out;}
long smalllen_slow(char *p){(void)p;rejected++;return 999;}
void *smallalloc_slow(long n){(void)n;rejected++;return (void*)123;}
void *smallnum_slow(long n){(void)n;rejected++;return (void*)123;}
long dictprobe_slow(void*a,void*b,void*c){(void)a;(void)b;(void)c;rejected++;return -777;}
long dictslot_slow(void*a,void*b,void*c){return dictprobe_slow(a,b,c);}
static uint64_t hash(const char*s){uint64_t h=1469598103934665603ull;while(*s)h=(h^(unsigned char)*s++)*1099511628211ull;return h&0x7fffffffffffffffull;}

char *smallcat_slow(char *a,char *b){(void)a;(void)b;rejected++;return (char*)123;}
int smallfree_slow(void *p){(void)p;rejected++;return 91;}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d\n",__LINE__);return 1;}}while(0)
int main(void){
 unsigned char *pool=mmap(0,4096,3,0x22,-1,0);
 unsigned char *a=mmap(0,12288,3,0x22,-1,0),*b=mmap(0,12288,3,0x22,-1,0);
 CHECK(pool!=(void*)-1&&a!=(void*)-1&&b!=(void*)-1);
 CHECK(mprotect(a,4096,0)==0&&mprotect(a+8192,4096,0)==0);
 CHECK(mprotect(b,4096,0)==0&&mprotect(b+8192,4096,0)==0);
 rt_base=(uintptr_t)heads;
 unsigned char *out=pool+64;owned=out;
 for(int la=0;la<16;la++)for(int lb=0;lb<16;lb++)for(int end=0;end<2;end++){
   char *sa=(char*)a+(end?8192-la-1:4096+17);
   char *sb=(char*)b+(end?8192-lb-1:4096+23);
   memset(sa,'a',la);sa[la]=0;memset(sb,'b',lb);sb[lb]=0;
   int k=(la+lb+1>16);memset(heads,0,sizeof(heads));heads[k]=(uintptr_t)out;
   ((uint64_t*)out)[-4]=16ull<<k;((uint64_t*)out)[-3]=k;
   ((uint64_t*)out)[-2]=0;((uint64_t*)out)[-1]=0;
   memset(out,0xa5,64);rt_last=0;rejected=0;
   char *got=smallcat(sa,sb);
   int guarded=(((uintptr_t)sa&4095)>4080)||(((uintptr_t)sb&4095)>4080);
   int cat_rejected=rejected;rejected=0;
   long len=smalllen(sa);
   CHECK(len==((((uintptr_t)sa&4095)>4080)?999:la));
   CHECK(rejected==((((uintptr_t)sa&4095)>4080)?1:0));
   rejected=cat_rejected;
   if(guarded){CHECK(got==(char*)123&&rejected==1&&out[0]==0xa5);continue;}
   CHECK(got==(char*)out&&rejected==0&&heads[k]==0&&rt_last==(uintptr_t)out);
   CHECK(((uint64_t*)out)[-1]==RT_MAGIC);
   for(int i=0;i<la;i++)CHECK(out[i]=='a');
   for(int i=0;i<lb;i++)CHECK(out[la+i]=='b');
   CHECK(out[la+lb]==0);
   for(int i=la+lb+1;i<64;i++)CHECK(out[i]==0xa5);
 }
 for(int k=0;k<2;k++){
   memset(out,0xa5,64);((uint64_t*)out)[-4]=16ull<<k;((uint64_t*)out)[-3]=k;
   ((uint64_t*)out)[-1]=RT_MAGIC;heads[k]=1234;rt_last=(uintptr_t)out;rejected=0;
   CHECK(smallfree(out)==0&&rejected==0&&heads[k]==(uintptr_t)out&&rt_last==0);
   CHECK(((uint64_t*)out)[-1]==RT_MAGIC_DEAD&&((uint64_t*)out)[-2]==1234);
   for(int i=0;i<(16<<k);i++)CHECK(out[i]==0);
   for(int i=16<<k;i<64;i++)CHECK(out[i]==0xa5);
   CHECK(smallfree(out)==91&&rejected==1);
 }
 for(int fault=0;fault<5;fault++){
   memset(out,0xa5,64);((uint64_t*)out)[-4]=16;((uint64_t*)out)[-3]=0;
   ((uint64_t*)out)[-1]=RT_MAGIC;heads[0]=0;rejected=0;
   if(fault==0)((uint64_t*)out)[-1]=0;
   if(fault==1)((uint64_t*)out)[-4]=32;
   if(fault==2)((uint64_t*)out)[-3]=2;
   if(fault==3)((uint64_t*)out)[-3]=-1;
   CHECK(smallfree(out+(fault==4))==91&&rejected==1&&heads[0]==0&&out[0]==0xa5);
 }
 rejected=0;CHECK(smallfree(0)==0&&rejected==0);
 for(int n=-1;n<=256;n++){
   int k=0;while((16<<k)<n)k++;
   memset(heads,0,sizeof(heads));heads[k]=(uintptr_t)out;
   ((uint64_t*)out)[-2]=0;((uint64_t*)out)[-1]=RT_MAGIC_DEAD;rt_last=0;rejected=0;
   CHECK(smallalloc(n)==out&&heads[k]==0&&rt_last==(uintptr_t)out&&rejected==0);
   CHECK(((uint64_t*)out)[-1]==RT_MAGIC);
 }
 rejected=0;CHECK(smallalloc(257)==(void*)123&&rejected==1);
 decimal_out=out;
 long ns[]={1,9,10,11,99,100,101,9999,10000,100000,999999999999999999L,1000000000000000000L,9223372036854775807L};
 for(unsigned i=0;i<sizeof(ns)/sizeof(*ns);i++){
   char expected[32];snprintf(expected,sizeof(expected),"%ld",ns[i]);memset(out,0xa5,64);rejected=0;
   CHECK(smallnum(ns[i])==out&&rejected==0);
   CHECK(strcmp((char*)out,expected)==0);
   for(size_t j=strlen(expected)+1;j<64;j++)CHECK(out[j]==0xa5);
 }
 for(long v=1;v<=100001;v++){
   char expected[32];snprintf(expected,sizeof(expected),"%ld",v);memset(out,0xa5,64);
   CHECK(smallnum(v)==out&&strcmp((char*)out,expected)==0);
   for(size_t j=strlen(expected)+1;j<64;j++)CHECK(out[j]==0xa5);
 }
 rejected=0;CHECK(smallnum(0)==(void*)123&&smallnum(-1)==(void*)123&&rejected==2);
 uint64_t idx[66]={64,63},ks[66]={64,0},vs[66]={64,0},d[5]={3,3,(uintptr_t)ks,(uintptr_t)vs,(uintptr_t)idx};
 char keys[32][16];
 for(int i=0;i<32;i++){
   snprintf(keys[i],16,"key-%d",i);rejected=0;
   CHECK(dictset(d,keys[i],i+1)==d&&rejected==0&&ks[1]==(uint64_t)i+1&&vs[1]==ks[1]);
   CHECK(dictprobe(idx,ks,keys[i])==i&&rejected==0);
   uint64_t at=hash(keys[i])&63;
   while(idx[at+2]&&strcmp((char*)(uintptr_t)ks[idx[at+2]+1],keys[i]))at=(at+1)&63;
   CHECK(dictslot(idx,ks,keys[i])==(long)at);
 }
 for(int i=31;i>=0;i--){
   char key[16];snprintf(key,16,"key-%d",i);
   CHECK(dictprobe(idx,ks,key)==i);
   CHECK(dictset(d,key,1000+i)==d&&vs[i+2]==(uint64_t)1000+i);
 }
 char growth_key[16]="new-key";
 CHECK(dictset(d,growth_key,777)==0&&ks[1]==32&&vs[1]==32);
 CHECK(dictprobe(idx,ks,"absent")==-1);
 /* Check the independently detected NUL extent for every short length,
    alignment and high-byte input; bytes after NUL deliberately differ. */
 for(int len=0;len<16;len++)for(int off=0;off<32;off++){
   char *key=(char*)a+4096+off,*query=(char*)b+4096+off;
   memset(key,0xa5,16);memset(query,0x5a,16);
   for(int j=0;j<len;j++)key[j]=query[j]=(char)(1+(len*37+j*53)%255);
   key[len]=query[len]=0;
   memset(idx+2,0,64*sizeof(*idx));ks[1]=vs[1]=0;
   CHECK(dictset(d,key,77)==d&&ks[1]==1&&vs[1]==1);
   CHECK(dictprobe(idx,ks,query)==0);
   CHECK(dictslot(idx,ks,query)==(long)(hash(key)&63));
   CHECK(dictset(d,query,88)==d&&ks[1]==1&&vs[1]==1&&vs[2]==88);
 }
 uint64_t old_n=ks[1];ks[0]=ks[1];
 CHECK(dictset(d,"new",777)==0&&ks[1]==old_n);ks[0]=64;
 rejected=0;CHECK(dictprobe(idx,ks,"abcdefghijklmnop")==-777&&rejected==1);
 char *end=(char*)a+8190;end[0]='x';end[1]=0;rejected=0;
 CHECK(dictprobe(idx,ks,end)==-777&&rejected==1);
 rt_base=4096;rt_off=128;
 long pubs[]={-1,0,4095,4096,4100,4223,4224,9223372036854775807L};
 for(unsigned i=0;i<sizeof(pubs)/sizeof(*pubs);i++){
   rejected=0;int inside=pubs[i]>=4096&&pubs[i]<4224;
   CHECK(smallkeep(pubs[i])==(inside?77:0)&&rejected==inside);
 }
 rt_over_count=1;rejected=0;
 CHECK(smallkeep(123)==77&&rejected==1);
 rt_over_count=0;
 owned=0;rejected=0;CHECK(smallfree(out)==91&&rejected==1);
 rt_base=0;rejected=0;CHECK(smallfree(out)==91&&rejected==1);
 munmap(a,12288);munmap(b,12288);munmap(pool,4096);puts("guarded small runtime passed");return 0;
}
"""
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;asm=(ROOT/'tools/fast/kernels_small_runtime.S').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-small-') as td:
        t=Path(td);c=t/'check.c';c.write_text(HARNESS)
        for name,src in [('native',asm),('wrong-dictionary-load-bound',asm.replace('    lea r11,[rcx+1]\n    shl r10,1\n    cmp r10,r11','    lea r11,[rcx+1]\n    lea r11,[r11+r11*2]\n    shl r10,2\n    cmp r10,r11',1)),('wrong-short-hash-seed',asm.replace('movabs r8,1469598103934665603','movabs r8,1469598103934665604',1)),('missing-block-ownership',asm.replace('    call _sov_block_owned','    mov eax,1',1)),('wrong-publication-bound',asm.replace('jge .Lkeepzero','jle .Lkeepzero',1)),('missing-overflow-ownership',asm.replace('    jne .Lkeepslow\n','    nop\n',1)),('missing-second-wipe',asm.replace('movdqu [rdi+16],xmm0','nop',1)),('missing-capacity-check',asm.replace('cmp [rdi-32],rdx','cmp rdx,rdx',1)),('missing-page-guard',asm.replace('cmp eax,4080','cmp eax,4095'))]:
            path=t/(name+'.S');path.write_text(src.replace('call _sov_dict_probe','call dictprobe')+'\n.section .text.smallkeep,\"ax\",@progbits\njmp smallkeep_slow\n.section .text.dictdispatch,"ax",@progbits\nxor eax,eax\nret\n.section .text.dictget,"ax",@progbits\nxor eax,eax\nret\n.text\njmp smallcat_slow\n.section .text.smallfree,"ax",@progbits\njmp smallfree_slow\n.section .text.smalllen,"ax",@progbits\njmp smalllen_slow\n.section .text.smallalloc,"ax",@progbits\njmp smallalloc_slow\n.section .text.smallnum,"ax",@progbits\njmp smallnum_slow\n.section .text.dictprobe,"ax",@progbits\njmp dictprobe_slow\n.section .text.dictslot,"ax",@progbits\njmp dictslot_slow\n.section .note.GNU-stack,"",@progbits\n')
            out=t/name;p=run(['gcc','-O2','-no-pie',c,path,'-o',out]);assert p.returncode==0,(name,p.stderr)
            p=run([out]);assert (p.returncode==0)==(name=='native'),(name,p.returncode,p.stdout,p.stderr)
            rows.append(dict(name=name,expected_rejection=name!='native',passed=True))
        source='''use string
main:
    unsafe:
        p: _sov_class_alloc(16)
        i: 0
        as long as i < 16
            poke_byte(p,i,123)
            i: i + 1
        _sov_free(p)
        i: 0
        sum: 0
        as long as i < 16
            sum: sum + peek_byte(p,i)
            i: i + 1
        print sum
        print _sov_class_alloc(16) is p
        a: str_cat("hello", " world")
        print str_len(a)
        _sov_free(a)
        print _sov_class_alloc(16) is a
'''
        s=t/'integration.sov';s.write_text(source);out=t/'integration'
        p=run([cc,s,'-o',out]);assert p.returncode==0,p.stderr
        p=run([out]);assert p.returncode==0 and p.stdout==b'0\n1\n11\n1\n',(p.returncode,p.stdout,p.stderr)
        rows.append(dict(name='compiled-runtime-wipe-and-last',passed=True))
        s.write_text('''use dict
main:
    unsafe:
        d: dict_new()
        i: 0
        as long as i < 17
            d: dict_set(d,"prefix" + "",i)
            i: i + 1
        d: dict_set(d,"a",1)
        d: dict_set(d,"b",2)
        d: dict_set(d,"c",3)
        d: dict_set(d,"d",4)
        d: dict_set(d,"e",5)
        d: dict_set(d,"f",6)
        d: dict_set(d,"g",7)
        d: dict_set(d,"h",8)
        d: dict_set(d,"i",9)
        d: dict_set(d,"j",10)
        d: dict_set(d,"k",11)
        d: dict_set(d,"l",12)
        d: dict_set(d,"m",13)
        d: dict_set(d,"n",14)
        d: dict_set(d,"o",15)
        print _sov_dict_set_fast(d,"p",16) is d
        print dict_get(d,"p")
'''.replace('"prefix" + ""','"prefix"'))
        p=run([cc,s,'-o',out]);assert p.returncode==0,p.stderr
        p=run([out]);assert p.returncode==0 and p.stdout==b'1\n16\n',(p.returncode,p.stdout,p.stderr)
        rows.append(dict(name='compiled-native-dictionary-success',passed=True))

        for name,edit,code in [('misaligned','_sov_free(p + 1)',71),('double','_sov_free(p)\n    _sov_free(p)',73),('magic','poke_i64(p,0 - 8,0)\n    _sov_free(p)',72),('capacity','poke_i64(p,0 - 32,32)\n    _sov_free(p)',74),('class','poke_i64(p,0 - 24,20)\n    _sov_free(p)',74)]:
            s.write_text('main:\n    unsafe:\n        p: _sov_class_alloc(16)\n        '+edit.replace('\n    ','\n        ')+'\n');p=run([cc,s,'-o',out]);assert p.returncode==0,(name,p.stderr)
            p=run([out]);assert p.returncode==code,(name,p.returncode,p.stdout,p.stderr)
            rows.append(dict(name='diagnostic-'+name,exit=code,passed=True))
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),assembly_sha256=hashlib.sha256(asm.encode()).hexdigest(),cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'short runtime/negative-control cases passed')
if __name__=='__main__':main()
