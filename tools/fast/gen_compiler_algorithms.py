#!/usr/bin/env python3
"""Lower selected retained integer algorithms to audited native implementation C.

This developer generator handles a deliberately bounded statement/expression
subset. It is not called by the shipped compiler. Evaluation order, wrapping
arithmetic and the existing callbacks are preserved. Program parsing and every
optimization remain live work on each translation; no input or output is cached.
"""
import argparse
from pathlib import Path
import re
from keyword_ids import function
from source_dependencies import relative_includes

ROOT = Path(__file__).resolve().parent
NAMES = ["p3_id_hash", "p3_ir_row", "p3_sym_probe", "source_parens", "p3_mod_index", "p3_mod_refs", "p3_mod_flood", "p3_mod_node", "p3_mod_edge", "p3_mod_seed", "p3_argc", "p3_args_pack", "p3_line_room", "p3_source_discard", "p3_source_job", "optimize_prefix", "expr_lvl", "primary", "unary_expr", "load_name", "do_call", "apply_op", "st_decl", "st_if", "st_return",
         "lir_x_take", "lir_x_reuse", "lir_x_clobbers", "lir_x_regsafe", "lir_x_victim", "lir_x_iprom", "lir_x_ipup",
         "lir_x_ipsafe", "lir_x_ipbusy", "lir_x_ipval", "lir_x_bce",
         "lir_x_rng_init", "lir_x_rng_fold", "lir_x_bc_loop",
         "dce_fact", "source_lines", "sov_mark",
         "lower_ir_x64", "cfg_dominators", "ir_verify", "close_task",
         "top_line", "compile_src", "body_line", "dce_scan",
         "lir_x_ivals", "lir_x_pin", "lir_x_reads", "lir_x_rng_get",
         "lir_x_immprep", "lir_x_ucnt", "lir_x_ipend", "lir_x_vreg",
         "lir_x_lreg", "lir_x_slp_match", "lir_x_slp_mem", "lir_x_vec_match",
         "lir_x_vdef", "lir_x_lhom", "lir_x_xhom", "cfg_dom_walk",
         "source_maybe_sugar", "dbytes", "dstrz", "native_hex",
         "native_reloc", "native_graphref", "native_body", "native_one",
         "native_callfix", "native_add", "emit_compiler_native", "native_entryid", "native_ref", "native_gslot", "native_dependency", "native_span_reset", "native_spanok", "native_graphdata", "emit_hex"]
NAMES += ['lir_x_vdag_base', 'lir_x_vdag_mem', 'lir_x_vdag_node', 'lir_x_vdag_alloc', 'lir_x_vdag_match', 'lir_x_vdag_slot', 'lir_x_vdag_stack', 'lir_x_vdag_saved', 'lir_x_vdag_get', 'lir_x_vdag_exit', 'lir_x_vdag_operand', 'lir_x_vdag_emit']
NAMES += ["p3_alias_index_build"]
NAMES += ["lir_x_udimm", "p3_text_return", "p3_text_finish"]
# Additional bounded integer pass drivers retain their source implementations.
NAMES += ["dce_runtime_roots", "cfg_new", "cfg_edge", "cfg_rpo", "cfg_dom", "cfg_inter",
          "cfg_reset", "cfg_leave", "cfg_intervals", "cfg_need_iv",
          "fx_init", "fx_insr", "fx_ist", "fx_short", "fx_set", "fx_site",
          "fx_build", "fx_widen", "fx_relax", "lir_x_getr", "lir_x_get",
          "lir_x_put", "lir_x_vslot", "lir_x_imv", "lir_x_srslot",
          "lir_x_fldx", "lir_x_fstx", "lir_x_movrr", "lir_x_vec_get",
          "lir_x_mbyte", "lir_x_immr", "lir_x_ldfm", "lir_x_x2r",
          "lir_x_xmov", "lir_x_iscall", "lir_x_aimm", "lir_x_imul_imm",
          "lir_x_vec_mem", "lir_x_ret", "lir_x_stom", "lir_x_ldrr",
          "lir_x_vec_base", "lir_x_margs", "lir_x_cnst2", "lir_x_call",
          "lir_x_xfree", "lir_x_luse", "lir_x_ucnt1", "lir_x_ucnt2",
          "lir_x_uread", "lir_x_umap", "lir_x_negr", "lir_x_notr",
          "lir_x_r2x", "lir_x_xsts", "lir_x_dominates", "lir_x_lprom",
          "lir_x_fvals", "lir_x_jhome", "lir_x_jcheck", "lir_x_jvalue",
          "ips_run", "ips_recfg", "ips_clone", "ips_eval", "ips_save",
          "ips_target", "ips_plain", "ips_put", "ips_value", "ips_freads",
          "eskip", "kw_at", "stmt_at", "is_text", "cexpr", "close_block",
          "open_task", "print_one", "loc_bind", "ir_call_rec", "pop_reg"]
