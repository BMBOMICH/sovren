#!/usr/bin/env python3
"""Spare-capacity fixed-width buffer append versus exact byte/store-order oracles."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
HARNESS=r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
extern void *bufappend(void*,const void*,long);
static int slow;
void *bufappend_slow(void *p,const void*s,long n){(void)p;(void)s;(void)n;slow++;return (void*)123;}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d\n",__LINE__);return 1;}}while(0)
int main(void){
 prctl(PR_SET_DUMPABLE,0);
 unsigned char raw[2048],want[2048];uint64_t state=123;
 unsigned checks=0;
 for(long n=-24;n<=128;n++)for(long spare=-1;spare<=2;spare++)for(int off=-24;off<=24;off++){
  for(unsigned i=0;i<sizeof raw;i++){state=state*6364136223846793005ull+1;raw[i]=(unsigned char)(state>>32);}
  unsigned char *p=raw+256;long cap=n+8+spare;memcpy(p,&cap,8);memcpy(p+8,&n,8);
  const unsigned char *s=p+16+n+off;memcpy(want,raw,sizeof raw);
  slow=0;void *ret=bufappend(p,s,8);
  if(spare<0){CHECK(ret==(void*)123&&slow==1);}
  else {unsigned char piece[8];memcpy(piece,want+(s-raw),8);memcpy(want+256+16+n,piece,8);long len=n+8;memcpy(want+264,&len,8);CHECK(ret==p&&slow==0);}
  CHECK(!memcmp(want,raw,sizeof raw));checks++;
 }
 for(long m=-2;m<=17;m++){
  memset(raw,0xa5,sizeof raw);long cap=64,n=0;memcpy(raw+256,&cap,8);memcpy(raw+264,&n,8);memcpy(want,raw,sizeof raw);
  slow=0;void *ret=bufappend(raw+256,raw+512,m);
  if(m==0){CHECK(ret==raw+256&&slow==0);CHECK(bufappend((void*)1,(void*)1,0)==(void*)1);}
  else if(m==8){long len=8;memcpy(want+264,&len,8);CHECK(ret==raw+256&&slow==0);}
  else CHECK(ret==(void*)123&&slow==1);
  CHECK(!memcmp(raw,want,sizeof raw));checks++;
 }
 for(int k=0;k<2;k++){
  memset(raw,0xa5,sizeof raw);long cap=INT64_MAX,n=INT64_MAX-(k?15:7);memcpy(raw+256,&cap,8);memcpy(raw+264,&n,8);memcpy(want,raw,sizeof raw);slow=0;
  CHECK(bufappend(raw+256,raw+512,8)==(void*)123&&slow==1);CHECK(!memcmp(raw,want,sizeof raw));checks++;
 }
 unsigned char *map=mmap(0,12288,3,0x22,-1,0);CHECK(map!=(void*)-1);
 CHECK(!mprotect(map,4096,0)&&!mprotect(map+8192,4096,0));
 for(int shift=0;shift<32;shift++){
  unsigned char *s=map+8192-8-shift;for(int i=0;i<8;i++)s[i]=(unsigned char)(i*19+shift);
  memset(raw,0xa5,sizeof raw);long cap=64,n=32;memcpy(raw+256,&cap,8);memcpy(raw+264,&n,8);slow=0;
  CHECK(bufappend(raw+256,s,8)==raw+256&&slow==0);CHECK(!memcmp(raw+304,s,8));checks++;
 }
 munmap(map,12288);printf("%u\n",checks);return 0;
}
'''
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    asm=(ROOT/'tools/fast/kernels_small_runtime.S').read_text();asm=asm[asm.index('# Spare-capacity eight-byte append.'):]
    asm=asm.replace('.Lbaslow:'+chr(10),' .Lbaslow:'+chr(10)+' jmp bufappend_slow'+chr(10),1)
    with tempfile.TemporaryDirectory(prefix='sov-buf-append-') as td:
        t=Path(td);c=t/'oracle.c';c.write_text(HARNESS)
        for lane,source in [('native',asm),('mutant-short-copy',asm.replace('    mov [rdi+r9],r10','    mov [rdi+r9],r10d',1)),('mutant-length',asm.replace('    mov [rdi+8],r8','    nop',1)),('mutant-offset-overflow',asm.replace('    add r9,16\n    jo .Lbaslow','    add r9,16',1))]:
            ss=t/(lane+'.S');ss.write_text(source);out=t/lane;p=run(['gcc','-O2','-no-pie',c,ss,'-o',out]);assert p.returncode==0,(lane,p.stderr)
            p=run([out])
            if lane=='native':assert p.returncode==0,(lane,p.returncode,p.stderr);count=int(p.stdout)
            else:assert p.returncode!=0,(lane,'mutation survived')
            rows.append(dict(name=lane,oracle_checks=count if lane=='native' else None,passed=True))
        # Complete source fallbacks stay active for growth, other widths and
        # the second ISA. The two compiled lanes must materialize identical data.
        key='  es_bufappend: sym_find("buf_add_n",9)'
        assert core.count(key)==1
        ds=t/'disabled.sov';ds.write_text(core.replace(key,'  es_bufappend: 0',1));disabled=t/'disabled'
        p=run([cc,ds,'-o',disabled,'--unsafe','--allow-fs']);assert p.returncode==0,p.stderr
        source='''use buf
main:
    p: buf_new(16)
    p: buf_add_n(p,"abcdefgh",8)
    p: buf_add_n(p,p + 16,8)
    p: buf_add_n(p,"0123456789",10)
    p: buf_add_n(p,p + 16,8)
    p: buf_add_n(p,"x",0)
    i: 0
    as long as i < 50
        p: buf_add_n(p,"ijklmnop",8)
        i: i + 1
    print buf_len(p)
    i: 0
    as long as i < buf_len(p)
        print peek_byte(p + 16,i)
        i: i + 1
'''
        expected=b'abcdefghabcdefgh0123456789abcdefgh'+b'ijklmnop'*50
        want=(str(len(expected))+'\n'+''.join(str(x)+'\n' for x in expected)).encode()
        src=t/'case.sov';src.write_text(unsafe_tasks(source));images={}
        for lane,builder in [('native',cc),('source-fallback',disabled)]:
            out=t/('case-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(lane,p.stderr);images[lane]=out.read_bytes();p=run([out]);assert p.returncode==0 and p.stdout==want,(lane,p.returncode,p.stdout[:100],p.stderr)
            rows.append(dict(name=lane+'-materialized-growth-and-aliases',passed=True))
        assert images['native']!=images['source-fallback'],'native hook not exercised'
        # Names alone never authorize the rewrite. Exact materialized outputs
        # and image equality prove each counterexample retains its source body.
        body=(ROOT/'library/core/buf.sov').read_text().split('buf_add_n p s m:\n',1)[1].split('buf_add_str p s:\n',1)[0]
        exact='buf_add_n p s m:\n'+body
        cases=[
            ('unrelated-name','buf_add_n p s m:\n    return 708\nmain:\n    print buf_add_n(1,1,8)\n',b'708\n'),
            ('changed-body','use mem\nbuf_reserve p need:\n    return p\n'+exact.replace('    if m is 0','    if m is 0 or m is 8',1)+'main:\n    print buf_add_n(731,1,8)\n',b'731\n'),
        ]
        for symbol in ('n','p','s','m'):
            observed={'p':'p is b'}.get(symbol,symbol)
            # Each global collides with an original parameter/local binding;
            # the source-disabled compiler independently determines semantics.
            cases.append(('global-'+symbol,'use buf\n'+symbol+': 19\nmain:\n    b: buf_new(32)\n    b: buf_add_n(b,"abcdefgh",8)\n    print '+observed+'\n    print buf_len(b)\n',None))
        for name,source,expected in cases:
            src.write_text(unsafe_tasks(source));pair=[];outputs=[]
            for lane,builder in [('native',cc),('source-fallback',disabled)]:
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,p.stderr);pair.append(out.read_bytes());p=run([out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr);outputs.append(p.stdout)
            assert pair[0]==pair[1],(name,'unauthorized native rewrite')
            assert outputs[0]==outputs[1] and (expected is None or outputs[0]==expected),(name,outputs)
            rows.append(dict(name=name,passed=True))
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),checks=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(count,'exact append/alias/guard/decline cases; three rejected mutants; source fallback equal')
if __name__=='__main__':main()
