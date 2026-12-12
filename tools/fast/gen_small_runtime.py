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
NUMINTO_BODY='num_text_into destination capacity n:\n    unsafe:\n        if capacity <= 0\n            return 0 - 1\n        x: n\n        if x > 0\n            x: 0 - x\n        end: capacity - 1\n        position: end\n        poke_byte(destination, end, 0)\n        as long as 1\n            if position <= 0\n                return 0 - 1\n            digit: 0 - (x % 10)\n            position: position - 1\n            poke_byte(destination, position, 48 + digit)\n            x: x / 10\n            if x is 0\n                leave\n        if n < 0\n            if position <= 0\n                return 0 - 1\n            position: position - 1\n            poke_byte(destination, position, 45)\n        length: end - position\n        _sov_mem_copy(destination, destination + position, length + 1)\n        return length\n'
COUNT_BODY='count_bytes s n b:\n    unsafe:\n        if b < 0 or b > 255\n            return 0\n        i: 0\n        c: 0\n        repeated: band(b, 255) * 72340172838076673\n        as long as i + 8 <= n\n            x: bxor(peek_i64(s, i), repeated)\n            mask: bnot(bor(bor(band(x, 9187201950435737471) + 9187201950435737471, x), 9187201950435737471))\n            c: c + popcount(mask)\n            i: i + 8\n        as long as i < n\n            if peek_byte(s, i) is b\n                c: c + 1\n            i: i + 1\n        return c\n'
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
    lines += ['  return 1']
    quoted=NUMINTO_BODY.replace('\\','\\\\').replace("'","\\'").replace('\n','\\n')
    lines += ['num_into_source_ok q:',f'  if q + {len(NUMINTO_BODY)} >= slen','    return 0',f'  if peek_byte(src,q + {len(NUMINTO_BODY)}) is 32 or peek_byte(src,q + {len(NUMINTO_BODY)}) is 9','    return 0',f"  return sub_at(q,'{quoted}',{len(NUMINTO_BODY)})",'num_into_globals_ok:']
    for symbol in ('destination','capacity','n','x','end','position','digit','length'):
        lines += [f'  if kind_of(sym_find("{symbol}",{len(symbol)})) is 3','    return 0']
    lines += ['  return 1']
    quoted=COUNT_BODY.replace('\\','\\\\').replace("'","\\'").replace('\n','\\n')
    lines += ['count_bytes_source_ok q:',f'  if q + {len(COUNT_BODY)} >= slen','    return 0',f'  if peek_byte(src,q + {len(COUNT_BODY)}) is 32 or peek_byte(src,q + {len(COUNT_BODY)}) is 9','    return 0',f"  return sub_at(q,'{quoted}',{len(COUNT_BODY)})",'count_bytes_globals_ok:']
    for symbol in ('s','n','b','i','c','repeated','x','mask'):
        lines += [f'  if kind_of(sym_find("{symbol}",{len(symbol)})) is 3','    return 0']
    lines += ['  return 1','emit_rt_small:','  if need_rt is 0','    return 0']
    with tempfile.TemporaryDirectory(prefix='sov-small-runtime-') as td:
        obj=Path(td)/'a.o';run('gcc','-c','-x','assembler-with-cpp','-DSOV_TLS_RUNTIME','-o',obj,ROOT/'kernels_small_runtime.S')
        for name,section,target,slow,argc in [('cat','.text','_sov_strcat','_sov_strcat_slow',2),('free','.text.smallfree','_sov_free','_sov_free_slow',1),('len','.text.smalllen','_sov_strlen','_sov_strlen_slow',1),('alloc','.text.smallalloc','_sov_class_alloc','_sov_class_alloc_slow',1),('dictprobe','.text.dictprobe','_sov_dict_probe','_sov_dict_probe_slow',3),('dictslot','.text.dictslot','_sov_dict_slot','_sov_dict_slot_slow',3),('num','.text.smallnum','_sov_num_text','_sov_num_text_slow',1),('dictset','.text.dictset','_sov_dict_set_fast','_sov_dict_set_fast_slow',3),('dictdispatch','.text.dictdispatch','_sov_dict_set','_sov_dict_set_slow',3),('dictget','.text.dictget','_sov_dict_get','_sov_dict_get_slow',2),('keep','.text.smallkeep','_sov_keep_if_heap','_sov_keep_if_heap_slow',1),('dictreindex','.text.dictreindex','_sov_dict_reindex','_sov_dict_reindex_slow',2),('bufappend','.text.bufappend','buf_add_n','buf_add_n',3),('numinto','.text.numinto','num_text_into','num_text_into',3),('countbytes','.text.countbytes','count_bytes','count_bytes',3)]:
            blob_path=Path(td)/('small'+section+'.text')
            run('objcopy','-O','binary','--only-section='+section,obj,blob_path)
            blob=Path(blob_path).read_bytes()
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
            if name=='numinto':
                lines[-3:-3]=['    if numinto_native_id is not es_numinto','      es_numinto: 0','    if num_into_globals_ok() is 0','      es_numinto: 0']
                lines.insert(len(lines)-2,'      es_numinto_old: val_of(es_numinto)')
            if name=='countbytes':
                lines[-3:-3]=['    if countbytes_native_id is not es_countbytes','      es_countbytes: 0','    if count_bytes_globals_ok() is 0','      es_countbytes: 0']
                lines.insert(len(lines)-2,'      es_countbytes_old: val_of(es_countbytes)')
            lines += ['    '+x for x in emit(blob)]
            for offset,symbol,adjust,kind in relocs:
                if kind=='data':
                    lines += [f'      dummy: rf_at(es_{name}_at + {offset},hot_data("{symbol}",{len(symbol)}) + ({adjust}))']
                else:
                    assert adjust==0
                    lines += [f'      es_link: sym_intern("{symbol}",{len(symbol)})',f'      dummy: hot_fix_task(es_{name}_at + {offset},es_link,es_{name},{3 if symbol=="_sov_dict_probe" else 1})']
            if name in ('bufappend','numinto','countbytes'):
                lines += ['      poke_byte(code,clen,233)',f'      poke_i32(code,clen + 1,es_{name}_old - clen - 5)','      clen: clen + 5']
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
