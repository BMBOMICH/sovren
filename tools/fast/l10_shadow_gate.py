#!/usr/bin/env python3
"""Executable contract for task bindings, global updates, and shadowing."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[2]
C=R/'compilers/linux/compiler'
CASES=[
 ('parameter_global','value: 7\nf value:\n    value: value + 1\n    return value\nmain:\n    print f(41)\n    print value\n','42\n7\n'),
 ('local_task','answer:\n    return 42\nmain:\n    answer: 9\n    print answer\n    print answer()\n','9\n42\n'),
 ('parameter_task','answer:\n    return 42\nf answer:\n    return answer + answer()\nmain:\n    print f(8)\n','50\n'),
 ('global_update','counter: 7\ninc:\n    counter: counter + 1\nmain:\n    inc()\n    print counter\n','8\n'),
 ('nested_update','main:\n    n: 1\n    if 1\n        n: n + 2\n    as long as n < 6\n        n: n + 1\n    print n\n','6\n'),
 ('task_scope','main:\n    if 1\n        n: 42\n    print n\n','42\n'),
 ('separate_tasks','f:\n    n: 12\n    return n\ng:\n    n: 30\n    return n\nmain:\n    print f() + g()\n','42\n'),
 ('recursive_parameter','n: 100\nf n:\n    if n < 2\n        return 1\n    return n * f(n - 1)\nmain:\n    print f(5)\n    print n\n','120\n100\n'),
 ('immutable','main:\n    immutable n: 42\n    print n\n','42\n'),
 ('duplicate_parameter','f n n:\n    return n\nmain:\n    print f(1,2)\n',None),
 ('immutable_reassign','main:\n    immutable n: 1\n    n: 2\n',None),
 ('immutable_parameter','f n:\n    immutable n: 2\nmain:\n    print f(1)\n',None),
 ('immutable_global','n: 1\nmain:\n    immutable n: 2\n',None),
 ('type_update','main:\n    n: 1\n    n: "text"\n',None),
]
def main():
 with tempfile.TemporaryDirectory(prefix='sov-l10-',dir='/tmp') as td:
  d=Path(td)
  for name,source,want in CASES:
   src=d/(name+'.sov');out=d/name;src.write_text(source)
   p=subprocess.run([str(C),str(src),'-o',str(out)],cwd=R,capture_output=True,timeout=10)
   if want is None:
    assert p.returncode==2 and b': error:' in p.stderr,(name,p.returncode,p.stderr)
    assert not out.exists(),name
   else:
    assert p.returncode==0,(name,p.stderr)
    p=subprocess.run([str(out)],cwd=d,capture_output=True,timeout=10)
    assert (p.returncode,p.stdout,p.stderr)==(0,want.encode(),b''),(name,p.returncode,p.stdout,p.stderr)
 print(json.dumps(dict(passed=True,cases=len(CASES),native_rejections=sum(c[2] is None for c in CASES),compiler_sha256=hashlib.sha256(C.read_bytes()).hexdigest())))
if __name__=='__main__':main()
