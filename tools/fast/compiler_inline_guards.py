#!/usr/bin/env python3
"""Native leaf inlining must reject changed retained dependency bodies."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import tempfile
import subprocess
from compiler_rows import support,run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from driver_packs import backend
from keyword_ids import function
ROOT=Path(__file__).resolve().parents[2]
CASES=[('_sov_alloc',2,0),('"_sov_alloc"',0,0),("# _sov_alloc",0,0),('_raw_pointer',2,2),('secret',2,2),('wrap_add',0,0),('wrap_unknown',2,2),('atomic_add',0,0),('atomic_unknown',2,2),('ordinary_name',0,0),('_abc',0,0)]

def fixture(core,mutation,forward=False):
    text=support(core)+'psc: 0\nLIR_REGN: 14\n'
    names=('str_eq','intrinsic_id','source_lf','cpyn','lir_x_lreg','sov_mark','is_sov') if forward else ('is_sov','str_eq','intrinsic_id','source_lf','cpyn','lir_x_lreg','sov_mark')
    text+=''.join(function(core,name) for name in names+('quote_span',))
    if mutation in ('prefix','allprefix'):
        original=function(core,'is_sov')
        text=text.replace(original,'is_sov p n:\n  return '+('1' if mutation=='allprefix' else '0')+'\n')
    if mutation == 'compare':
        text = text.replace(function(core,'str_eq'), 'str_eq a b n:\n  return 0\n')
    text+='main:\n  dummy: oracle_init()\n'
    import json
    for value,_,_ in CASES:
        text+=f'  dummy: cpyn({json.dumps(value)},src,4095)\n  psc: 0\n  dummy: sov_mark(src,{len(value)})\n  print psc\n'
    text+='  h: 0 - 64\n  as long as h <= 128\n    print lir_x_lreg(h)\n    h: h + 1\n'
    return text+'  return 0\n'

def entry_fixture(core, dump, check):
    text=support(core)
    for name in ('core_init','compile_src','is_wordc','skip_space','word_len','kw_is'):
        import re
        text=re.sub(r'^'+name+r'( [^:\n]*)?:$',lambda m:'#~\n'+m.group(),text,flags=re.M)
    text+=f'CFG_DUMP: {dump}\nSSA_CHECK: {check}\n#~\n'+function(core,'cfg_need_iv')
    return text

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);ap.add_argument('--compiler',type=Path,default=backend());a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/'tools/fast/native_core.sov').read_text();cc=a.compiler.resolve()
    data,relocs=compile_kernels()['auto_sov_mark'];signature=longest_signature(data,relocs)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-inline-guards-') as td:
        t=Path(td)
        for forward in (False,True):
            for mutation in ('none','prefix','allprefix','compare'):
                expected=[row[2] if mutation=='prefix' else 2 if mutation=='allprefix' and row[0]=='_abc' else row[1] for row in CASES]
                if mutation == 'compare':
                    expected = [2 if i == 0 else 0 for i in range(len(CASES))]
                registers=(-1,6,7,8,9,3,12,13,14,15,10,11,2,1,0)
                expected += [registers[h] if 0 <= h < len(registers) else -1 for h in range(-64,129)]
                for lane in ('source','native'):
                    text=fixture(core,mutation,forward)
                    if lane=='source':text=text.replace('compile_src','probe_compile')
                    src,out=t/'probe.sov',t/'probe';src.write_text(text)
                    run([cc,src,'-o',out,'--unsafe','--allow-fs'])
                    selected=signature in out.read_bytes()
                    assert selected==(lane=='native' and mutation=='none'),(lane,mutation,'selection',selected)
                    result=run([out]);actual=list(map(int,result.stdout.split()))
                    assert actual==expected,(lane,mutation,actual,expected)
                    rows.append(dict(lane=lane,mutation=mutation,forward_dependency=forward,native_selected=selected,answers=len(actual),stdout_sha256=hashlib.sha256(result.stdout).hexdigest()))
        for dump,check in ((0,0),(1,0),(0,1)):
            for lane in ('source','native'):
                text=entry_fixture(core,dump,check)
                if lane=='source':text=text.replace('compile_src','probe_compile')
                src,out=t/'entry.sov',t/'entry';src.write_text(text)
                run([cc,src,'-o',out,'--unsafe'])
                result=subprocess.run(['timeout','-k','2s','15s',str(out)],capture_output=True,timeout=18)
                assert result.returncode==int(bool(dump or check)),('native entry',lane,dump,check,result.returncode)
                rows.append(dict(lane=lane,entry_selector='explicit root',cfg_dump=dump,ssa_check=check,exit_status=result.returncode))
        # Inlining must retain exact transitive guards for both local probes.
        from source_dependencies import stage_relative_includes
        from compiler_descriptor import signature as kernel_signature, body_matches as kernel_matches
        expected=t/'reference-target'
        run([cc,ROOT/'tests/tccbench/s.sov','-o',expected])
        for caller,dependencies in (
                ('p3_mod_refs',('p3_local_update','p3_loc_find')),
                ('gp_dce',('line_end','source_lf'))):
            selected_signature=kernel_signature(core,caller)
            assert kernel_matches(core,caller,cc.read_bytes()), (caller,'selected caller body missing')
            for dependency in dependencies:
                old=function(core,dependency)
                changed=old.replace('\n','\n  # exact dependency guard mutant\n',1)
                assert changed != old, 'guard fixture mutation was empty'
                probe=core.replace(old,changed,1)
                src,out=t/'dependency.sov',t/'dependency'
                src.write_text(probe)
                stage_relative_includes(ROOT/'tools/fast/native_core.sov',t,probe)
                run([cc,src,'-o',out,'--unsafe','--allow-fs'])
                assert not kernel_matches(core,caller,out.read_bytes()), (caller,dependency,'inlined guard accepted edited dependency')
                actual=t/'mutant-target'
                run([out,ROOT/'tests/tccbench/s.sov','-o',actual])
                assert actual.read_bytes()==expected.read_bytes(), (caller,dependency,'fallback target changed')
                rows.append(dict(caller=caller,inlined_dependency=dependency,native_caller_declined=True,exact_target_preserved=True))
    report=dict(passed=True,checks=rows,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print('16 dependency lanes, preceding/forward definitions; 6 source/native explicit-root entry cases; 4 local/line-scan dependency declines')
if __name__=='__main__':main()
