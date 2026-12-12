#!/usr/bin/env python3
"""Exercise public explicit arenas, including growth and reclaimed-byte wipe."""
import argparse
from pathlib import Path
import tempfile
from common import ROOT,constrain,pins,report,run,sha

SOURCE='''use arena
use mem
main:
    unsafe:
        print arn_depth()
        arn_begin()
        print arn_depth()
        before: arn_used()
        p: mem_new(128)
        poke_byte(p,0,165)
        print arn_used() > before
        arn_end()
        print arn_used() is before
        print peek_byte(p,0)
        print arn_depth()
        arn_begin()
        arn_begin()
        print arn_depth()
        arn_end()
        print arn_depth()
        arn_end()
        print arn_depth()
        i: 0
        as long as i < 5000
            arn_begin()
            i: i + 1
        print arn_depth()
        print _sov_arena_capacity() > 4096
        as long as i > 0
            arn_end()
            i: i - 1
        print arn_depth()
        print arn_used() is before
'''
EXPECTED='0\n1\n1\n1\n0\n0\n2\n1\n0\n5000\n1\n0\n1\n'

# A list may publish storage allocated in a nested automatic arena.
PUBLICATION_SOURCE = 'use list\npublish_leaf owner tag:\n    unsafe:\n        value: _sov_alloc(80)\n        poke_i64(value,0,tag)\n        poke_i64(value,72,tag + 1)\n        _sov_list_set(owner,0,value)\n    return 0\npublish_middle owner tag:\n    unsafe:\n        scratch: _sov_alloc(96)\n        poke_i64(scratch,0,999)\n        publish_leaf(owner,tag)\n    return 0\nmain:\n    unsafe:\n        owner: list_add(list_new(),0)\n    i: 0\n    sum: 0\n    as long as i < 128\n        unsafe:\n            publish_middle(owner,i)\n            scratch: _sov_alloc(80)\n            poke_i64(scratch,0,99999)\n            value: list_get(owner,0)\n            sum: sum + peek_i64(value,0) + peek_i64(value,72)\n            list_set(owner,0,0)\n        i: i + 1\n    print sum\n    unsafe:\n        list_set(owner,0,123456)\n        print list_get(owner,0)\n        list_set(owner,0,0 - 7)\n        print list_get(owner,0)\n'

def cases():
    return [
        ('scope-growth-reclaim-wipe', SOURCE, EXPECTED),
        ('nested-list-publication', PUBLICATION_SOURCE, '16384\n123456\n-7\n'),
        ('dictionary-growth-publication', (ROOT/'tests/exec/dict100k.sov').read_text(),
         '100000\n5000050000\n'),
    ]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lane',choices=('x86','arm64'),required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();constrain();before=pins()
    cc=ROOT/('compilers/linux/compiler' if a.lane=='x86' else 'compilers/linux/arm64/compiler.arm64')
    runner=[] if a.lane=='x86' else ['qemu-aarch64']
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-arena-api-') as td:
        for name,text,expected in cases():
            source=Path(td)/'arena.sov';source.write_text(text);image=Path(td)/'arena'
            image.unlink(missing_ok=True)
            build=run([*runner,cc,source,'-o',image]);execute=None
            if build['rc']==0 and image.is_file():execute=run([*runner,image])
            good=bool(execute and (execute['rc'],execute['stdout'],execute['stderr'])==(0,expected,''))
            rows.append(dict(name=name,passed=good,source_sha256=sha(text.encode()),
                build=build,execute=execute,expected_stdout=expected))
    return report('public-arena-api',rows,a.output,before,lane=a.lane,runner=runner)
if __name__=='__main__':raise SystemExit(main())
