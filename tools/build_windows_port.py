"""Reproducibly derive the full Windows x86-64 driver from the Linux frontend.

The register bridge is built from source and linked before extraction. Its
explicit relocation labels become normal compiler fixups, with no scan or
rewriting of already emitted instructions. This tool stores no translations.
"""
import argparse, hashlib, json, pathlib, re, shutil, struct, subprocess, tempfile

KERNEL = ['GetStdHandle','ReadFile','WriteFile','CreateFileW','CloseHandle',
 'SetFilePointerEx','GetFileSizeEx','VirtualAlloc','VirtualFree','VirtualProtect',
 'ExitProcess','GetCommandLineW','WideCharToMultiByte','MultiByteToWideChar',
 'GetCurrentProcessId','GetCurrentThreadId','GetTickCount64',
 'QueryPerformanceCounter','QueryPerformanceFrequency','Sleep',
 'GetSystemTimeAsFileTime','SetEndOfFile','FlushFileBuffers','GetLastError',
 'GetModuleFileNameW','GetFileInformationByHandle','GetFileAttributesW',
 'SetFileAttributesW','AddVectoredExceptionHandler','GetTempPathW','DeleteFileW','VirtualQuery',
 'CreateProcessW','WaitForSingleObject','GetExitCodeProcess','SetHandleInformation','MoveFileExW','SetFileInformationByHandle',
 'CreateThread','TlsAlloc','TlsGetValue','TlsSetValue',
 'VirtualLock','VirtualUnlock','GetProcessWorkingSetSize','SetProcessWorkingSetSize','LocalFree',
 'WerRegisterExcludedMemoryBlock','WerUnregisterExcludedMemoryBlock']
GROUPS = [('KERNEL32.dll',KERNEL),
 ('api-ms-win-core-synch-l1-2-0.dll',['WaitOnAddress','WakeByAddressSingle','WakeByAddressAll']),
 ('ADVAPI32.dll',['SystemFunction036','ConvertStringSecurityDescriptorToSecurityDescriptorA','SetKernelObjectSecurity'])]

def task_span(text,name):
 m=re.search(r'^'+re.escape(name)+r'(?:[ \t]+[^:\n]+)?:[ \t]*\n',text,re.M)
 assert m, 'missing task '+name
 end=m.end()
 for line in text[end:].splitlines(True):
  if line.strip() and not line.startswith((' ','\t','#')):break
  end+=len(line)
 return m.start(),end

def replace_task(text,name,body):
 lo,hi=task_span(text,name);return text[:lo]+body.rstrip()+'\n'+text[hi:]

def one(text,old,new):
 assert text.count(old)==1,(old[:80],text.count(old))
 return text.replace(old,new)

def inline_driver_includes(text,base,active=()):
 # The current compiler does not carry a nested include's own directory.
 # Inline the driver's complete local helper graph at generation time and keep
 # all of it in the full self-build source and source-byte accounting.
 def replace(match):
  source=(base/match[1]).resolve()
  assert source.is_file(),source
  assert source not in active,('include cycle',source)
  return inline_driver_includes(source.read_text(),source.parent,(*active,source))
 return re.sub(r'^include ([a-z0-9_]+\.sov)$',replace,text,flags=re.M)

