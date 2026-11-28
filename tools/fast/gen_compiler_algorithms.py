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
         "lir_x_take", "lir_x_reuse", "lir_x_iprom", "lir_x_ipup",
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
INLINE = ("native_b64val", "is_wordc", "kind_of", "val_of", "set_val", "set_kind",
          "is_sov", "lir_x_defs", "lir_x_reads", "lir_x_pure",
          "lir_x_lreg", "lir_x_vreg", "lir_x_lhom", "lir_x_xhom")

# Keep frequently nested frontend and relocation work in one native walk.
# Every inlined retained body remains part of the caller's transitive guards.
EXTRA_INLINE = ("str_eq", "kw_at", "dce_spaces", "dce_mix", "native_hex",
                "line_end", "source_maybe_sugar", "dce_fact", "has_rt_word",
                "p3_dce_slot", "p3_dce_findat", "p3_dce_putat", "p3_dce_word", "dce_add", "is_sp",
                "intrinsic_id")
SPECIAL_INLINE = {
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
    "native_reloc": ("native_hex",),
    "native_body": ("str_eq",),
    "native_spanok": ("line_end",),
}

PREC = {"or":1,"and":2,"=":3,"is":3,"!=":3,"<":3,">":3,"<=":3,">=":3,
        "|":4,"^":5,"&":6,"<<":7,">>":7,"+":8,"-":8,"*":9,"/":9,"%":9}
TOKEN = re.compile(r'\s*("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*|[0-9]+|!=|<=|>=|<<|>>|[^\s])')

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
        builtin = dict(atomic_cas="__sync_val_compare_and_swap((I*){0},{1},{2})",syscall="compiler_host_syscall({0},{1},{2},{3},{4},{5},{6})",peek_byte="(I)*(B*)({0}+{1})",peek_i32="(I)*(AW*)({0}+{1})",
                       peek_i64="*(AI*)({0}+{1})",peek_ptr="*(AI*)({0}+{1}*8)",
                       poke_byte="(*(B*)({0}+{1})=(B){2},(I){2})",
                       poke_i32="(*(AW*)({0}+{1})=(W){2},(I){2})",
                       poke_i64="(*(AI*)({0}+{1})={2},(I){2})",
                       bor="(I)((U){0}|(U){1})",band="(I)((U){0}&(U){1})",
                       bxor="(I)((U){0}^(U){1})",bnot="(I)~(U){0}",
                       bshl="(I)((U){0}<<((U){1}&63))",bshr="(I)((U){0}>>((U){1}&63))",
                       bsar="({0}>>((U){1}&63))",wrap_add="(I)((U){0}+(U){1})",
                       wrap_sub="(I)((U){0}-(U){1})",wrap_mul="(I)((U){0}*(U){1})")
        # A retained exact comparator with a literal operand can use bounded
        # immediate loads. Keep its dependency guard, including edited-source
        # fallback, and never read beyond the original comparison length.
        if name == "str_eq" and len(args) == 3 and args[1] in self.literals:
            raw = self.literals[args[1]]
            match = re.fullmatch(r"\(\(I\)([0-9]+)UL\)", args[2])
            count = int(match.group(1)) if match else -1
            if 0 <= count <= len(raw):
                self.deps.add("str_eq")
                pointer = self.temp()
                tests, at = [], 0
                for width, cast in ((8, "AU"), (4, "AW"), (1, "B")):
                    while at + width <= count:
                        value = int.from_bytes(raw[at:at+width], "little")
                        tests.append(f"*(const {cast}*)({pointer}+{at})=={value}UL")
                        at += width
                return "({I " + pointer + "=" + args[0] + ";(I)(" + ("&&".join(tests) or "1") + ");})"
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
                self.calls.add("native_print")
                out.append(prefix+"sov_native_print("+self.expr(line[6:])+");")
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
        if name == "source_lines":
            self.dependencies[name].update(("source_parens", "p3_line_room", "p3_source_discard"))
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
if __name__=="__main__":main()
