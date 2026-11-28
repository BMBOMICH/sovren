import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import hashlib,json,subprocess,sys
R=_sovrenos_root();C=_sovren_root()
sys.path.insert(0,str(C/'tools'));from build_windows_port import task_span
text=(R/'kernel/integrated_kernel.sov').read_text();a,b=task_span(text,'main')
body='''main:
    cli()
    sinit()
    sputs("NATIVE LARGE SXE CHECK\\n")
    if dmar_prepare_rmrr() is not 1 -> fail("loader DMAR policy")
    if pm_init() is not 1 -> fail("loader E820 allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    code_len: 2101248
    data_len: 65536
    data_offset: 4096 + code_len
    reloc_offset: data_offset + data_len
    size: reloc_offset + 24
    image_pages: (size + 4095) / 4096
    image: alloc_contig(image_pages)
    code: alloc_contig(code_len / 4096)
    data: alloc_contig(data_len / 4096)
    directory: alloc_frame()
    plan: alloc_frame()
    if image is 0 or code is 0 or data is 0 or directory is 0 or plan is 0 -> fail("loader allocation")
    mem_zero(image, image_pages * 4096)
    mem_zero(directory, 4096)
    poke_raw64(image, 0, 4544595)
    poke_raw64(image + 8, 0, 1)
    poke_raw64(image + 16, 0, 4096)
    poke_raw64(image + 24, 0, 3)
    poke_raw64(image + 32, 0, 1)
    poke_raw64(image + 40, 0, 4096)
    poke_raw64(image + 48, 0, code_len)
    poke_raw64(image + 56, 0, 3)
    poke_raw64(image + 64, 0, data_offset)
    poke_raw64(image + 72, 0, data_len)
    poke_raw64(image + 80, 0, 4)
    poke_raw64(image + 88, 0, reloc_offset)
    poke_raw64(image + 96, 0, 24)
    poke_raw32(image + 4096, 0, 1976)
    poke_byte(image + 4096, 4, 0)
    poke_byte(image + 4096, 5, 195)
    poke_byte(image + 4096, code_len - 1, 91)
    poke_raw64(image + reloc_offset, 0, data_offset)
    poke_raw64(image + reloc_offset + 8, 0, 4096)
    poke_raw64(image + reloc_offset + 16, 0, 1)
    sxe_plan_begin(plan)
    sxe_plan_section(plan, 1, code, code_len, USER_VA)
    sxe_plan_section(plan, 2, 0, 0, USER_VA + 33554432)
    sxe_plan_section(plan, 3, data, data_len, USER_VA + 67108864)
    if sxe_load_sections(image, size, plan) is not code_len -> fail("large SXE load")
    if peek_raw64(plan, 0) is not USER_VA -> fail("large SXE entry")
    if peek_raw64(data, 0) is not USER_VA -> fail("large SXE relocation")
    if peek_raw64(image + data_offset, 0) is not 0 -> fail("SXE input mutated")
    offset: 0
    as long as offset < code_len
        leaf: user_leaf_address(directory, USER_VA + offset, 1)
        if leaf is 0 -> fail("large SXE code table")
        poke_raw64(leaf, 0, code + offset + 5)
        offset: offset + 4096
    offset: 0
    as long as offset < data_len
        leaf: user_leaf_address(directory, USER_VA + 67108864 + offset, 1)
        if leaf is 0 -> fail("large SXE data table")
        poke_raw64(leaf, 0, bor(data + offset + 7, bshl(1, 63)))
        offset: offset + 4096
    root: band(read_cr3(), 4294963200)
    pdpt: band(peek_raw64(root, 0), 4294963200)
    parent: pdpt + 8
    old: peek_raw64(parent, 0)
    poke_raw64(parent, 0, directory + 7)
    write_cr3(read_cr3())
    if cfunc(USER_VA, 0) is not 7 -> fail("loaded SXE instructions")
    if peek_byte(USER_VA, code_len - 1) is not 91 -> fail("large SXE last code page")
    if peek_raw64(USER_VA + 67108864, 0) is not USER_VA -> fail("large SXE mapped data")
    poke_raw64(parent, 0, old)
    write_cr3(read_cr3())
    slot: 0
    as long as slot < 512
        parent_entry: peek_raw64(directory + slot * 8, 0)
        if band(parent_entry, 1) is 1
            table: band(parent_entry, 4294963200)
            index: 0
            as long as index < 512
                value: peek_raw64(table + index * 8, 0)
                if band(value, 1) is 1
                    if free_frame(band(value, 4294963200)) is not 1 -> fail("SXE backing reclamation")
                index: index + 1
            if free_frame(table) is not 1 -> fail("SXE table reclamation")
        slot: slot + 1
    offset: 0
    as long as offset < image_pages
        if free_frame(image + offset * 4096) is not 1 -> fail("SXE image reclamation")
        offset: offset + 1
    if free_frame(directory) is not 1 -> fail("SXE directory reclamation")
    if free_frame(plan) is not 1 -> fail("SXE plan reclamation")
    sputs("NATIVE LARGE SXE PASS\\n")
    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
source=R/'kernel/.compiler-sxe-loader-probe.sov';source.write_text(text[:a]+body+text[b:])
cache=Path('~/.cache/sovrenos-kernel-build');image=cache/'compiler-sxe-loader-probe.img';disk=cache/'compiler-sxe-loader-probe.dsk'
for args in ([C/'compilers/linux/compiler',source,'--kernel','-o',image],[R/'work/build_boot',image,disk]):
    q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=120)
    assert q.returncode==0,q.stdout+q.stderr
with disk.open('r+b') as f:f.truncate(16*1024*1024)
q=subprocess.run(['qemu-system-x86_64','-m','128','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw','-d','int,cpu_reset','-D',str(R/'work/sxe-loader-probe-cpu.log')],capture_output=True,timeout=30)
report=dict(shipping_modules={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [R/'kernel/sxe_native_loader.sov',R/'kernel/user_page_tables.sov']},execution='QEMU system CPU/MMU, allocator-backed mappings, execution of loaded SXE instructions',code_bytes=2101248,data_bytes=65536,whole_os_or_compiler_self_qualification=False,rc=q.returncode,stdout=q.stdout.decode(errors='replace'),stderr=q.stderr.decode(errors='replace'))
report['passed']=q.returncode==99 and b'NATIVE LARGE SXE PASS' in q.stdout
(R/'work/compiler-sxe-loader-native-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
raise SystemExit(0 if report['passed'] else 1)
