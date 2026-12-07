from pathlib import Path
import os,sys,subprocess,json,hashlib
r=Path('/root/sovren-fast');os.chdir(r);sys.path.insert(0,str(r/'tools/fast'))
import gen_compiler_algorithms as alg,gen_compiler_native as gen,gen_compiler_scanners as scanners
from source_dependencies import stage_relative_includes
d=Path(__file__).resolve().parent;alg.ROOT=d;gen.ROOT=d;scanners.ROOT=d
stage_relative_includes(r/'tools/fast/native_core.sov',d,(d/'native_core.sov').read_text())
for generation in range(4):
 sys.argv=["gen_compiler_scanners.py","--write"];scanners.main()
 inc=alg.generate();oldinc=(d/'kernels_compiler_algorithms.inc').read_text();(d/'kernels_compiler_algorithms.inc').write_text(inc)
 k=gen.compile_kernels();g=gen.generate(k);s=(d/'native_core.sov').read_text();lo=s.index(gen.BEGIN);hi=s.index(gen.END,lo)+len(gen.END)
 same=inc==oldinc and s[lo:hi]==g
 s=s[:lo]+g+s[hi:];(d/'native_core.sov').write_text(s)
 print('generated',generation,'stable',same,flush=True)
 if same:break
else:raise RuntimeError('generator not stable')
(d/'compiler.sov').write_text(s)
prior=r/'work/completion-20261207/feature-bce-intervals/maintained-2';rows=[]
for i in range(1,6):
 out=d/('scratch'+str(i));p=subprocess.run([prior,d/'compiler.sov','-o',out,'--unsafe','--allow-fs'],capture_output=True,timeout=30);assert not p.returncode,(p.returncode,p.stdout[-500:],p.stderr[-1000:]);rows.append(dict(generation=i,bytes=out.stat().st_size,sha256=hashlib.sha256(out.read_bytes()).hexdigest()));prior=out;print(rows[-1],flush=True)
assert rows[-1]['sha256']==rows[-2]['sha256']==rows[-3]['sha256'];(d/'scratch-build.json').write_text(json.dumps(rows,indent=2)+'\n')
