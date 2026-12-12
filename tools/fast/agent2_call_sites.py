#!/usr/bin/env python3
"""Disjoint call-site tables, stress past both old boundaries, exact cap refusal."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def fixture(count,chunk=1000):
    source='g: 0\nsink:\n    g: g + 1\n'+'    g: g\n'*64+'    return 0\n'
    tasks=[]
    while count:
        take=min(chunk,count);name='batch'+str(len(tasks));tasks.append(name)
        source+=name+':\n'+'    sink()\n'*take+'    return 0\n';count-=take
    return source+'main:\n'+''.join('    '+n+'()\n' for n in tasks)+'    print g\n'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;rows=[]
    core=(ROOT/'tools/fast/native_core.sov').read_text()
    positions=[int(core.split(k+': ')[1].splitlines()[0]) for k in ['CF_POS','CF_ID','CF_ARGC','CF_FROM','CF_SRC','CF_WRAP']]
    maximum=int(core.split('CF_MAX: ')[1].splitlines()[0]);assert all(positions[i]+maximum*8<=positions[i+1] for i in range(len(positions)-1))
    assert positions[0]>=201326592 and positions[-1]+maximum*8<=227000000
    with tempfile.TemporaryDirectory(prefix='sov-call-sites-') as td:
        t=Path(td)
        for count in (8192,9000):
            source=fixture(count);src=t/'stress.sov';src.write_text(source);out=t/'stress'
            p=run([cc,src,'-o',out]);assert p.returncode==0,(count,'compile',p.returncode,p.stderr)
            p=run([out]);assert p.returncode==0 and p.stdout==f'{count}\n'.encode(),(count,p.returncode,p.stdout,p.stderr)
            rows.append(dict(calls=count,source_sha256=hashlib.sha256(source.encode()).hexdigest(),passed=True))
        src=t/'bounded.sov';src.write_text(core.replace('CF_MAX: 131072','CF_MAX: 64',1));bounded=t/'bounded'
        p=run([cc,src,'-o',bounded,'--unsafe','--allow-fs']);assert p.returncode==0,(p.returncode,p.stderr)
        for calls in (64,65):
            source='g: 0\nsink:\n    g: g + 1\n'+'    g: g\n'*64+'    return 0\nmain:\n'+'    sink()\n'*calls+'    print g\n'
            src=t/f'cap{calls}.sov';src.write_text(source);out=t/f'cap{calls}';p=run([bounded,src,'-o',out])
            if calls==64:
                assert p.returncode==0,(calls,p.returncode,p.stderr)
                p=run([out]);assert p.returncode==0 and p.stdout==b'64\n',(p.returncode,p.stdout)
            else:assert p.returncode==2 and b'code 31' in p.stderr and not out.exists(),(calls,p.returncode,p.stderr)
            rows.append(dict(calls=calls,test_capacity=64,rejected=calls>64,passed=True))
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),capacity=maximum,table_offsets=positions,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print('call-site tables: 8192/9000 calls exact; 64-site boundary accepts 64 and refuses 65')
if __name__=='__main__':main()