# Retained parser, IR, emitter and optimizer leaves use the same exact-body
# validation as the selected drivers. Calls remain independently relocatable.
NAMES += [
    'ir_rec_bin2',
    'ir_side_add', 'ir_left_save', 'ir_left_take', 'ir_rec_bin', 'ir_rec_un',
    'ir_br_pend', 'ir_br_set', 'w3', 'rr_rex', 'rr_me',
    'mov_rr', 'cmp_rr', 'imul_rax', 'imul_rr', 'imul_slo',
    'hole', 'patch_at', 'bhole', 'fmap_lin', 'jmp_f',
    'jz_f', 'jnz_f', 'jmp_b', 'jcc_b', 'build_classes',
    'sym_intern', 'sym_find', 'sym_text', 'loc_grow', 'loc_new',
    'dcell', 'data_addr', 'rf_add', 'rf_at', 'lea_data',
    'lea_data_si', 'note_slot', 'st_lod', 'st_lod_nr', 'st_abs',
    'ld_abs', 'addr_task', 'call_at', 'ir_arg_push', 'ir_arg_save',
    'ir_arg_restore', 'ir_mem2', 'ir_mem3', 'ir_mem4', 'ir_arg_ok',
    'call_task', 'streq', 'cpyn',
    'path_len', 'copy_str', 'dir_of', 'cat_lit', 'file_of',
    'line_hdr', 'source_sugar', 'sov_hit', 'sov_scan', 'has_sov',
    'has_rt_word', 'root_runtime_words', 'span_cp', 'mod_base', 'path_lt',
    'mod_marker', 'canonical_modules',
    'fwd_chain', 'skip_at', 'indent_of', 'push_block',
    'mx_patch', 'mx_finish', 'close_deeper', 'close_to', 'close_all',
    'cur_loop', 'peek_op', 'setcc', 'ord_np_cl', 'ord_p_cl',
    'cmp_ax', 'op_follows_tight', 'pow2_k', 'sdiv_pow2', 'dmg_l',
    'dmg_m', 'dmg_imm', 'srem_pow2', 'dmg_ex', 'dmg_emit',
    'fold_imm64', 'fold_imm', 'fold_mem_emit', 'fold_mem', 'mul_imm_sr',
    'fold_emit', 'flt_conv_l', 'flt_conv_r', 'flt_op', 'bin_op',
    'cmp_tail', 'bitcast_pair', 'sqrt_code', 'bit_hw_code', 'pow10',
    'lit_big', 'int_bits', 'fbit', 'fround', 'frac_bits',
    'fnum_at', 'safe_checks', 'div_guard', 'overflow_guard', 'bin_alu',
    'boolize', 'sd_fix', 'bin_alu_r', 'bin_op_r', 'sd_reg',
    'sd_push', 'sd_pop', 'ssave', 'srestore', 'sd_scan',
    'sd_finish', 'rhs_rcx', 'test_rax', 'spill', 'addr_name',
    'arg_list', 'mov_ax_reg', 'mem_byte', 'mem_u32', 'mem_i64',
    'mem_ptr', 'st_byte', 'st_u32', 'st_i64', 'arg_loadable',
    'one_args', 'two_args', 'three_args', 'four_args', 'bounds_guard',
    'bounds_scale_i64', 'bounds_i64_intr', 'bounds_byte_intr', 'bounds_poke_intr', 'bounds_poke_byte_intr',
    'bounds_lir_guard', 'bounds_lir_load', 'bounds_lir_store', 'pop_sys', 'intr_syscall',
    'cfunc_pop', 'cfunc_intr', 'bin_call_imm', 'bin_call', 'evaluate',
    'lit_off', 'skip_parens', 'text_tail', 'sov_txt', 'enum_of',
    'st_print', 'print_str_row', 'print_int_row', 'fwd_target',
    'tco_shape', 'st_stop', 'st_leave', 'st_defer', 'st_scoped',
    'st_unsafe', 'st_match', 'mx_arm', 'secret_expr', 'secret_lock_slot',
    'st_secret', 'cmp_branch', 'scv_same', 'scv_try', 'st_loop',
    'st_forever', 'st_wipe', 
    'scv_emit', 'nops', 'mnop', 'init_names', 'arena_begin_code',
    'arena_end_code', 'arena_end_keep_code', 'arena_save_code', 'arena_restore_code', 'keep_if_heap_code',
    'arl_seed', 'arl_skip', 'arl_closure', 'arl_nop', 'arl_apply',
    'defer_emit', 'append_rt', 'body_publishes', 'sub_at', 'st_slot',
    'ssa_linear', 'ssa_build', 'lir_fix_add', 'lir_lab_set', 'lir_lab_clear',
    'lir_x_licm_v', 'lir_x_licm_ok', 'lir_x_licm_one', 'lir_x_licm', 'lcn_known',
    'p3_ivforward', 'lir_x_rf_keep', 'lir_fix_resolve', 'lir_x_jmp', 'lir_x_jcc',
    'lir_x_jcc_cc', 'lir_x_argscan', 'lir_x_cc', 'lir_x_dimm_ok', 'lir_x_fcdef',
    'lir_x_fcdata', 'lir_x_cse_bar', 'lir_x_cse_pure', 'lir_x_cse_h', 'lir_x_cse_same',
    'lir_x_sr_mul', 'lir_x_sr1', 'lir_x_bc_init', 'lir_x_bc_len', 'lir_x_bc_mem',
    'lir_x_rng_put', 'lir_x_rng_loop', 'lir_x_bc_prove', 'lir_x_uconst', 'lir_x_uchain',
    'lir_x_unroll_one', 'lir_x_unroll', 'lir_x_copyval', 'lir_x_spill', 'lir_x_ld_w',
    'lir_x_st_w', 'lir_x_load_slot', 'lir_x_store_slot', 'lir_x_arg', 'lxs_mask_push',
    'lxs_mask_pop', 'canary_data', 'lir_x_cmprr', 'lir_x_srx', 'lir_x_strr',
    'rr_slo', 'lir_x_binm', 'lir_x_dalu', 'lir_x_dmagic', 'lir_x_muli',
    'lir_x_dimm', 'lir_x_cmpfold', 'lir_x_cmpem', 'lir_x_xlds', 'lir_x_xld',
    'lir_x_xst', 'lir_x_xldrr', 'lir_x_xsync', 'lir_x_gsync', 'lir_x_fglob',
    'lir_x_farith', 'lir_x_fmem', 'lir_x_fbin', 'lir_x_fcls', 'lir_x_fid',
    'lir_x_vec_task', 'lir_x_vec_put', 'lir_x_vec_save', 'lir_x_vec_setup', 'lir_x_vec_restore',
    'lir_x_vec_code1', 'lir_x_vec_code2', 'lir_x_vec_code3', 'lir_x_vec_code4', 'lir_x_vec_code5',
    'lir_x_vec_code6', 'lir_x_vec_code7', 'lir_x_vec_code8', 'lir_x_vec_code9', 'lir_x_vec_code10',
    'lir_x_vec_code11', 'lir_x_vec_emit', 'lir_x_stencil_def', 'lir_x_stencil_local', 'lir_x_stencil_operand',
    'lir_x_stencil_label', 'lir_x_stencil_base', 'lir_x_stencil_match', 'lir_x_stencil_task', 'lir_x_stencil_emit',
    'lir_x_stencil_cap', 'lir_x_stencil_code', 'lir_x_slp_mark', 'lir_x_slp_code5', 'lir_x_slp_code6',
    'lir_x_slp_code7', 'lir_x_slp_code8', 'lir_x_slp_code9', 'lir_x_slp_code10', 'lir_x_slp_code11',
    'lir_x_slp_emit', 'lir_x_mhex', 'lir_x_matrix', 'lir_x_memit', 'lir_x_gemm_emit',
    'optimize_task', 'cs', 'cmat', 'cunary', 'cprimary',
    'ceval', 'dce_mix', 'dce_spaces', 'dce_seed', 'dce_dead',
    'dce_live_words', 'dce_live_scan', 'dce_flood', 'mark_reach', 'hot_jcc',
    'hot_patch', 'hot_ld_rax', 'hot_ld_rcx', 'hot_ld_rdx', 'hot_st_rax',
    'hot_ld_r8', 'hot_st_rcx', 'hot_jmp_task', 'hot_data', 'hot_endbr',
    'else_head', 'stmts_run', 'resolve_calls', 'simd2', 'simd3',
    'hw_emit_cap', 'hw_emit_sha_cap', 'hw_emit_avx2_safe', 'hw_emit_avx2_cap', 'hw_pa',
    'hw_call4', 'hw_pop3', 'hw_call5', 'hw_call6', 'hw_emit_fma_cap',
    'bid_k', 'bid_kinit', 'bid_of', 'gpr_note', 'bid_note',
    'elf_header', 'phdr', 's_len', 's_eq', 'u_dec',
    'dloc', 'report_sugar', 'cli_err', 'cli_err_arg', 'cli_flag',
    'f64_p2b', 'f64_push', 'f64_p2', 'f64_p2r', 'f64_p1',
    'f64_back', 'f64_sd', 'f64_sd_r', 'f64_hw_sqrt', 'f64_hw_from_i64',
    'f64_to_i64_bytes', 'f64_hw_to_i64', 'f64_hw_cmp', 'f64_cmp_bytes', 'f64_hw_lt',
    'f64_lt_bytes', 'f64_hw_eq', 'f64_eq_bytes',
]
# Handwritten output emitters benefit from sequenced store combining as well.
NAMES += ['emit_mod', 'emit_canary_check', 'emit_rt_hot', 'emit_compiler_passes', 'emit_comp_hot', 'emit_print_str', 'emit_simd', 'emit_coresec', 'emit_prelude']
NAMES += ["native_b64", "native_unpack", "native_copy", "core_init", "dce_add",
          "load_file", "load_into", "load_module", "write_image_fd", "flush_image"]
