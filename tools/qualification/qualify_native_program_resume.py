from pathlib import Path
import os,sys, subprocess, json, hashlib, struct
C=Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
O=Path(os.environ.get('SOVRENOS_ROOT', str(C.parent/'sovrenos')))
sys.path.insert(0,str(C/'tools'))
from build_windows_port import task_span
W=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR', str(Path.home()/'.cache/sovrenos-kernel-build')))/'native-compiler-qualification';W.mkdir(parents=True,exist_ok=True);W.mkdir(parents=True,exist_ok=True)
for name,body in [('exit','main:\n    return 7\n'),('print','main:\n    print 42\n    return 7\n'),('args','main argc argv:\n    print argc\n    return 7\n')]:
    p=W/(name+'.sov');p.write_text(body);q=subprocess.run([str(C/'compilers/operating-systems/sovrenos/compiler'),str(p),'-o',str(W/(name+'.sxe'))],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr
source=(O/'kernel/integrated_kernel.sov').read_text()
a,b=task_span(source,'main')
body=r'''native_probe_free:
    total: 0
    i: RESERVE_FRAMES
    as long as i < MAX_FRAME
        if pm_bit(i) is not 0
            total: total + 1
        i: i + 1
    return total
native_probe_image lba argc argv:
    header: alloc_frame()
    if header is 0 -> fail("native probe header")
    if ata_blk_read(lba, header) is not 0 -> fail("native probe header I/O")
    length: peek_raw64(header, 0)
    if length < 56 or length > 33554432 -> fail("native probe image length")
    pages: (length + 4095) / 4096
    image: alloc_contig(pages)
    if image is 0 -> fail("native probe image allocation")
    sectors: (length + 511) / 512
    index: 0
    as long as index < sectors
        if ata_blk_read(lba + 1 + index, image + index * 512) is not 0 -> fail("native probe image I/O")
        index: index + 1
    baseline: native_probe_free()
    sputs("LAUNCH\n")
    status: native_program_run(image, length, argc, argv)
    sputs("RETURN ")
    snum(status)
    sputs("\n")
    if status is not 7 -> fail("native program exit status")
    if native_probe_free() is not baseline -> fail("native program resource balance")
    native_release_span(image, pages)
    free_frame(header)
    return 1
main:
    cli()
    sinit()
    sputs("NATIVE SXE LAUNCH CHECK\n")
    if dmar_prepare_rmrr() is not 1 -> fail("native DMAR policy")
    if pm_init() is not 1 -> fail("native allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    if ata_identify() is not 1 -> fail("native ATA device")
    if user_boundary_selftest() is not 1 -> fail("native copy pool")
    if process_table_init() is not 1 -> fail("native process table")
    handlep: alloc_frame()
    argv: alloc_frame()
    if handlep is 0 or argv is 0 -> fail("native console allocation")
    kh_table_init(handlep, 16)
    poke_raw64(USER_HANDLES_PTR, 0, handlep)
    poke_raw64(USER_CAPS, 0, 1)
    rights: KH_RIGHT_WRITE + KH_RIGHT_POLL + KH_RIGHT_DUP
    if kh_install(handlep, 16, 1, 3, KH_TYPE_CONSOLE, rights, 0) is not 1 -> fail("native stdout")
    if kh_install(handlep, 16, 2, 4, KH_TYPE_CONSOLE, rights, 0) is not 1 -> fail("native stderr")
    poke_raw64(argv, 0, "probe")
    poke_raw64(argv + 8, 0, "first")
    poke_raw64(argv + 16, 0, "second")
    native_probe_image(131072, 1, argv)
    native_probe_image(139264, 1, argv)
    native_probe_image(147456, 3, argv)
    native_probe_image(131072, 1, argv)
    free_frame(argv)
    free_frame(handlep)
    poke_raw64(USER_HANDLES_PTR, 0, 0)
    if user_copy_pool_destroy() is not 1 -> fail("native copy teardown")
    sputs("NATIVE SXE LAUNCH PASS\n")
    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
probe=O/'kernel/.native-program-probe.sov'
probe.write_text(source[:a]+body+source[b:])
cache=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')));cache.mkdir(parents=True,exist_ok=True)
cache.mkdir(parents=True,exist_ok=True)
q=subprocess.run([str(C/'compilers/linux/compiler'),str(O/'kernel/build_boot.sov'),'-o',str(cache/'build-boot')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;(cache/'build-boot').chmod(0o755)
image=cache/'native-program-probe.img';disk=cache/'native-program-probe.dsk'
for args in ([C/'compilers/linux/compiler',probe,'--kernel','-o',image],[cache/'build-boot',image,disk]):
    q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=120)
    assert q.returncode==0,(q.stdout+q.stderr).decode(errors='replace')
payload=cache/'native-program-payload.dsk'
with payload.open('wb') as f:
    f.truncate(96*1024*1024)
    for lba,name in [(131072,'exit'),(139264,'print'),(147456,'args')]:
        data=(W/(name+'.sxe')).read_bytes()
        f.seek(lba*512);f.write(struct.pack('<Q',len(data))+bytes(504));f.write(data)
log=cache/'native-program-cpu.log'
cmd=['qemu-system-x86_64','-m','512','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw,index=0','-drive',f'file={payload},format=raw,index=1']
try:
    q=subprocess.run(cmd,capture_output=True,timeout=25)
    rc,stdout,stderr=q.returncode,q.stdout,q.stderr
except subprocess.TimeoutExpired as e:
    rc,stdout,stderr=124,e.stdout or b'',e.stderr or b''
report=dict(module_sha256=hashlib.sha256((O/'kernel/native_program.sov').read_bytes()).hexdigest(),rc=rc,stdout=stdout.decode(errors='replace'),stderr=stderr.decode(errors='replace'))
report['passed']=rc==99 and b'NATIVE SXE LAUNCH PASS' in stdout and stdout.count(b'RETURN 7')==4 and b'42\n' in stdout and b'3\n' in stdout
(O/'work/compiler-native-launch-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
sys.exit(0 if report['passed'] else 1)
