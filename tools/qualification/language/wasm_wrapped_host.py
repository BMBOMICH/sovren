from pathlib import Path
import subprocess,json,os
HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('SOVREN_ROOT',str(Path(__file__).resolve().parents[3])))
class Host:
    def __init__(self,path,args=()):self.path=path;self.args=list(args)
    def run(self):
        q=subprocess.run(['node',HERE/'wasm_wrapped_host.mjs',os.environ['VARIANT'],self.path,json.dumps(self.args),*([str(ROOT)] if os.environ.get('WASM_SELF_HOST') else [])],cwd=ROOT,capture_output=True,timeout=900)
        if q.returncode:raise RuntimeError(q.stderr.decode(errors='replace'))
        row=json.loads(q.stdout);return row['rc'],row['stdout'],row['stderr']
