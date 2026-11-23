"""Reconstruct a complete x86-64 driver with an explicit Darwin bridge.

The initial static Mach-O port remains a candidate until macOS executes its
programs and compiler generations. Unsupported services stay explicit.
"""
import argparse,hashlib,json,pathlib,re,shutil,subprocess,tempfile
from build_windows_port import one,replace_task,task_span,inline_driver_includes
parser=argparse.ArgumentParser()
parser.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1])
parser.add_argument('--output',type=pathlib.Path)
args=parser.parse_args();ROOT=args.root.resolve()
OUT=args.output or ROOT/'artifacts/macos';OUT.mkdir(parents=True,exist_ok=True)

def runtime_blob():
    with tempfile.TemporaryDirectory() as temporary:
        td=pathlib.Path(temporary)
        flags=['-O2','-fPIC','-fvisibility=hidden','-ffreestanding','-fno-builtin',
               '-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables',
               '-fno-jump-tables','-fno-tree-switch-conversion','-fcf-protection=none','-mno-red-zone',
               '-mno-sse','-mno-sse2','-mno-sse3','-mno-ssse3','-mno-sse4.1','-mno-sse4.2']
        for name,out,extra in [('native_darwin_runtime.c','runtime.o',flags),('native_bsd_entry.S','entry.o',[])]:
            subprocess.run(['gcc','-c',pathlib.Path(__file__).with_name(name),'-o',td/out,*extra],check=True)
        (td/'blob.ld').write_text('SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }')
        subprocess.run(['ld','-T',td/'blob.ld','-o',td/'blob.elf',td/'entry.o',td/'runtime.o'],check=True)
        assert not subprocess.check_output(['nm','-u',td/'blob.elf'],text=True).strip()
        assert 'There are no relocations' in subprocess.check_output(['readelf','-r',td/'blob.elf'],text=True)
        subprocess.run(['objcopy','-O','binary','-j','.blob',td/'blob.elf',td/'blob.bin'],check=True)
        data=(td/'blob.bin').read_bytes()
    lines=['# unsafe-module','mp_emit_runtime:',
           '    fn_names: _sov_list_add(fn_names, "_sov_darwin_syscall")',
           '    fn_offs: _sov_list_add(fn_offs, here())']
    for at in range(0,len(data),240):lines.append('    emit_hex_tail("'+data[at:at+240].hex()+'")')
    lines.append('    return 0')
    return '\n'.join(lines)+'\n',{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}

HEADER='''    # Mach-O64: PAGEZERO, executable text, writable data, native thread
    # entry and an explicit macOS build platform. All commands fit page 0.
    dummy: _sov_bzero(flat, HDR)
    poke4(flat, 0, 4277009103)
    poke4(flat, 4, 16777223)
    poke4(flat, 8, 3)
    poke4(flat, 12, 2)
    poke4(flat, 16, 5)
    poke4(flat, 20, 424)
    # __PAGEZERO
    poke4(flat, 32, 25)
    poke4(flat, 36, 72)
    mp_name(flat, 40, "__PAGEZERO")
    poke8(flat, 64, BASE)
    # __TEXT
    poke4(flat, 104, 25)
    poke4(flat, 108, 72)
    mp_name(flat, 112, "__TEXT")
    poke8(flat, 128, BASE)
    poke8(flat, 136, gfoff)
    poke8(flat, 152, gfoff)
    poke4(flat, 160, 5)
    poke4(flat, 164, 5)
    # __DATA
    poke4(flat, 176, 25)
    poke4(flat, 180, 72)
    mp_name(flat, 184, "__DATA")
    poke8(flat, 200, BASE + gfoff)
    mp_mem: sl8 + relsz + pad + sbtot + 65536
    mp_mem: (mp_mem + 4095) / 4096 * 4096
    poke8(flat, 208, mp_mem)
    poke8(flat, 216, gfoff)
    poke8(flat, 224, sl8 + relsz + pad)
    poke4(flat, 232, 3)
    poke4(flat, 236, 3)
    # LC_UNIXTHREAD x86_THREAD_STATE64, 42 words. RIP is register 16.
    poke4(flat, 248, 5)
    poke4(flat, 252, 184)
    poke4(flat, 256, 4)
    poke4(flat, 260, 42)
    poke8(flat, 392, BASE + HDR)
    poke8(flat, 400, 514)
    # LC_BUILD_VERSION
    poke4(flat, 432, 50)
    poke4(flat, 436, 24)
    poke4(flat, 440, 1)
    poke4(flat, 444, 659200)
    poke4(flat, 448, 917504)
'''

