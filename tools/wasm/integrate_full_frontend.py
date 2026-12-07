"""Develop the full Wasm compiler in the isolated candidate only."""
raise SystemExit("Retired frontend integrator; use tools/wasm/build_native_wasm.py from native_core.sov")
from pathlib import Path
import os
import re
import base64
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
host=(HERE/'sovren-runtime.mjs').read_text().split('\nif(node&&process.argv[1]',1)[0]+'\n'
(ROOT/'compilers/webassembly/shared/sovren-runtime.mjs').write_text(host)
encoded_host=base64.b64encode(host.encode()).decode()
host_baked='# Embedded host source, generated from sovren-runtime.mjs.\nwasm_host_cat:\n    t: ""\n'
host_baked+=''.join('    t: join(t, "'+encoded_host[i:i+800]+'")\n' for i in range(0,len(encoded_host),800))
host_baked+='    return t\nwasm_host_text:'+(ROOT/'library/core/rt_baked.sov').read_text().split('rt_baked_text:',1)[1].replace('rt_b64_cat()','wasm_host_cat()',1)
(ROOT/'compilers/webassembly/shared/host_baked.sov').write_text(host_baked)
packager=[]
for line in (HERE/'wasm_packager.sov').read_text().splitlines():
    if len(line)>900 and line.lstrip().startswith('body: join(body, "'):
        # Respect the language's existing statement-length limit, preserving
        # each escape as a unit when splitting embedded JavaScript text.
        text=line.split('body: join(body, "',1)[1][:-2]
        units=re.findall(r'\\.|[^\\]',text)
        for i in range(0,len(units),500):
            packager.append('        body: join(body, "'+''.join(units[i:i+500])+'")')
    else:packager.append(line)
(ROOT/'compilers/webassembly/shared/packager.sov').write_text('\n'.join(packager)+'\n')
shared=ROOT/'compilers/shared/cx86_p3.sov'
s=shared.read_text()
if 'ntk__sov_wasm_emit' in s:
    s=s.replace('ntk__sov_wasm_emit: 0\n','',1)
    s=s.replace('    ntk__sov_wasm_emit: intern_kid("_sov_wasm_emit")\n','',1)
    s=s.replace('    if wtid is ntk__sov_wasm_emit\n        if nm_lookup("emit_nt_wasm_backend") > 0 - 1\n            return 1\n','',1)
    s=s.replace('    if tid is ntk__sov_wasm_emit\n        if nm_lookup("emit_nt_wasm_backend") > 0 - 1\n            return emit_nt_wasm_backend()\n','',1)
    shared.write_text(s)
source=(ROOT/'compilers/linux/compiler.sov').read_text()
def expanded(path):
    def child(match):
        name=match.group(1)
        choices=[path.parent/name,ROOT/name,ROOT/'compilers/linux'/name,ROOT/'library'/name]
        found=next((p for p in choices if p.is_file()),None)
        if found is None:raise FileNotFoundError((str(path),name))
        return expanded(found)
    return re.sub(r'^include ([^\n]+)$',child,path.read_text(),flags=re.M)
source=expanded(ROOT/'compilers/linux/compiler.sov')
assert source.count('use cx86\n')==1
source=source.replace('use cx86\n',expanded(ROOT/'library/cx86.sov')+'\n',1)
# This twin belongs to the full Wasm frontend. Keeping the dispatch local
# avoids introducing an unresolved emitter call into native-only drivers.
source=source.replace('ntk__sov_emit_tw: 0','ntk__sov_emit_tw: 0\nntk__sov_wasm_emit: 0',1)
source=source.replace('    ntk__sov_emit_tw: intern_kid("_sov_emit_tw")','    ntk__sov_emit_tw: intern_kid("_sov_emit_tw")\n    ntk__sov_wasm_emit: intern_kid("_sov_wasm_emit")',1)
source=source.replace('    if wtid is ntk__sov_emit_tw -> return 1','    if wtid is ntk__sov_emit_tw -> return 1\n    if wtid is ntk__sov_wasm_emit -> return 1',1)
source=source.replace('    if tid is ntk__sov_emit_tw -> return emit_nt_syntax_emit_tw()','    if tid is ntk__sov_emit_tw -> return emit_nt_syntax_emit_tw()\n    if tid is ntk__sov_wasm_emit -> return emit_nt_wasm_backend()',1)
assert 'if tid is ntk__sov_wasm_emit' in source
# The Wasm runtime owns its linear-memory allocation policy. Reuse that
# maintained target source instead of regenerating it from a native runtime.
runtime=(ROOT/'compilers/webassembly/shared/runtime.sov').read_text()
encoded=base64.b64encode(runtime.encode()).decode()
baked='# Generated from compilers/webassembly/shared/runtime.sov.\nrt_b64_cat:\n    t: ""\n'
baked+=''.join('    t: join(t, "'+encoded[i:i+800]+'")\n' for i in range(0,len(encoded),800))
baked+='    return t\nrt_b64_val '+(ROOT/'library/core/rt_baked.sov').read_text().split('\nrt_b64_val ',1)[1]
(ROOT/'compilers/webassembly/shared/rt_baked.sov').write_text(baked)
source=source.replace('use rt_baked','include compilers/webassembly/shared/rt_baked.sov',1)
source=re.sub(r'        rt: load_file\("runtime.sov"\).*?            rt: rt_baked_text\(\)',
              '        rt: load_file("compilers/webassembly/shared/runtime.sov")\n        if rt is 0\n            rt: rt_baked_text()',source,count=1,flags=re.S)
