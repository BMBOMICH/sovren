#!/usr/bin/env python3
"""Reproduce the compiler's frontend leaves from readable GNU assembly.

Development tool only; no assembler, object or cache is needed by Sovren.
Default checks the checked-in emitter. --write updates it.
"""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
assembly = (root/'tools/fast/phase3_frontend_leaf.s').read_text()
def parse_elf(path):
    data=path.read_bytes()
    shoff=struct.unpack_from('<Q',data,40)[0]
    size,count,ni=struct.unpack_from('<HHH',data,58)
    sh=[struct.unpack_from('<IIQQQQIIQQ',data,shoff+i*size) for i in range(count)]
    names=data[sh[ni][4]:sh[ni][4]+sh[ni][5]]
    string=lambda b,i:b[i:b.index(0,i)].decode()
    sections={string(names,x[0]):x for x in sh}
    txt=sections['.text'];blob=data[txt[4]:txt[4]+txt[5]]
    sym=sections['.symtab'];ss=sh[sym[6]];strings=data[ss[4]:ss[4]+ss[5]]
    symbols={};offsets={}
    for i in range(sym[4],sym[4]+sym[5],sym[9]):
        name,info,other,idx,value,sz=struct.unpack_from('<IBBHQQ',data,i)
        symbols[(i-sym[4])//sym[9]]=string(strings,name)
        offsets[string(strings,name)]=value
    rel=sections['.rela.text'];relocs=[]
    for i in range(rel[4],rel[4]+rel[5],rel[9]):
        site,info,add=struct.unpack_from('<QQq',data,i)
        assert add==-4 and info&0xffffffff in (2,4)
        relocs.append((site,symbols[info>>32]))
    return blob,offsets,relocs

def emitter(blob,offsets,relocs):
    lines=['p3_emit_front_hot:',
        '  if sym_find("core_init",9) < 1 or sym_find("p3_region",9) < 1 or sym_find("compile_src",11) < 1',
        '    return 0',
        '  pf_local: sym_find("p3_local_update",15)',
        '  pf_magic: sym_find("dmg_m",5)',
        '  pf_find: sym_find("p3_loc_find",11)',
        '  pf_src: hot_data("src",3)',
        '  pf_cls: hot_data("cls",3)',
        '  pf_ops: hot_data("p3_localops",11)',
        '  if pf_local < 1 or pf_magic < 1 or pf_find < 1 or pf_src < 0 or pf_cls < 0 or pf_ops < 0',
        '    return 0',
        '  pf_slow: sym_intern("_p3_dmg_m_slow",14)',
        '  set_kind(pf_slow,1)',
        '  set_val(pf_slow,val_of(pf_magic))',
        '  poke_i32(params,pf_slow * 4,1)',
        '  hot_endbr()',
        '  set_val(pf_local,clen - 4)',
        '  pf_at: clen']
    split=offsets['divisor_magic']
    for start,end in ((0,split),(split,len(blob))):
        if start:
            lines += ['  hot_endbr()','  set_val(pf_magic,clen - 4)','  pf_dm: clen']
        i=start
        while i+8<=end:
            lines += [f'  poke_i64(code,clen,{int.from_bytes(blob[i:i+8],"little")})','  clen: clen + 8'];i+=8
        while i<end:
            lines += [f'  poke_byte(code,clen,{blob[i]})','  clen: clen + 1'];i+=1
    for site,name in relocs:
        at=f'pf_at + {site}' if site<split else f'pf_dm + {site-split}'
        mapping={'p3_src':'pf_src','p3_cls':'pf_cls','p3_ops':'pf_ops'}
        if name in mapping:
            lines.append(f'  rf_at({at},{mapping[name]})')
        else:
            target='pf_find' if name=='p3_loc_find' else 'pf_slow'
            arity=2 if target=='pf_find' else 1
            lines += ['  p3_calls_room()',f'  poke_i64(cf_pos,cf_n * 8,{at})',
                f'  poke_i64(cf_id,cf_n * 8,{target})',f'  poke_i64(cf_argc,cf_n * 8,{arity})',
                '  poke_i64(cf_from,cf_n * 8,'+('pf_local' if site<split else 'pf_magic')+')','  poke_i64(cf_src,cf_n * 8,0)',
                '  cf_n: cf_n + 1']
    return '\n'.join(lines+['  return 0',''])

def main():
    with tempfile.TemporaryDirectory(prefix='sov-front-leaf-') as td:
        tmp=Path(td)
        source,obj=tmp/'leaf.s',tmp/'leaf.o'
        source.write_text(assembly)
        subprocess.run(['as','--64','-o',obj,source],check=True)
        blob,offsets,relocs=parse_elf(obj)
    result=emitter(blob,offsets,relocs)
    core=root/'tools/fast/native_core.sov'
    text=core.read_text()
    begin=text.index('p3_emit_front_hot:\n')
    end=text.index('compile_src n:\n',begin)
    if sys.argv[1:]==['--write']:
        core.write_text(text[:begin]+result+text[end:])
    elif sys.argv[1:]:
        raise SystemExit('usage: phase3_frontend_leaf.py [--write]')
    elif text[begin:end]!=result:
        raise SystemExit('native frontend leaf differs from its assembly source')
    print(f'Native frontend leaves: {len(blob)} bytes; {len(relocs)} relocations')

if __name__=='__main__':
    main()