def blob(root,out):
 with tempfile.TemporaryDirectory() as temporary:
  td=pathlib.Path(temporary)
  flags=['-O2','-fPIC','-fvisibility=hidden','-ffreestanding','-fno-builtin',
   '-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables',
   '-fno-jump-tables','-fno-tree-switch-conversion','-fcf-protection=none',
   '-mno-red-zone','-mno-sse','-mno-sse2','-mno-sse3','-mno-ssse3','-mno-sse4.1','-mno-sse4.2',
   '-Wall','-Wextra','-Wno-misleading-indentation']
  for source,output,extra in [('native_windows_runtime.c','runtime.o',flags),
                            ('native_windows_entry.S','entry.o',[])]:
   subprocess.run(['gcc','-c',str(root/'tools'/source),'-o',str(td/output),*extra],check=True)
  (td/'blob.ld').write_text('SECTIONS { . = 0; .blob : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }')
  subprocess.run(['ld','-T',str(td/'blob.ld'),'-o',str(td/'blob.elf'),str(td/'entry.o'),str(td/'runtime.o')],check=True)
  undefined=subprocess.check_output(['nm','-u',str(td/'blob.elf')],text=True).strip()
  assert not undefined,undefined
  relocation=subprocess.check_output(['readelf','-r',str(td/'blob.elf')],text=True)
  assert 'There are no relocations' in relocation,relocation
  subprocess.run(['objcopy','-O','binary','-j','.blob',str(td/'blob.elf'),str(td/'blob.bin')],check=True)
  raw=(td/'blob.bin').read_bytes()
  symbols={line.split()[2]:int(line.split()[0],16) for line in
           subprocess.check_output(['nm','-n',str(td/'blob.elf')],text=True).splitlines() if len(line.split())==3}
  fixes=sorted((symbols[name],'wp_api0' if '_api_' in name else 'wp_state')
    for name in ['wp_api_syscall','wp_state_syscall','wp_api_start','wp_state_start','wp_state_veh'])
  assert all(raw[at:at+4]==b'\0'*4 for at,_ in fixes)
  lines=['# unsafe-module','# Generated from tools/native_windows_runtime.c and native_windows_entry.S.',
   'win_emit_runtime:', '    glob_names: _sov_list_add(glob_names, "wp_state")']
  count=sum(len(names)+1 for _,names in GROUPS)
  for index in range(count):
   lines.append(f'    glob_names: _sov_list_add(glob_names, "wp_api{index}")')
  lines += ['    win_blob_base: here()', '    wp_rt_base: win_blob_base',
    '    fn_names: _sov_list_add(fn_names, "_sov_windows_syscall")',
    f'    fn_offs: _sov_list_add(fn_offs, win_blob_base + {symbols["wp_syscall_entry"]})',
    '    fn_names: _sov_list_add(fn_names, "_sov_windows_startup")',
    f'    fn_offs: _sov_list_add(fn_offs, win_blob_base + {symbols["wp_start_entry"]})']
  pos=0
  for at,globname in [*fixes,(len(raw),None)]:
   while pos<at:
    end=min(pos+240,at);lines.append('    emit_hex_tail("'+raw[pos:end].hex()+'")');pos=end
   if globname:
    lines+=['    win_fix: here()','    emit4(0)',f'    addp(win_fix, "grel", "{globname}")'];pos+=4
  lines.append('    return 0');out.write_text('\n'.join(lines)+'\n')
  return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'symbols':symbols,'fixups':fixes}

def c0_port(root):
 source=(root/'tools/native_c0parse.c').read_text()
 lo=source.index('/* ---- raw syscalls');hi=source.index('/* ---- context',lo)
 source=source[:lo]+source[hi:]
 for name in ['sys_open','sys_write','sys_close']:
  source=source.replace(name+'(',name+'(c, ')
 wrappers='''
static S sys_open(C0 *c,U p,U f,U m) {
 return ((U(*)(U,U,U,U))c->tbl[15])(2,p,f,m);
}
static S sys_write(C0 *c,U fd,U buf,U n) {
 return ((U(*)(U,U,U,U))c->tbl[15])(1,fd,buf,n);
}
static S sys_close(C0 *c,U fd) {
 return ((U(*)(U,U,U,U))c->tbl[15])(3,fd,0,0);
}
'''
 source=one(source,'} C0;\n','} C0;\n'+wrappers)
 assert '"syscall"' not in source
 path=root/'tools/native_windows_c0parse.c';path.write_text(source)
 with tempfile.TemporaryDirectory() as temporary:
  td=pathlib.Path(temporary);obj=td/'c0.o';rawfile=td/'c0.bin'
  flags=('-O3 -fPIC -ffreestanding -fno-builtin -fno-jump-tables -fno-tree-vectorize '
   '-fno-tree-switch-conversion -fno-stack-protector '
   '-fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none '
   '-mno-sse -mno-sse2 -mno-sse3 -mno-ssse3 -mno-sse4.1 -mno-sse4.2').split()
  subprocess.run(['gcc','-c',str(path),'-o',str(obj),*flags],check=True)
  assert not subprocess.check_output(['nm','-u',obj],text=True).strip()
  assert 'There are no relocations' in subprocess.check_output(['readelf','-r',obj],text=True)
  subprocess.run(['objcopy','-O','binary','-j','.text',obj,rawfile],check=True)
  raw=rawfile.read_bytes();symbols=subprocess.check_output(['nm','-n',obj],text=True).splitlines()
  offset=int(next(line.split()[0] for line in symbols if line.split()[-1]=='_sov_c0_parse'),16)
  if offset:raw=b'\xe9'+struct.pack('<i',offset)+raw
 lines=['# unsafe-module','# Target-aware native C0 parser; operating-system calls use table slot 15.',
  'emit_nt_c0_parse:']
 for index in range(0,len(raw),240):lines.append('    emit_hex_tail("'+raw[index:index+240].hex()+'")')
 lines.append('    return 1')
 text='\n'.join(lines)+'\n';(root/'compilers/windows/c0parse_windows_native.sov').write_text(text)
 return text,{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}

