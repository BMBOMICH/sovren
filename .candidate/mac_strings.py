from pathlib import Path
import hashlib,json,platform,subprocess as sp,time,resource,tempfile
r=Path(__file__).resolve().parents[1];cc=r/'compilers/apple/macos/compiler.macos';ev=r/'candidate-ci/mac-strings.json'
assert platform.machine()=='x86_64' and platform.system()=='Darwin'
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
prefix='''use string
main:
    unsafe:
        b: syscall(9,0,12288,3,34,0 - 1,0)
        if b < 0
            return 3
        if syscall(10,b,4096,0,0,0,0) is not 0
            return 4
        if syscall(10,b + 8192,4096,0,0,0,0) is not 0
            return 5
'''
body='''        n: 0
        as long as n <= 4095
            p: b + 8191 - n
            i: 0
            as long as i < n
                poke_byte(p,i,65 + i % 23)
                i: i + 1
            poke_byte(p,n,0)
            if str_len(p) is not n
                return 8
            n: n + 1
        print n
        return 0
'''
rows=[]
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 for name,flags,src,expected,rounds in [('normal',[],prefix+body,b'4096\n',1),('scalar',['--no-simd'],prefix+body,b'4096\n',1),('guard',[],prefix+'        print peek_byte(b + 8192,0)\n        return 0\n',None,1),('alloc',[],None,b'24000000\n',5)]:
  p=d/(name+'.sov');img=d/name
  if src:p.write_text(src)
  else:p=r/'tests/exec/alloc.sov'
  q=sp.run([cc,p,'-o',img,*flags],cwd=r,capture_output=True,timeout=15);assert (q.returncode,q.stdout,q.stderr)==(0,b'',b'');img.chmod(0o755)
  check=sp.run(['codesign','--verify','--strict',img],capture_output=True);assert check.returncode==0
  for i in range(rounds):
   t=time.perf_counter_ns()
   try:
    q=sp.run([img],cwd=r,capture_output=True,timeout=15);rc,so,se=q.returncode,q.stdout,q.stderr
   except sp.TimeoutExpired:rc,so,se=124,b'',b'timeout'
   ns=time.perf_counter_ns()-t;passed=(rc,so,se)==(0,expected,b'') if expected is not None else rc in (-11,-10) and not so and not se
   rows.append(dict(name=name,index=i,ns=ns,passed=passed,rc=rc,stdout=so.decode(errors='replace'),stderr=se.decode(errors='replace'),image=sha(img),size=img.stat().st_size,source=sha(p),codesign_verify=check.returncode))
   ev.write_text(json.dumps(dict(compiler=sha(cc),platform=platform.platform(),rows=rows,passed=len(rows)==8 and all(x['passed'] for x in rows)),indent=2)+'\n')
raise SystemExit(int(not (len(rows)==8 and all(x['passed'] for x in rows))))
