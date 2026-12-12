from pathlib import Path
import hashlib,json,os,subprocess,sys,time,statistics
R=Path(__file__).resolve().parents[1];out=R/'candidate-ci';sys.path.insert(0,str(R/'tools/verification'))
from native_windows import memory_job
job=memory_job()
src=R/'tests/exec/alloc.sov';cc=R/'compilers/windows/compiler.exe';image=out/'allocation-diagnostic.exe'
build=subprocess.run([str(cc),str(src),'-o',str(image)],cwd=R,capture_output=True,timeout=30);assert build.returncode==0 and image.is_file()
rows=[]
for sample in range(7):
 start=time.monotonic()
 try:
  p=subprocess.run([str(image)],cwd=R,capture_output=True,timeout=90)
  rc,stdout,stderr=p.returncode,p.stdout,p.stderr
 except subprocess.TimeoutExpired as e:rc,stdout,stderr=124,e.stdout or b'',e.stderr or b''
 rows.append(dict(sample=sample,seconds=time.monotonic()-start,rc=rc,stdout=stdout.decode(errors='replace'),stderr=stderr.decode(errors='replace'),semantic_pass=rc==0 and stdout==b'24000000\n' and not stderr))
 (out/'allocation-diagnostic.json').write_text(json.dumps(dict(rows=rows,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),diagnostic_deadline_s=90,original_required_deadline_s=15,original_deadline_satisfied=all(r['seconds']<=15 and r['semantic_pass'] for r in rows),semantics_passed=all(r['semantic_pass'] for r in rows),scope='Diagnostic only; successful long run does not replace failed original 15-second R3 predicate'),indent=2)+'\n')
print(json.dumps(dict(passed=sum(r['semantic_pass'] for r in rows),failed=sum(not r['semantic_pass'] for r in rows))))
raise SystemExit(int(not all(r['semantic_pass'] for r in rows)))
