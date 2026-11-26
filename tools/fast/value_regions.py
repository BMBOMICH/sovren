#!/usr/bin/env python3
"""Direct differential for growing value metadata and interval-colored spills."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]

def run(cmd, data=None):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,
                          input=data,capture_output=True,timeout=20)

def build(cc, src, out):
    p = run([cc,src,'-o',out,'--unsafe','--allow-fs'])
    assert p.returncode == 0,(p.returncode,p.stderr[-500:],p.stdout[-500:])
    return p.stdout

def frame_sizes(path):
    b = path.read_bytes()
    prologue = bytes.fromhex('55 48 89 e5 48 81 ec')
    frames = []
    pos = 0
    while (pos := b.find(prologue,pos)) >= 0:
        frames.append(struct.unpack_from('<I',b,pos+7)[0]); pos += 11
    return frames

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc = (ROOT/a.compiler).resolve()
    core = (ROOT/'tools/fast/native_core.sov').read_text()
    source = 'sum x:\n    s: x\n'+''.join(f'    s: s + {i%7}\n' for i in range(50000))+'    return s\n'
    source += '''main:
    p: _sov_alloc(8)
    got: syscall(0,0,p,8,0,0,0)
    if got is not 8
        return 1
    print sum(peek_i64(p,0))
'''
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-value-regions-') as td:
        t = Path(td)
        fixture=t/'long.sov'; fixture.write_text(source)
        small=t/'small.sov'
        assert core.count('IR_VMAX: 74000') == 1
        assert core.count('LIR_REGN: 9') == 1
        small.write_text(core.replace('IR_VMAX: 74000','IR_VMAX: 64',1)
                         .replace('LIR_REGN: 9','LIR_REGN: 0',1)
                         .replace('SSA_CHECK: 0','SSA_CHECK: 1',1))
        limited=t/'limited'; build(cc,small,limited)
        for tag,compiler in [('normal',cc),('small-tables-no-GPR',limited)]:
            out=t/tag; build(compiler,fixture,out)
            frames=frame_sizes(out)
            assert frames and max(frames)<16384,(tag,frames)
            for seed in (-777,0,1,123456789):
                p=run([out],struct.pack('<q',seed))
                want=f'{seed+sum(i%7 for i in range(50000))}\n'.encode()
                assert (p.returncode,p.stdout)==(0,want),(tag,seed,p.returncode,p.stdout)
            rows.append(dict(lane=tag,cases=4,max_frame_bytes=max(frames),image_bytes=out.stat().st_size))
    report=dict(passed=True,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(core.encode()).hexdigest(),statements=50000,
                fixture_sha256=hashlib.sha256(source.encode()).hexdigest(),rows=rows)
    if a.output: (ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print('8/8 runtime-input cases; grown metadata; bounded colored spill frames',rows)

if __name__=='__main__': main()
