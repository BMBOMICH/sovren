from pathlib import Path
import os,sys, json, hashlib, subprocess
C=Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
O=Path(os.environ.get('SOVRENOS_ROOT', str(C.parent/'sovrenos')))
sys.path.insert(0,str(C/'tools'))
from build_windows_port import task_span,replace_task
source=(O/'kernel/integrated_kernel.sov').read_text()
assert '    if base + length > USER_VA + 1073741824\n' in source
module=(O/'kernel/user_prefault.sov').read_text()
injected=replace_task(module,'user_prefault_frame','''user_prefault_frame:
    if fault_after is 0 -> return 0
    if fault_after > 0
        fault_after: fault_after - 1
    return alloc_frame()
''')
source=source.replace('include user_prefault.sov',injected)
anon=(O/'kernel/user_anon_lifecycle.sov').read_text()
injected_anon=replace_task(anon,'user_fork_frame','''user_fork_frame:
    if fault_after is 0 -> return 0
    if fault_after > 0
        fault_after: fault_after - 1
    return alloc_frame()
''')
source=source.replace('include user_anon_lifecycle.sov',injected_anon)
a,b=task_span(source,'main')
body='''fault_after: 0 - 1
prefault_free_count:
    total: 0
    i: RESERVE_FRAMES
    as long as i < MAX_FRAME
        if pm_bit(i) is not 0
            total: total + 1
        i: i + 1
    return total
prefault_case address pages failure:
    baseline: prefault_free_count()
    fault_after: failure
    result: user_vma_prefault(address, pages * 4096)
    if failure >= 0
        if result is not 0 -> fail("injected allocation did not fail")
        if prefault_free_count() is not baseline -> fail("prefault rollback leaked resources")
    if failure < 0
        if result is not 1 -> fail("large prefault did not complete")
    index: 0
    as long as index < pages
        leaf: user_leaf_address(peek_raw64(USER_PD_PHYS, 0), address + index * 4096, 0)
        value: 0
        if leaf is not 0
            value: peek_raw64(leaf, 0)
        if index is 0 or index is 65 or index is 257
            if band(value, 1) is not 1 -> fail("prefault retired previous mapping")
            physical: band(value, 4294963200)
            if peek_byte(physical, 0) is not index % 256 -> fail("prefault changed previous contents")
        if index is not 0 and index is not 65 and index is not 257
            if failure >= 0
                if value is not 0 -> fail("prefault rollback left a new page")
            if failure < 0
                if band(value, 7) is not 7 -> fail("prefault page permission")
                if band(value, bshl(1, 63)) is 0 -> fail("prefault executable data")
                physical: band(value, 4294963200)
                if peek_byte(physical, 0) is not 0 -> fail("prefault uninitialized page")
        index: index + 1
    snum(failure)
    sputs(" PREFAULT CASE PASS\\n")
    return 1
main:
    cli()
    sinit()
    if dmar_prepare_rmrr() is not 1 -> fail("prefault DMAR policy")
    if pm_init() is not 1 -> fail("prefault E820 allocator")
    wrmsr(3221225600, bor(rdmsr(3221225600), 2048))
    directory: alloc_frame()
    if directory is 0 -> fail("prefault directory")
    mem_zero(directory, 4096)
    poke_raw64(USER_PD_PHYS, 0, directory)
    address: USER_VA + 2097152 - 32768
    pages: 1024
    if user_vma_table_init() is not 1 -> fail("prefault VMA init")
    if process_table_init() is not 1 -> fail("VMA process table init")
    token: process_create(0, directory, 0, 0, 0, 0)
    if token is 0 -> fail("VMA process allocation")
    owner: process_record(token)
    resources: peek_raw64(owner + PROCESS_RESOURCE_BASE, 0)
    snapshot: peek_raw64(owner + PROCESS_VMA_ROOT, 0)
    poke_raw64(resources + 4096, 0, 123456789)
    index: 0
    as long as index < USER_VMA_CAPACITY
        if user_vma_map(USER_ANON_BASE + index * 8192, 4096, USER_VMA_READ + USER_VMA_WRITE + USER_VMA_ANON) is not 1 -> fail("expanded VMA capacity")
        index: index + 1
    if user_vma_map(USER_ANON_BASE + USER_VMA_CAPACITY * 8192, 4096, USER_VMA_READ + USER_VMA_WRITE + USER_VMA_ANON) is not 0 -> fail("VMA capacity overflow accepted")
    if user_vma_active_count() is not 511 -> fail("expanded VMA count")
    if process_vma_sync(token) is not 1 -> fail("large process VMA snapshot")
    if peek_raw64(resources + 4096, 0) is not 123456789 -> fail("VMA snapshot overwrote handles")
    epoch: peek_raw64(snapshot, 0)
    if process_vma_sync(token) is not 1 -> fail("unchanged process VMA snapshot")
    if peek_raw64(snapshot, 0) is not epoch -> fail("unchanged VMA advanced epoch")
    if user_vma_table_init() is not 1 -> fail("VMA snapshot clear")
    if process_vma_load(token) is not 1 -> fail("large process VMA restore")
    if process_vma_matches(token) is not 1 -> fail("VMA snapshot roundtrip")
    if user_vma_active_count() is not 511 -> fail("VMA restore lost upper records")
    index: 0
    as long as index < USER_VMA_PAGES
        if free_frame(snapshot + index * 4096) is not 1 -> fail("VMA snapshot resource teardown")
        index: index + 1
    index: 0
    as long as index < PROCESS_RESOURCE_PAGES
        if free_frame(resources + index * 4096) is not 1 -> fail("VMA process resource teardown")
        index: index + 1
    process_table: peek_raw64(PROCESS_RECORDS_PTR, 0)
    index: 0
    as long as index < 4
        if free_frame(process_table + index * 4096) is not 1 -> fail("VMA process table teardown")
        index: index + 1
    poke_raw64(PROCESS_RECORDS_PTR, 0, 0)
    if user_vma_table_init() is not 1 -> fail("prefault VMA restore")
    if user_vma_find_anon_gap(USER_ANON_LIMIT - USER_ANON_BASE) is not USER_ANON_BASE -> fail("large anonymous reservation")
    sputs("VMA 511 RECORDS AND EXPANDED RESERVATION PASS\\n")
    if user_vma_map(address, pages * 4096, USER_VMA_READ + USER_VMA_WRITE + USER_VMA_ANON) is not 1 -> fail("prefault VMA ownership")
    index: 0
    as long as index < pages
        if index is 0 or index is 65 or index is 257
            leaf: user_leaf_address(directory, address + index * 4096, 1)
            physical: alloc_frame()
            if leaf is 0 or physical is 0 -> fail("prefault previous mapping")
            mem_zero(physical, 4096)
            poke_byte(physical, 0, index % 256)
            poke_raw64(leaf, 0, bor(physical + 7, bshl(1, 63)))
        index: index + 1
    baseline: prefault_free_count()
    prefault_case(address, pages, 0)
    prefault_case(address, pages, 16)
    prefault_case(address, pages, 80)
    prefault_case(address, pages, 600)
    prefault_case(address, pages, 0 - 1)
    guard: address + 128 * 4096
    if user_vma_protect(guard, 4096, 0) is not 1 -> fail("guard VMA policy")
    if user_vma_apply_protection(guard, 4096, 0) is not 1 -> fail("guard PTE publication")
    if user_vma_range_ok(guard, 1, 0) is not 0 -> fail("guard remains readable")
    if user_vma_range_ok(guard, 1, 1) is not 0 -> fail("guard remains writable")
    guard_leaf: user_leaf_address(directory, guard, 0)
    if band(peek_raw64(guard_leaf, 0), 4) is not 0 -> fail("guard user hardware permission")
    if user_vma_lock_range(address + 65 * 4096, 4096) is not 1 -> fail("large pin publication")
    if user_vma_lock_range(address + 600 * 4096, 4096) is not 1 -> fail("large pin second table")
    if user_vma_locked_overlap(address + 65 * 4096, 4096) is not 1 -> fail("large pin disappeared")
    if user_vma_locked_overlap(address + 66 * 4096, 4096) is not 0 -> fail("large pin aliased")
    child: alloc_frame()
    child_low: alloc_frame()
    if child is 0 or child_low is 0 -> fail("fork directory allocation")
    mem_zero(child, 4096)
    mem_zero(child_low, 4096)
    poke_raw64(child, 0, child_low + 7)
    fork_baseline: prefault_free_count()
    fault_after: 80
    if user_fork_clone_anon(directory, child) is not 0 -> fail("fork injected allocation failure")
    if prefault_free_count() is not fork_baseline -> fail("fork rollback frame balance")
    fault_after: 0 - 1
    if user_fork_clone_anon(directory, child) is not 1 -> fail("large anonymous fork")
    index: 0
    as long as index < pages
        parent_leaf: user_leaf_address(directory, address + index * 4096, 0)
        child_leaf: user_leaf_address(child, address + index * 4096, 0)
        if child_leaf is 0 -> fail("fork omitted upper table")
        parent_value: peek_raw64(parent_leaf, 0)
        child_value: peek_raw64(child_leaf, 0)
        if band(parent_value, 4294963200) is band(child_value, 4294963200) -> fail("fork shared anonymous backing")
        if band(child_value, USER_PTE_PIN) is not 0 -> fail("fork inherited residency pin")
        if index is 128
            if band(child_value, 4) is not 0 -> fail("fork relaxed guard permission")
        parent_physical: band(parent_value, 4294963200)
        child_physical: band(child_value, 4294963200)
        if peek_byte(parent_physical, 0) is not peek_byte(child_physical, 0) -> fail("fork lost anonymous contents")
        index: index + 1
    if user_vma_unlock_range(address + 65 * 4096, 4096) is not 1 -> fail("large unpin")
    if user_vma_locked_overlap(address + 65 * 4096, 4096) is not 0 -> fail("large unpin incomplete")
    if user_vma_locked_overlap(address + 600 * 4096, 4096) is not 1 -> fail("large unpin changed unrelated page")
    if user_vma_protect(guard, 4096, USER_VMA_READ + USER_VMA_WRITE) is not 1 -> fail("guard VMA restoration")
    if user_vma_apply_protection(guard, 4096, USER_VMA_READ + USER_VMA_WRITE) is not 1 -> fail("guard PTE restoration")
    if user_vma_range_ok(guard, 1, 1) is not 1 -> fail("guard restoration lost copy access")
    if band(peek_raw64(guard_leaf, 0), 7) is not 7 -> fail("guard restoration hardware permission")
    sputs("GUARD POLICY AND FORK PRESERVATION PASS\\n")
    root: band(read_cr3(), 4294963200)
    pdpt: band(peek_raw64(root, 0), 4294963200)
    parent: pdpt + 8
    old: peek_raw64(parent, 0)
    poke_raw64(parent, 0, directory + 7)
    write_cr3(read_cr3())
    poke_byte(address + (pages - 1) * 4096, 0, 91)
    leaf: user_leaf_address(directory, address + (pages - 1) * 4096, 0)
    physical: band(peek_raw64(leaf, 0), 4294963200)
    if peek_byte(physical, 0) is not 91 -> fail("prefault real MMU mapping")
    poke_raw64(parent, 0, child + 7)
    write_cr3(read_cr3())
    if peek_byte(address + (pages - 1) * 4096, 0) is not 0 -> fail("fork inherited parent later write")
    poke_byte(address + (pages - 1) * 4096, 0, 73)
    if peek_byte(physical, 0) is not 91 -> fail("fork child mutated parent")
    poke_raw64(parent, 0, old)
    write_cr3(read_cr3())
    if user_fork_free_anon(child) is not 1 -> fail("fork anonymous teardown")
    if free_frame(child_low) is not 1 -> fail("fork low-table ownership")
    if free_frame(child) is not 1 -> fail("fork directory ownership")
    if user_vma_unlock_range(address + 600 * 4096, 4096) is not 1 -> fail("final unpin")
    sputs("ANON FORK AND PIN NATIVE PASS\\n")
    index: 0
    as long as index < pages
        if index is not 0 and index is not 65 and index is not 257
            leaf: user_leaf_address(directory, address + index * 4096, 0)
            value: peek_raw64(leaf, 0)
            poke_raw64(leaf, 0, 0)
            if free_frame(band(value, 4294963200)) is not 1 -> fail("prefault cleanup")
        index: index + 1
    entry: peek_raw64(directory + 16, 0)
    poke_raw64(directory + 16, 0, 0)
    if free_frame(band(entry, 4294963200)) is not 1 -> fail("prefault cleanup table")
    if prefault_free_count() is not baseline -> fail("prefault final frame balance")
    sputs("PREFAULT NATIVE PASS\\n")
    port_out8(244, 49)
    as long as 1 is 1
        hlt()
'''
probe=O/'kernel/.compiler-prefault-probe.sov'
probe.write_text(source[:a]+body+source[b:])
cache=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')))
cache.mkdir(parents=True,exist_ok=True)
q=subprocess.run([str(C/'compilers/linux/compiler'),str(O/'kernel/build_boot.sov'),'-o',str(cache/'build-boot')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;(cache/'build-boot').chmod(0o755)
image=cache/'prefault.img';disk=cache/'prefault.dsk'
for args in ([C/'compilers/linux/compiler',probe,'--kernel','-o',image],[cache/'build-boot',image,disk]):
    q=subprocess.run(list(map(str,args)),cwd=C,capture_output=True,timeout=90)
    assert q.returncode==0,q.stdout+q.stderr
with disk.open('r+b') as f:f.truncate(16*1024*1024)
q=subprocess.run(['qemu-system-x86_64','-m','128','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw'],capture_output=True,timeout=40)
report=dict(module_sha256=hashlib.sha256(module.encode()).hexdigest(),anon_module_sha256=hashlib.sha256(anon.encode()).hexdigest(),kernel_sha256=hashlib.sha256((O/'kernel/integrated_kernel.sov').read_bytes()).hexdigest(),execution='real allocator, x86-64 instructions and MMU under QEMU system emulation',fault_injection='only user_prefault_frame/user_fork_frame replaced in disposable probe; shipping allocator helpers have no injection',pages=1024,fail_after=[0,16,80,600],fork_fail_after=80,whole_compiler_qualification=False,rc=q.returncode,stdout=q.stdout.decode(errors='replace'),stderr=q.stderr.decode(errors='replace'))
report['passed']=q.returncode==99 and b'PREFAULT NATIVE PASS' in q.stdout and b'ANON FORK AND PIN NATIVE PASS' in q.stdout and q.stdout.count(b'PREFAULT CASE PASS')==5
report.update(vma_capacity=511,anonymous_pool_bytes=805289984,process_snapshot_roundtrip=b'VMA 511 RECORDS AND EXPANDED RESERVATION PASS' in q.stdout)
report['guard_policy_and_fork']=b'GUARD POLICY AND FORK PRESERVATION PASS' in q.stdout
report['passed']=report['passed'] and report['process_snapshot_roundtrip'] and report['guard_policy_and_fork']
(O/'work/compiler-prefault-native-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
raise SystemExit(0 if report['passed'] else 1)
