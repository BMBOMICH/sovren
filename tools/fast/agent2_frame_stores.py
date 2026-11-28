#!/usr/bin/env python3
"""Store-only parser locals must retain the frame they address."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/'compilers/linux/compiler';rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-store-frame-') as td:
        t=Path(td)
        for slots in (5,6,7,8,15,16,17,33):
            source='f seed:\n'+''.join(f'    v{i}: seed + {i}\n' for i in range(slots))+'''    ignored: syscall(39,0,0,0,0,0,0)
    return v0 + v1 + v2
main argc argv:
    print f(argc)
    print f(argc + 10)
'''
            src=t/'case.sov';src.write_text(unsafe_tasks(source));out=t/'case';p=run([cc,src,'-o',out]);assert p.returncode==0,(slots,p.returncode,p.stderr);p=run([out]);assert p.returncode==0 and p.stdout==b'6\n36\n',(slots,p.returncode,p.stdout,p.stderr)
            rows.append(dict(store_only_locals=slots-3,source_sha256=hashlib.sha256(source.encode()).hexdigest(),passed=True))
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'store-only frame cases passed')
if __name__=='__main__':main()
