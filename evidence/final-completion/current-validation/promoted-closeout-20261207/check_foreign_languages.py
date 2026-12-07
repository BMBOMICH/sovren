from pathlib import Path
import sys,os,subprocess,tempfile,json,hashlib
r=Path('/root/sovren-fast');w=r/'work/completion-20261207/closeout';os.chdir(r)
sys.path[:0]=[str(r/'tools/fast'),str(r/'tools/verification')]
import build_macho,agent8_macho_gate as gate,windows_language
cases=windows_language.fixtures();rows=[]
module=r/'library/apple_promoted_compile_probe_20261207.sov';assert not module.exists()
try:
 with tempfile.TemporaryDirectory(prefix='sov-promoted-apple-') as td:
  d=Path(td)
  for target,spec in build_macho.TARGETS.items():
   driver=r/'compilers/apple'/target/'compiler';checked=0;failures=[]
   for case in cases:
    src=d/'case.sov';src.write_text(case['source'].replace('WT7_MODULE',module.stem));windows_language.prepare_files(case,d,module)
    image=d/'case.macho';image.unlink(missing_ok=True)
    p=subprocess.run([driver,src,'-o',image],capture_output=True,timeout=15)
    good=(p.returncode==2 and b'error:' in p.stderr and not image.exists()) if case['reject'] else (p.returncode==0 and image.exists())
    if good and not case['reject']:gate.inspect(image.read_bytes(),spec);checked+=1
    if not good:failures.append(dict(group=case['group'],name=case['name'],rc=p.returncode,stderr=p.stderr.decode()))
   instructions=[]
   for name,source,expected in [('empty','main:\n    return 0\n',b''),('hello','main:\n    print 42\n',b'42\n'),('mutable','g: 0\nmain:\n    g: 42\n    print g\n',b'42\n'),('argv','main argc argv:\n    print argc\n    unsafe:\n        print as text peek_ptr(argv,1)\n',b'2\nalpha\n')]:
    src=d/'instruction.sov';src.write_text(source);image=d/'instruction.macho'
    subprocess.run([driver,src,'-o',image],capture_output=True,check=True,timeout=15)
    raw=image.read_bytes();info=gate.inspect(raw,spec);payload=d/'instruction.elf';gate.posix_payload(raw,info,payload,spec[3])
    command=[payload] if spec[3]=='x64' else ['qemu-aarch64',payload]
    if name=='argv':command.append('alpha')
    p=subprocess.run(command,capture_output=True,timeout=15)
    instructions.append(dict(name=name,rc=p.returncode,stdout=p.stdout.decode(),stderr=p.stderr.decode(),passed=p.returncode==0 and p.stdout==expected))
   row=dict(target=target,driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),case_count=len(cases),compiled_images_checked=checked,failures=failures,instructions=instructions,passed=not failures and all(x['passed'] for x in instructions))
   rows.append(row);print('APPLE',target,row['passed'],len(cases),checked,failures,flush=True)
finally:module.unlink(missing_ok=True)
(w/'promoted-apple-floor.json').write_text(json.dumps(dict(rows=rows,passed=all(x['passed'] for x in rows),scope='Structural Mach-O, signatures, complete maintained fixture compile/refusal controls, and four Linux/QEMU payload controls per profile; no Apple kernel execution claim.'),indent=2)+'\n')
for profile in sorted(p.name for p in (r/'compilers/webassembly').iterdir() if (p/'compiler').is_file()):
 result=subprocess.run([sys.executable,'-B','tools/verification/wasm_language.py',profile,str(r/'compilers/webassembly'/profile/'compiler'),str(w/('promoted-wasm-'+profile+'.json'))],cwd=r)
 print('WASM',profile,result.returncode,flush=True)
