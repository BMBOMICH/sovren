#!/usr/bin/env python3
"""Check auditable stdout assembly against the embedded native byte streams."""
import argparse, hashlib, json, os, re, resource, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.check_output(['timeout','-k','2s','15s',*map(str,cmd)],stderr=subprocess.STDOUT,timeout=18)
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-print-emitters-',dir=os.environ.get('TMPDIR')) as td:
        td=Path(td)
        for lane,assembler,copy,source in [
            ('x86','as','objcopy','buffered_print_x64.S'),
            ('arm','aarch64-linux-gnu-as','aarch64-linux-gnu-objcopy','print_arm64.S')]:
            obj=td/(lane+'.o')
            run([assembler,'-o',obj,ROOT/'tools/fast'/source])
            assert b'There are no relocations' in run(['readelf','-r',obj])
            blob_path=td/(lane+'.text')
            run([copy,'-O','binary','--only-section=.text',obj,blob_path])
            blob=blob_path.read_bytes()
            symbols={}
            for line in run(['nm','--defined-only',obj]).decode().splitlines():
                f=line.split()
                if len(f)==3:symbols[f[2]]=int(f[0],16)
            core=ROOT/'tools/fast'/('native_core.sov' if lane=='x86' else 'native_core_arm64.sov')
            text=core.read_text()
            if lane=='x86':
                part=text.split('    pw_addr: clen\n',1)[1].split('    dummy: rf_at(',1)[0]
                data=b''.join(int(value).to_bytes(8 if kind=='i64' else 1,'little')
                    for kind,value in re.findall(r'poke_(i64|byte)\(code,clen,(\d+)\)',part))
                assert symbols['sov_print_flush']==150
                assert symbols['sov_print_failure_call']==240
                for offset in (23,75,114,155):
                    assert f'rf_at(pw_addr + {offset},pbuf_off)' in text
            else:
                part=text.split('  ps_addr: clen\n',1)[1].split('  pi_addr:',1)[0]
                data=b''.join(int(v).to_bytes(4,'little') for v in re.findall(r'emit4\((\d+)\)',part))
                assert symbols['sov_print_integer']==80
                assert symbols['sov_print_failure_call']==236
                assert '  pi_addr: ps_addr + 80\n' in text
                assert '  clen: ps_addr + 236\n' in text
            assert blob==data,(lane,'assembly/emitter mismatch',len(blob),len(data))
            rows.append(dict(lane=lane,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),passed=True))
    result=dict(passed=True,checks=rows)
    if a.output:a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
