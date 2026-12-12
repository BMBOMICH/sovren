#!/usr/bin/env python3
"""Sample fresh compiler processes without a debug/build cache or shipped timer.

A private symbol-dump compiler must reproduce the complete shipped image. Its
final task addresses label raw perf file offsets; no ELF or target is patched.
"""
import argparse
import bisect
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
from build_noopt import run, ROOT, CORE, SEED
from source_dependencies import stage_relative_includes

DUMP = '''
agent_symbol_dump:
  si: 1
  as long as si <= nsym
    if kind_of(si) is 1 and val_of(si) > 0
      se: p3_symnames + si * 16
      dummy: syscall(1,1,peek_i64(se,0),peek_i32(se,8),0,0,0)
      print ""
      print val_of(si)
    si: si + 1
  return 0
'''

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,default=CORE)
    ap.add_argument('--seconds',type=float,default=4)
    ap.add_argument('--output',type=Path)
    ap.add_argument('--event',choices=('cycles','minor-faults'),default='cycles')
    ap.add_argument('--symbols-output',type=Path)
    ap.add_argument('--symbols-only',action='store_true')
    a=ap.parse_args()
    assert 0 < a.seconds <= 10
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    source=CORE.read_text()
    marker='  if band(cli_mode,1) is 1\n    poke_i64(av,0,out_path)\n'
    assert source.count(marker)==1
    source=source.replace(marker,'  dummy: agent_symbol_dump()\n'+marker,1)+DUMP
    with tempfile.TemporaryDirectory(prefix='sov-sampled-') as td:
        t=Path(td);src=t/'spy.sov';src.write_text(source);spy=t/'spy';out=t/'image'
        stage_relative_includes(CORE, t, source)
        run([SEED,src,'-o',spy,'--unsafe','--allow-fs'])
        result=run([spy,CORE,'-o',out,'--unsafe','--allow-fs'])
        data=out.read_bytes()
        assert data==SEED.read_bytes(),'private symbol dump changed target bytes'
        ph=struct.unpack_from('<Q',data,32)[0];width,count=struct.unpack_from('<HH',data,54)
        co=next(struct.unpack_from('<Q',data,ph+i*width+16)[0] for i in range(count) if struct.unpack_from('<II',data,ph+i*width)==(1,5))
        lines=result.stdout.splitlines();assert len(lines)%2==0
        symbols=sorted((int(lines[i+1])+co,lines[i].decode()) for i in range(0,len(lines),2))
        starts=[addr for addr,name in symbols]
        assert starts and all(0 < addr < len(data) for addr in starts), 'empty or invalid final task-address map'
        if a.symbols_output:
            a.symbols_output.parent.mkdir(parents=True,exist_ok=True)
            a.symbols_output.write_text(json.dumps({
                'schema':1,'compiler_sha256':hashlib.sha256(SEED.read_bytes()).hexdigest(),
                'source_sha256':hashlib.sha256(CORE.read_bytes()).hexdigest(),
                'target_sha256':hashlib.sha256(data).hexdigest(),
                'symbol_count':len(symbols),'symbols':sorted({name for _,name in symbols}),
                'method':'fresh compiler build of exact source; runtime symbol dump after reachable-task selection'
            },indent=2)+'\n')
        if a.symbols_only:
            if not a.symbols_output:ap.error('--symbols-only requires --symbols-output')
            print(json.dumps({'symbols':len({name for _,name in symbols}),
                              'compiler_sha256':hashlib.sha256(SEED.read_bytes()).hexdigest(),
                              'source_sha256':hashlib.sha256(CORE.read_bytes()).hexdigest(),
                              'target_sha256':hashlib.sha256(data).hexdigest(),
                              'receipt':str(a.symbols_output)},indent=2))
            return
        command=[str(SEED),str(a.input.resolve()),'-o',str(out)]
        if a.input.resolve()==CORE:command+=['--unsafe','--allow-fs']
        loop=t/'loop.py'
        loop.write_text('import time,subprocess\nend=time.monotonic()+'+repr(a.seconds)+'\nwhile time.monotonic()<end:\n subprocess.run('+repr(['timeout','-k','2s','15s',*command])+',check=True,stdout=subprocess.DEVNULL)\n')
        event=['-e','cycles:u','-F','1997'] if a.event=='cycles' else ['-e','minor-faults:u','-c','1']
        run(['perf','record','--no-buildid-cache','--no-buildid','-q',*event,'-m','64','-o',t/'perf.data','--',sys.executable,loop])
        raw=run(['perf','report','--stdio','--no-children','-g','none','--percent-limit','0','-n','-i',t/'perf.data']).stdout.decode()
        counts=collections.Counter();total=0
        for line in raw.splitlines():
            match=re.match(r'\s*[0-9.]+%\s+([0-9]+)\s+compiler\s+compiler\s+\[.\]\s+0x([0-9a-f]+)',line)
            if match:
                n,addr=int(match[1]),int(match[2],16)
                i=bisect.bisect_right(starts,addr)-1
                counts[symbols[i][1] if i>=0 else 'prelude']+=n;total+=n
        assert total>0,raw[:500]
        rows=[dict(name=name,samples=n,share=n/total) for name,n in counts.most_common()]
        report=dict(compiler_sha256=hashlib.sha256(SEED.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest(),input=str(a.input),input_sha256=hashlib.sha256(a.input.read_bytes()).hexdigest(),identical_symbol_target=True,symbol_count=len(symbols),event=a.event,pinned_cpu=min(os.sched_getaffinity(0)),samples=total,rows=rows)
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(total,'compiler samples; exact final task-address map')
    for row in rows[:45]:print(f'{row["share"]*100:6.2f}% {row["samples"]:5} {row["name"]}')

if __name__=='__main__':main()