text=(ROOT/'compilers/operating-systems/freebsd/compiler.sov').read_text()
linux=inline_driver_includes((ROOT/'compilers/linux/compiler.sov').read_text(),ROOT/'compilers/linux')
lo,hi=task_span(linux,'emit_start')
text=replace_task(text,'emit_start',linux[lo:hi])
text=one(text,'BASE: 4194304','BASE: 4294967296')
text=one(text,'HDR: 320','HDR: 4096')
text=text.replace('_sov_bsd_syscall','_sov_darwin_syscall').replace('bsd_emit_runtime()','mp_emit_runtime()')
text=one(text,'use bsd_cx86\n','use darwin_cx86\n')
text=one(text,'include bsd_runtime_native.sov\n','include darwin_runtime_native.sov\n')
text=text.replace('Generated complete freebsd','Generated complete macOS').replace('BSD SXE','macOS SXE').replace('BSD kernel','macOS kernel')
# Stack wiping must query writable protection, not just mapped status.
# Private bridge operation 65536 checks proc_regioninfo without mprotect.
lo,hi=task_span(text,'emit_stack_wipe');wipe=text[lo:hi]
wipe=one(wipe,'    emit4(27)\n','    emit4(65536)\n')
wipe=one(wipe,'    emit_hex_tail("4c89c2be00100000b81b000000")\n',
              '    emit_hex_tail("4c89c2be00100000b800000100")\n')
start=wipe.index('    emit(190)\n    emit4(4096)\n    emit(186)\n',wipe.index('    up_loop: here()'))
end=wipe.index('    emit(49)\n    emit(192)\n',start)
wipe=wipe[:start]+wipe[end:]
wipe=one(wipe,'    patch(up_exit)\n','')
text=text[:lo]+wipe+text[hi:]
lo,hi=task_span(text,'write_elf');writer=text[lo:hi]
writer=one(writer,'    if opt_tiny is 1\n        if sxe_mode is 0\n            HDR: 232\n','')
writer=one(writer,'    padto: 4096\n    if gfoff < 65536\n        padto: 16\n','    padto: 4096\n')
start=writer.index('    dummy: _sov_set_byte(flat, 0, 127)\n')
end=writer.index('    i: 0\n    dummy: _sov_blit(flat + HDR, oc, clen)\n',start)
writer=writer[:start]+'''    sbtot: 0
    sw: 0
    as long as sw < _sov_list_len(sbss_sizes)
        swv: _sov_list_get(sbss_sizes, sw)
        sbtot: (sbtot + 15) / 16 * 16 + swv
        sw: sw + 1
'''+HEADER+writer[end:]
writer=one(writer,'    dummy: _sov_set_byte(flat, 7, 9)\n','')
text=text[:lo]+writer+text[hi:]
text += '''
mp_name buffer off name:
    i: 0
    as long as i < length(name)
        poke_byte(buffer, off + i, peek_byte(name, i))
        i: i + 1
    return 0
'''
driver=ROOT/'compilers/apple/macos/compiler.sov';driver.write_text(text)
blob,receipt=runtime_blob();(driver.parent/'darwin_runtime_native.sov').write_text(blob)
shared=(ROOT/'compilers/shared/bsd_cx86.sov').read_text()
(ROOT/'compilers/shared/darwin_cx86.sov').write_text(shared)
(ROOT/'library/darwin_cx86.sov').write_text('# unsafe-module\ninclude compilers/shared/darwin_cx86.sov\n')
cc=OUT/'compiler-cross'
q=subprocess.run([ROOT/'compilers/linux/compiler',driver,'-o',cc],cwd=ROOT,capture_output=True,timeout=120)
assert q.returncode==0 and cc.is_file(),q.stdout.decode(errors='replace')[-6000:]
rows=[]
for name,src in [('tiny',OUT/'tiny.sov'),('hello',ROOT/'tests/hello.sov'),('self',driver)]:
    if name=='tiny':src.write_text('main:\n    return 7\n')
    out=OUT/(name+'.macho');out.unlink(missing_ok=True)
    q=subprocess.run([cc,src,'-o',out],cwd=ROOT,capture_output=True,timeout=120)
    assert q.returncode==0 and out.is_file(),q.stdout.decode(errors='replace')[-6000:]
    rows.append({'case':name,'bytes':out.stat().st_size,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()})
    print('macOS candidate built',name,out.stat().st_size,flush=True)
receipt={'schema':1,'runtime':receipt,'source_sha256':hashlib.sha256(driver.read_bytes()).hexdigest(),
         'rows':rows,'native_execution':'pending','complete':False,
         'service_gaps':['signals','clocks','threads','complete fcntl/terminal/process portability']}
(OUT/'restoration-candidate.json').write_text(json.dumps(receipt,indent=2)+'\n')
