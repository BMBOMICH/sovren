"""Execute the genuine component using standard WASI 0.2 host interfaces."""
from pathlib import Path
import os
import tempfile
import wasmtime
import wasmtime.component as component
ROOT=Path(os.environ.get('SOVREN_ROOT',str(Path(__file__).resolve().parents[3])))
class Host:
    def __init__(self,path,args=()):
        self.engine=wasmtime.Engine();self.store=wasmtime.Store(self.engine)
        self.temp=tempfile.TemporaryDirectory(prefix='sovren-component-qualification-')
        self.stdout=Path(self.temp.name)/'stdout';self.stderr=Path(self.temp.name)/'stderr'
        config=wasmtime.WasiConfig();config.argv=['sovren',*map(str,args)]
        config.preopen_dir(str(ROOT),'/');config.preopen_dir('/tmp','/tmp')
        config.stdout_file=str(self.stdout);config.stderr_file=str(self.stderr)
        self.store.set_wasi(config)
        self.linker=component.Linker(self.engine);self.linker.add_wasip2()
        self.component=component.Component.from_file(self.engine,str(path))
        self.instance=self.linker.instantiate(self.store,self.component)
    def run(self):
        func=self.instance.get_func(self.store,'run-code')
        rc=func(self.store);func.post_return(self.store)
        if rc>=2**31:rc-=2**32
        try:return rc,self.stdout.read_text(),self.stderr.read_text()
        finally:self.temp.cleanup()
if __name__=='__main__':
    import sys
    rc,out,err=Host(sys.argv[1],sys.argv[2:]).run()
    print(out,end='');print(err,end='',file=sys.stderr);raise SystemExit(rc)