# Instruction writers retain the same bounded exact-source guards.
NAMES += ['emit_print_int', 'emit_print_bytes', 'emit_print_text', 'emit_compiler_cnst', 'emit_compiler_copies', 'emit_compiler_cse', 'emit_compiler_dce', 'emit_compiler_dcefind', 'emit_compiler_dceput', 'emit_compiler_dceslot', 'emit_compiler_dceword', 'emit_compiler_deadstores', 'emit_compiler_features', 'emit_compiler_fmap', 'emit_compiler_fnumlen', 'emit_compiler_idhash', 'emit_compiler_intrinsicid', 'emit_compiler_irrow', 'emit_compiler_ivforward', 'emit_compiler_kw', 'emit_compiler_lf', 'emit_compiler_locfind', 'emit_compiler_lochash', 'emit_compiler_numat', 'emit_compiler_numlen', 'emit_compiler_numscan', 'emit_compiler_quotespan', 'emit_compiler_stmtid', 'emit_compiler_symprobe', 'emit_compiler_word', 'emit_hw', 'emit_reduce', 'emit_find', 'emit_text_find', 'emit_text_find_scalar', 'emit_blen', 'emit_bfind', 'emit_bcopy', 'emit_strlen', 'emit_vset', 'emit_copy', 'emit_veq', 'emit_fma_kernel', 'emit_fma_cap_kernel', 'emit_exp_fma_kernel', 'emit_sin_fma_kernel', 'emit_gemm_i64_kernel', 'emit_gemm_f64_kernel', 'emit_canary_seed']
NAMES += ['p3_resolve', 'p3_value_len', 'p3_name_len', 'p3_prelude_word', 'text_prescan', 'lir_x_gvn', 'lir_x_gvn_key', 'lir_x_commutative', 'lir_x_identities', 'lir_x_localdse', 'lir_x_pprom', 'p3_definition_find', 'p3_definition_intern', 'p3_assignment_id', 'p3_scope_hash', 'p3_ptr_add', 'p3_ptr_find', 'p3_ptr_rehash', 'p3_shard', 'p3_sym_room', 'p3_rehash', 'p3_mod_explicit', 'p3_mod_scoped', 'p3_alias_find', 'p3_alias_in', 'p3_export_pick']
# Native fallback coverage for retained integer parser, optimizer, and emitter
# tasks. Each template uses the same exact body and dependency guards.
NAMES += ['af_await', 'af_call', 'af_close', 'af_complete', 'af_count_patch', 'af_entry', 'af_handle', 'af_poll', 'af_scan', 'af_suspend', 'af_yield', 'bounds_validate', 'buf_append_globals_ok', 'buf_append_source_ok', 'count_bytes_globals_ok', 'count_bytes_source_ok', 'definite_assignment', 'diag_remap', 'diag_span_add', 'diag_warn_scan', 'diag_warning', 'div_auto', 'emit_print_direct', 'emit_rt_small', 'ewrite', 'ex_check', 'ex_defer_call', 'ex_edge', 'ex_epilogue', 'ex_except', 'ex_jump', 'ex_raise', 'ex_route', 'ex_scan', 'ex_target', 'ex_tls_decl', 'ex_tls_load', 'ex_tls_store', 'ex_try', 'ex_verify', 'fb_add', 'fb_cmp', 'fb_half', 'fb_mul', 'fb_sub', 'ff_call', 'ff_callback', 'ff_decl', 'ff_enter', 'ff_finish', 'ff_header', 'ff_leave', 'ff_runtime', 'ff_runtime_one', 'ff_space', 'ff_string', 'ff_tag', 'ff_thread_address', 'ff_thread_calls', 'ff_xmm', 'fmap', 'fwd_once', 'ge_call', 'ge_header', 'ge_instance', 'ge_line', 'ge_owner', 'ge_payload', 'ge_type', 'gp_atom', 'gp_call', 'gp_close', 'gp_dce', 'gp_emit', 'gp_expr', 'gp_header', 'gp_impl', 'gp_line', 'gp_method', 'gp_node', 'gp_pattern', 'gp_post', 'gp_question', 'gp_resolve', 'gp_sum_atom', 'gp_sum_emit', 'gp_var', 'hot_fix_task', 'ips_ce', 'ips_harg', 'ips_hloop', 'ips_hoist', 'ips_hpure', 'ips_record_entry', 'ips_record_summary', 'ir_meta_grow', 'is_sov', 'is_sp', 'is_wordc', 'it_new', 'it_next', 'jns_f', 'kind_of', 'kw_is', 'legacy_apply_op', 'legacy_do_call', 'line_end', 'lir_x_abi', 'lir_x_aconst', 'lir_x_acvalue', 'lir_x_affine', 'lir_x_bc_stride', 'lir_x_bl_inv', 'lir_x_breadth_licm', 'lir_x_callargs', 'lir_x_callstores', 'lir_x_checked_load', 'lir_x_checked_store', 'lir_x_cold_overflow', 'lir_x_coldblocks', 'lir_x_deadbranches', 'lir_x_defs', 'lir_x_entry_leaf', 'lir_x_entry_path', 'lir_x_frame_compact', 'lir_x_gvn_flow', 'lir_x_gvn_h', 'lir_x_gvn_same', 'lir_x_hoist', 'lir_x_hread', 'lir_x_hregion', 'lir_x_leaf_value', 'lir_x_mdisp', 'lir_x_memdisp', 'lir_x_overstores', 'lir_x_path_get', 'lir_x_path_keep', 'lir_x_path_try', 'lir_x_path_value', 'lir_x_pure', 'lir_x_record', 'lir_x_record_flow', 'lir_x_record_set', 'lir_x_records', 'lir_x_textlife', 'lir_x_ucopy', 'lir_x_umark', 'lir_x_unroll_tail', 'lir_x_vec_byte', 'lir_x_vec_code12', 'lir_x_vec_code13', 'lir_x_vec_code14', 'lir_x_vec_linear', 'lir_x_vec_slice', 'lir_x_vec_small', 'loc_hash', 'native_b64val', 'nt_chan', 'nt_edge', 'nt_foreign', 'nt_global', 'nt_hot_offset', 'nt_hot_tls', 'nt_join', 'nt_maybe', 'nt_recv', 'nt_scan', 'nt_send', 'nt_spawn', 'nt_start', 'nt_verify', 'num_into_globals_ok', 'num_into_source_ok', 'p3_alias_add', 'p3_batch_begin', 'p3_batch_exit', 'p3_batch_skip', 'p3_batch_wait', 'p3_block_room', 'p3_calls_room', 'p3_cfg_edges', 'p3_cfg_room', 'p3_code_room', 'p3_data_room', 'p3_dce_edge_room', 'p3_dce_findat', 'p3_dce_params', 'p3_dce_slot', 'p3_dep', 'p3_diag_owner', 'p3_emit_front_hot', 'p3_emit_sym_hot', 'p3_enum_room', 'p3_expand_room', 'p3_export_add', 'p3_external', 'p3_fields_room', 'p3_file_room', 'p3_fx_room', 'p3_heap_add', 'p3_heap_pop', 'p3_initial', 'p3_io', 'p3_ir_room', 'p3_ir_side_room', 'p3_job_at', 'p3_job_begin', 'p3_job_cpu', 'p3_job_cpu_restore', 'p3_job_done', 'p3_job_inside', 'p3_job_link', 'p3_job_link_copy', 'p3_job_map', 'p3_job_spawn', 'p3_job_wait', 'p3_loc_find', 'p3_loc_room', 'p3_local_update', 'p3_many_call', 'p3_mod_declare', 'p3_oom', 'p3_packed', 'p3_path_add', 'p3_path_find', 'p3_print_room', 'p3_ptr_hash', 'p3_pure_end', 'p3_region', 'p3_result_map', 'p3_rf_room', 'p3_signature', 'p3_source_check', 'p3_source_copy', 'p3_source_map', 'p3_span_add', 'p3_use_closure', 'p3_worker_word', 'prepare_output', 'quote_end', 'raw_analyze', 'raw_builtin', 'raw_check', 'raw_node', 'raw_required', 'raw_safe', 'report', 'run_image_fd', 'same_input_inode', 'scv_binary', 'scv_bound', 'scv_operand', 'scv_push', 'scv_store', 'sec_analyze', 'sec_body', 'sec_expr', 'sec_fresh', 'sec_local', 'sec_node', 'sec_pure', 'sec_set', 'sec_value', 'sec_walk', 'set_kind', 'set_val', 'skip_space', 'st_immutable', 'startup_exec', 'str_eq', 'str_eq_n', 'tx_access', 'tx_argument', 'tx_array', 'tx_binary', 'tx_bind_arm', 'tx_capture_reg', 'tx_closure', 'tx_construct', 'tx_convert', 'tx_error', 'tx_field', 'tx_fn', 'tx_fn_target', 'tx_fn_type', 'tx_forever', 'tx_has_struct', 'tx_hidden', 'tx_invoke', 'tx_isarray', 'tx_jcc', 'tx_load', 'tx_owned', 'tx_param_add', 'tx_param_type', 'tx_pop', 'tx_postfix', 'tx_print_u64', 'tx_print_utf8', 'tx_publish_local', 'tx_push', 'tx_question', 'tx_range', 'tx_read_inner', 'tx_read_type', 'tx_region_bind', 'tx_repeat', 'tx_reserved', 'tx_return_check', 'tx_round', 'tx_runtime', 'tx_runtime_call', 'tx_scalar', 'tx_scope_allowed', 'tx_size', 'tx_slice', 'tx_store', 'tx_struct_field', 'tx_struct_open', 'tx_sum', 'tx_sum_schema', 'tx_type_end', 'tx_utf8', 'tx_utf8_index', 'tx_verify_calls', 'tx_write', 'val_of', 'word_len', 'xexec', 'z1_entry_ir', 'z1_write_image', 'z1_zero_return']
NAMES += ["lir_x_mask_affine"]
NAMES += ["native_init_installed"]
NAMES += ["ir_const_seen", "ir_const_note", "ir_const_hoist"]

