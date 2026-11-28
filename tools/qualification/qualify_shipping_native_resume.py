from pathlib import Path
import os,subprocess,sys,json,struct,re,hashlib,os,time
C=Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])));O=Path(os.environ.get('SOVRENOS_ROOT', str(C.parent/'sovrenos')));W=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR', str(Path.home()/'.cache/sovrenos-kernel-build')))/'native-compiler-qualification';W.mkdir(parents=True,exist_ok=True);cache=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')));cache.mkdir(parents=True,exist_ok=True)
cache.mkdir(parents=True,exist_ok=True)
q=subprocess.run([str(C/'compilers/linux/compiler'),str(O/'kernel/build_boot.sov'),'-o',str(cache/'build-boot')],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;(cache/'build-boot').chmod(0o755)
sources={'compiler.sov':(C/'compilers/operating-systems/sovrenos/compiler.sov').read_bytes(),'native_service.sov':(C/'compilers/operating-systems/sovrenos/native_service.sov').read_bytes(),'runtime.sov':(C/'compilers/operating-systems/sovrenos/runtime.sov').read_bytes(),'compilers/operating-systems/sovrenos/runtime.sov':(C/'compilers/operating-systems/sovrenos/runtime.sov').read_bytes()}
cases=sorted((C/'tests/conformance/corpus').glob('c[0-9][0-9]_*.sov'))
assert len(cases)==16
for case in cases:sources['corpus/'+case.name]=case.read_bytes()
pending=list(sources)
while pending:
    name=pending.pop()
    for kind,token in re.findall(r'^(use|include)\s+([^\s#]+)',sources[name].decode(),re.M):
        if kind=='use':target=Path('library')/(token+'.sov')
        else:
            target=Path(os.path.normpath(str(Path(name).parent/token)))
            if target.as_posix() in sources:continue
            if not (C/target).is_file():target=Path(token)
            if not (C/target).is_file():target=Path('library')/token
        key=target.as_posix()
        if key not in sources:
            assert (C/target).is_file(),key
            sources[key]=(C/target).read_bytes();pending.append(key)
items=[('compiler.sxe',(C/'compilers/operating-systems/sovrenos/compiler.sxe').read_bytes(),0)]+[(k,v,0) for k,v in sources.items()]+[(f'g-{g}.sxe',b'',8388608) for g in 'bcd']+[(p.stem+'.sxe',b'',4194304) for p in cases]+[('tmp/sovren_conf.tmp',b'',4194304),('boot.args',b'',8192)]
assert len(items)<=128
payload=cache/'shipping-native-volume.dsk';blocks=2097152;next_lba=129;positions={}
package_inputs=cache/'package-inputs';package_inputs.mkdir(parents=True,exist_ok=True)
manifest=cache/'shipping-volume.tsv';lines=[]
for index,(name,data,capacity) in enumerate(items):
    input_path=package_inputs/str(index);input_path.write_bytes(data)
    lines.append(name+'\t'+(str(input_path) if data else '-')+'\t'+str(capacity))
manifest.write_text('\n'.join(lines)+'\n')
builder=cache/'package-volume'
q=subprocess.run([str(C/'compiler'),str(O/'tools/package_volume.sov'),'-o',str(builder)],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr;builder.chmod(0o755)
q=subprocess.run([str(builder),str(manifest),str(payload)],capture_output=True,timeout=30);assert q.returncode==0,q.stdout+q.stderr
with payload.open('rb') as f:
    header=f.read(512);assert struct.unpack_from('<QQQ',header)==(1398165070,1,blocks)
    for index,(name,data,cap) in enumerate(items):
        record=f.read(512);assert record[:len(name)+1]==name.encode()+b'\0'
        length,start,capacity=struct.unpack_from('<QQQ',record,384)
        assert length==len(data) and capacity>=length
        positions[name]=(index,start,capacity)
images=[]
for i in range(2):
    image=cache/f'shipping-native-{i}.img';q=subprocess.run([str(C/'compilers/linux/compiler'),str(O/'kernel/integrated_kernel.sov'),'--kernel','-o',str(image)],cwd=C,capture_output=True,timeout=120)
    assert q.returncode==0,(q.stdout+q.stderr)[-2000:];images.append(image)
assert images[0].read_bytes()==images[1].read_bytes()
disk=cache/'shipping-native.dsk';q=subprocess.run([str(cache/'build-boot'),str(images[0]),str(disk)],capture_output=True);assert q.returncode==0
report={'shipping_kernel_sha256':hashlib.sha256(images[0].read_bytes()).hexdigest(),'kernel_reproducible':True,'execution':'shipping kernel main -> native_package_boot -> native_package_run, QEMU x86-64 CPU/MMU and persistent ATA/common block volume','self':[],'cases':[],'complete':False}
report_path=O/'work/compiler-shipping-native-report.json'
def save():report_path.write_text(json.dumps(report,indent=2))
def read_file(name):
    index,_,_=positions[name]
    with payload.open('rb') as f:
        f.seek((index+1)*512);r=f.read(512);length,start=struct.unpack_from('<QQ',r,384);f.seek(start*512);return f.read(length)
def boot(args,label):
    command=('\n'.join(args)+'\n').encode();index,start,capacity=positions['boot.args'];assert len(command)<=capacity
    with payload.open('r+b') as f:
        f.seek(start*512);f.write(command);f.seek((index+1)*512+384);f.write(struct.pack('<Q',len(command)))
    cmd=['qemu-system-x86_64','-m','768','-display','none','-serial','stdio','-no-reboot','-device','isa-debug-exit,iobase=0xf4,iosize=0x04','-drive',f'file={disk},format=raw,index=0','-drive',f'file={payload},format=raw,index=1']
    begin=time.monotonic()
    try:q=subprocess.run(cmd,capture_output=True,timeout=90);rc,stdout,stderr=q.returncode,q.stdout.decode(errors='replace'),q.stderr.decode(errors='replace')
    except subprocess.TimeoutExpired as e:rc,stdout,stderr=124,(e.stdout or b'').decode(errors='replace'),(e.stderr or b'').decode(errors='replace')
    result=dict(rc=rc,stdout=stdout,stderr=stderr,seconds=round(time.monotonic()-begin,3))
    print(label,rc,stdout[-180:].replace('\n',' | '),flush=True)
    return result
for previous,generation in [('compiler','b'),('g-b','c'),('g-c','d')]:
    run=boot([previous+'.sxe','compiler.sov','-o',f'g-{generation}.sxe'],'self '+generation)
    data=read_file(f'g-{generation}.sxe');(W/f'shipping-generation-{generation}.sxe').write_bytes(data)
    cell={'generation':generation,'execution':run,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'passed':run['rc']==99 and '0 NATIVE PACKAGE EXIT' in run['stdout'] and data==(C/'compilers/operating-systems/sovrenos/compiler.sxe').read_bytes()}
    report['self'].append(cell);save()
    if not cell['passed']:print(json.dumps(report));sys.exit(1)
import importlib.util
spec=importlib.util.spec_from_file_location('conformance',C/'tests/conformance/language_conformance.py');oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
expected={name:'\n'.join(lines)+'\n' for name,lines in oracle.EXPECTED.items()}
for case in cases:
    compile_run=boot(['g-d.sxe','corpus/'+case.name,'-o',case.stem+'.sxe'],'compile '+case.name)
    args=[case.stem+'.sxe']+(['alpha','beta'] if case.name=='c07_argv.sov' else [])
    run=boot(args,'run '+case.name)
    prefix='SOVREN COMMON INTEGRATED KERNEL\n';suffix='0 NATIVE PACKAGE EXIT\n';out=run['stdout']
    output=out[len(prefix):-len(suffix)] if out.startswith(prefix) and out.endswith(suffix) else None
    cell={'name':case.name,'compile':compile_run,'execution':run,'output':output,'expected':expected[case.name],'passed':compile_run['rc']==99 and '0 NATIVE PACKAGE EXIT' in compile_run['stdout'] and run['rc']==99 and output==expected[case.name]}
    report['cases'].append(cell);save()
    if not cell['passed']:print(json.dumps(cell));sys.exit(1)
report.update(complete=True,corpus_passed=len(report['cases']),four_identical_self_images=True,compiler_source_sha256=hashlib.sha256((C/'compilers/operating-systems/sovrenos/compiler.sov').read_bytes()).hexdigest(),native_compiler_sha256=hashlib.sha256((C/'compilers/operating-systems/sovrenos/compiler.sxe').read_bytes()).hexdigest(),linux_cross_compiler_sha256=hashlib.sha256((C/'compilers/operating-systems/sovrenos/compiler').read_bytes()).hexdigest());save();print(json.dumps({k:v for k,v in report.items() if k not in ('cases','self')}),flush=True)
