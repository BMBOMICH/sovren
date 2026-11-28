"""Qualification host using Wasmtime's standard WASI implementation."""
from pathlib import Path
import os
import tempfile
import wasmtime
ROOT=Path(os.environ.get('SOVREN_ROOT',str(Path(__file__).resolve().parents[3])))
class Host:
    def __init__(self,path,args=()):
        cfg=wasmtime.Config();cfg.wasm_memory64=True
        self.engine=wasmtime.Engine(cfg);self.store=wasmtime.Store(self.engine)
        self.temp=tempfile.TemporaryDirectory(prefix='sovren-wasi-qualification-')
        self.stdout=Path(self.temp.name)/'stdout';self.stderr=Path(self.temp.name)/'stderr'
        config=wasmtime.WasiConfig();config.argv=['sovren',*map(str,args)]
        config.preopen_dir(str(ROOT),'/');config.preopen_dir('/tmp','/tmp');config.stdout_file=str(self.stdout);config.stderr_file=str(self.stderr)
        self.store.set_wasi(config)
        self.linker=wasmtime.Linker(self.engine);self.linker.define_wasi()
        module=wasmtime.Module.from_file(self.engine,str(path))
        self.instance=self.linker.instantiate(self.store,module)
    def run(self):
        rc=0
        try:self.instance.exports(self.store)['_start'](self.store)
        except wasmtime.ExitTrap as e:rc=e.code
        try:return rc,self.stdout.read_text(),self.stderr.read_text()
        finally:self.temp.cleanup()
if __name__=='__main__':
    import sys
    h=Host(sys.argv[1],sys.argv[2:]);rc,out,err=h.run();print(out,end='');print(err,end='',file=sys.stderr);raise SystemExit(rc)