INLINE = ("native_b64val", "is_wordc", "kind_of", "val_of", "set_val", "set_kind",
          "is_sov", "lir_x_defs", "lir_x_reads", "lir_x_pure",
          "lir_x_lreg", "lir_x_vreg", "lir_x_lhom", "lir_x_xhom",
          "skip_space", "kw_is", "word_len", "line_end", "safe_checks", "nt_hot_offset", "lir_x_commutative")

# Keep frequently nested frontend and relocation work in one native walk.
# Every inlined retained body remains part of the caller's transitive guards.
EXTRA_INLINE = ("str_eq", "kw_at", "dce_spaces", "dce_mix", "native_hex",
                "source_maybe_sugar", "dce_fact", "has_rt_word",
                "p3_dce_slot", "p3_dce_findat", "p3_dce_putat", "p3_dce_word", "dce_add", "is_sp",
                "intrinsic_id", "p3_ptr_hash", "p3_shard", "p3_scope_hash", "p3_signature", "p3_id_hash", "loc_hash", "p3_prelude_word")
# Keep these short raw-safety predicates within their native caller. Their
# retained source/dependency guards still qualify the complete generated body.
EXTRA_INLINE += ("str_eq_n", "native_ref", "native_gslot", "p3_line_room",
                 "p3_source_discard", "p3_ir_room", "p3_ir_row")
