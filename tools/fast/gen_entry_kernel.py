#!/usr/bin/env python3
"""Regenerate the bounded entry mark-walk emitter and exact RIP fixups."""
import argparse,re,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],capture_output=True,check=True,timeout=18).stdout
def generate():
    with tempfile.TemporaryDirectory(prefix='sov-entry-gen-') as td:
        t=Path(td);o=t/'entry.o';b=t/'entry.bin'
        run(['as','--64',ROOT/'tools/fast/kernels_entry.S','-o',o])
        rel=run(['readelf','-rW',o]).decode()
        refs=[]
        for line in rel.splitlines():
            m=re.match(r'([0-9a-f]+)\s+\S+\s+R_X86_64_PC32\s+\S+\s+(rt_\w+)\s+- 4$',line.strip())
            if m:refs.append((int(m[1],16),m[2]))
            elif 'R_X86_64_' in line:raise AssertionError(line)
        assert {name for _,name in refs}=={'rt_base','rt_off','rt_mtop','rt_marks'}
        run(['objcopy','-O','binary','-j','.text.entry_keep',o,b]);data=b.read_bytes()
        lines=['# BEGIN generated entry mark walk','lir_x_path_keep:','  lpk_start: clen']
        for i in range(0,len(data),8):
            a=data[i:i+8];lines.extend([f'  poke_i64(code,clen,{int.from_bytes(a,"little")})',f'  clen: clen + {len(a)}'])
        for off,name in refs:lines.append(f'  dummy: rf_at(lpk_start + {off},val_of(sym_find("{name}",{len(name)})))')
        lines+=['  return 0','# END generated entry mark walk']
        return '\n'.join(lines)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args()
    p=ROOT/'tools/fast/native_core.sov';s=p.read_text();start=s.index('# BEGIN generated entry mark walk');end=s.index('# END generated entry mark walk')+len('# END generated entry mark walk')
    out=generate()
    if a.check:assert s[start:end]==out,'entry mark-walk emitter is stale'
    else:p.write_text(s[:start]+out+s[end:])
    print('entry mark-walk emitter '+('verified' if a.check else 'regenerated'))
if __name__=='__main__':main()
