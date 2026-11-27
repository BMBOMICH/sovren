#!/usr/bin/env python3
"""Refresh Agent 2 evidence from source, serially, without reusing build outputs.

Invoke under flock -w 300 /tmp/sovren_wsl.lock and a 1-GiB ulimit.
Every tested/compiler/benchmark child in these harnesses has a 15-second
GNU timeout; the orchestration of many separate cases is not one test run.
The broader fast_verify.py sweep is separate so a refresh never hides it.
"""
import os,resource,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
JOBS=[
 ('agent2_entry_path.py','entry-path',[]),
 ('agent2_buf_append.py','buf-append',[]),
 ('agent2_chacha8.py','chacha8',[]),
 ('agent2_entry_leaf.py','entry-leaf',[]),
 ('agent2_call_hoist.py','call-hoist',[]),
 ('agent2_frame_compact.py','frame-compact',[]),
 ('agent2_dict_reindex.py','dict-reindex',[]),
 ('agent2_bce_strides.py','bce-strides',[]),
 ('agent2_global_snapshots.py','global-snapshots',[]),
 ('agent2_sha_schedule.py','sha-schedule',[]),
 ('sha256.py','sha-public',[]),
 ('agent2_addressing.py','addressing',[]),
 ('agent2_aes_parallel.py','aes-parallel',[]),
 ('agent2_div_width.py','div-width',[]),
 ('agent2_frame_stores.py','frame-stores',[]),
 ('agent2_collections.py','collections',[]),
 ('agent2_collections.py','collections-arm64',['--arm64']),
 ('agent2_regex.py','regex',['--repeat','3']),
 ('agent2_lz4.py','lz4',['--repeat','3']),
 ('agent2_tls_records.py','tls-records',[]),
 ('agent2_transport.py','transport',['--repeat','3']),
 ('agent2_contention.py','contention',['--repeat','5']),
 ('agent2_recursive.py','recursive-specialization',[]),
 ('agent2_loop_hoist.py','loop-hoist',[]),
 ('agent2_call_sites.py','call-sites',[]),
 ('agent2_dead_branches.py','dead-branches',[]),
 ('agent2_text_lifetime.py','text-lifetime',[]),
 ('agent2_small_runtime.py','small-runtime',[]),
 ('agent2_byte_count.py','byte-count',[]),
 ('agent2_fnv_uniform.py','fnv-uniform',[]),
 ('agent2_lowering_barriers.py','lowering-barriers',[]),
 ('agent2_local_liveness.py','local-liveness',[]),
 ('agent2_call_arguments.py','call-arguments',[]),
 ('body_inline.py','body-inline',[]),
 ('loop_unroll.py','runtime-unroll',[]),
 ('agent2_affine.py','affine',[]),
 ('agent2_specialization.py','record-specialization',[]),
 ('agent2_strings.py','strings',[]),
 ('agent2_strings.py','strings-arm64',['--arm64']),
 ('c3_audit.py','integer-audit',['--repeat','3','--baseline','compilers/linux/compiler.old-cport']),
 ('c3_audit.py','lcg-affine',['--only','lcg','--repeat','5']),
 ('canonical_roofline.py','canonical-roofline',['--repeat','5']),
 ('stencil_roofline.py','blur-roofline',['--repeat','5']),
 ('gemm_roofline.py','gemm-roofline',['--repeat','5']),
 ('memory_roofline.py','memory-roofline',['--repeat','5']),
 ('memory_roofline.py','memory64-roofline',['--repeat','5','--bytes','67108864','--operations','1']),
 ('loop_bench.py','array-sum',['--only','array_sum','--repeat','5']),
 ('loop_bench.py','fpdot',['--only','fpdot','--repeat','5']),
 ('agent2_array_audit.py','array-roofline',['--repeat','5']),
 ('agent2_fnv_audit.py','fnv-roofline',['--repeat','5']),
 ('agent2_crc_audit.py','crc-roofline',['--repeat','5']),
 ('roofline_audit.py','crypto-buffer-print',['--repeat','3','--warm-iterations','8']),
 ('agent2_domain_audit.py','domain-audit',['--repeat','3']),
 ('goose.py','goose',['--verify-only']),
]
def main():
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    for script,name,args in JOBS:
        print('refresh',name,flush=True)
        command=[sys.executable,'tools/fast/'+script,*args,'--output','tools/fast/evidence/agent2-'+name+'.json']
        subprocess.run(command,cwd=ROOT,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),check=True)
    subprocess.run([sys.executable,'tools/fast/agent2_report.py'],cwd=ROOT,check=True)
if __name__=='__main__':main()