EXTRA_INLINE += ("lir_x_stimm", "p3_worker_word", "raw_builtin")
# A reference walk repeatedly probes locals and recognizes local updates.
# Keep those exact retained bodies inside the walk with transitive guards.
EXTRA_INLINE += ("p3_local_update", "p3_loc_find", "p3_index_line", "p3_value_len")
SPECIAL_INLINE = {
    "str_eq_n": ("str_eq",),
    "raw_safe": ("str_eq_n",),
    "raw_builtin": ("str_eq_n", "str_eq"),
    "raw_node": ("p3_dce_slot", "str_eq"),
    "p3_mod_refs": ("p3_prelude_word", "p3_worker_word", "p3_local_update", "p3_loc_find", "raw_builtin", "str_eq_n", "p3_value_len"),
    "p3_local_update": ("p3_loc_find",),
    "p3_value_len": ("p3_loc_find",),
    "p3_sym_probe": ("p3_ptr_hash", "p3_shard", "p3_scope_hash", "p3_signature", "p3_id_hash", "str_eq"),
    "p3_loc_find": ("loc_hash", "str_eq"),
    "p3_scope_hash": ("p3_id_hash",),
    "kw_at": ("str_eq",),
    "has_rt_word": ("kw_at",),
    "root_runtime_words": ("has_rt_word", "str_eq"),
    "sov_mark": ("str_eq",),
    "source_lines": ("source_maybe_sugar", "kw_at"),
    "dce_fact": ("str_eq", "kw_at", "intrinsic_id"),
    "do_call": ("intrinsic_id",),
    "dce_scan": ("dce_fact", "dce_spaces", "kw_at", "has_rt_word", "p3_dce_word",
                 "p3_dce_findat", "p3_dce_putat", "p3_dce_slot", "dce_add"),
    "dce_spaces": ("is_sp",),
    "p3_dce_findat": ("str_eq",),
    "p3_dce_putat": ("str_eq",),
    "p3_dce_word": ("dce_mix",),
    "p3_dce_slot": ("dce_mix",),
    "native_reloc": ("native_hex", "native_ref", "native_gslot"),
    "p3_ir_row": ("p3_ir_room",),
    "native_body": ("str_eq",),
    "native_spanok": ("line_end",),
}


# Fuse the checked row builder into its compact constructors. The complete
# retained row-builder/growth bodies remain transitive source guards.
NAMES += ["definite_assignment_fast"]
SPECIAL_INLINE["lower_ir_x64"] = (*SPECIAL_INLINE.get("lower_ir_x64", ()), "lir_x_stimm")

for _constructor in ("ir_const_i", "ir_const_f", "ir_rec_bin2", "ir_rec_un",
                     "ir_br_pend", "ld_lod", "st_lod", "st_abs", "ld_abs",
                     "ir_mem2", "ir_mem3", "ir_mem4", "ir_call_rec"):
    SPECIAL_INLINE[_constructor] = (*SPECIAL_INLINE.get(_constructor, ()), "p3_ir_row")

PREC = {"or":1,"and":2,"=":3,"is":3,"!=":3,"<":3,">":3,"<=":3,">=":3,
        "|":4,"^":5,"&":6,"<<":7,">>":7,"+":8,"-":8,"*":9,"/":9,"%":9}
TOKEN = re.compile(r'\s*("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*|[0-9]+|!=|<=|>=|<<|>>|[^\s])')

# Inline atomics use the normal effectful call rows and register allocator.
ATOMIC_NAMES = ('lir_x_hasatomic', 'lir_x_atomic_pprom', 'lir_x_atomic_iprom', 'lir_x_ipupdate', 'lir_x_atomic_name', 'lir_x_atomic_emit', 'lir_x_atomic_ipval', 'lir_x_atomic_callrow', 'lir_x_relax')
NAMES += ATOMIC_NAMES

