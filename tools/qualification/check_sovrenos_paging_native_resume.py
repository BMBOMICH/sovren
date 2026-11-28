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
    sputs("SOVREN COMPILER PAGING CHECK\\n")
    if dmar_prepare_rmrr() is not 1 -> fail("probe DMAR policy")
    if pm_init() is not 1 -> fail("probe E820 allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    directory: alloc_frame()
    low_table: alloc_frame()
    if directory is 0 or low_table is 0 -> fail("probe table allocation")
    mem_zero(directory, 4096)
    mem_zero(low_table, 4096)
    poke_raw64(directory, 0, low_table + 7)
    root: band(read_cr3(), 4294963200)
    pdpt: band(peek_raw64(root, 0), 4294963200)
    parent: pdpt + 8
    old: peek_raw64(parent, 0)
    poke_raw64(parent, 0, directory + 7)
    write_cr3(read_cr3())
    checked: user_high_leaf_check(directory)
    poke_raw64(parent, 0, old)
    write_cr3(read_cr3())
    if checked is not 1 -> fail("probe high leaf hardware access/reclamation")
    if free_frame(low_table) is not 1 -> fail("probe low-table reclamation")
    if free_frame(directory) is not 1 -> fail("probe directory reclamation")
    sputs("COMPILER PAGING NATIVE PASS\\n")
    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
source=R/'kernel/.compiler-paging-probe.sov';source.write_text(text[:a]+body+text[b:])
cache=Path('~/.cache/sovrenos-kernel-build');image=cache/'compiler-paging-probe.img';disk=cache/'compiler-paging-probe.dsk'
report={'shipping_module_sha256':hashlib.sha256((R/'kernel/user_page_tables.sov').read_bytes()).hexdigest(),'execution':'actual x86-64 MMU under QEMU system emulation','whole_os_or_compiler_self_qualification':False}
for args in ([C/'compilers/linux/compiler',source,'--kernel','-o',image],[R/'work/build_boot',image,disk]):
 q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=120);print(q.stdout.decode());assert q.returncode==0,q.stdout+q.stderr
with disk.open('r+b') as f:f.truncate(16*1024*1024)
q=subprocess.run(['qemu-system-x86_64','-m','128','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw','-d','int,cpu_reset','-D',str(R/'work/paging-probe-cpu.log')],capture_output=True,timeout=30)
report.update(rc=q.returncode,stdout=q.stdout.decode(errors='replace'),stderr=q.stderr.decode(errors='replace'),passed=q.returncode==99 and b'COMPILER PAGING NATIVE PASS' in q.stdout)
(R/'work/compiler-paging-native-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report));raise SystemExit(0 if report['passed'] else 1)
