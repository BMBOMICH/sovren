#!/usr/bin/env python3
"""Pin page-guarded SSE2 short concatenation and checked wiping free bodies."""
import argparse,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BEGIN='# BEGIN generated small runtime\n'
END='# END generated small runtime\n'
# Exact source is the semantic authorization for the public-name idiom.
# Whitespace/body edits safely retain source until this proof is reviewed.
BUF_BODY='buf_add_n p s m:\n    unsafe:\n        if m is 0\n            return p\n        n: peek_i64(p, 8)\n        if n + m > peek_i64(p, 0)\n            p: buf_reserve(p, n + m)\n        if m is 8\n            poke_i64(p, 16 + n, peek_i64(s, 0))\n        if not\n            mem_copy(p + 16 + n, s, m)\n        poke_i64(p, 8, n + m)\n        return p\n'
def run(*a):
    return subprocess.check_output(['timeout','-k','2s','15s',*map(str,a)])
def emit(data):
    out=[]
    for i in range(0,len(data),8):
        b=data[i:i+8]
        if len(b)==8:out += [f'  poke_i64(code,clen,{int.from_bytes(b,"little")})','  clen: clen + 8']
        else:
            for n in b:out += [f'  poke_byte(code,clen,{n})','  clen: clen + 1']
    return out
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true');a=ap.parse_args()
    quoted=BUF_BODY.replace('\\','\\\\').replace("'","\\'").replace('\n','\\n')
    lines=['buf_append_source_ok q:',f'  if q + {len(BUF_BODY)} >= slen','    return 0',f'  if peek_byte(src,q + {len(BUF_BODY)}) is 32 or peek_byte(src,q + {len(BUF_BODY)}) is 9','    return 0',f"  return sub_at(q,'{quoted}',{len(BUF_BODY)})",'buf_append_globals_ok:']
    for symbol in ('p','s','m','n'):
        lines += [f'  if kind_of(sym_find("{symbol}",1)) is 3','    return 0']
    lines += ['  return 1','emit_rt_small:','  if need_rt is 0','    return 0']
    with tempfile.TemporaryDirectory(prefix='sov-small-runtime-') as td:
        obj=Path(td)/'a.o';run('gcc','-c','-x','assembler-with-cpp','-DSOV_TLS_RUNTIME','-o',obj,ROOT/'kernels_small_runtime.S')
        for name,section,target,slow,argc in [('cat','.text','_sov_strcat','_sov_strcat_slow',2),('free','.text.smallfree','_sov_free','_sov_free_slow',1),('len','.text.smalllen','_sov_strlen','_sov_strlen_slow',1),('alloc','.text.smallalloc','_sov_class_alloc','_sov_class_alloc_slow',1),('dictprobe','.text.dictprobe','_sov_dict_probe','_sov_dict_probe_slow',3),('dictslot','.text.dictslot','_sov_dict_slot','_sov_dict_slot_slow',3),('num','.text.smallnum','_sov_num_text','_sov_num_text_slow',1),('dictset','.text.dictset','_sov_dict_set_fast','_sov_dict_set_fast_slow',3),('dictdispatch','.text.dictdispatch','_sov_dict_set','_sov_dict_set_slow',3),('dictget','.text.dictget','_sov_dict_get','_sov_dict_get_slow',2),('keep','.text.smallkeep','_sov_keep_if_heap','_sov_keep_if_heap_slow',1),('dictreindex','.text.dictreindex','_sov_dict_reindex','_sov_dict_reindex_slow',2),('bufappend','.text.bufappend','buf_add_n','buf_add_n',3)]:
            blob=run('objcopy','-O','binary','--only-section='+section,obj,'/dev/stdout')
            relocs=[];active=False
            for line in run('readelf','-Wr',obj).decode().splitlines():
                if line.startswith('Relocation section '):active=("'.rela"+section+"'") in line
                elif active and ('R_X86_64_PC32' in line or 'R_X86_64_PLT32' in line):
                    parts=line.split();assert parts[-2]=='-',parts
                    relocs.append((int(parts[0],16),parts[4],4-int(parts[-1],16),'task' if parts[2]=='R_X86_64_PLT32' else 'data'))
            if name in ('cat','free','alloc'):assert relocs,(name,'missing relocations')
            lines += [f'  es_{name}: sym_find("{target}",{len(target)})',f'  es_{name}_slow: sym_find("{slow}",{len(slow)})',
                      f'  if es_{name} > 0 and es_{name}_slow > 0',
                      f'    if kind_of(es_{name}) is 1 and kind_of(es_{name}_slow) is 1',
                      f'      es_{name}_at: clen',f'      dummy: set_val(es_{name},clen)']
            if name=='bufappend':
                # Keep the original source body at its exact entry address.
                # A decline jumps there, preserving every arena/growth effect.
                lines[-3:-3]=['    if buf_native_id is not es_bufappend','      es_bufappend: 0','    if buf_append_globals_ok() is 0','      es_bufappend: 0']
                lines.insert(len(lines)-2,'      es_bufappend_old: val_of(es_bufappend)')
            lines += ['    '+x for x in emit(blob)]
            for offset,symbol,adjust,kind in relocs:
                if kind=='data':
                    lines += [f'      dummy: rf_at(es_{name}_at + {offset},hot_data("{symbol}",{len(symbol)}) + ({adjust}))']
                else:
                    assert adjust==0
                    lines += [f'      es_link: sym_intern("{symbol}",{len(symbol)})',f'      dummy: hot_fix_task(es_{name}_at + {offset},es_link,es_{name},{3 if symbol=="_sov_dict_probe" else 1})']
            if name=='bufappend':
                lines += ['      poke_byte(code,clen,233)','      poke_i32(code,clen + 1,es_bufappend_old - clen - 5)','      clen: clen + 5']
            else:
                lines += [f'      dummy: hot_jmp_task(es_{name}_slow,es_{name},{argc})']
    lines += ['  return 0','']
    generated=BEGIN+'\n'.join(lines)+END
    path=ROOT/'native_core.sov';source=path.read_text()
    if BEGIN not in source:
        assert a.write,'missing generated region'
        pos=source.index('emit_comp_hot:')
        source=source[:pos]+BEGIN+END+source[pos:]
        source=source.replace('  dummy: emit_rt_hot()\n','  dummy: emit_rt_hot()\n  dummy: emit_rt_small()\n',1)
    lo=source.index(BEGIN);hi=source.index(END,lo)+len(END)
    if a.write:path.write_text(source[:lo]+generated+source[hi:])
    else:assert generated==source[lo:hi],'stale small runtime bytes'
    print('small SSE2 runtime bytes and symbolic relocations match assembly')
if __name__=='__main__':main()
