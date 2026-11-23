from pathlib import Path
import os,subprocess,sys,struct,json,hashlib
C=Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])));O=Path(os.environ.get('SOVRENOS_ROOT', str(C.parent/'sovrenos')))
sys.path.insert(0,str(C/'tools'));from build_windows_port import task_span
W=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR', str(Path.home()/'.cache/sovrenos-kernel-build')))/'native-compiler-qualification';W.mkdir(parents=True,exist_ok=True);K=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')))
K.mkdir(parents=True,exist_ok=True)
q=subprocess.run([str(C/'compiler'),str(O/'kernel/build_boot.sov'),'-o',str(K/'build-boot')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;(K/'build-boot').chmod(0o755)
fixture=r'''main:
    buffer: _sov_heap_alloc(4096)
    h: syscall(2, "input", 0, 0, 0, 0, 0)
    if h < 0 -> return 10
    d: syscall(32, h, 0, 0, 0, 0, 0)
    if d < 0 -> return 11
    if syscall(0, h, buffer, 1, 0, 0, 0) is not 1 -> return 12
    if peek_byte(buffer, 0) is not 65 -> return 13
    if syscall(0, d, buffer, 1, 0, 0, 0) is not 1 -> return 14
    if peek_byte(buffer, 0) is not 66 -> return 15
    if syscall(3, h, 0, 0, 0, 0, 0) is not 0 -> return 16
    if syscall(0, h, buffer, 1, 0, 0, 0) is not 0 - 9 -> return 17
    if syscall(0, d, buffer, 1, 0, 0, 0) is not 1 -> return 18
    if peek_byte(buffer, 0) is not 67 -> return 19
    if syscall(1, d, buffer, 1, 0, 0, 0) is not 0 - 9 -> return 20
    if syscall(8, d, 0 - 1, 0, 0, 0, 0) is not 0 - 22 -> return 21
    if syscall(8, d, 0, 3, 0, 0, 0) is not 0 - 22 -> return 22
    syscall(3, d, 0, 0, 0, 0, 0)
    h: syscall(2, "input", 1, 0, 0, 0, 0)
    if h < 0 -> return 23
    if syscall(0, h, buffer, 1, 0, 0, 0) is not 0 - 9 -> return 24
    if syscall(8, h, 1, 2, 0, 0, 0) is not 4 -> return 25
    if syscall(1, h, buffer, 1, 0, 0, 0) is not 0 - 22 -> return 26
    syscall(3, h, 0, 0, 0, 0, 0)
    if syscall(2, "missing", 0, 0, 0, 0, 0) is not 0 - 2 -> return 27
    if syscall(2, "../escape", 0, 0, 0, 0, 0) >= 0 -> return 28
    count: 0
    as long as count < 13
        if syscall(2, "input", 0, 0, 0, 0, 0) < 0 -> return 29
        count: count + 1
    if syscall(2, "input", 0, 0, 0, 0, 0) is not 0 - 24 -> return 30
    print "FILE LIFECYCLE PASS"
    return 7
'''
(W/'file-edges.sov').write_text(fixture)
q=subprocess.run([str(C/'compilers/operating-systems/sovrenos/compiler'),str(W/'file-edges.sov'),'-o',str(W/'file-edges.sxe')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr
payload=K/'volume-edges.dsk'
def make():
    next_lba=129;records=[]
    with payload.open('wb') as f:
        f.truncate(1073741824)
        for name,data in [('file-edges.sxe',(W/'file-edges.sxe').read_bytes()),('input',b'ABC')]:
            capacity=(len(data)+511)//512*512;r=bytearray(512);r[:len(name)]=name.encode();struct.pack_into('<QQQQQ',r,384,len(data),next_lba,capacity,493,1);records.append(r);f.seek(next_lba*512);f.write(data);next_lba+=capacity//512
        f.seek(0);f.write(struct.pack('<QQQQ',1398165070,1,2097152,next_lba)+bytes(480));f.write(b''.join(records)+bytes((128-len(records))*512))
make()
source=(O/'kernel/integrated_kernel.sov').read_text();a,b=task_span(source,'main')
common=r'''edge_free:
    total: 0
    i: RESERVE_FRAMES
    as long as i < MAX_FRAME
        if pm_bit(i) is not 0 -> total: total + 1
        i: i + 1
    return total
main:
    cli()
    sinit()
    if dmar_prepare_rmrr() is not 1 -> fail("edge DMAR")
    if pm_init() is not 1 -> fail("edge allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    if ata_identify() is not 1 -> fail("edge ATA")
    if common_block_registry_init() is not 1 -> fail("edge block registry")
    if common_block_register(1, peek_raw64(ATA_CAPACITY, 0), KBLK_DEVICE_FLUSH) is not 1 -> fail("edge block device")
    poke_raw64(BLOCK_BACKEND, 0, 1)
'''
positive=r'''    if native_volume_mount(0) is not 1 -> fail("edge volume mount")
    if user_boundary_selftest() is not 1 -> fail("edge user boundary")
    if process_table_init() is not 1 -> fail("edge process table")
    argv: alloc_frame()
    poke_raw64(argv, 0, "file-edges.sxe")
    baseline: edge_free()
    if native_package_run("file-edges.sxe", 1, argv) is not 7 -> fail("edge file fixture")
    if edge_free() is not baseline -> fail("edge file handles leaked")
    if native_package_run("file-edges.sxe", 1, argv) is not 7 -> fail("edge repeat fixture")
    if edge_free() is not baseline -> fail("edge repeated handles leaked")
    sputs("VOLUME EDGES PASS\n")
'''
negative=r'''    baseline: edge_free()
    if native_volume_mount(0) is not 0 - 8 -> fail("malformed volume accepted")
    if NV_ACTIVE is not 0 -> fail("failed mount active")
    if edge_free() is not baseline -> fail("failed mount resources leaked")
    sputs("VOLUME EDGES PASS\n")
'''
tail=r'''    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
def build(body,label):
    probe=O/f'kernel/.volume-edge-{label}.sov';probe.write_text(source[:a]+common+body+tail+source[b:]);image=K/f'volume-edge-{label}.img';disk=K/f'volume-edge-{label}.dsk'
    for args in ([C/'compiler',probe,'--kernel','-o',image],[K/'build-boot',image,disk]):
        q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=120);assert q.returncode==0,q.stdout+q.stderr
    return disk
def boot(disk):
    q=subprocess.run(['qemu-system-x86_64','-m','512','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw,index=0','-drive',f'file={payload},format=raw,index=1'],capture_output=True,timeout=25)
    assert q.returncode==99 and b'VOLUME EDGES PASS' in q.stdout,(q.returncode,q.stdout,q.stderr)
    return q.stdout.decode()
report={'lifecycle':boot(build(positive,'positive')),'negative':[]}
disk=build(negative,'negative')
mutations=[('bad magic',0,struct.pack('<Q',0)),('bad version',8,struct.pack('<Q',2)),('out of device',16,struct.pack('<Q',2097153)),('bad directory marker',512+416,struct.pack('<Q',2)),('length > capacity',1024+384,struct.pack('<Q',513)),('nonaligned extent',1024+400,struct.pack('<Q',513)),('overlap',1024+392,struct.pack('<Q',129)),('noncanonical path',1024,b'../a\0'),('duplicate',1024,b'file-edges.sxe\0')]
for name,offset,data in mutations:
    make()
    with payload.open('r+b') as f:f.seek(offset);f.write(data)
    report['negative'].append({'name':name,'stdout':boot(disk),'passed':True})
report.update(passed=True,module_sha256=hashlib.sha256((O/'kernel/native_volume.sov').read_bytes()).hexdigest())
(O/'work/compiler-volume-edges-report.json').write_text(json.dumps(report,indent=2));print(json.dumps({'passed':True,'negative_cases':len(mutations),'lifecycle':report['lifecycle']}),flush=True)