def uscan_port(root):
 source=(root/'tools/native_uscan.c').read_text()
 lo=source.index('static inline U sys3(');hi=source.index('/* uskip gate:',lo)
 source=source[:lo]+source[hi:]
 source=one(source,'U u_scan_core_native(const C *src, U listing, U srclen)',
  'U u_scan_core_native(const C *src, U listing, U srclen, U printer)')
 source=source.replace('sys3(', '((U(*)(U,U,U,U))printer)(')
 assert '"syscall"' not in source
 path=root/'tools/native_windows_uscan.c';path.write_text(source)
 with tempfile.TemporaryDirectory() as temporary:
  td=pathlib.Path(temporary);obj=td/'scan.o';rawfile=td/'scan.bin'
  flags=('-O3 -fPIC -ffreestanding -fno-builtin -fno-jump-tables -fno-tree-vectorize '
   '-fno-tree-switch-conversion -fno-stack-protector '
   '-fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none '
   '-mno-sse -mno-sse2 -mno-sse3 -mno-ssse3 -mno-sse4.1 -mno-sse4.2').split()
  subprocess.run(['gcc','-c',str(path),'-o',str(obj),*flags],check=True)
  assert not subprocess.check_output(['nm','-u',obj],text=True).strip()
  assert 'There are no relocations' in subprocess.check_output(['readelf','-r',obj],text=True)
  subprocess.run(['objcopy','-O','binary','-j','.text',obj,rawfile],check=True)
  raw=rawfile.read_bytes();symbols=subprocess.check_output(['nm','-n',obj],text=True).splitlines()
  offset=int(next(line.split()[0] for line in symbols if line.split()[-1]=='u_scan_core_native'),16)
  if offset:raw=b'\xe9'+struct.pack('<i',offset)+raw
 lines=['# unsafe-module','# Target-aware native unsafe-site scanner; diagnostics use a callback.',
  'emit_nt_u_scan_core:']
 for index in range(0,len(raw),240):lines.append('    emit_hex_tail("'+raw[index:index+240].hex()+'")')
 lines.append('    return 1')
 text='\n'.join(lines)+'\n';(root/'compilers/windows/uscan_windows_native.sov').write_text(text)
 return text,{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}

START='''emit_start:
    emit_hex_tail("4883e4f0")
    calln("_sov_windows_startup")
    emit_hex_tail("488b38488b7008")
    if want_args is 1
        emit_hex_tail("4889fb4889f5")
        emit2(72, 184)
        wp_ga: here()
        emit8(0)
        addp(wp_ga, "glob", "g_argc")
        emit_hex_tail("488918")
        emit2(72, 184)
        wp_gv: here()
        emit8(0)
        addp(wp_gv, "glob", "g_argv")
        emit_hex_tail("4889284889df4889ee")
    emit(233)
    wp_entry: here()
    emit4(0)
    addp(wp_entry, "rel", entry_nm)
'''

