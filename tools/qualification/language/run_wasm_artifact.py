"""One isolated qualification process per Wasm artifact execution."""
import os,sys
profile=int(sys.argv[1]);os.environ['VARIANT']=str(profile)
if profile==1:from wasm_wasi_host import Host
elif profile==9:from wasm_component_host import Host
elif profile in [6,7,8]:from wasm_wrapped_host import Host
elif profile==3:from wasm_node_host import Host
else:from wasm_host import Host
rc,out,err=Host(sys.argv[2],sys.argv[3:]).run()
print(out,end='');print(err,end='',file=sys.stderr);raise SystemExit(rc)
