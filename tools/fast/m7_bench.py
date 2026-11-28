"""Cold processes on Desktop and WSL filesystems; no compilation-result cache."""
from pathlib import Path
import hashlib,json,os,shutil,statistics,subprocess,time

ROOT=Path(__file__).resolve().parents[2]
D=Path('/tmp/m7'); PROJECT=D/'linux-project'
SRC=Path('compilers/linux/compiler.sov')
FAST=Path('/tmp/fsp-m7');CONTROL=Path('/tmp/control_compiler')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
env={**os.environ,'FAST_DEPS':str(D/'dependencies.txt')}
subprocess.run([FAST,SRC,'-o',D/'bench-desktop'],cwd=ROOT,env=env,check=True,capture_output=True)
paths=set((D/'dependencies.txt').read_text().splitlines())
manifest=[]
for spelling in sorted(paths):
    src=(ROOT/spelling).resolve();rel=src.relative_to(ROOT)
    dst=PROJECT/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    manifest.append(dict(path=str(rel),bytes=src.stat().st_size,sha256=sha(src)))
sa_root=ROOT.parent/'sovren-assembler'
for name in ('sa','sa.asm'):
    shutil.copyfile(sa_root/name,D/name)
(D/'sa').chmod(0o755)
report=dict(fast=sha(FAST),control=sha(CONTROL),sa=sha(D/'sa'),
            sa_source_bytes=(D/'sa.asm').stat().st_size,dependencies=manifest,
            source_bytes=(ROOT/SRC).stat().st_size,caching=False,
            conditions='WSL2 Ubuntu-24.04; serial, fresh processes, interleaved order; OS page cache uncontrolled',
            kernel=subprocess.check_output(['uname','-a'],text=True).strip(),
            cpus=os.cpu_count(),samples={},comparability='Self-build tasks in different languages, with different source and emitted byte counts.')
for fs,cwd in [('desktop',ROOT),('linux',PROJECT)]:
    samples={'sa':[],'fast':[]}
    for i in range(21):
        for lane in (('sa','fast') if i%2==0 else ('fast','sa')):
            out=D/f'{fs}-{lane}-image';out.unlink(missing_ok=True)
            args=[D/'sa',D/'sa.asm',out] if lane=='sa' else [FAST,SRC,'-o',out]
            t=time.perf_counter_ns();p=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True)
            ms=(time.perf_counter_ns()-t)/1e6
            assert p.returncode==0,(lane,p.returncode,p.stderr)
            samples[lane].append(ms)
    report['samples'][fs]=samples
    summary={k:dict(min_ms=min(v),median_ms=statistics.median(v)) for k,v in samples.items()}
    report.setdefault('summary',{})[fs]=summary
    print(fs,summary,flush=True)
    (D/'benchmark.json').write_text(json.dumps(report,indent=2)+'\n')
assert (D/'desktop-fast-image').read_bytes()==(D/'linux-fast-image').read_bytes()
p=subprocess.run([FAST,SRC,'-o',D/'inprocess-image','--bench','21'],cwd=PROJECT,capture_output=True,check=True)
report['inprocess_stderr']=p.stderr.decode()
report['inprocess_scope']='Lexing through fixup resolution; excludes loading/splicing, ELF serialization and writes.'
(D/'benchmark.json').write_text(json.dumps(report,indent=2)+'\n')
print(p.stderr.decode(),flush=True)