def header_source(blob_info):
 # PE sections use the same file offsets and RVAs as the existing flat image.
 # This lets the existing checked patcher retain its complete fixup accounting.
 lines=['win_align n a:','    return n + (a - n % a) % a',
 'win_copy p off s:', '    dummy: _sov_blit(p + off, s, length(s))',
 '    return 0',
 'win_section p at name size rva raw flags:',
 '    win_copy(p, at, name)', '    poke4(p, at + 8, size)',
 '    poke4(p, at + 12, rva)', '    poke4(p, at + 16, raw)',
 '    poke4(p, at + 20, rva)', '    poke4(p, at + 36, flags)',
 '    return 0',
 'win_write_pe path wp_pars:',
 '    flat: peek_i64(wp_pars, 0)',
 '    filesz: peek_i64(wp_pars, 8)',
 '    gfoff: peek_i64(wp_pars, 16)',
 '    sbtot: peek_i64(wp_pars, 24)',
 '    rel_n: peek_i64(wp_pars, 32)',
 '    rel_at: peek_i64(wp_pars, 40)',
 '    glob_addr: peek_i64(wp_pars, 48)',
 '    clen: peek_i64(wp_pars, 56)',
 '    wp_host: win_align(filesz + sbtot, 8)',
 f'    wp_import: wp_host + {8*(2+sum(len(names)+1 for _,names in GROUPS))}',
 '    wp_extra: 8192 + rel_n * 16',
 '    wp_cap: win_align(wp_import + wp_extra, 4096)',
 '    wp_image: _sov_heap_alloc(wp_cap)',
 '    dummy: _sov_bzero(wp_image, wp_cap)',
 '    dummy: _sov_blit(wp_image, flat, filesz)',
 '    dummy: _sov_bzero(wp_image, 4096)',
 '    wp_iat: wp_host + 8',
 # The runtime state and IAT live outside the language's global/BSS wipe
 # range. Reapply the blob's explicit named fixups to those PE host slots.
 # All language globals, literals and BSS still use the original wipe lane.
 *[f'    poke4(wp_image, HDR + wp_rt_base + {at}, wp_host + {8 if name=="wp_api0" else 0} - (HDR + wp_rt_base + {at} + 4))'
   for at,name in blob_info['fixups']],
 '    wp_desc: wp_import',
 '    wp_next: wp_import + 60',
 '    wp_name: wp_next',
 '    wp_next: wp_next + 32',
 '    wp_lookup: wp_next',
 f'    wp_next: wp_next + {8*sum(len(n)+1 for _,n in GROUPS)}',
 '    wp_hint: wp_next']
 apiindex=0;lookoff=0
 for gi,(dll,names) in enumerate(GROUPS):
  lines += [f'    win_copy(wp_image, wp_name + {gi*16}, "{dll}")',
   f'    poke4(wp_image, wp_desc + {gi*20}, wp_lookup + {lookoff})',
   f'    poke4(wp_image, wp_desc + {gi*20+12}, wp_name + {gi*16})',
   f'    poke4(wp_image, wp_desc + {gi*20+16}, wp_iat + {apiindex*8})']
  for name in names:
   lines += [f'    poke8(wp_image, wp_iat + {apiindex*8}, wp_hint)',
    f'    poke8(wp_image, wp_lookup + {lookoff}, wp_hint)',
    f'    win_copy(wp_image, wp_hint + 2, "{name}")',
    f'    wp_hint: win_align(wp_hint + {len(name)+3}, 2)']
   apiindex+=1;lookoff+=8
  apiindex+=1;lookoff+=8
 lines += [
 '    wp_reloc: win_align(wp_hint, 4096)',
 '    wp_ro: wp_reloc',
 '    wp_pages: (gfoff + 4095) / 4096 + 1',
 '    wp_counts: _sov_heap_alloc(wp_pages * 16)',
 '    dummy: _sov_bzero(wp_counts, wp_pages * 16)',
 '    wp_offsets: wp_counts + wp_pages * 8',
 '    wp_index: 0',
 '    as long as wp_index < rel_n',
 '        wp_at: HDR + peek_i64(rel_at, 16 + wp_index * 8)',
 '        wp_page: wp_at / 4096',
 '        poke_i64(wp_counts, wp_page * 8, peek_i64(wp_counts, wp_page * 8) + 1)',
 '        wp_index: wp_index + 1',
 '    wp_page: 0',
 '    as long as wp_page < wp_pages',
 '        wp_count: peek_i64(wp_counts, wp_page * 8)',
 '        if wp_count > 0',
 '            wp_block: win_align(8 + wp_count * 2, 4)',
 '            poke4(wp_image, wp_ro, wp_page * 4096)',
 '            poke4(wp_image, wp_ro + 4, wp_block)',
 '            poke_i64(wp_offsets, wp_page * 8, wp_ro + 8)',
 '            wp_ro: wp_ro + wp_block',
 '        wp_page: wp_page + 1',
 '    wp_index: 0',
 '    as long as wp_index < rel_n',
 '        wp_at: HDR + peek_i64(rel_at, 16 + wp_index * 8)',
 '        wp_page: wp_at / 4096',
 '        wp_slot: peek_i64(wp_offsets, wp_page * 8)',
 '        poke2(wp_image, wp_slot, 40960 + wp_at % 4096)',
 '        poke_i64(wp_offsets, wp_page * 8, wp_slot + 2)',
 '        wp_index: wp_index + 1',
 '    if wp_ro is wp_reloc',
 '        poke4(wp_image, wp_ro + 4, 12)',
 '        wp_ro: wp_ro + 12',
 '    wp_rel_size: wp_ro - wp_reloc',
 '    wp_total: win_align(wp_ro, 4096)',
 '    win_copy(wp_image, 0, "MZ")',
 '    poke4(wp_image, 60, 128)',
 '    win_copy(wp_image, 128, "PE")',
 '    poke2(wp_image, 132, 34404)',
 '    poke2(wp_image, 134, 3)',
 '    poke2(wp_image, 148, 240)',
 '    poke2(wp_image, 150, 34)',
 '    wp_opt: 152',
 '    poke2(wp_image, wp_opt, 523)',
 '    poke4(wp_image, wp_opt + 4, gfoff - 4096)',
 '    poke4(wp_image, wp_opt + 8, wp_total - gfoff)',
 '    poke4(wp_image, wp_opt + 16, 4096)',
 '    poke4(wp_image, wp_opt + 20, 4096)',
 '    poke8(wp_image, wp_opt + 24, BASE)',
 '    poke4(wp_image, wp_opt + 32, 4096)',
 '    poke4(wp_image, wp_opt + 36, 512)',
 '    poke2(wp_image, wp_opt + 40, 6)',
 '    poke2(wp_image, wp_opt + 48, 6)',
 '    poke4(wp_image, wp_opt + 56, wp_total)',
 '    poke4(wp_image, wp_opt + 60, 4096)',
 '    poke2(wp_image, wp_opt + 68, 3)',
 '    poke2(wp_image, wp_opt + 70, 352)',
 '    poke8(wp_image, wp_opt + 72, 8388608)',
 '    poke8(wp_image, wp_opt + 80, 65536)',
 '    poke8(wp_image, wp_opt + 88, 1048576)',
 '    poke8(wp_image, wp_opt + 96, 4096)',
 '    poke4(wp_image, wp_opt + 108, 16)',
 '    poke4(wp_image, wp_opt + 120, wp_desc)',
 '    poke4(wp_image, wp_opt + 124, 60)',
 '    poke4(wp_image, wp_opt + 152, wp_reloc)',
 '    poke4(wp_image, wp_opt + 156, wp_rel_size)',
 '    poke4(wp_image, wp_opt + 208, wp_iat)',
 f'    poke4(wp_image, wp_opt + 212, {8*apiindex})',
 '    win_section(wp_image, 392, ".text", clen, 4096, gfoff - 4096, 1610612768)',
 '    win_section(wp_image, 432, ".data", wp_reloc - gfoff, gfoff, wp_reloc - gfoff, 3221225536)',
 '    win_section(wp_image, 472, ".reloc", wp_rel_size, wp_reloc, wp_total - wp_reloc, 1107296320)',
 '    wp_written: _sov_write_n(path, wp_image, wp_total)',
 '    if wp_written is 0', '        print "Error: cannot write Windows output"',
 '        fail()', '    return 0']
 return '\n'.join(lines)+'\n'

