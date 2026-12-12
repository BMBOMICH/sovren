#!/usr/bin/env python3
"""Serial automatic-print-buffer and direct-output ordering regression gate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--output')
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    cc=ROOT/a.compiler
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-print-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td)
        def case(name,source,expected,stderr=b'',loads=None):
            src=tmp/(name+'.sov');out=tmp/name;src.write_text(source)
            p=subprocess.run([str(cc),str(src),'-o',str(out)],cwd=ROOT,capture_output=True,timeout=4)
            assert p.returncode==0,(name,'compile',p.returncode,p.stderr)
            b=out.read_bytes();phoff=struct.unpack_from('<Q',b,32)[0];ents,n=struct.unpack_from('<HH',b,54)
            load_flags=[struct.unpack_from('<I',b,phoff+i*ents+4)[0] for i in range(n) if struct.unpack_from('<I',b,phoff+i*ents)[0]==1]
            if loads is not None:assert load_flags==loads,(name,load_flags,loads)
            p=subprocess.run([str(out)],cwd=ROOT,capture_output=True,timeout=4)
            assert p.returncode==0 and p.stdout==expected and p.stderr==stderr,(name,p.returncode,len(p.stdout),p.stdout[:100],p.stderr[:100])
            rows.append({'name':name,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'image_bytes':len(b),'load_flags':load_flags,'stdout_bytes':len(expected),'stdout_sha256':hashlib.sha256(expected).hexdigest(),'pass':True})
            print('ok',name,flush=True)
        case('straight-line-floor','main:\n    print 42\n',b'42\n',loads=[5,6])
        case('dead-loop-floor','unused:\n    as long as 1\n        print 99\nmain:\n    print 42\n',b'42\n',loads=[5,6])
        loop='''main:
    i: 0
    as long as i < 200000
        print i
        i: i + 1
'''
        case('standalone-200k-integers',loop,b''.join(str(i).encode()+b'\n' for i in range(200000)),loads=[5,6])
        small=loop.replace('200000','3')
        case('loop-helper','show x:\n    print x\n'+small.replace('print i','show(i)'),b'0\n1\n2\n',loads=[5,6])
        raw='    unsafe:\n        syscall(1, 1, "raw\\n", 4, 0, 0, 0)\n'
        case('raw-write-after',small+raw,b'0\n1\n2\nraw\n')
        case('raw-write-before',small.replace('    i: 0\n',raw+'    i: 0\n'),b'raw\n0\n1\n2\n')
        case('raw-dynamic-number',(small+raw).replace('main:','main argc argv:').replace('syscall(1,','syscall(argc,'),b'0\n1\n2\nraw\n')
        case('raw-dynamic-fd',(small+raw).replace('main:','main argc argv:').replace('syscall(1, 1,','syscall(1, argc,'),b'0\n1\n2\nraw\n')
        case('raw-number-expression',(small+raw).replace('syscall(1,','syscall(0 + 1,'),b'0\n1\n2\nraw\n')
        case('stderr-independent',(small+raw).replace('syscall(1, 1,','syscall(1, 2,'),b'0\n1\n2\n',stderr=b'raw\n')
        case('write-out-order','use os/sys\n'+small+'    unsafe:\n        write_out("raw\\n")\n',b'0\n1\n2\nraw\n')
        case('zero-iterations',loop.replace('200000','0'),b'',loads=[5,6])
        case('stop-flush',small+'    stop\n',b'0\n1\n2\n')
        long='z'*18000
        case('large-string-flush',small+'    print "'+long+'"\n',b'0\n1\n2\n'+long.encode()+b'\n')
        case('large-text-flush',small+'    text: "'+long+'"\n    print text\n',b'0\n1\n2\n'+long.encode()+b'\n')
        case('mixed-literals',small.replace('        print i\n','        print i\n        print "text"\n'),b'0\ntext\n1\ntext\n2\ntext\n')
        case('value-across-literal','show x:\n    t: x * 3\n    print "text"\n    return t + x\n'+small.replace('print i','print show(i)'),b'text\n0\ntext\n4\ntext\n8\n')
        case('signed-extremes',small+'    print -9223372036854775808\n    print 9223372036854775807\n',b'0\n1\n2\n-9223372036854775808\n9223372036854775807\n')
    print(f'{len(rows)}/{len(rows)} print-buffer cases passed')
    if a.output:Path(a.output).write_text(json.dumps({'compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),'cases':rows},indent=2)+'\n')

if __name__=='__main__':main()
