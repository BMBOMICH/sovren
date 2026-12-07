"""Derive retained AArch64 Apple kits with signed Mach-O and a Darwin ABI bridge."""
import argparse, base64, hashlib, json, pathlib, re, subprocess, tempfile
import build_arm64_port as port
from build_windows_port import task_span
R=pathlib.Path(__file__).resolve().parents[1]
def blob():
    with tempfile.TemporaryDirectory() as td:
        t=pathlib.Path(td)
        flags=['-O2','-fPIC','-fvisibility=hidden','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fno-jump-tables','-fno-tree-switch-conversion','-fno-tree-loop-distribute-patterns','-mgeneral-regs-only','-ffixed-x18']
        subprocess.run(['aarch64-linux-gnu-gcc','-c',R/'tools/native_darwin_arm64_runtime.c','-o',t/'runtime.o',*flags],check=True)
        subprocess.run(['aarch64-linux-gnu-gcc','-c',R/'tools/native_darwin_arm64_entry.S','-o',t/'entry.o'],check=True)
        (t/'blob.ld').write_text('SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }')
        subprocess.run(['aarch64-linux-gnu-ld','-T',t/'blob.ld','-o',t/'blob.elf',t/'entry.o',t/'runtime.o'],check=True)
        assert not subprocess.check_output(['aarch64-linux-gnu-nm','-u',t/'blob.elf'],text=True).strip()
        assert 'There are no relocations' in subprocess.check_output(['aarch64-linux-gnu-readelf','-r',t/'blob.elf'],text=True)
        subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','-j','.blob',t/'blob.elf',t/'blob.bin'],check=True)
        data=(t/'blob.bin').read_bytes()
    lines=['mp_emit_runtime:','    fn_names: _sov_list_add(fn_names, "_sov_darwin_arm64_syscall")','    fn_offs: _sov_list_add(fn_offs, here())']
    for i in range(0,len(data),240):lines.append('    emit_hex_tail("'+data[i:i+240].hex()+'")')
    lines.append('    return 0')
    return '\n'.join(lines)+'\n',hashlib.sha256(data).hexdigest()
def darwin_runtime():
    # Large allocations and their guards must use the OS page size.
    # Medium allocation slabs retain their independent 4 KB block size.
    runtime=(R/'tools/fast/rt.sov').read_text()
    for name in ('_sov_guard_none','_sov_alloc_large','_sov_try_grow_large'):
        lo,hi=task_span(runtime,name);body=runtime[lo:hi]
        for old,new in ((4095,16383),(4096,16384),(8192,32768)):
            body=re.sub(r'\b'+str(old)+r'\b',str(new),body)
        runtime=runtime[:lo]+body+runtime[hi:]
    lo,hi=task_span(runtime,'_sov_realloc');body=runtime[lo:hi]
    body=body.replace('if n + 4096 > old','if n + 16384 > old').replace('(n + 4095) / 4096 * 4096 is old','(n + 16383) / 16384 * 16384 is old')
    runtime=runtime[:lo]+body+runtime[hi:]
    baked=(R/'library/rt_baked.sov').read_text()
    encoded=base64.b64encode(runtime.encode()).decode()
    lo,hi=task_span(baked,'rt_b64_cat')
    body='rt_b64_cat:\n    t: ""\n'+''.join('    t: join(t, "'+encoded[i:i+768]+'")\n' for i in range(0,len(encoded),768))+'    return t\n'
    baked=baked[:lo]+body+baked[hi:]
    (R/'library/rt_baked_darwin.sov').write_text(baked)
    return runtime
def derive(target='apple/macos-arm64'):
    raise SystemExit("Retired frontend derivation; use tools/fast/build_macho.py from native_core*.sov")
    port.derive_kit(R,target,0,2,0)
    p=R/'compilers'/target/'compiler.sov';s=p.read_text()
    (p.parent/'runtime.sov').write_text(darwin_runtime())
    s=port.one(s,'use rt_baked\n','use rt_baked_darwin\n')
    s=port.one(s,'        rt: load_file("runtime.sov")\n','        rt: load_file(join(self_dir, "/runtime.sov"))\n')
    s=port.one(s,'BASE: 4194304','BASE: 4294967296')
    s=port.one(s,'HDR: 320','HDR: 16384')
    s=port.one(s,'use carm2\n','use carm2_darwin\nuse sha256\n')
    s=port.replace_task_text(s,'write_elf',port.apply_firewall((R/'tools/arm64/apple_macho.sov').read_text()))
    s=port.one(s,'    a64_emit_abi_wrappers()\n','    mp_emit_runtime()\n    a64_emit_abi_wrappers()\n')
    # LC_MAIN passes argc/argv in w0/x1. Preserve both across runtime
    # initialization, then normalize them into the Sovren call registers.
    start,end=task_span(s,'emit_start')
    body=s[start:end]
    body=port.one(body,'emit_start:\n','emit_start:\n    emit4(a64_mov_reg(19, 0))\n    emit4(a64_mov_reg(20, 1))\n')
    body=body.replace('emit4(a64_ldr_x(10, 31, 0))','emit4(a64_mov_reg(10, 19))').replace('emit4(a64_add_imm(10, 31, 8))','emit4(a64_mov_reg(10, 20))')
    body=body.replace('emit4(a64_ldr_x(1, 31, 0))','emit4(a64_mov_reg(1, 19))').replace('emit4(a64_add_imm(2, 31, 8))','emit4(a64_mov_reg(2, 20))')
    s=s[:start]+body+s[end:]
    module=(R/'compilers/shared/carm2.sov').read_text()
    bodies={
      'sysc':'sysc:\n    calln("_sov_darwin_arm64_syscall")\n    return 0\n',
      'a64fw_sysc_raw':'a64fw_sysc_raw:\n    calln("_sov_darwin_arm64_syscall")\n    return 0\n',
      'emit_sys_num':'emit_sys_num n:\n    a64_num_x(8, n)\n    return 0\n',
      'emit_sys_exit':'emit_sys_exit:\n    a64_num_x(8, 60)\n    calln("_sov_darwin_arm64_syscall")\n    return 0\n',
      'emit_thread_create':'emit_thread_create argc:\n    a64_num_x(0, -38)\n    return 0\n',
      'emit_abi_call':"""emit_abi_call argc native:
    emit4(a64_mov_reg(8, 1))
    ai: 2
    as long as ai <= argc
        emit4(a64_mov_reg(ai - 2, ai))
        ai: ai + 1
    if native is 1
        emit4(a64_mov_reg(16, 8))
        emit4(3556773889)
    if not
        calln("_sov_darwin_arm64_syscall")
    return 0
"""}
    for name,body in bodies.items():
        s,hit=port.graft_body(s,name,body)
        module,hit2=port.graft_body(module,name,body)
        assert hit or hit2,name
    s=port.one(s,'if ca_h is 153394246971\n        emit_abi_call(argc, 1)','if ca_h is 153394246971\n        emit_abi_call(argc, 0)')
    s=port.one(s,'if ca_h is 153006450804\n        emit_abi_call(argc, 0)','if ca_h is 153006450804\n        emit_abi_call(argc, 1)')
    data,receipt=blob();s+='\n'+data
    for folder in ('library','compilers/shared'):(R/folder/'carm2_darwin.sov').write_text(module)
    p.write_text(s)
    return {'target':target,'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'darwin_bridge_sha256':receipt}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--target',default='apple/macos-arm64');a=p.parse_args();print(json.dumps(derive(a.target)))