def generate(root,blob_info):
 raise SystemExit("Retired frontend derivation; use tools/fast/build_windows_full.py from native_core.sov")
 linux=(root/'compilers/linux/compiler.sov').read_text()
 shared='\n'.join((root/f'compilers/shared/cx86_p{i}.sov').read_text() for i in range(1,8))
 shared=one(shared,'    if tid is kid_sysc_raw -> return emit_nt_e2(15, 5)\n','')
 shared=re.sub(r'\bsysc_raw\b','wp_sysc_raw',shared)
 shared=replace_task(shared,'wp_sysc_raw','wp_sysc_raw:\n    sysc()\n    return 0')
 shared=shared.replace('thin_main: 1','thin_main: 0')
 (root/'compilers/shared/windows_cx86.sov').write_text('# Generated by tools/build_windows_port.py.\n'+shared)
 (root/'library/windows_cx86.sov').write_text('# unsafe-module\ninclude compilers/shared/windows_cx86.sov\n')
 driver=inline_driver_includes(linux,root/'compilers/linux')
 c0text,c0receipt=c0_port(root)
 ustext,usreceipt=uscan_port(root)
 driver=one(driver,(root/'compilers/linux/c0parse_native.sov').read_text(),c0text)
 driver=one(driver,(root/'compilers/linux/uscan_native.sov').read_text(),ustext)
 driver=one(driver,'u_scan_wide source us_listing us_len:',
  'u_scan_wide source us_listing us_len us_printer:')
 driver=one(driver,'u_scan_wide(src, u_listing, u_srclen)',
  'u_scan_wide(src, u_listing, u_srclen, addr_of wp_native_os)')
 driver=one(driver,'    poke_i64(c0_tbl, 72, 1)\n',
  '    poke_i64(c0_tbl, 72, 1)\n    poke_i64(c0_tbl, 120, addr_of wp_native_os)\n')
 # Linux MAP_NORESERVE relies on demand commitment. Windows must reserve the
 # headroom separately and commit the active payload explicitly; committing
 # the allocator's entire 16x headroom exhausts Windows' commit budget.
 old_alloc='    map: syscall(9, 0, res, 3, 16418, 0 - 1, 0)'
 new_alloc='    map: syscall(9, 0, res, 0, 16418, 0 - 1, 0)\n    dummy: syscall(10, map, total, 3, 0, 0, 0)'
 runtime=one((root/'tools/fast/rt.sov').read_text(),old_alloc,new_alloc)
 (root/'compilers/windows/runtime.sov').write_text(runtime)
 driver=one(driver,'        rt: load_file("runtime.sov")',
  '        rt: load_file("compilers/windows/runtime.sov")')
 driver=one(driver,'    mark("1-rt-loaded")\n','    rt: wp_runtime_source(rt)\n    mark("1-rt-loaded")\n')
 driver=one(driver,'use cx86\n','use windows_cx86\n')
 driver=one(driver,'HDR: 320','HDR: 4096')
 # PE cannot use the ELF compact-header layout. Keep the code RVA and
 # raw offsets at 4096 in every mode, including --tiny.
 driver=one(driver,'            HDR: 232','            HDR: 4096')
 # The runtime distinguishes byte scalars from text pointers below 4 MiB.
 # Use the standard 64-bit PE image base plus HIGH_ENTROPY_VA so Windows
 # relocations keep static text outside that scalar range.
 driver=one(driver,'BASE: 4194304 ', 'BASE: 5368709120 ')
 # An unsafe block header is a complete logical line on both LF and
 # CRLF inputs. Keep the original cursor/line accounting and ignore only
 # the CR terminator while matching the header's seven spelling bytes.
 driver=one(driver,'        if e - k is 7\n',
  '        up_end: e\n        if up_end > k\n'+
  '            if peek_byte(source, up_end - 1) is 13\n'+
  '                up_end: up_end - 1\n        if up_end - k is 7\n')
 driver=re.sub(r'^include ([a-z0-9_]+\.sov)$',r'include ../linux/\1',driver,flags=re.M)
 driver=replace_task(driver,'sysc','sysc:\n    calln("_sov_windows_syscall")\n    return 0')
 driver=replace_task(driver,'emit_pie_walk','emit_pie_walk:\n    return 0')
 driver=replace_task(driver,'emit_start',START)
 driver=replace_task(driver,'stub_diet','stub_diet:\n    return 0')
 # The upward stack walk resumes after an ordinary runtime call. R8 is
 # caller-saved, so preserve the page cursor across the heap wipe.
 driver=one(driver,'            calln("_sov_heap_wipe")\n',
  '            emit2(65, 80)\n            calln("_sov_heap_wipe")\n            emit2(65, 88)\n')
 # A Windows stack must not be committed beyond its original bounds or
 # scrubbed into the loader frames. The private bridge returns safe bytes.
 lo,hi=task_span(driver,'emit_stack_wipe');wipe=driver[lo:hi]
 start=wipe.index('    sw_loop: here()\n');end=wipe.index('    # Library text/list allocation',start)
 wipe=wipe[:start]+'''    sw_loop: here()
    emit_hex_tail("4989fabe00100000b800000100")
    sysc()
    emit_hex_tail("4885c0")
    sw_exit: jz()
    emit_hex_tail("4889c148c1e90331c0fcf348ab498dba00f0ffff41ffc9")
    sw_cap: jz()
    sw_back: jmp()
    put(sw_back, sw_loop - (sw_back + 4))
    patch(sw_exit)
    patch(sw_cap)
'''+wipe[end:]
 start=wipe.index('    up_loop: here()\n');end=wipe.index('    emit(49)\n    emit(219)\n',start)
 wipe=wipe[:start]+'''    up_loop: here()
    emit_hex_tail("4989fabe00100000b800000100")
    sysc()
    emit_hex_tail("4885c0")
    up_exit: jz()
    emit_hex_tail("4889c148c1e90331c0fcf348ab498dba0010000041ffc9")
    up_cap: jz()
    up_back: jmp()
    put(up_back, up_loop - (up_back + 4))
    patch(up_exit)
    patch(up_cap)
'''+wipe[end:]
 driver=driver[:lo]+wipe+driver[hi:]
 driver=replace_task(driver,'run_exec',
  'run_exec path argv argc:\n    return run_prog(path, argv, argc)\n')
 driver=replace_task(driver,'run_prog','''run_prog path argv argc:
    argv2: _sov_heap_alloc((argc + 2) * 8)
    poke_i64(argv2, 0, path)
    k: 1
    i: 1
    as long as i < argc
        a: peek_ptr(argv, i)
        keep: 1
        if _sov_str_eq(a, "-o") is 1
            keep: 0
            i: i + 1
        if not
            if _sov_str_eq(a, "--run") is 1
                keep: 0
            if _sov_str_eq(a, "--exec") is 1
                keep: 0
            if _sov_str_eq(a, "--fmt") is 1
                keep: 0
            if _sov_str_eq(a, "--debug") is 1
                keep: 0
            if _sov_str_eq(a, "--flat") is 1
                keep: 0
            if _sov_str_eq(a, "--bare") is 1
                keep: 0
            if _sov_str_eq(a, path) is 1
                keep: 0
        if keep is 1
            poke_i64(argv2, k * 8, a)
            k: k + 1
        i: i + 1
    poke_i64(argv2, k * 8, 0)
    code: syscall(65537, path, argv2, k, 0, 0, 0)
    if code < 0
        print "Error: cannot run Windows output"
        sys_exit(1)
    sys_exit(code)
    return 0
''')
 driver=replace_task(driver,'par_setup','par_setup:\n    par_late: 0\n    par_do: 0\n    return 0')
 # Always retain the Windows entry stub, including tiny/zero-parameter main.
 driver=one(driver,'    if has_vm is 1\n        glob_names:','    thin_main: 0\n    if has_vm is 1\n        glob_names:')
 driver=one(driver,'    dce_globals()\n',
  '    dce_globals()\n    win_emit_runtime()\n    pk_sync()\n'+
  '    gn_tbl: 0\n    gn_ln: 0\n    fn_htcap: 0\n    fn_sync_hi: 0\n')
 driver=one(driver,'    padto: 4096\n    if gfoff < 65536\n        padto: 16\n','    padto: 4096\n')
 driver=one(driver,'    if filesz + 64 <= 65536\n        dummy: _sov_bzero(flat, filesz + 64)\n',
  '    dummy: _sov_bzero(flat, filesz + 64)\n')
 driver=one(driver,'    if length(inf) is 0\n','    inf: repl(inf, "\\\\", "/")\n    outf: repl(outf, "\\\\", "/")\n    if length(inf) is 0\n')
 driver=one(driver,'self_dir: dirname(peek_i64(argv, 0))','self_dir: dirname(repl(peek_i64(argv, 0), "\\\\", "/"))')
 # No target substitution for Linux-specific SXE or kernel images. Their
 # capability status remains open rather than silently emitting another form.
 driver=one(driver,'    if fmt_mode is 1\n',
  '    if sxe_mode is 1\n        print "Error: Windows SXE support is not restored"\n        fail()\n'+
  '    if kern_mode is 1\n        print "Error: Windows kernel output is not restored"\n        fail()\n'+
  '    if fmt_mode is 1\n')
 # Replace only the final normal write inside the complete ELF layout routine.
 lo,hi=task_span(driver,'write_elf');writer=driver[lo:hi]
 marker='    w: _sov_write_n(path, flat, filesz)\n'
 at=writer.rfind(marker);assert at>=0
 writer=writer[:at]+'    wp_pars: _sov_heap_alloc(64)\n'
 for index,value in enumerate(['flat','filesz','gfoff','sbtot','rel_n','rel_at','glob_addr','clen']):
  writer+=f'    poke_i64(wp_pars, {index*8}, {value})\n'
 writer+='    win_write_pe(path, wp_pars)\n    return 0\n'
 driver=driver[:lo]+writer+driver[hi:]
 driver += '\nwp_native_os n a b c:\n    return syscall(n, a, b, c, 0, 0, 0)\n'
 driver += '\nwp_runtime_source text:\n    return repl(text, '+json.dumps(old_alloc)+', '+json.dumps(new_alloc)+')\n'
 driver += '\nwp_rt_base: 0\ninclude windows_runtime_native.sov\n'+header_source(blob_info)
 path=root/'compilers/windows/compiler.sov';path.write_text('# unsafe-module\n# Generated complete Windows x86-64 driver.\n'+driver)
 return {'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
  'source_bytes':path.stat().st_size,'shared_bytes':len(shared.encode()),
  'linux_source_sha256':hashlib.sha256(linux.encode()).hexdigest(),
  'target_c0':c0receipt,'target_uscan':usreceipt}

def main():
 raise SystemExit("Retired frontend derivation; use tools/fast/build_windows_full.py")
 parser=argparse.ArgumentParser();parser.add_argument('--root',type=pathlib.Path)
 args=parser.parse_args();root=args.root or pathlib.Path(__file__).resolve().parents[1]
 receipt={'schema':1,'no_translation_result_cache':True,'full_parity_complete':False}
 receipt['blob']=blob(root,root/'compilers/windows/windows_runtime_native.sov')
 receipt['driver']=generate(root,receipt['blob'])
 print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
