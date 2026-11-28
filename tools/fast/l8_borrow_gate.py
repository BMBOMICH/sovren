#!/usr/bin/env python3
"""Native compile-time rejection and execution for the explicit borrow slice."""
import argparse, hashlib, json, re, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler');a=ap.parse_args()
    def source(lines, header='main:', before='', after='    return 0\n'):
        return header+'\n'+before+'    borrowed:\n'+''.join('        '+s+'\n' for s in lines)+after
    owner=['owner: array(u8, 2)']
    valid=owner+['owner[0]: u8(42)','first: borrow_shared(owner)','second: borrow_shared(owner)',
        'print first[0]','print second[0]','borrow_end(first)','borrow_end(second)',
        'writer: borrow_unique(owner)','writer[1]: u8(7)','borrow_end(writer)',
        'moved: borrow_move(owner)','print moved[1]']
    rejects=[
        owner+['view: borrow_shared(owner)','owner[0]: u8(1)','borrow_end(view)'],
        owner+['view: borrow_unique(owner)','print owner[0]','borrow_end(view)'],
        owner+['view: borrow_unique(owner)','other: borrow_unique(owner)'],
        owner+['view: borrow_shared(owner)','other: borrow_unique(owner)'],
        owner+['view: borrow_unique(owner)','other: borrow_shared(owner)'],
        owner+['view: borrow_shared(owner)','view[0]: u8(1)','borrow_end(view)'],
        owner+['view: borrow_shared(owner)','moved: borrow_move(owner)'],
        owner+['moved: borrow_move(owner)','print owner[0]'],
        owner+['view: borrow_shared(owner)','borrow_end(view)','print view[0]'],
        owner+['view: borrow_shared(owner)','borrow_end(view)','borrow_end(view)'],
        owner+['alias: owner'], owner+['return owner'], owner+['print owner'],
        owner+['unknown(owner)'], owner+['if 1','    print owner[0]'],
        ['print owner[0]',*owner], owner+['view: borrow_shared(owner)'],
        owner+['borrow_end(owner)'], owner+['owner: array(u8, 1)'],
        owner+['view: borrow_shared(owner)','other: borrow_shared(view)'],
    ]
    cases=[(source(valid),'42\n42\n7\n',False,[])]
    cases += [(source(lines),'',True,[]) for lines in rejects]
    cases += [(source(owner,after='    print owner[0]\n'),'',True,[]),
              (source(owner,before='    value: 1\n'),'',True,[]),
              (source(owner,header='main argc argv:'),'',True,[]),
              (source(owner),'',True,['--unsafe']),
              ('owner: 1\n'+source(owner),'',True,[]),
              ('main:\n    owner: array(u8,1)\n    view: borrow_shared(owner)\n','',True,[]),
              ('main:\n    if 1\n        x: 42\n    print x\n','42\n',False,[])]
    with tempfile.TemporaryDirectory(prefix='sov-l8-') as temporary:
        d=Path(temporary)
        for n,(text,want,reject,flags) in enumerate(cases):
            src=d/f'case{n}.sov';image=d/f'image{n}';src.write_text(text)
            p=subprocess.run([str(a.compiler.resolve()),str(src),'-o',str(image),*flags],cwd=ROOT,capture_output=True,timeout=10)
            if reject:
                assert p.returncode==2 and b'ownership or slice grammar' in p.stderr,(n,p.returncode,p.stderr)
                assert re.search(rb':\d+:\d+: error:',p.stderr),(n,p.stderr)
            else:
                assert p.returncode==0,(n,p.stderr)
                p=subprocess.run([str(image)],capture_output=True,timeout=5)
                assert (p.returncode,p.stdout.decode(),p.stderr)==(0,want,b''),(n,p.returncode,p.stdout,p.stderr)
    print(json.dumps(dict(checks=len(cases),rejections=sum(x[2] for x in cases),passed=True,
                          compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest())))
if __name__=='__main__':main()