class Lower:
    def __init__(self, globals, signatures):
        self.globals, self.signatures = globals, signatures
        self.calls, self.fields, self.serial = set(), set(), 0
        self.dependencies, self.deps = {}, set()
        self.literals = {}
    def temp(self):
        self.serial += 1
        return f"a_{self.serial}"
    def var(self,name):
        if name in self.globals and name not in self.locals:
            self.fields.add(name)
            return name
        return "v_"+name
    def call(self,name,args):
        builtin = dict(ctz="({0} ? (I)__builtin_ctzl((U){0}) : (I)64)",atomic_cas="__sync_val_compare_and_swap((I*){0},{1},{2})",syscall="compiler_host_syscall({0},{1},{2},{3},{4},{5},{6})",peek_byte="(I)*(B*)({0}+{1})",peek_i32="(I)*(AW*)({0}+{1})",
                       peek_i64="*(AI*)({0}+{1})",peek_ptr="*(AI*)({0}+{1}*8)",
                       poke_byte="(*(B*)({0}+{1})=(B){2},(I){2})",
                       poke_i32="(*(AW*)({0}+{1})=(W){2},(I){2})",
                       poke_i64="(*(AI*)({0}+{1})={2},(I){2})",
                       bor="(I)((U){0}|(U){1})",band="(I)((U){0}&(U){1})",
                       bxor="(I)((U){0}^(U){1})",bnot="(I)~(U){0}",
                       bshl="(I)((U){0}<<((U){1}&63))",bshr="(I)((U){0}>>((U){1}&63))",
                       bsar="({0}>>((U){1}&63))",wrap_add="(I)((U){0}+(U){1})",
                       wrap_sub="(I)((U){0}-(U){1})",wrap_mul="(I)((U){0}*(U){1})")
        # Literal comparisons preserve exact retained bodies as dependencies.
        # Read only complete 8/4/1 byte chunks inside the original extent;
        # retain each keyword's original bound and identifier boundary checks.
        position = {"str_eq": 1, "str_eq_n": 2, "kw_is": 1, "kw_at": 2}.get(name)
        arity = {"str_eq": 3, "str_eq_n": 4, "kw_is": 3, "kw_at": 4}.get(name)
        if position is not None and len(args) == arity and args[position] in self.literals:
            raw = self.literals[args[position]]
            match = re.fullmatch(r"\(\(I\)([0-9]+)UL\)", args[-1])
            count = int(match.group(1)) if match else -1
            if 0 <= count <= len(raw):
                self.deps.add(name)
                pointer = self.temp()
                tests, at = [], 0
                for width, cast in ((8, "AU"), (4, "AW"), (1, "B")):
                    while at + width <= count:
                        value = int.from_bytes(raw[at:at+width], "little")
                        tests.append(f"*(const {cast}*)({pointer}+{at})=={value}UL")
                        at += width
                test = "&&".join(tests) or "1"
                if name == "str_eq":
                    return "({I " + pointer + "=" + args[0] + ";(I)(" + test + ");})"
                if name == "str_eq_n":
                    length=self.temp()
                    return "({I " + pointer + "=" + args[0] + ";I " + length + "=" + args[1] + ";(I)(" + length + "==" + str(count) + "&&(" + test + "));})"
                self.deps.add("is_wordc")
                self.fields.add("cls")
                offset=self.temp()
                boundary="*(const B*)(cls+*(const B*)("+pointer+"+"+str(count)+"))!=1"
                if name == "kw_is":
                    self.fields.update(("src","slen"))
                    return "({I " + offset + "=" + args[0] + ";I " + pointer + "=src+" + offset + ";(I)(" + offset + ">=0&&" + offset + "+" + str(count) + "<=slen&&(" + test + ")&&(" + boundary + "));})"
                base=self.temp()
                return "({I " + base + "=" + args[0] + ";I " + offset + "=" + args[1] + ";I " + pointer + "=" + base + "+" + offset + ";(I)((" + test + ")&&(" + boundary + "));})"
        if name == "emit_hex" and len(args) == 2 and args[0] in self.literals:
            raw = self.literals[args[0]]
            match = re.fullmatch(r"\(\(I\)([0-9]+)UL\)", args[1])
            count = int(match.group(1)) if match else -1
            if 0 <= count <= (len(raw)-1)//2 and re.fullmatch(b"[0-9a-fA-F]*", raw[:count*2]):
                self.deps.add("emit_hex")
                if count == 0:
                    return "((I)0)"
                data = bytes.fromhex(raw[:count*2].decode("ascii"))
                return "compiler_emit_raw("+self.literal(data)+","+str(count)+")"
        names=[self.temp() for _ in args]
        prefix="".join(f"I {n}={a};" for n,a in zip(names,args))
        if name in builtin: result=builtin[name].format(*names)
        elif name == "syscall":
            assert len(args) == 7
            result="compiler_syscall("+",".join(names)+")"
        elif name in ("source_lf", "quote_span", "source_maybe_sugar"):
            self.deps.add(name)
            result="compiler_"+name+"("+",".join(names)+")"
        elif name in INLINE or name in SPECIAL_INLINE.get(self.current, ()):
            self.deps.add(name)
            result="compiler_inline_"+name+"("+",".join(names)+")"
        else:
            if name not in self.signatures: raise ValueError((name,"unsupported intrinsic"))
            assert len(args)==self.signatures[name],(name,len(args),self.signatures[name])
            self.calls.add(name)
            result="sov_"+name+"("+",".join(names)+")"
        return "({"+prefix+result+";})"
    def expr(self,text):
        self.tokens=TOKEN.findall(text);self.pos=0
        result=self.binary(1)
        assert self.pos==len(self.tokens),(text,self.tokens[self.pos:])
        return result
    def binary(self,minimum):
        left=self.atom()
        while self.pos<len(self.tokens):
            op=self.tokens[self.pos];prec=PREC.get(op,0)
            if prec<minimum:break
            self.pos+=1
            if op=="is" and self.pos<len(self.tokens) and self.tokens[self.pos]=="not":
                self.pos+=1;op="!="
            right=self.binary(prec+1)
            cop={"is":"==","=":"==","and":"&&","or":"||"}.get(op,op)
            if op in ("and","or"):left=f"({left}{cop}{right})"
            else:
                a,b=self.temp(),self.temp()
                if op==">>":operation=f"((U){a}>>((U){b}&63))"
                elif op=="<<":operation=f"((U){a}<<((U){b}&63))"
                else:operation=f"({a}{cop}{b})"
                left=f"({{I {a}={left};I {b}={right};(I){operation};}})"
        return left
    def literal(self, raw):
        name = self.temp()
        seq = ",".join(map(str, raw))
        # Keep literal bytes in an ordinary read-only section. The native
        # packer audits executable instructions and resolves the RIP relocation;
        # an embedded output opcode must never be decoded as compiler code.
        section = ".rodata.sov_literal_" + name
        assembly = ('.pushsection ' + section + ',"a",@progbits\n'
                    '1:\n.byte ' + seq + '\n.popsection\nlea 1b(%%rip),%0')
        import json
        return '({I '+name+';__asm__ volatile('+json.dumps(assembly)+' : "=r"('+name+'));'+name+';})'

    def atom(self):
        t=self.tokens[self.pos];self.pos+=1
        if t in ("-","not","+"):
            return "("+{"-":"-","not":"!","+":"+"}[t]+self.atom()+")"
        if t=="(":
            value=self.binary(1);assert self.tokens[self.pos]==")";self.pos+=1;return value
        if t[0] in "\"'":
            # RIP-relative literal data uses audited local rodata relocations.
            import ast
            raw=ast.literal_eval(t).encode()+b"\0"
            expression = self.literal(raw)
            self.literals[expression] = raw
            return expression
        if t[0].isdigit():return f"((I){t}UL)"
        if self.pos<len(self.tokens) and self.tokens[self.pos]=="(":
            self.pos+=1;args=[]
            if self.tokens[self.pos]!=")":
                while True:
                    args.append(self.binary(1))
                    if self.tokens[self.pos]!=",":break
                    self.pos+=1
            assert self.tokens[self.pos]==")";self.pos+=1
            return self.call(t,args)
        assert re.fullmatch(r"[A-Za-z_]\w*",t),t
        return self.var(t)
    def task(self,source,name):
        self.current = name
        self.deps=set()
        raw=self.function_sources[name]
        # Stop before adjacent global cells included by the historical extractor.
        lines=[]
        for line in raw.splitlines()[1:]:
            if line and not line[0].isspace() and not line.startswith("#"):break
            tokens=TOKEN.findall(line)
            if "#" in tokens: tokens=tokens[:tokens.index("#")]
            if not tokens:continue
            indent=len(line)-len(line.lstrip())
            lines.append((indent," ".join(tokens)))
        header=raw.splitlines()[0];args=header[:-1].split()[1:]
        assigned={m.group(1) for _,line in lines if (m:=re.match(r"(\w+) : ",line))}
        self.locals=set(args)|(assigned-self.globals)
        out=["I k_compiler_auto_"+name+"("+(",".join("I v_"+a for a in args) or "void")+"){" ]
        if self.locals-set(args):out.append("  I "+",".join("v_"+n+"=0" for n in sorted(self.locals-set(args)))+";")
        levels=[]
        for indent,line in lines:
            while levels and levels[-1]>=indent:
                levels.pop();out.append("  "*len(levels)+"}")
            prefix="  "*(len(levels)+1)
            if line=="if not":out.append(prefix+"else {");levels.append(indent)
            elif line.startswith("if "):out.append(prefix+"if("+self.expr(line[3:])+"){" );levels.append(indent)
            elif line.startswith("as long as "):out.append(prefix+"while("+self.expr(line[11:])+"){" );levels.append(indent)
            elif line.startswith("return "):out.append(prefix+"return "+self.expr(line[7:])+";")
            elif line=="leave":out.append(prefix+"break;")
            elif line.startswith("print "):
                value=line[6:]
                if value.startswith(('"', "'")):
                    self.calls.add("native_print_text")
                    out.append(prefix+"sov_native_print_text("+self.expr(value)+");")
                else:
                    self.calls.add("native_print")
                    out.append(prefix+"sov_native_print("+self.expr(value)+");")
            else:
                m=re.match(r"(\w+) : (.*)",line)
                if m:out.append(prefix+self.var(m.group(1))+"="+self.expr(m.group(2))+";")
                else:out.append(prefix+self.expr(line)+";")
        while levels:levels.pop();out.append("  "*len(levels)+"}")
        out.append("  return 0;\n}")
        self.dependencies[name]=set(self.deps)
        result = "\n".join(out)
        if name == "intrinsic_id":
            from gen_compiler_keywords import c_kernel, INTRINSICS
            result = c_kernel("intrinsic_id", INTRINSICS)
        if name == "sov_mark":
            result = "I k_compiler_auto_sov_mark(I p,I n){return compiler_sov_mark(p,n);}"
        if name == "root_runtime_words":
            result = (ROOT / "kernels_compiler_runtime_words.inc").read_text()
        if name == "p3_prelude_word":
            result = r'''I k_compiler_auto_p3_prelude_word(I p,I n){
  if(n<2)return 0;
  B head=r8(p,0);
  if(head=='h' && n>=6 && n<=13 && r8(p,1)=='w' && r8(p,2)=='_')return 1;
  if(head=='s' && n>=5 && r32(p,0)==0x646d6973 && r8(p,4)=='_')return 1;
  switch(n){
    case 2:return head=='a' && r8(p,1)=='s';
    case 3:return head=='t' && r8(p,1)=='r' && r8(p,2)=='y';
    case 4:switch(r32(p,0)){
      case 946238581: case 1919251561: case 1851877475:
      case 1819045744: case 1885693291: case 1701865847:return 1;
      default:return 0;
    }
    case 5:switch(r32(p,0)){
      case 1634890337:return r8(p,4)=='y';
      case 1667853427:return r8(p,4)=='e';
      case 1936286066:return r8(p,4)=='e';
      case 2002874483:return r8(p,4)=='n';
      case 1853453153:return r8(p,4)=='c';
      case 1767995233:return r8(p,4)=='t';
      case 1852404336:return r8(p,4)=='t';
      case 1668571501:return r8(p,4)=='h';
      default:return 0;
    }
    case 6:switch(r32(p,0)){
      case 1970435187:return r8(p,4)=='c' && r8(p,5)=='t';
      case 1886348147:return r8(p,4)=='e' && r8(p,5)=='d';
      case 1919116659:return r8(p,4)=='e' && r8(p,5)=='t';
      case 1601336435:return r8(p,4)=='e' && r8(p,5)=='q';
      default:return 0;
    }
    case 7:switch(r32(p,0)){
      case 1936682083:return r8(p,4)=='u' && r8(p,5)=='r' && r8(p,6)=='e';
      case 1601004909:return r8(p,4)=='s' && r8(p,5)=='e' && r8(p,6)=='t';
      case 1668512115:return r8(p,4)=='a' && r8(p,5)=='l' && r8(p,6)=='l';
      default:return 0;
    }
    case 8:switch(r64(p,0)){
      case 8750616548574324077ULL: case 7236837539639882867ULL:return 1;
      default:return 0;
    }
    case 9:
      if(r64(p,0)==3833233334085842803ULL && r8(p,8)=='6')return 1;
      if(r64(p,0)==8462087114201854583ULL && r8(p,8)=='t')return 1;
      if(r64(p,0)==8463213099689865825ULL && r8(p,8)=='m')return 1;
      return 0;
    case 10: case 11: case 12: case 13:
      if(r64(p,0)==8463213099689865825ULL && r8(p,8)=='m')return 1;
      if(n>=11 && r64(p,0)==7237128953171046244ULL && r8(p,8)=='u' && r8(p,9)=='c' && r8(p,10)=='t')return 1;
      return 0;
    case 14: case 15:
      return r64(p,0)==7237128953171046244ULL && r8(p,8)=='u' && r8(p,9)=='c' && r8(p,10)=='t';
    default:return 0;
  }
}'''
        if name == "p3_mod_refs":
            # Lowering collected the complete reference dependencies before
            # substituting the fused lexical walk. Keep all transitive guards.
            self.dependencies[name].update(("loc_hash", "str_eq", "skip_space", "word_len", "p3_loc_find", "p3_value_len", "p3_local_update"))
            result = (ROOT / "kernels_compiler_refs.inc").read_text()
        if name == "skip_parens":
            result = (ROOT / "kernels_skip_parens.inc").read_text()
        if name == "source_parens":
            result = (ROOT / "kernels_compiler_parens.inc").read_text()
        if name == "source_lines":
            self.dependencies[name].update(("source_parens", "p3_line_room", "p3_source_discard", "p3_index_line"))
            # The maintained walk fuses the exact LF and sugar-candidate scans.
            # Lowering above already collected callback and inline dependencies.
            result = (ROOT / "kernels_compiler_lines.inc").read_text()
        if name == "dce_scan" and "p3_mod_node" not in (ROOT / "native_core.sov").read_text():
            # The maintained graph walk consumes validated line boundaries.
            # Edited line/quote scanners conservatively retain the byte walker.
            self.dependencies[name].update(("source_lines", "line_end", "source_lf",
                                            "quote_span", "skip_space", "word_len", "num_at"))
            result = (ROOT / "kernels_compiler_graph.inc").read_text()
        if name == "native_unpack":
            scalar = result.replace("I k_compiler_auto_native_unpack(",
                "static inline __attribute__((always_inline)) I compiler_source_unpack(", 1)
            self.dependencies[name].add("native_b64")
            result = scalar + "\n" + (ROOT / "kernels_compiler_unpack.inc").read_text()
        if name == "native_b64":
            # The retained scalar algorithm remains generated verbatim. A
            # maintained bounded bulk prefix never handles a partial group.
            scalar = result.replace("I k_compiler_auto_native_b64(",
                "static inline __attribute__((always_inline)) I compiler_scalar_b64(", 1)
            result = scalar + "\n" + """I k_compiler_auto_native_b64(I p,I n,I out,I cap){
  if(n<0 || cap<0)return -1;
  I consumed=compiler_b64_bulk(p,n,out,cap);
  if(consumed<0)return -1;
  I written=consumed/4*3;
  I tail=compiler_scalar_b64(p+consumed,n-consumed,out+written,cap-written);
  return tail<0?tail:written+tail;
}"""
        if name in ("p3_mod_refs", "p3_sym_probe", "root_runtime_words", "p3_mod_index", "source_parens", "source_lines", "diag_warning", "native_body", "p3_prelude_word", "emit_hex", "dmg_m", "sec_expr", "sov_mark", "p3_local_update", "source_lf", "diag_warn_scan"):
            result = result.replace("I k_compiler_auto_", '__attribute__((optimize("O2"))) I k_compiler_auto_', 1)
        # Size optimization is local to cold front-end and emission paths.
        if name in ("sec_walk", "gp_header", "st_match", "tx_read_inner", "gp_line",
                    "ssa_build", "text_prescan", "ff_decl", "p3_source_check", "emit_hw",
                    "fwd_target", "ex_tls_decl", "dce_fact", "native_unpack", "st_defer",
                    "gp_atom", "emit_compiler_passes", "emit_rt_small", "emit_comp_hot",
                    "emit_rt_hot", "emit_prelude", "emit_compiler_intrinsicid", "report",
                    "p3_emit_front_hot", "gp_dce", "gp_close", "ex_scan", "af_call",
                    "af_await", "af_suspend", "nt_scan", "ff_callback", "ff_call",
                    "gp_declare", "tx_postfix", "tx_array", "tx_slice", "tx_read",
                    "p3_emit_sym_hot", "lir_x_vdag_emit", "dmg_emit", "p3_job_link",
                    "lir_x_stencil_match", "ge_line", "lir_x_vec_code13", "lir_x_vec_code12",
                    "gp_emit", "gp_call", "ge_header", "lir_x_slp_match", "emit_compiler_cnst",
                    "sec_analyze", "lir_x_record", "tx_access", "tx_binary", "lir_x_unroll_tail",
                    "lir_x_atomic_iprom", "st_secret", "gp_pattern", "ex_except", "fnum_at",
                    "tx_convert", "lir_x_path_keep", "lir_x_vdag_node", "emit_compiler_dce",
                    "emit_compiler_copies", "emit_print_str", "lir_x_fvals", "lir_x_vec_code14",
                    "emit_gemm_i64_kernel", "ff_finish", "emit_compiler_cse", "ge_instance",
                    "emit_compiler_irrow", "native_init_installed", "ff_header", "fold_mem_emit",
                    "sec_fresh", "mx_finish", "tx_invoke", "native_b64", "sec_expr",
                    "lir_x_checked_store", "emit_compiler_ivforward", "ips_hloop", "canonical_modules",
                    "p3_cfg_room", "lir_x_record_flow", "emit_gemm_f64_kernel", "tx_struct_open",
                    "f64_cmp_bytes", "flt_op", "num_into_source_ok", "tx_fn_type", "emit_compiler_stmtid",
                    "nt_chan", "lir_x_atomic_pprom", "p3_batch_wait", "tx_bind_arm", "tx_question",
                    "tx_fn_target", "emit_sin_fma_kernel", "frac_bits", "nt_spawn", "nt_foreign",
                    "lir_x_relax", "emit_compiler_symprobe", "p3_job_wait", "lir_x_stencil_code",
                    "st_immutable", "lir_x_vec_slice", "tx_struct_field", "ips_harg", "tx_load",
                    "emit_exp_fma_kernel", "lir_x_fbin", "tx_repeat", "af_scan", "af_entry",
                    "p3_job_spawn", "bounds_lir_store", "report_sugar", "nt_start",
                    "emit_compiler_deadstores", "emit_reduce", "p3_many_call"):
            result = result.replace("I k_compiler_auto_", '__attribute__((optimize("Os"))) I k_compiler_auto_', 1)
        return result

