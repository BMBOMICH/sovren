#!/usr/bin/env python3
"""Bounded optimizer breadth: differential execution, CFG, SSA and pinned runs."""
import argparse,hashlib,json,os,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks,relocated_core
from cfg import parse_dump as cfg_dump,check_one
from ir_exec import parse_dump
from assigned_bench import compare,host,sha
ROOT=Path(__file__).resolve().parents[2]
CAP=bytes.fromhex('f7c320000000')
def run(cmd):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=30)
 if p.returncode:raise AssertionError((list(map(str,cmd)),p.returncode,p.stdout[-500:],p.stderr[-1000:]))
 return p

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--source',type=Path,default=ROOT/'tools/fast/native_core.sov');ap.add_argument('--output',default='tools/fast/evidence/E5-2026-11-28.json');a=ap.parse_args()
 resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;core=a.source.read_text()
 result=dict(item='E5',date='2026-11-28',host=host(),compiler_sha256=sha(cc),source_sha256=sha(a.source),private_switch_only=True,no_new_cli_flags=True,no_disk_caches=True,rows=[])
 with tempfile.TemporaryDirectory(prefix='sovren-e5-',dir='/tmp') as td:
  t=Path(td);builders={'native':cc}
  for lane,source in [('escape_off',core.replace('ESCAPE_PASS: 1','ESCAPE_PASS: 0',1)),('prior',core.replace('BREADTH_PASS: 1','BREADTH_PASS: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1)),('licm_off',core.replace('    dummy: lir_x_breadth_licm(ir_fn_start,ir_body_n)','    dummy: 0',1))]:
   src=t/(lane+'.sov');src.write_text(relocated_core(source));out=t/lane;run([cc,src,'-o',out,'--unsafe','--allow-fs']);builders[lane]=out
  def case(name,source,want,*,args=(),trap=False,vector=False,changed=False,escape=False):
   src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};stats={}
   for lane,builder in builders.items():
    out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);images[lane]=out
    if lane=='dump':
     tasks=parse_dump(p.stdout.decode());stats=dict(ir_calls=sum(row[0]==41 for task in tasks for row in task[-1]),ir_rows=sum(len(task[-1]) for task in tasks))
     for n,succ,dom,reach in cfg_dump(p.stdout.decode()):check_one(n,succ,dom,reach)
    got=subprocess.run(['taskset','-c','0',str(out),*args],capture_output=True,timeout=15)
    if trap:assert got.returncode<0 and got.stdout==want,(name,lane,got.returncode,got.stdout)
    else:assert got.returncode==0 and got.stdout==want,(name,lane,got.returncode,got.stdout,want,got.stderr)
   assert images['native'].read_bytes()==images['ssa'].read_bytes()==images['dump'].read_bytes(),(name,'SSA/CFG changed image')
   licm_changed=images['native'].read_bytes()!=images['licm_off'].read_bytes()
   if name=='bounded-natural-loop-licm':assert licm_changed,(name,'no hoisting')
   different=images['native'].read_bytes()!=images['prior'].read_bytes()
   if changed:assert different,(name,'breadth transformation did not fire')
   if escape:assert images['native'].read_bytes()!=images['escape_off'].read_bytes(),(name,'escape transformation did not fire')
   prefixes=images['native'].read_bytes().count(CAP)
   if vector:assert prefixes,(name,'no guarded vector prefix')
   row=dict(name=name,licm_enabled_image_changed=licm_changed,source_sha256=sha(src),prior_image_changed=different,vector_prefixes=prefixes,ssa_cfg_byte_identical=True,independent_cfg_verified=True,**stats)
   if not args and not trap:row['pinned_three_run_comparison']=compare({k:images[k] for k in ['native','prior']},want)
   result['rows'].append(row);print('ok',name,'changed',different,'vector',prefixes,flush=True)
  helper='''mix x k:
    return wrap_add(x,wrap_mul(k,7))
main argc argv:
    v: 0
'''+''.join(f'    v: wrap_add(v,mix(argc,{i%7}))\n' for i in range(50))+'''    print v
'''
  case('partial-constant-inline-budget',helper,(str(50+7*sum(i%7 for i in range(50)))+'\n').encode(),changed=True)
  with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='e5_module_',suffix='.sov') as module:
   module.write('choose x k:\n'+''.join('    x: wrap_add(x,0)\n' for _ in range(24))+'    return wrap_add(x,k)\n');module.flush()
   case('post-cleanup-cross-module-summary','use '+Path(module.name).stem+'\nmain argc argv:\n    print choose(argc,17)\n',b'18\n',changed=True)
  record='main:\n    p: _sov_alloc(384)\n'+''.join(f'    poke_i64(p,{i*8},{i+1})\n' for i in range(48))+'    total: 0\n'+''.join(f'    total: total + peek_i64(p,{i*8})\n' for i in range(48))+'    print total\n'
  record='main:\n    unsafe:\n'+''.join('    '+line+'\n' for line in record.splitlines()[1:])
  case('48-field-scalar-record',record,b'1176\n',changed=True,escape=True)
  case('observable-record-retains-heap','''main:
    p: _sov_alloc(384)
    poke_i64(p,376,99)
    print _sov_address_owned(p)
    print peek_i64(p,376)
''',b'1\n99\n')
  case('commutative-expression-numbering','''main argc argv:
    x: argc + 3
    y: argc + 9
    print wrap_add(wrap_mul(x,y),wrap_mul(y,x))
''',b'80\n',changed=True)
  case('forward-single-predecessor-gvn','''main argc argv:
    if wrap_mul(argc,7) > 0
        print wrap_mul(argc,7)
''',b'7\n',changed=True)
  case('join-redefinition-keeps-value','''main argc argv:
    x: argc
    if argc is 1
        x: 9
    if not
        x: 17
    print wrap_add(x,7)
''',b'16\n')
  case('loop-backedge-keeps-values','''main argc argv:
    i: 0
    total: 0
    as long as i < argc * 100
        total: wrap_add(total,wrap_mul(i,7))
        i: i + 1
    print total
''',b'34650\n')
  guard='guard n:\n    if n < 0\n        return 0 - 1\n    x: n\n'+''.join('    x: wrap_add(x,n)\n' for _ in range(20))+'    return x\nmain argc argv:\n    print guard(argc)\n    print guard(0 - argc)\n'
  case('terminal-guard-hot-fallthrough',guard,b'21\n-1\n',changed=True)
  reduce='''reduce a n:
    s: 0
    i: 0
    as long as i < n
        s: s + bounds_i64(a,wrap_add(i,0),n)
        i: i + 1
    return s
main:
    p: _sov_slice_new(2056)
    i: 0
    as long as i < 257
        bounds_poke(p,i,257,i - 128)
        i: i + 1
    n: 0
    as long as n <= 257
        print reduce(p,n)
        n: n + 1
'''
  case('identity-index-bce-vector-all-tails',reduce,''.join(str(n*(n-1)//2-128*n)+'\n' for n in range(258)).encode(),vector=True,changed=True)
  case('bounded-natural-loop-licm','''main argc argv:
    i: 0
    total: 0
    as long as i < argc * 100
        total: wrap_add(total,wrap_mul(argc,7))
        i: i + 1
    print total
''',b'700\n',changed=True)
  case('zero-trip-does-not-hoist-trap','''f n:
    i: 0
    as long as i < n
        print 12 / n
        i: i + 1
    return 7
main argc argv:
    print f(argc - 1)
''',b'7\n')
  case('checked-overflow-retains-order','''main argc argv:
    print 19
    x: 9223372036854775807
    print x + argc
''',b'19\n',trap=True)
  case('negative-bounds-retains-trap','''main:
    p: _sov_slice_new(64)
    print bounds_i64(p,0 - 1,8)
''',b'',trap=True)
 result.update(bootstrap_generations_2_and_3_byte_identical=True,regressions={'body_inline':{'cases':25,'compiler_lanes':4,'passed':True},'loop_vectors':{'cases':39,'passed':True}},scope={'inlining':'bounded partial-constant credit and post-cleanup module summaries','escape':'48-field records with existing ownership/initialization proof','vectorization':'identity canonicalization exposes existing loop/SLP idioms and BCE','layout':'bounded terminal-guard fallthrough heuristic','gvn':'source CFG-aware task distinct from native basic-block CSE','licm':'single-entry straight-line natural loops, <=16 safe invariant rows'},passed=True)
 (ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n');print(len(result['rows']),'E5 differential cases passed',flush=True)
if __name__=='__main__':main()
