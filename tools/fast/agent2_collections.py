#!/usr/bin/env python3
"""Signed radix/decimal/dictionary regressions against independent Python oracles."""
import argparse,hashlib,json,random,resource,struct,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd,data=b''):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],input=data,cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--arm64',action='store_true');ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    prefix=['qemu-aarch64'] if a.arm64 else [];cc=ROOT/('compilers/linux/arm64/compiler.arm64' if a.arm64 else a.compiler)
    readno,writeno=(63,64) if a.arm64 else (0,1);rows=[];rng=random.Random(208241)
    with tempfile.TemporaryDirectory(prefix='sov-collections-') as td:
        t=Path(td)
        def compile(name,source):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));out=t/name;p=run([*prefix,cc,src,'-o',out]);assert p.returncode==0,(name,'compile',p.returncode,p.stderr);return out
        source=f'''use sort
main:
    header: _sov_alloc(8)
    if syscall({readno},0,header,8,0,0,0) is not 8
        return 2
    n: peek_i64(header,0)
    v: _sov_heap_alloc(16 + n * 8)
    poke_i64(v,0,n)
    poke_i64(v,8,n)
    i: 0
    as long as i < n * 8
        got: syscall({readno},0,v + 16 + i,n * 8 - i,0,0,0)
        if got <= 0
            return 3
        i: i + got
    result: sx_sort(v)
    if result is not v
        return 4
    i: 0
    as long as i < n * 8
        got: syscall({writeno},1,v + 16 + i,n * 8 - i,0,0,0)
        if got <= 0
            return 5
        i: i + got
    return 0
'''
        out=compile('radix',source)
        for n in [0,1,2,15,17,127,2047,2048,2049,4096]:
            for kind in ['random','uniform','extremes','signed-duplicates']:
                if kind=='random':values=[rng.randrange(-(1<<63),1<<63) for _ in range(n)]
                elif kind=='uniform':values=[-9223372036854775808]*n
                elif kind=='extremes':values=([-(1<<63),(1<<63)-1,0,-1,1,256,-256]*((n+6)//7))[:n]
                else:values=[rng.randrange(-17,18) for _ in range(n)]
                data=struct.pack('<q',n)+b''.join(struct.pack('<q',x) for x in values)
                expected=b''.join(struct.pack('<q',x) for x in sorted(values));p=run([*prefix,out],data)
                assert p.returncode==0 and p.stdout==expected,(n,kind,p.returncode,p.stdout[:64],p.stderr)
                rows.append(dict(name=f'radix-{n}-{kind}',result_sha256=hashlib.sha256(expected).hexdigest(),passed=True))
        values=[-(1<<63),(1<<63)-1,0,-1,1]+[s*10**i+d for i in range(19) for s in (-1,1) for d in (-1,0,1) if -(1<<63)<=s*10**i+d<(1<<63)]
        values += [rng.randrange(-(1<<63),1<<63) for _ in range(300)]
        def lit(x):return str(x) if x>=0 else '0 - '+str(-x) if x>-(1<<63) else '0 - 9223372036854775807 - 1'
        source='use num\nuse dict\nmain:\n'+''.join('    print num_text('+lit(x)+')\n' for x in values)
        source+='''    d: dict_new()
    i: 0
    as long as i < 5000
        d: dict_set(d,num_text(i),i * 3 - 7)
        i: i + 1
    i: 0
    as long as i < 5000
        if i % 3 is 0
            d: dict_set(d,num_text(i),0 - i)
        i: i + 1
    print dict_len(d)
    total: 0
    i: 4999
    as long as i >= 0
        total: total + dict_get(d,num_text(i))
        i: i - 1
    print total
    print dict_has(d,"missing")
    print dict_get(d,"missing")
    print dict_has(d,"0")
    # Historical two-list representations still acquire an index lazily.
    old: list_new()
    old: list_add(old,list_new())
    old: list_add(old,list_new())
    i: 0
    as long as i < 100
        old: dict_set(old,num_text(i),i)
        i: i + 1
    print dict_len(old)
    print dict_get(old,"97")
    old: dict_set(old,"97",1234)
    print dict_get(old,"97")
    print dict_len(old)
'''
        expected=(''.join(str(x)+'\n' for x in values)+'5000\n'+str(sum(-i if i%3==0 else i*3-7 for i in range(5000)))+'\n0\n0\n1\n100\n97\n1234\n100\n').encode()
        out=compile('decimal-dict',source);p=run([*prefix,out]);assert p.returncode==0 and p.stdout==expected,('decimal-dict',p.returncode,p.stdout[-100:],p.stderr)
        rows.append(dict(name='decimal-boundaries-and-dict-growth-replacement-legacy',decimal_values=len(values),dict_operations=11800,result_sha256=hashlib.sha256(expected).hexdigest(),passed=True))
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),architecture='aarch64-qemu' if a.arm64 else 'x86-64-native',cases=rows,checks=len(rows),passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'collection cases passed',report['architecture'])
if __name__=='__main__':main()