source=source.replace('        mmap_sz: 1073741824\n','        mmap_sz: 67108864\n',1)
source=source.replace('main argc argv:\n','main argc argv:\n    wasm_mode: 1\n    wasm_variant: wasm_default_variant\n',1)
source=source.replace('        flag_ok: 0\n','        flag_ok: 0\n        if _sov_str_eq(a2, "--native-bootstrap") is 1\n            wasm_mode: 0\n            flag_ok: 1\n        if _sov_str_eq(a2, "--wasi") is 1\n            wasm_variant: 1\n            flag_ok: 1\n',1)
for flag,profile in [('simd',2),('threads',3),('memory64',4),('wat',5),('browser',6),('edge',7),('emscripten',8),('component',9)]:
    source=source.replace('        flag_ok: 0\n','        flag_ok: 0\n        if _sov_str_eq(a2, "--'+flag+'") is 1\n            wasm_variant: '+str(profile)+'\n            flag_ok: 1\n',1)
source=source.replace('sovren — native x86-64, self-contained','sovren — full Sovren to WebAssembly',1)
source=source.replace('bare_mode: 0','wasm_mode: 0\nwasm_variant: 0\nbare_mode: 0',1)
assert 'wasm_mode: 0\nwasm_variant: 0' in source
needle='    w: _sov_write_n(path, flat, filesz)\n    if w is 0\n        print "Error: cannot write output (is it running?)"'
assert needle in source
source=source.replace(needle,'''    if wasm_mode is 1
        wasm_write(path, flat, filesz)
        return
'''+needle,1)
source+='''
# Full-language WebAssembly output; the native frontend's patched image is
# consumed in memory by a first-party static backend. No result is cached.
include compilers/webassembly/shared/wasm_native.sov
include compilers/webassembly/shared/host_baked.sov
include compilers/webassembly/shared/packager.sov
wasm_write path image size:
    state: _sov_heap_alloc(96)
    poke_i64(state, 0, addr_of _sov_heap_alloc)
    poke_i64(state, 8, addr_of wasm_package)
    poke_i64(state, 16, fn_names)
    poke_i64(state, 24, fn_offs)
    poke_i64(state, 32, 0)
    poke_i64(state, 40, 0)
    poke_i64(state, 48, 0)
    poke_i64(state, 56, HDR)
    poke_i64(state, 64, wasm_variant)
    poke_i64(state, 72, 0)
    wrote: _sov_wasm_emit(state, image, size, path)
    if wrote is 0
        print "Error: WebAssembly lowering failed at native offset"
        print peek_i64(state, 40)
        print peek_i64(state, 48)
        fail()
_sov_wasm_emit state image size path:
    # This initial bootstrap fallback is replaced by the maintained native
    # backend in subsequent generations. It refuses incomplete output.
    return 0
'''
target=ROOT/'compilers/webassembly/shared/frontend.sov'
target.write_text(source)
(ROOT/'compilers/webassembly/shared/bootstrap.sov').write_text('# unsafe-module\n# Full-language generic WebAssembly development bootstrap.\nwasm_default_variant: 0\ninclude compilers/webassembly/shared/frontend.sov\n')
print('Full frontend',target,len(source),'bytes')
