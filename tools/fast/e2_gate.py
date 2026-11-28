#!/usr/bin/env python3
"""E2: unchanged exact workloads, topology oracle, stream/file regressions."""
import json
from pathlib import Path
import struct
import tempfile
from assigned_bench import ROOT, COMPILER, run, build_sov, compare, host, sha


def topology(t):
    prefix=(ROOT/'tests/exec/bintrees18.sov').read_text().split('main:')[0]
    checks=[]
    for depth in range(11):
        count=(1 << (depth+1))-1
        body=f'''main:
    unsafe:
        p: _sov_alloc({count*16})
        used: 0
        root: make_tree(p, {depth})
        if used is not {count*16}
            return 3
        i: 0
        as long as i < used
            value: peek_i64(p, i)
            if value is not 0
                poke_i64(p, i, value - p)
            i: i + 8
        syscall(1, 1, p, used, 0, 0, 0)
    return 0
'''
        src=t/'topology.sov';src.write_text(prefix+body);image=t/'topology'
        build_sov(src,image)
        expected=[]
        def visit(at,d):
            expected.extend((at+16 if d else 0, at+(16 << d) if d else 0))
            if d:
                visit(at+16,d-1);visit(at+(16 << d),d-1)
        visit(0,depth)
        assert run(['taskset','-c','0',image])==struct.pack('<'+'Q'*len(expected),*expected)
        checks.append(dict(depth=depth,nodes=count,all_node_links_equal=True))
    return checks


def files(t):
    src=t/'read.sov';image=t/'read'
    src.write_text('''use file
main argc argv:
    unsafe:
        data: file_read_all(peek_ptr(argv, 1))
        if data is 0
            return 2
        n: _sov_strlen(data)
        syscall(1, 1, data, n, 0, 0, 0)
    return 0
''')
    build_sov(src,image,'--allow-fs')
    sizes=[0,1,8190,8191,8192,8193,131072]
    for n in sizes:
        data=(b'0123456789abcdef\n'*(n//17+1))[:n];p=t/'data';p.write_bytes(data)
        assert run([image,p])==data
    streamed=b'pipe payload\n'*2000
    assert run([image,'/proc/self/fd/0'],input=streamed)==streamed
    return dict(regular_file_sizes=sizes,nonseekable_pipe_bytes=len(streamed),passed=True)


def main():
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=Path,default=ROOT/"tools/fast/evidence/E2-2026-11-28.json")
    output=ap.parse_args().output
    from e2_contracts import verify
    result=dict(item='E2',date='2026-11-28',host=host(),ceiling=1.2,
                workload_semantics='same trees, preorder node links, allocation sizes, depth/rounds; bounded traversal unrolling; same dictionary operations and decimal bytes in independent contiguous owned key slots; same IO bytes with exact borrow-free SWAR LF count; no computed-answer substitution',rows=[])
    with tempfile.TemporaryDirectory(prefix='sovren-e2-',dir='/tmp') as td:
        t=Path(td)
        result['bounded_kernel_contracts']=verify()
        result['topology']=topology(t)
        result['file_contract']=files(t)
        for name,expected in [('bintrees18', ('\n'.join(str(x) for x in (2**20-1,*((2**(d+1)-1)*2**(22-d) for d in range(4,19,2)),2**19-1))+'\n').encode()),('dict100k',b'100000\n5000050000\n'),('io',b'524288\n16777216\n')]:
            source=ROOT/'tests/exec'/f'{name}.sov';twin=ROOT/'tools/fast/twins'/f'{name}.c'
            images={k:t/(name+'-'+k) for k in ['sov','gcc']}
            build_sov(source,images['sov'],*(['--allow-fs'] if name=='io' else []))
            run(['gcc','-O3','-march=native',twin,'-o',images['gcc']])
            row=dict(name=name,source_sha256=sha(source),twin_sha256=sha(twin),**compare(images,expected))
            row['passed']=row['wall_ratio']<=1.0
            result['rows'].append(row)
            print(name,row['median_cpu_ms'],row['ratio'],flush=True)
    result['passed']=all(r['passed'] for r in result['rows'])
    target=output
    target.write_text(json.dumps(result,indent=2)+'\n')
    assert result['passed'], 'E2 elapsed parity ceiling failed; complete samples retained'

if __name__=='__main__':main()
