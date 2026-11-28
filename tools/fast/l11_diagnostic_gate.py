#!/usr/bin/env python3
"""Exact compiler spans, physical include maps, and warning/LSP severity."""
import hashlib,importlib.util,json,re,subprocess,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[2];C=R/'compilers/linux/compiler'
def main():
 count=0
 with tempfile.TemporaryDirectory(prefix='sov-l11-',dir='/tmp') as td:
  d=Path(td)
  def check(name,text,line,col,message,flags=(),rc=2,filename=None):
   nonlocal count
   src=d/(name+'.sov');out=d/name;src.write_text(text)
   p=subprocess.run([str(C),str(src),'-o',str(out),*flags],cwd=R,capture_output=True,timeout=15)
   path=filename or src
   expected=f'{path}:{line}:{col}: '+('warning: ' if rc==0 else 'error: ')+message
   assert p.returncode==rc and p.stderr.decode().strip()==expected,(name,expected,p.returncode,p.stderr)
   assert out.exists()==(rc==0),(name,'rejected source emitted image')
   count+=1
  check('unknown','main:\n    print absent\n',2,11,"unresolved symbol 'absent'")
  check('arity','f n:\n    return n\nmain:\n    print f(1,2)\n',4,11,"argument count mismatch for 'f'")
  check('typed','main:\n    n: u8(2)\n    n: u16(3)\n',3,5,'type mismatch or invalid typed operation')
  check('parenthesis','main:\n    print (((1\n',2,15,"expected ')'")
  check('closing','main:\n    print 1)\n',2,12,'syntax error')
  check('expression','main:\n    print @\n',2,11,'syntax error')
  check('sugar','main:\n    if 1 -> print 2\n',2,10,"removed syntax '->': indent the body on the next line")
  check('duplicate_parameter','f n n:\n    return n\nmain:\n    print f(1,2)\n',1,5,'syntax error')
  check('immutable','main:\n    immutable n: 1\n    n: 2\n',3,5,'syntax error')
  for prefix in ('','#'+('x'*10000)+'\n'):
   peer=d/'peer.sov';peer.write_text(prefix+'pub f:\n    print missing\n')
   check('import_large' if prefix else 'import','mod peer\nmain:\n    peer.f()\n',3 if prefix else 2,11,"unresolved symbol 'missing'",filename=peer)
  included=d/'part.sov';included.write_text('# first\nhelper:\n    print missing\n')
  check('include','include part.sov\nmain:\n    helper()\n',3,11,"unresolved symbol 'missing'",filename=included)
  (d/'peer.sov').write_text('pub f:\n    print (((1\n')
  check('import_paren','mod peer\nmain:\n    peer.f()\n',2,15,"expected ')'",filename=d/'peer.sov')
  warning='main:\n    return 0\n    print 42\n'
  check('warning',warning,3,5,'W001: unreachable statement after return',rc=0)
  check('warning_error',warning,3,5,'W001: unreachable statement after return',flags=['--warnings-as-errors'])
  for name,text,flags in [('suppressed',warning,['--no-warnings']),('dedent','main:\n    if 0\n        return 1\n    print 42\n',[])]:
   src=d/(name+'.sov');src.write_text(text)
   p=subprocess.run([str(C),str(src),'-o',str(d/name),*flags],cwd=R,capture_output=True,timeout=15)
   assert p.returncode==0 and not p.stderr,(name,p.stderr);count+=1
  spec=importlib.util.spec_from_file_location('tooling',R/'bin/sov_tooling.py');tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool)
  uri=(d/'overlay.sov').as_uri()
  rows=tool._compiler_diagnostics(uri,warning)
  assert len(rows)==1 and rows[0]['severity']==2 and rows[0]['range']['start']=={'line':2,'character':4},rows
  text='f a b:\n    return b\nmain:\n    print f("😀", absent)\n'
  rows=tool._compiler_diagnostics(uri,text)
  col=len(text.splitlines()[3].split('absent')[0].encode('utf-16-le'))//2
  assert len(rows)==1 and rows[0]['severity']==1 and rows[0]['range']['start']=={'line':3,'character':col},rows
  count+=2
 print(json.dumps(dict(passed=True,cases=count,physical_source_maps=True,utf8_byte_columns=True,lsp_utf16=True,warning_severity=True,compiler_sha256=hashlib.sha256(C.read_bytes()).hexdigest())))
if __name__=='__main__':main()
