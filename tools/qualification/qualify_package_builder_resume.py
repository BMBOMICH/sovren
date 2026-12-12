from pathlib import Path
import os,subprocess,json,hashlib,struct
C=Path(os.environ.get('SOVREN_ROOT',str(Path(__file__).resolve().parents[2])))
O=Path(os.environ.get('SOVRENOS_ROOT',str(C.parent/'sovrenos')))
T=Path(__file__).resolve().parent
K=Path(os.environ.get('SOVREN_REPAIR_BUILD_DIR',str(Path.home()/'.cache/sovrenos-kernel-build')));K.mkdir(parents=True,exist_ok=True)
source=O/'tools/package_volume.sov'
images=[]
for i in range(2):
    out=K/f'package-volume-{i}';q=subprocess.run([str(C/'compiler'),str(source),'-o',str(out)],cwd=C,capture_output=True,timeout=90);assert q.returncode==0,q.stdout+q.stderr
    out.chmod(0o755);images.append(out)
assert images[0].read_bytes()==images[1].read_bytes()
binary=K/'package-volume';binary.write_bytes(images[0].read_bytes());binary.chmod(0o755)
data=b'hello'+b'x'*131068;payload=K/'builder-input.bin';payload.write_bytes(data)
manifest=K/'builder.tsv';volume=K/'builder-volume.dsk'
manifest.write_text(f'nested/input\t{payload}\t0\nempty\t-\t4096\n')
q=subprocess.run([str(binary),str(manifest),str(volume)],capture_output=True,timeout=15);assert q.returncode==0,q.stdout+q.stderr
with volume.open('rb') as f:
    head=f.read(512);r1=f.read(512);r2=f.read(512)
    assert struct.unpack_from('<QQQ',head)==(1398165070,1,2097152)
    length,start,capacity,mode,present=struct.unpack_from('<QQQQQ',r1,384)
    assert length==len(data) and start==129 and present==1 and mode==493 and capacity%512==0
    f.seek(start*512);assert f.read(length)==data
    assert r2[:6]==b'empty\0' and struct.unpack_from('<Q',r2,400)[0]==4096
assert volume.stat().st_size==1073741824
bad=['../escape\t-\t0\n','/absolute\t-\t0\n','a//b\t-\t0\n','a/.\t-\t0\n','a\t-\t0\na\t-\t0\n','a\t-\t-1\n','a\t-\t1x\n','a\t-\t1073741825\n','badfields\n','a\t/missing/package/input\t0\n']
negative=[]
for text in bad:
    manifest.write_text(text);q=subprocess.run([str(binary),str(manifest),str(volume)],capture_output=True,timeout=10);negative.append(q.returncode!=0)
assert all(negative)
report=dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),reproducible=True,independent_format_check=True,payload_bytes=len(data),negative_cases=len(bad),passed=True)
(O/'work/compiler-package-builder-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
