import sys,runpy
from pathlib import Path
r=Path.cwd();sys.path.insert(0,str(r/'tools/fast'))
import compiler_rows
original=compiler_rows.run
cc=r/'work/completion-20261207/header-text-3'
def private(command,*args,**kwargs):
 command=[cc if str(x)==str(r/'compilers/linux/compiler') else x for x in command]
 return original(command,*args,**kwargs)
compiler_rows.run=private
script=sys.argv.pop(1)
sys.argv[0]=script
runpy.run_path(script,run_name='__main__')
