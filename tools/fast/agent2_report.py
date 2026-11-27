#!/usr/bin/env python3
"""Build an honest Agent 2 audit inventory from hash-matched fresh evidence."""
import hashlib,json
from fast_verify import CHECKS
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'tools/fast/evidence'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(name):
    p=E/(name+'.json');data=json.loads(p.read_text())
    expected=data.get('compiler_sha256')
    if isinstance(expected,str):
        compiler='compilers/linux/arm64/compiler.arm64' if data.get('architecture')=='aarch64-qemu' else 'compilers/linux/compiler'
        assert expected==sha(ROOT/compiler),('stale evidence',name)
    return data

def main():
    # Do not leave an attractive but superseded supplementary result beside
    # the final report. Every Agent 2 compiler-tagged evidence file must match.
    for path in sorted(E.glob('agent2-*.json')):
        if path.stem not in ('agent2-roofline-inventory','agent2-provenance'):
            read(path.stem)
    assert sha(ROOT/'compilers/linux/compiler.old-cport')=='4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7'
    integer=read('agent2-integer-audit');canonical=read('agent2-canonical-roofline');crypto=read('agent2-crypto-buffer-print');memory=read('agent2-memory64-roofline');array=read('agent2-array-roofline');crc=read('agent2-crc-roofline');fnv=read('agent2-fnv-roofline');fast=read('agent2-fast-verify');domain=read('agent2-domain-audit')
    for path,digest in fast['compiler_sha256'].items():assert sha(ROOT/path)==digest
    assert fast['passed']==fast['total']==len(CHECKS)
    assert {r['id'] for r in fast['checks']}=={r[0] for r in CHECKS}
    for row in integer['rows']:
        assert sha(ROOT/('tests/exec/'+row['name']+'.sov'))==row['source_sha256'],('source drift',row['name'])
        assert sha(ROOT/('tools/fast/twins/'+row['name']+'.c'))==row['twin_sha256'],('twin drift',row['name'])
    provenance=read('agent2-provenance')
    for row in provenance['rows']:
        assert sha(ROOT/row['source'])==row['current_sha256'],('provenance source drift',row['name'])
    ii={r['name']:r for r in integer['rows']};cc={r['name']:r for r in canonical['rows']};roof=[]
    def add(name,ms,target,units,unit,scope,provenance,source_file,ceiling_only=True):
        roof.append(dict(name=name,sov_median_ms=ms,target_range_ms=target,upper_target_met=ms<=target[-1],work_units=units,unit=unit,units_per_second=units*1000/ms,nominal_cycles_per_unit_3_6_GHz=ms*3600000/units,cycles_are_measured=False,scope=scope,provenance=provenance,evidence=source_file))
    for name,target in [('lcg',[170,200]),('findscan',[50,150])]:
        x=ii[name];add(name,x['median_ms']['sov'],target,x['work_units'],x['metric'],integer['timing'],'Source survives unchanged from the 2026-11-23 rebaseline; pre-rebaseline Git history was lost','agent2-integer-audit.json')
    add('fnv',fnv['median_ms']['sov'],[14,25],16777216,'bytes',fnv['scope'],fnv['provenance'],'agent2-fnv-roofline.json')
    add('array_sum100M',array['median_ms']['sov'],[9,15],100000000,'i64 elements',array['scope'],array['provenance'],'agent2-array-roofline.json')
    for x in memory['rows']:add('memory64-'+x['name'],x['median_ms']['sov'],[5,10],x['bytes_per_operation'],'bytes',memory['scope'],memory['fixture'],'agent2-memory64-roofline.json')
    x=cc['matmul256'];add('matmul256',x['kernel_median_us']['sov']/1000,[3,10],16777216,'i64 multiply-accumulates',x['kernel_scope'],canonical['provenance'],'agent2-canonical-roofline.json')
    for name,target,units in [('aes128ecb',[1,5],1600000),('sha256',[2,8],1048576)]:
        x=next(x for x in crypto['cases'] if x['name']==name and x['mode']=='cold');add(name,x['stats']['sov']['median_ns']/1e6,target,units,'bytes',x['scope'],'Pinned public byte-oracle fixture; default source unchanged by this work','agent2-crypto-buffer-print.json')
    add('crc32-16MiB',crc['median_ms']['sov'],[0,6],crc['work_units'],'bytes',crc['scope'],'Newly clocked IEEE zero-buffer fixture; independent zlib oracle','agent2-crc-roofline.json')
    floor_models={
        'lcg':'About 3 cycles per original recurrence step (~170 ms). Affine contraction changes the dependence graph: logical work can exceed this untransformed floor.',
        'findscan':'SIMD search model: below 50 ms for the plan scan volume. Current fixture work count and full-process scope are recorded separately.',
        'fnv':'About 3 cycles per byte (~14 ms at nominal 3.6 GHz).',
        'array_sum100M':'AVX2 arithmetic model about 8 integers/cycle; plan practical target 9-15 ms includes memory limits.',
        'memory64-set':'10-20 GB/s logical-byte model: about 3-6 ms per 64 MiB; measured kernel excludes allocation/pre-touch.',
        'memory64-copy':'10-20 GB/s logical-byte model: about 3-6 ms per 64 MiB; copy traffic is larger than logical bytes.',
        'matmul256':'Blocked AVX2/FMA model: a few milliseconds; fixture is integer, so not a floating FMA peak claim.',
        'aes128ecb':'AES-NI model: low milliseconds per 100k blocks; cold public operation measured.',
        'sha256':'SHA-NI/AVX2 model: low milliseconds per MiB; this host has no SHA instruction flag.',
        'crc32-16MiB':'Supplementary <=6 ms ceiling; not an extra original section 4A.4 row.'}
    assert crypto['sov_flags']==[] and crc['sov_flags']==[], 'default checked crypto timing required'
    for row in roof:
        row['sov_flags']=[]
        row['hardware_floor_model']=floor_models[row['name']]
        row['original_nov17_row_closed']=False
    out=dict(date='2026-11-27',branch='wt-2',base='43018aba277767207a3325104260f010d1b1ac5a',compiler_sha256=sha(ROOT/'compilers/linux/compiler'),arm64_compiler_sha256=sha(ROOT/'compilers/linux/arm64/compiler.arm64'),compiler_bytes=(ROOT/'compilers/linux/compiler').stat().st_size,arm64_compiler_bytes=(ROOT/'compilers/linux/arm64/compiler.arm64').stat().st_size,native_core_sha256=sha(ROOT/'tools/fast/native_core.sov'),old_cport_sha256=sha(ROOT/'compilers/linux/compiler.old-cport'),nominal_host='Intel Core i3-10100 @3.60 GHz under WSL2; 4 cores/8 threads; AVX2/FMA/AES/PCLMUL/BMI2; SHA instruction flag absent',timing_note='Fresh pinned serial alternating processes. Each evidence file identifies setup/kernel/output scope and compile flags. Cycles use nominal 3.6 GHz, not perf counters. Rate counts are logical work, not measured memory traffic. A target range supplies an upper ceiling; faster does not fail.',fast_verify={'passed':fast['passed'],'total':fast['total'],'evidence':'agent2-fast-verify.json'},roofline=roof,integer_parity=[dict(name=r['name'],median_ms=r['median_ms'],gcc_ratio=r['ratio'],gcc_parity_met=r['ratio']<=1,old_cport_ratio=r['old_cport_ratio'],old_cport_parity_met=(r['old_cport_ratio']<=1) if r['old_cport_ratio'] is not None else None,baseline_error=r['baseline_error']) for r in integer['rows']],provenance=read('agent2-provenance'),domain_rows=domain['domain_rows'],open_domain_rows=domain['open_rows'],optimizer_complete=False,parity_complete=False,domain_complete=domain['complete'],all_roofline_targets_met=all(x['upper_target_met'] for x in roof),complete=False,remaining_optimizer_work=['General profitability-driven user/library/cross-task inlining beyond bounded bottom-up summaries','Whole-program specialization and escape analysis across arbitrary CFGs/modules','Interprocedural escape/aggregate analysis beyond initialized bounded i64 records and single-use materialized text','General vectorization and affine BCE beyond proved counted reductions, byte predicates, guarded hash blocks, matrices, stencils and SLP'],optimizer_capabilities={
        'inlining':'Bounded CFG bodies with loops, unknown predicates, ordered raw/global stores, bottom-up module summaries and one recursive peel; checked traps remain ordered',
        'specialization':'Constant arguments, bounded memoized pure recursion, proved dead branches and unreachable CFG cleanup; no persisted cache or alternate public mode',
        'escape':'Entry-owned must-initialized i64 records across joins/loops and proved closed record-call summaries; exact single-use materialized text release; aliases, metadata observers and escapes retain heap behavior',
        'registers':'Immutable integer parameters reserve up to three preserved homes across calls; mutable/secret/address-taken parameters retain frame semantics; global publication is a hidden-call barrier; parallel SysV argument copies handle cycles, duplicates and a seventh stack argument',
        'locals':'CFG fixed-point liveness removes unobserved private stores; bounded integer straight-line frames compact surviving memory homes and spills while retaining original canary eligibility; address-taken, secret and opaque paths retain their fallback',
        'branches':'Forward JO branches share one cold per-task UD2; bounded pure returns and one proved call-free effectful leaf path can precede frame creation, guarded by the exact whole-call-graph arena-elision verdict; effect order and checked traps remain exact; parser/capacity fallback retains inline overflow guards',
        'bounds_and_motion':'Nonnegative starts, positive checked strides and immutable runtime bounds; stale induction snapshots retain checks. Definitely entered invariant read-only calls and complete ordered integer/FP inner loops may move without reassociation; zero-trip and observer paths retain execution order',
        'vectors':'SSE2 byte equality/inequality reductions retain exact lane counts until one final fold; exact affine 256-step FNV blocks after proving every source byte uniform; arbitrary data and checked overflow use original scalar recurrence',
        'runtime':'Page-bounded short text, validated wiping free, compact decimal allocations, short-key dictionary dispatch and exact native index rebuilds; native x86 paths have source fallbacks on both ISAs',
        'sha256':'Guarded AVX2 eight-block schedule transposes feed the original sequential compression state; scalar, no-AVX2 and SHA-NI paths retain byte oracles, complete-block boundaries and overlap order'
    },additional_evidence=['agent2-entry-path.json','agent2-buf-append.json','agent2-chacha8.json','agent2-entry-leaf.json','agent2-call-hoist.json','agent2-frame-compact.json','agent2-dict-reindex.json','agent2-bce-strides.json','agent2-global-snapshots.json','agent2-sha-schedule.json','agent2-sha-public.json','agent2-addressing.json','agent2-aes-parallel.json','agent2-local-liveness.json','agent2-call-arguments.json','agent2-call-sites.json','agent2-dead-branches.json','agent2-text-lifetime.json','agent2-small-runtime.json','agent2-byte-count.json','agent2-fnv-uniform.json','agent2-lowering-barriers.json','agent2-frame-stores.json','agent2-div-width.json','agent2-collections.json','agent2-collections-arm64.json','agent2-regex.json','agent2-lz4.json','agent2-tls-records.json','agent2-transport.json','agent2-contention.json','agent2-recursive-specialization.json','agent2-loop-hoist.json','agent2-body-inline.json','agent2-runtime-unroll.json','agent2-affine.json','agent2-record-specialization.json','agent2-strings.json','agent2-strings-arm64.json','agent2-domain-audit.json','agent2-blur-roofline.json','agent2-gemm-roofline.json','agent2-memory-roofline.json','agent2-array-sum.json','agent2-fpdot.json','agent2-goose.json'])
    (E/'agent2-roofline-inventory.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(dict(roofline_rows=len(roof),numeric_ceilings_met=sum(x['upper_target_met'] for x in roof),gcc_parity_rows=sum(x['gcc_parity_met'] for x in out['integer_parity']),integer_rows=len(ii),complete=out['complete'])))
if __name__=='__main__':main()
