#!/usr/bin/env python3
"""Compare retained foreign images with GCC and inject model entropy faults."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
MODEL=ROOT/'tools/qualification/unicorn_foreign_probe.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--artifacts',type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error('entropy controls require assertions enabled')
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-foreign-entropy-controls-') as directory:
        temp=Path(directory)
        raw=args.artifacts.resolve() if args.artifacts else temp/'raw'
        raw.mkdir(parents=True,exist_ok=False)
        def execute(name,command,*,env=None):
            result=subprocess.run(list(map(str,command)),cwd=ROOT,env=env,capture_output=True,timeout=15)
            (raw/(name+'.stdout')).write_bytes(result.stdout)
            (raw/(name+'.stderr')).write_bytes(result.stderr)
            return result,dict(command=list(map(str,command)),rc=result.returncode,
                 stdout_sha256=sha(result.stdout),stderr_sha256=sha(result.stderr))
        oracle=raw/'oracle'
        source=ROOT/'tools/fast/fixtures/driver_oracle.c'
        built,record=execute('gcc-build',['gcc','-std=c11','-O2','-Wall','-Wextra','-Werror',source,'-o',oracle])
        assert built.returncode==0,record
        expected,_=execute('gcc-oracle',[oracle])
        assert expected.returncode==7 and len(expected.stdout.splitlines())==18 and not expected.stderr
        index=json.loads((ROOT/'compilers/drivers/index.json').read_bytes())
        selected={}
        for target in ('openbsd','redox'):
            packs=[row for row in index['images'] if row['host']=='linux-x64' and row['target'].split('/')[-1]==target]
            assert len(packs)==1,(target,packs)
            row=packs[0]
            compiler=ROOT/row['executable']
            assert len(compiler.read_bytes())==row['bytes'] and sha(compiler.read_bytes())==row['sha256']
            selected[target]=dict(path=str(compiler),sha256=row['sha256'])
            image=raw/target
            built,record=execute('compile-'+target,[compiler,ROOT/'tools/fast/fixtures/driver_oracle.sov','-o',image])
            okay=built.returncode==0 and not built.stdout and not built.stderr and image.is_file()
            rows.append(dict(case='compile-'+target,passed=okay,**record))
            if not okay:continue
            for mode in ('normal','error','eof','partial'):
                result,record=execute(target+'-'+mode,[sys.executable,'-B',MODEL,target,image],
                     env=dict(os.environ,SOVREN_MODEL_ENTROPY=mode))
                if mode=='normal':
                    good=(result.returncode,result.stdout,result.stderr)==(expected.returncode,expected.stdout,expected.stderr)
                else:
                    # An arbitrary runner failure is not an accepted refusal.
                    # The actual emitted seed must execute its invalid opcode,
                    # with no first application output from the value corpus.
                    good=result.returncode==1 and not result.stdout and b'UC_ERR_INSN_INVALID' in result.stderr
                rows.append(dict(case=target+'-'+mode,passed=good,image_sha256=sha(image.read_bytes()),**record))
        report=dict(kind='foreign-entropy-model-controls',rows=rows,total=len(rows),
                    pass_all=len(rows)==10 and all(row['passed'] for row in rows),
                    model_sha256=sha(MODEL.read_bytes()),indexed_compilers=selected,
                    c_oracle_sha256=sha(oracle.read_bytes()),c_source_sha256=sha(source.read_bytes()),
                    scope='Explicit CPU/syscall models with retained indexed compilers; no native target kernel claim')
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({key:report[key] for key in ('kind','total','pass_all')}))
        return 0 if report['pass_all'] else 1


if __name__=='__main__':
    raise SystemExit(main())
