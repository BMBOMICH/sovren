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

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lane',choices=('x86','arm64'),required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();constrain();before=pins()
    cc=ROOT/('compilers/linux/compiler' if a.lane=='x86' else 'compilers/linux/arm64/compiler.arm64')
    runner=[] if a.lane=='x86' else ['qemu-aarch64']
    with tempfile.TemporaryDirectory(prefix='sov-arena-api-') as td:
        source=Path(td)/'arena.sov';source.write_text(SOURCE);image=Path(td)/'arena'
        build=run([*runner,cc,source,'-o',image]);execute=None
        if build['rc']==0 and image.is_file():execute=run([*runner,image])
        good=bool(execute and (execute['rc'],execute['stdout'],execute['stderr'])==(0,EXPECTED,''))
    return report('public-arena-api',[dict(name='scope-growth-reclaim-wipe',passed=good,
        source_sha256=sha(SOURCE.encode()),build=build,execute=execute,expected_stdout=EXPECTED)],
        a.output,before,lane=a.lane,runner=runner)
if __name__=='__main__':raise SystemExit(main())