def generate_with_dependencies():
    core = ROOT / "native_core.sov"
    source = core.read_text()
    # Includes supply ordinary callback signatures and globals too. Their
    # retained implementations remain separately linked by native fixups.
    for _, dependency in relative_includes(core):
        source += "\n" + dependency.read_text()
    globals=set(re.findall(r"^([A-Za-z_]\w*): [^\n]*$",source,re.M))
    signatures={m.group(1):len((m.group(2) or "").split()) for m in re.finditer(r"^([A-Za-z_]\w*)(?: ([A-Za-z_0-9 ]+))?:$",source,re.M)}
    signatures["native_print"] = 1
    signatures["native_print_text"] = 1
    lower=Lower(globals,signatures)
    # One invocation-local index replaces hundreds of repeated whole-source
    # regular-expression walks. Entries retain the extractor's exact bytes,
    # including adjacent globals that task() already stops before lowering.
    headers=list(re.finditer(r"^([A-Za-z_]\w*)(?: [A-Za-z_0-9 ]+)?:\n",source,re.M))
    lower.function_sources={}
    for index,match in enumerate(headers):
        assert match[1] not in lower.function_sources,match[1]
        end=headers[index+1].start() if index+1<len(headers) else len(source)
        lower.function_sources[match[1]]=source[match.start():end]
    text_globals=set(re.findall(r'^([A-Za-z_]\w*): [\"\']',source,re.M))
    helpers=[lower.task(source,name).replace("I k_compiler_auto_"+name+"(",
             "static inline __attribute__((always_inline)) I compiler_inline_"+name+"(",1) for name in (*INLINE, *EXTRA_INLINE)]
    bodies=[lower.task(source,name) for name in NAMES]
    assert not lower.fields & text_globals, "native data loads cannot reinterpret text-global offsets"
    dependencies={name:set(values) for name,values in lower.dependencies.items()}
    changed=True
    while changed:
        changed=False
        for name,values in dependencies.items():
            extra=set().union(*(dependencies.get(dep,set()) for dep in values))-values if values else set()
            if extra:values.update(extra);changed=True
    text="/* Generated selected integer algorithms; see gen_compiler_algorithms.py. */\n"
    text+="\n".join("G("+name+");" for name in sorted(lower.fields))+"\n"
    text+="\n".join("extern I sov_"+name+"("+(",".join(["I"]*signatures[name]) or "void")+");" for name in sorted(lower.calls))+"\n"
    text+="\n".join("static inline __attribute__((always_inline)) I compiler_inline_"+name+"("+(",".join(["I"]*signatures[name]) or "void")+");" for name in (*INLINE, *EXTRA_INLINE))+"\n"
    return text+"\n".join(helpers+bodies)+"\n",dependencies

def generate():
    return generate_with_dependencies()[0]

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--write",action="store_true");a=ap.parse_args()
    generated=generate();p=ROOT/"kernels_compiler_algorithms.inc"
    if a.write:p.write_text(generated)
    else:assert p.read_text()==generated,"stale selected native algorithms"
    print(len(NAMES),"integer algorithms; explicit sequenced evaluation")
NAMES += ["lir_x_rng_seed", "lir_x_rng_expr", "lir_x_rng_local"]
if __name__=="__main__":main()
