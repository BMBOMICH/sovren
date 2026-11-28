"""Qualification wrapper for the maintained JavaScript host."""
from pathlib import Path
import os
import subprocess
ROOT=Path(os.environ.get('SOVREN_ROOT',str(Path(__file__).resolve().parents[3])))
class Host:
    def __init__(self,path,args=()):self.path=path;self.args=args
    def run(self):
        p=subprocess.run(['node',Path(__file__).with_name('wasm_node_runner.mjs'),self.path,*self.args],cwd=ROOT,capture_output=True,timeout=180)
        return p.returncode,p.stdout.decode(errors='replace'),p.stderr.decode(errors='replace')
