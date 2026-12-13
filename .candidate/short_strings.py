"""Native Windows string boundary and exact bootstrap qualification."""
from pathlib import Path
import argparse,hashlib,json,os,platform,subprocess,sys
ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
R=a.root.resolve();E=a.output.parent;E.mkdir(parents=True,exist_ok=True);B=E/'short-string-check';B.mkdir(exist_ok=True);cc=R/'compilers/windows/compiler.exe'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sys.path.insert(0,str(R/'tools/verification'));from native_windows import memory_job
job=memory_job();rows=[]
def run(args):
    p=subprocess.run(list(map(str,args)),cwd=R,capture_output=True,timeout=15)
    return p
src=B/'page-end.sov';text='''use string
main:
    unsafe:
        b: syscall(9,0,12288,3,34,0 - 1,0)
        if b < 0
            return 3
        if syscall(10,b,4096,0,0,0,0) is not 0
            return 4
        if syscall(10,b + 8192,4096,0,0,0,0) is not 0
            return 5
        n: 0
        total: 0
        as long as n <= 65
            p: b + 8191 - n
            i: 0
            as long as i < n
                poke_byte(p,i,65 + i % 23)
                i: i + 1
            poke_byte(p,n,0)
            total: total + str_len(p)
            n: n + 1
        print total
        return 0
''';src.write_text(text)
for mode,flags in [('normal',[]),('scalar',['--no-simd'])]:
    image=B/(mode+'.exe');p=run([cc,src,'-o',image,*flags]);assert(p.returncode,p.stdout,p.stderr)==(0,b'',b'')
    p=run([image]);rows.append(dict(name='page-ending-lengths0-through65-'+mode,passed=(p.returncode,p.stdout,p.stderr)==(0,b'2145\n',b''),image_sha256=sha(image),rc=p.returncode,stdout=p.stdout.decode(),stderr=p.stderr.decode()))
bad=B/'guard.sov';bad.write_text(text[:text.index('        n: 0')]+'''        print peek_byte(b + 8192,0)
        return 0
''');image=B/'guard.exe';p=run([cc,bad,'-o',image]);assert(p.returncode,p.stdout,p.stderr)==(0,b'',b'');p=run([image]);rows.append(dict(name='guard-must-fault-negative',passed=p.returncode in [3221225477,-1073741819] and not p.stdout and not p.stderr,rc=p.returncode))
previous=cc
for gen in [1,2]:
    image=B/('gen'+str(gen)+'.exe');p=run([previous,R/'compilers/windows/compiler.sov','-o',image,'--unsafe','--allow-fs']);good=(p.returncode,p.stdout,p.stderr)==(0,b'',b'') and image.read_bytes()==cc.read_bytes();rows.append(dict(name='raw-fixed-point-'+str(gen),passed=good,rc=p.returncode,sha256=sha(image) if image.is_file() else None));assert good;previous=image
j=dict(passed=all(x['passed'] for x in rows),rows=rows,compiler_sha256=sha(cc),host=platform.platform(),scope='Native Windows exact compiler fixed point, every short/transition string length against no-access page, no-simd and guard-fault controls. All complete streams checked.')
a.output.write_text(json.dumps(j,indent=2)+'\n');print('Windows string/fixed-point controls',sum(x['passed'] for x in rows),'/',len(rows));raise SystemExit(int(not j['passed']))
