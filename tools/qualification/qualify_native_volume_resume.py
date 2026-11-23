from pathlib import Path
import os,subprocess,sys,json,struct,hashlib
C=Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])));O=Path(os.environ.get('SOVRENOS_ROOT', str(C.parent/'sovrenos')))
sys.path.insert(0,str(C/'tools'));from build_windows_port import task_span
W=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR', str(Path.home()/'.cache/sovrenos-kernel-build')))/'native-compiler-qualification';W.mkdir(parents=True,exist_ok=True)
fixture=r'''main:
    data: _sov_read_file("nested/./child/../long-input.sov")
    if data is 0 -> return 11
    if _sov_strlen(data) is not 131073 -> return 12
    if peek_byte(data, 131072) is not 90 -> return 13
    if _sov_write_n("./output.bin", data, 131073) is not 1 -> return 14
    print "NATIVE FILE I/O PASS"
    return 7
'''
(W/'files.sov').write_text(fixture)
q=subprocess.run([str(C/'compilers/operating-systems/sovrenos/compiler'),str(W/'files.sov'),'-o',str(W/'files.sxe')],cwd=C,capture_output=True,timeout=90)
assert q.returncode==0,(q.stdout+q.stderr).decode(errors='replace')
cache=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')));payload=cache/'native-volume-payload.dsk'
cache.mkdir(parents=True,exist_ok=True)
q=subprocess.run([str(C/'compilers/linux/compiler'),str(O/'kernel/build_boot.sov'),'-o',str(cache/'build-boot')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;(cache/'build-boot').chmod(0o755)
def make_volume(path,items):
    blocks=2097152;next_lba=129
    records=[]
    with path.open('wb') as f:
        f.truncate(blocks*512)
        for name,data,cap in items:
            cap=(max(len(data),cap)+511)//512*512
            rec=bytearray(512);raw=name.encode();assert len(raw)<256
            rec[:len(raw)]=raw
            struct.pack_into('<QQQQQ',rec,384,len(data),next_lba,cap,420,1)
            records.append(rec)
            f.seek(next_lba*512);f.write(data);next_lba+=cap//512
        f.seek(0);f.write(struct.pack('<QQQQ',1398165070,1,blocks,next_lba)+bytes(480))
        for i in range(128):f.write(records[i] if i<len(records) else bytes(512))
items=[('files.sxe',(W/'files.sxe').read_bytes(),0),('nested/long-input.sov',b'A'*131072+b'Z',0),('output.bin',b'',67108864)]
make_volume(payload,items)
source=(O/'kernel/integrated_kernel.sov').read_text();a,b=task_span(source,'main')
body=r'''main:
    cli()
    sinit()
    sputs("NATIVE VOLUME CHECK\n")
    if dmar_prepare_rmrr() is not 1 -> fail("volume DMAR")
    if pm_init() is not 1 -> fail("volume allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    if ata_identify() is not 1 -> fail("volume ATA")
    if common_block_registry_init() is not 1 -> fail("volume common block registry")
    if common_block_register(1, peek_raw64(ATA_CAPACITY, 0), KBLK_DEVICE_FLUSH) is not 1 -> fail("volume common device")
    poke_raw64(BLOCK_BACKEND, 0, 1)
    if native_volume_mount(0) is not 1 -> fail("volume mount")
    if user_boundary_selftest() is not 1 -> fail("volume copy pool")
    if process_table_init() is not 1 -> fail("volume process table")
    handlep: alloc_frame()
    argv: alloc_frame()
    if handlep is 0 or argv is 0 -> fail("volume handles")
    kh_table_init(handlep, 16)
    poke_raw64(USER_HANDLES_PTR, 0, handlep)
    poke_raw64(USER_CAPS, 0, 1)
    rights: KH_RIGHT_WRITE + KH_RIGHT_POLL + KH_RIGHT_DUP
    if kh_install(handlep, 16, 1, 3, KH_TYPE_CONSOLE, rights, 0) is not 1 -> fail("volume stdout")
    if kh_install(handlep, 16, 2, 4, KH_TYPE_CONSOLE, rights, 0) is not 1 -> fail("volume stderr")
    poke_raw64(argv, 0, "files.sxe")
    result: native_package_run("files.sxe", 1, argv)
    snum(result)
    sputs(" NATIVE VOLUME RESULT\n")
    if result is not 7 -> fail("volume file fixture")
    sputs("NATIVE VOLUME PASS\n")
    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
probe=O/'kernel/.native-volume-probe.sov';probe.write_text(source[:a]+body+source[b:])
image=cache/'native-volume-probe.img';disk=cache/'native-volume-probe.dsk'
for args in ([C/'compilers/linux/compiler',probe,'--kernel','-o',image],[cache/'build-boot',image,disk]):
    q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=120);assert q.returncode==0,(q.stdout+q.stderr).decode(errors='replace')
log=cache/'native-volume-cpu.log'
cmd=['qemu-system-x86_64','-m','512','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw,index=0','-drive',f'file={payload},format=raw,index=1']
try:
    q=subprocess.run(cmd,capture_output=True,timeout=45);rc,stdout,stderr=q.returncode,q.stdout,q.stderr
except subprocess.TimeoutExpired as e:rc,stdout,stderr=124,e.stdout or b'',e.stderr or b''
with payload.open('rb') as f:
    f.seek(3*512);record=f.read(512);length,start=struct.unpack_from('<QQ',record,384)
    f.seek(start*512);data=f.read(length)
report=dict(rc=rc,stdout=stdout.decode(errors='replace'),stderr=stderr.decode(errors='replace'),output_bytes=length,output_matches=data==items[1][1])
report['passed']=rc==99 and b'NATIVE VOLUME PASS' in stdout and report['output_matches']
(O/'work/compiler-native-volume-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
sys.exit(0 if report['passed'] else 1)
