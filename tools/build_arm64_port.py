#!/usr/bin/env python3
"""Derive a complete arm64 compiler driver from the Linux frontend.

Architecture: the Linux kit (frontend + orchestration + statement walk) is
kept; the x86 backend module (cx86) is re-generated as carm2 with the
machine-task layer rewritten for AArch64 (accumulator x0, task args x1..x7,
syscall number x8, frame anchor x28, locals at [x28,#k], globals and strings
via ADRP+ADD pairs). The kit's own x86 regions (startup, call emitter,
epilogue, ELF fixup passes) are replaced with arm64 equivalents. Fixups are
applied into the flat image by the interpreted a64 finalizer inside
write_elf. Output programs are arm64 Linux ELF (e_machine 183) using the
Linux arm64 syscall numbering; foreign OS branding is a driver constant.
"""
import argparse, hashlib, json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'repair'))
from build_windows_port import inline_driver_includes  # noqa: E402
import flatten_prov  # noqa: E402

CORE = (HERE / 'arm64' / 'arm64_core.sov').read_text()
KITBLOCK = (HERE / 'arm64' / 'arm64_kit.sov').read_text()

# ---------------------------------------------------------------- twin firewall

# The Linux driver that builds this kit plants an x86-64 machine twin for
# any task whose name appears in ITS try_native_body dispatch (kid_/ntk_
# tables).  The machine-output members of that dispatch (branch/ret/mov/
# patch emitters) write x86 bytes into the output stream, so their names
# must never appear in the arm64 driver source: every task below is
# renamed (definition + call sites) so the planting dispatch misses and
# the interpreted arm64 body compiles instead.  Semantic twins (string,
# list, scan, emit-byte, oc primitives) keep their names: their native
# bodies are backend-neutral.
TWIN_FIREWALL = (
    'jmp', 'jz', 'jnz', 'jne', 'jae', 'jb', 'jg', 'jge', 'jl', 'jle',
    'ret', 'test_rax', 'rexx', 'patch', 'addp', 'pop_rax', 'pop_rcx',
    'xor_rax', 'add_rax_rcx', 'cmp_rax_rcx', 'mov_rax_rcx', 'mov_rax_rdi',
    'mov_rax_rsi', 'mov_rcx_rsi', 'mov_rcx_rax', 'mov_rdi_rax',
    'mov_rsi_rax', 'mov_rcx_rdx', 'sub_rax_rcx', 'sysc_raw', 'push_rax',
    'sibx', 'imul_rax_rcx', 'emit_peek_rax', 'peek_rax', 'emit2', 'emit3',
    'emit8', 'mov_rax_mem', 'pop_rcx_h', 'regslot2',
)

def apply_firewall(text):
    for name in TWIN_FIREWALL:
        text = re.sub(r'\b' + re.escape(name) + r'\b', 'a64fw_' + name, text)
    return text

# ---------------------------------------------------------------- task parse

def parse_tasks(text):
    """Ordered {name: full_text} for column-0 task definitions."""
    lines = text.split('\n')
    out = {}
    cur = None
    buf = []
    for ln in lines:
        m = re.match(r'^([a-z_0-9]+)(\s+[^\n]*)?:', ln)
        if m and not ln.startswith((' ', '\t')):
            if cur is not None:
                out[cur] = '\n'.join(buf)
            cur = m.group(1)
            buf = [ln]
        elif cur is not None:
            buf.append(ln)
        # column-0 non-task lines end the previous task
        elif ln.strip() and cur is not None:
            out[cur] = '\n'.join(buf)
            cur = None
            buf = []
    if cur is not None:
        out[cur] = '\n'.join(buf)
    return out

def replace_task_text(text, name, new_body):
    """Replace the whole task (header + body) with new_body; assert once."""
    pat = re.compile(r'(?m)^' + re.escape(name) + r'(\s+[^\n]*)?:[ \t]*\n'
                     r'(?:[ \t][^\n]*\n|[ \t]*\n)*')
    matches = list(pat.finditer(text))
    assert len(matches) == 1, f'task {name}: {len(matches)} matches'
    return text[:matches[0].start()] + new_body.rstrip() + '\n' + text[matches[0].end():]

def drop_task(text, name):
    return replace_task_text(text, name, f'{name}:\n    return 0\n')


def graft_body(orig_text, name, my_body):
    """Replace task `name` keeping the ORIGINAL header; rename my params."""
    pat = re.compile(r'(?m)^(' + re.escape(name) + r')(\s+[^\n]*)?:[ \t]*\n'
                     r'(?:[ \t][^\n]*\n|[ \t]*\n)*')
    ms = list(pat.finditer(orig_text))
    if not ms:
        return orig_text, False
    head = ms[0].group(0).split('\n')[0]
    # original params
    m = re.match(r'^[a-z_0-9]+\s+([^:]+):', head)
    orig_params = m.group(1).split() if m else []
    lines = my_body.split('\n')
    myhead = lines[0]
    m2 = re.match(r'^[a-z_0-9]+\s+([^:]+):', myhead)
    my_params = m2.group(1).split() if m2 else []
    body = '\n'.join(lines[1:])
    if len(orig_params) != len(my_params):
        if body.strip() != 'return 0':
            raise ValueError(f'{name}: incompatible parameters {orig_params} vs {my_params}')
        myhead = head
    # Positional callers do not depend on parameter names. Keep the new
    # header to avoid capturing locals or swapping parameters by repeated
    # textual substitution.
    return orig_text[:ms[0].start()] + myhead + '\n' + body.rstrip() + '\n' + orig_text[ms[0].end():], True



def one(text, old, new, count=1):
    n = text.count(old)
    assert n == count, f'pattern count {n} != {count} for {old[:60]!r}'
    return text.replace(old, new)

# ---------------------------------------------------------------- carm2

CARM2_STUBS = """
try_fp_dot a b c:
    return 0
try_count_while a b c:
    return 0
try_opt_while a b c:
    return 0
try_append_while a b c:
    return 0
try_bytecount_while a b c:
    return 0
try_listsum_while a b c:
    return 0
try_patfill_while a b c:
    return 0
try_peekscan_while a b c:
    return 0
try_cat_while a b c:
    return 0
try_fill_while a b c:
    return 0
try_scaled_mem a b c:
    return 0
try_sel_if a b c:
    return 0
try_tail_call ln:
    return 0
try_inline_pkb a b c:
    return 0
try_def_peek a b:
    return 0
try_slot_forms a b:
    return 0
try_lea_arg a b:
    return 0
try_alloc_imm a b:
    return 0
try_mem a b c d e f g:
    return 0
try_self_chain a b:
    return 0
try_self_infix a b:
    return 0
try_stmt_inline a b:
    return 0
try_native_body:
    return 0
nt_will_twin tnm:
    return 0
emit_nt_find:
    return 0
emit_nt_list_set:
    return 0
emit_nt_streq:
    return 0
emit_nt_starts:
    return 0
emit_nt_memcpy:
    return 0
emit_nt_trim:
    return 0
emit_nt_strlen:
    return 0
emit_nt_list_get:
    return 0
emit_nt_f64add:
    return 0
emit_nt_f64sub:
    return 0
emit_nt_f64mul:
    return 0
emit_nt_f64div:
    return 0
emit_nt_f64cmp:
    return 0
emit_nt_f64sqrt:
    return 0
emit_nt_f64from:
    return 0
emit_nt_f64to:
    return 0
emit_nt_pu_find:
    return 0
emit_nt_sp_inc:
    return 0
emit_nt_sg_plain_vector:
    return 0
emit_nt_sg_extra_ls:
    return 0
emit_nt_base_scan:
    return 0
emit_nt_syntax_build:
    return 0
emit_nt_syntax_emit_tw:
    return 0
emit_nt_collect_body:
    return 0
emit_nt_lines_of_fast:
    return 0
emit_nt_front_scan:
    return 0
emit_nt_st_build:
    return 0
emit_nt_syntax_statements:
    return 0
emit_nt_intern_kid_n:
    return 0
emit_nt_cx_read:
    return 0
emit_nt_licm_scan:
    return 0
emit_nt_inl2_scan:
    return 0
emit_nt_c0_parse:
    return 0
emit_nt_stmt:
    return 0
emit_nt_flat_pass:
    return 0
emit_nt_dce:
    return 0
emit_nt_dce_stores:
    return 0
emit_nt_dce_litter:
    return 0
emit_nt_lord_build:
    return 0
emit_rep_movs a b:
    return 0
emit_rep_stos a b:
    return 0
mem_peek_byte a b:
    return 0
mem_poke_byte_reg a b:
    return 0
mem_poke_byte_imm a b c:
    return 0
sc_emit_op a b:
    return 0
sc_emit_op_imm a b:
    return 0
sel_fast a b:
    return 0
sel_emit a b:
    return 0
sel_emit_cmp a b:
    return 0
fx_emit_ir a b:
    return 0
fx_emit_fromi a b:
    return 0
fx_tree_ir a b c:
    return 0
fx_canon_xmm a:
    return 0
fx_canon_xmm2 a:
    return 0
fx_canon1_xmm a:
    return 0
fx_canon1_xmm2 a:
    return 0
fx_movaps a:
    return 0
fx_movq_xr a b:
    return 0
fx_movq_rx a b:
    return 0
fx_movq_gx a b:
    return 0
fx_opsd a b:
    return 0
fx_leaf_rax a:
    return 0
emit_f64_canon_slow a:
    return 0
emit_f64_canon1_slow a:
    return 0
fsem_put a b:
    return 0
fsem_slot nm:
    return 0 - 1
fx_parse a:
    return 0
fx_ok a:
    return 0
fx_ok_ir a:
    return 0
fx_emit a:
    return 0
dce tbl:
    return 0
dce_stores tbl:
    return 0
dce_litter tbl:
    return 0
dce_globals:
    return 0
dead_iota lines:
    return 0
licm_scan a:
    return 0
licm2_match a:
    return 0
inl2_scan a:
    return 0
inl2_lp a:
    return 0
inl2_lnum a:
    return 0
inl2_lmeas a:
    return 0
inl2_lsum a:
    return 0
inl_site_present a:
    return 0
build_inl_set:
    return 0
leaf8_scan a:
    return 0
fiblike a b c:
    return 0
lord_build a b c d e:
    return 0
sq_square:
    return 0
emit_sum_closed a:
    return 0
fast_ret_do line i:
    return 0
""".lstrip()


def repair_scan_scratch(shared):
    old = '    bn: _sov_list_len(lines)\n    bt_n: bn\n    if bn > bt_cap\n        bt_cap: 65536\n        bt_m: _sov_heap_alloc(16 + bt_cap * 8)\n        bt_ind: _sov_heap_alloc(16 + bt_cap * 8)\n        bt_col: _sov_heap_alloc(16 + bt_cap * 8)\n        bt_eq: _sov_heap_alloc(16 + bt_cap * 8)\n        bt_tab: _sov_heap_alloc(16 + bt_cap * 8)\n        bt_tr: _sov_heap_alloc(16 + bt_cap * 8)\n'
    new = '    bn: _sov_list_len(lines)\n    bt_n: bn\n    # Statement lowering temporarily repoints bt_* at its typed arena.\n    # Keep raw scan scratch separately so that transition cannot abandon\n    # six 512-KiB mappings on every function in a self-compilation.\n    if bn > bt_scan_cap\n        bt_scan_cap: 65536\n        bt_scan_m: _sov_heap_alloc(16 + bt_scan_cap * 8)\n        bt_scan_ind: _sov_heap_alloc(16 + bt_scan_cap * 8)\n        bt_scan_col: _sov_heap_alloc(16 + bt_scan_cap * 8)\n        bt_scan_eq: _sov_heap_alloc(16 + bt_scan_cap * 8)\n        bt_scan_tab: _sov_heap_alloc(16 + bt_scan_cap * 8)\n        bt_scan_tr: _sov_heap_alloc(16 + bt_scan_cap * 8)\n    bt_cap: bt_scan_cap\n    bt_m: bt_scan_m\n    bt_ind: bt_scan_ind\n    bt_col: bt_scan_col\n    bt_eq: bt_scan_eq\n    bt_tab: bt_scan_tab\n    bt_tr: bt_scan_tr\n'
    declarations = '# Scratch is overwritten on every scan; no previous translation is reused.\nbt_scan_cap: 0\nbt_scan_m: 0\nbt_scan_ind: 0\nbt_scan_col: 0\nbt_scan_eq: 0\nbt_scan_tab: 0\nbt_scan_tr: 0\n'
    if old in shared:
        shared=shared.replace(old,new).replace('bt_cap: 0\n',declarations+'bt_cap: 0\n',1)
    return shared

def build_carm2(root, kit_names):
    lines, _ = flatten_prov.flatten(str(root / 'compilers/shared/cx86.sov'))
    shared = '\n'.join(lines)
    # Twin-name firewall: the Linux driver that builds THIS driver plants
    # x86-64 machine twins for any task whose name is in its try_native_body
    # dispatch (ntk__/kid_ tables). Two of those twins emit output machine
    # code and carry x86 register contracts, so their names must never
    # appear in the arm64 driver source:
    #   _sov_stmt    -> the native_stmt.c statement lowerer (x86 byte
    #                   emission + lshf2 lookup contracts)
    #   rax_imm      -> the x86 mov rax,imm emitter
    # Renaming the task (and every call site) makes the planting dispatch
    # miss, so the interpreted arm64 bodies compile in unmodified.
    shared = re.sub(r'\b_sov_stmt\b', '_a64_stmt_slow', shared)
    shared = re.sub(r'\brax_imm\b', 'a64_rax_imm', shared)
    core_tasks = parse_tasks(CORE)
    replaced = []
    for name, body in core_tasks.items():
        if name in kit_names:
            continue
        shared, hit = graft_body(shared, name, body)
        if hit:
            replaced.append(name)
    shared = one(shared, '                calln("_sov_print_int")\n            return',
                         '                calln("_sov_print_int")\n                emit_write_lit("\\n")\n            return')
    # opt_peep default lives in the p5 pull: force it off for arm64
    shared = shared.replace('opt_peep: 1\n', 'opt_peep: 0\n')
    # stub out x86 fast paths and twins
    stub_tasks = parse_tasks(CARM2_STUBS)
    for name, body in stub_tasks.items():
        if name in kit_names:
            continue
        shared, hit = graft_body(shared, name, body)
        if hit:
            replaced.append(name)
    # ocgrow's interpreted body bumps the growth counter global that the
    # x86 chain only ever reached through its native twin (the flat text
    # never declares it); with the twin gate closed the body runs
    # interpreted, so declare it here.
    shared = shared.replace('''oc_n: 0
oc_cap: 0
ocgrow:
    pc_gr: pc_gr + 1''', '''oc_n: 0
oc_cap: 0
pc_gr: 0
ocgrow:
    pc_gr: pc_gr + 1''')
    # --- surgical x86 byte-sequence replaces inside kept backend tasks ---
    shared = shared.replace('emit(72)\n            emit(131)\n            emit(240)\n            emit(1)',
                            'xor_rax_one()')
    # x86 residue in the flattened chain: the checked div/mod register
    # paths (CQO/XCHG remnants live in bin_regop_k via carm2 stubs --
    # bin_regop_k itself is grafted from CORE, so only the pieces that
    # survived in non-grafted tasks need replaces here).
    shared = shared.replace('''    if oid is kid_opdiv
        chk_zreg(sl)
        chk_div_overflow(sl)
        emit2(72, 153)
        idiv_reg(sl)
        return 0
    if oid is kid_opmod
        chk_zreg(sl)
        chk_div_overflow(sl)
        emit2(72, 153)
        idiv_reg(sl)
        emit2(72, 146)
        return 0''', '''    if oid is kid_opdiv
        chk_zreg(sl)
        chk_div_overflow(sl)
        idiv_reg(sl)
        return 0
    if oid is kid_opmod
        chk_zreg(sl)
        chk_div_overflow(sl)
        imod_reg(sl)
        return 0''')
    shared = shared.replace('''    if oid is kid_opbshl
        mov_rcx_reg(sl)
        emit3(72, 211, 224)
        return 0
    if oid is kid_opbshr
        mov_rcx_reg(sl)
        emit3(72, 211, 232)
        return 0
    if oid is kid_opbsar
        mov_rcx_reg(sl)
        emit3(72, 211, 248)
        return 0''', '''    if oid is kid_opbshl
        mov_rcx_reg(sl)
        emit4(a64_lslv(0, 0, 4))
        return 0
    if oid is kid_opbshr
        mov_rcx_reg(sl)
        emit4(a64_lsrv(0, 0, 4))
        return 0
    if oid is kid_opbsar
        mov_rcx_reg(sl)
        emit4(a64_asrv(0, 0, 4))
        return 0''')
    # stmt's literal-zero fast path: the x86 register-home zeroing becomes
    # a scratch zero store into the frame slot
    shared = shared.replace('''                            if zl < 5
                                cset(var, 0)
                                if zl is 0
                                    emit3(72, 49, 219)
                                if not
                                    emit2(77, 49)
                                    emit(192 + 9 * (zl + 3))
                                zi: cn_lookup(var)''', '''                            if zl < 5
                                cset(var, 0)
                                a64_num_x(9, 0)
                                emit4(a64_str_x(9, 28, zl * 8))
                                zi: cn_lookup(var)''')
    shared = shared.replace('''                            if leaf8 is 1
                                if zl < 9
                                    cset(var, 0)
                                    emit2(77, 49)
                                    emit(192 + 9 * (zl - 5))
                                    zi: cn_lookup(var)''', '''                            if leaf8 is 1
                                if zl < 9
                                    cset(var, 0)
                                    a64_num_x(9, 0)
                                    emit4(a64_str_x(9, 28, zl * 8))
                                    zi: cn_lookup(var)''')
    # bin_k's x*x square peephole (imul rax,rax)
    shared = shared.replace('''                                    loadv(span_str(L, Ln))
                                    emit(72)
                                    emit(15)
                                    emit(175)
                                    emit(192)
                                    chk_ov()
                                    return 0''', '''                                    loadv(span_str(L, Ln))
                                    emit4(a64_madd(0, 0, 0, 31))
                                    chk_ov()
                                    return 0''')
    # stmt's wipe statement: rep stosb becomes a store/decrement/branch loop
    # (note: runs before the mov_rcx_rax rename replaces below, so the old
    # text carries the raw emit3(72, 137, 193) form)
    shared = shared.replace('''    if wid is kid_wipe
            expr(scutr(s, 5))
            mov_rdi_rax()
            emit3(72, 133, 255)
            wsk: jz()
            emit(87)
            used_sl: 1
            calln("_sov_strlen")
            emit3(72, 137, 193)
            emit(95)
            xor_rax()
            emit3(252, 243, 170)
            patch(wsk)
            return''', '''    if wid is kid_wipe
            expr(scutr(s, 5))
            mov_rdi_rax()
            emit4(a64_cbz0(1))
            wsk: here() - 4
            used_sl: 1
            calln("_sov_strlen")
            emit3(72, 137, 193)
            xor_rax()
            wp1: here()
            emit4(a64_strb_w(0, 1, 0))
            emit4(a64_add_imm(1, 1, 1))
            emit4(a64_subs_imm(4, 4, 1))
            emit4(a64_bcond0(1))
            wp2: here() - 4
            dummy: a64_patch26(wp2, a64_get32(wp2), wp1 - wp2)
            patch(wsk)
            return''')
    # stmt's private-statement task tail: push/pop rax around the
    # restores becomes a spill slot on the stack
    shared = shared.replace('''            if fw_on is 1
                if no_frame is 0
                    canary_check()
                    emit(80)
                    restores()
                    frame_wipe()
                    emit(88)
                    stmt_leave_op()
                    ret()
                    return''', '''            if fw_on is 1
                if no_frame is 0
                    canary_check()
                    emit4(a64_sub_imm(31, 31, 16))
                    emit4(a64_str_x(0, 31, 0))
                    restores()
                    frame_wipe()
                    emit4(a64_ldr_x(0, 31, 0))
                    emit4(a64_add_imm(31, 31, 16))
                    stmt_leave_op()
                    ret()
                    return''')
    shared = shared.replace('emit3(72, 15, 175)\n            emit(192)', 'imul_rax_rax()')
    shared = shared.replace('emit3(72, 137, 194)', 'mov_rdx_rax()')
    shared = shared.replace('emit3(72, 137, 193)', 'mov_rcx_rax()')
    shared = shared.replace('emit3(73, 137, 192)', 'mov_r8_rax()')
    shared = shared.replace('emit3(73, 137, 193)', 'mov_r9_rax()')
    shared = shared.replace('emit3(72, 137, 199)', 'mov_rdi_rax()')
    shared = shared.replace('emit2(49, 255)', 'rdi_imm(0)')
    shared = shared.replace('emit2(72, 184)\n            fadr: here()\n            emit8(0)\n            addp(fadr, "fnaddr", scut(fa0, 1, length(fa0) - 1))',
        'emit4(a64_adrp0(0))\n            fadr: here() - 4\n            emit4(a64_add_imm(0, 0, 0))\n            addp(fadr, "a64fn", scut(fa0, 1, length(fa0) - 1))')
    shared = shared.replace('emit2(72, 184)\n            aat: here()\n            emit8(0)\n            addp(aat, "fnaddr", strip(cutn(e, 8, en, en)))',
        'emit4(a64_adrp0(0))\n            aat: here() - 4\n            emit4(a64_add_imm(0, 0, 0))\n            addp(aat, "a64fn", strip(cutn(e, 8, en, en)))')
    # append tasks not already present
    fresh = []
    for name, body in core_tasks.items():
        if name not in replaced and name not in kit_names:
            shared += '\n' + body.rstrip() + '\n'
            fresh.append(name)
    for name, body in stub_tasks.items():
        if name not in replaced and name not in kit_names:
            shared += '\n' + body.rstrip() + '\n'
    header = ('# unsafe-module\n'
              '# Generated by tools/build_arm64_port.py from the flattened\n'
              '# cx86 chain: the AArch64 backend (accumulator x0, args\n'
              '# x1..x7, nr x8, frame anchor x28, ADRP+ADD data access, svc).\n'
              '# Machine-emitter task names are renamed by the twin firewall\n'
              '# (see TWIN_FIREWALL) so the Linux driver building this kit\n'
              '# cannot plant x86 machine twins over them.\n')
    from arm64.control_lowering import rewrite as repair_control
    from arm64.language_lowering import fix_shared as repair_language
    (root / 'compilers/shared/carm2.sov').write_text(
        repair_language(repair_control(header + apply_firewall(repair_scan_scratch(shared).rstrip()) + '\n')))
    (root / 'library/carm2.sov').write_text('# unsafe-module\ninclude ../compilers/shared/carm2.sov\n')
    return {'replaced_tasks': sorted(replaced), 'new_tasks': sorted(fresh)}

# ---------------------------------------------------------------- kit

def derive_kit(root, target, osabi, elf_type, brand):
    raise SystemExit("Retired frontend derivation; use tools/fast/port_arm64.py from native_core_arm64.sov")
    kit = (root / 'compilers/linux/compiler.sov').read_text()
    kit = inline_driver_includes(kit, root / 'compilers/linux')
    # Twin-name firewall (see build_carm2): the inlined statements/syntax
    # helpers carry the twin entry names; rename them so the Linux driver
    # building this kit cannot plant the x86 statement/expression twins,
    # and so kit-level rax_imm call sites resolve to the arm64 emitter.
    kit = re.sub(r'\b_sov_stmt\b', '_a64_stmt_slow', kit)
    kit = re.sub(r'\b_sov_emit_tw\b', '_a64_emit_tw_slow', kit)
    kit = re.sub(r'\brax_imm\b', 'a64_rax_imm', kit)

    kit_tasks = parse_tasks(KITBLOCK)
    # A real machine implementation takes precedence over an old kit
    # placeholder, including helpers absent from the x86 kit itself.
    for name, body in parse_tasks(CORE).items():
        if name in kit_tasks:
            kit_tasks[name] = body
    kit_new = []
    for name, body in kit_tasks.items():
        kit, hit = graft_body(kit, name, body)
        if not hit:
            kit_new.append(name)
    # core overrides that are defined at kit level (sysc, copyargs, ...)
    core_tasks = parse_tasks(CORE)
    kit_names = set()
    for name, body in core_tasks.items():
        kit, hit = graft_body(kit, name, body)
        if hit:
            kit_names.add(name)
    stub_tasks = parse_tasks(CARM2_STUBS)
    for name, body in stub_tasks.items():
        kit, hit = graft_body(kit, name, body)
        if hit:
            kit_names.add(name)

    # Restore state omitted by the old native-parser-only fragments.
    kit = one(kit, '_sov_c0_parse lns tbl:\n',
                   '_sov_c0_parse lns tbl:\n    in_t: 0\n    cur: _sov_list_new()\n    cur_ln: _sov_list_new()\n')
    kit = one(kit, '        cb2: cb2 + 1\n', '')
    kit = one(kit, 'rpp_repeat_prepass:\n', 'rpx_n: 0\nrpp_repeat_prepass:\n')
    # backend swap
    kit = one(kit, 'use cx86\n', 'use carm2\n')
    # the arm64 backend has no inline runtime stubs: always splice the
    # runtime source (the x86 inlined print/strlen/streq/alloc instead)
    kit = one(kit, '    need: front_scan(src, src_len)\n', '    need: 1\n')
    kit = one(kit, '        mmap_sz: 1073741824\n', '        mmap_sz: 16777216\n')

    kit = one(kit, '    src: splice_inc(src, dir_of(inf))\n',
                   '    a64_source_unsafe: 0\n    a64_src_head: strip(cut(src, 0, 64))\n    if starts(a64_src_head, "# unsafe-module") is 1\n        a64_source_unsafe: 1\n    src: splice_inc(src, dir_of(inf))\n')

    # global defaults: disable the x86-only DCE lane in the kit
    kit = one(kit, '    opt_dce: 1\n', '    opt_dce: 0\n', 2)

    # --- surgical byte-sequence replaces inside kept kit tasks ---
    # syntax_prefix: fnaddr literal (kit-level)
    kit = kit.replace('''emit2(72, 184)
            fadr: here()
            emit8(0)
            addp(fadr, "fnaddr", scut(fa0, 1, length(fa0) - 1))''',
                      '''emit4(a64_adrp0(0))
            fadr: here() - 4
            emit4(a64_add_imm(0, 0, 0))
            addp(fadr, "a64fn", scut(fa0, 1, length(fa0) - 1))''')
    kit = kit.replace('''emit2(72, 184)
            aat: here()
            emit8(0)
            addp(aat, "fnaddr", strip(cutn(e, 8, en, en)))''',
                      '''emit4(a64_adrp0(0))
            aat: here() - 4
            emit4(a64_add_imm(0, 0, 0))
            addp(aat, "a64fn", strip(cutn(e, 8, en, en)))''')
    kit = kit.replace('''emit2(72, 184)
        sx_at: here()
        emit8(0)
        addp(sx_at, "fnaddr", sx_text)''',
                      '''emit4(a64_adrp0(0))
        sx_at: here() - 4
        emit4(a64_add_imm(0, 0, 0))
        addp(sx_at, "a64fn", sx_text)''')

    # kid_return exit: mov rdi,rax + exit -> emit_sys_exit (acc is x0)
    kit = kit.replace('''emit3(72, 137, 199)
            emit_sys_num(60)
            emit_sys_do()''', '''emit_sys_exit()''')
    kit = kit.replace('''emit3(72, 137, 199)
                emit_sys_num(60)
                emit_sys_do()''', '''emit_sys_exit()''')
    # stop statement: xor edi,edi + exit
    kit = kit.replace('''emit2(49, 255)
            emit_sys_num(60)
            emit_sys_do()''', '''xor_rax()
            emit_sys_exit()''')
    kit = kit.replace('''emit2(49, 255)
                    emit_sys_num(60)
                    emit_sys_do()''', '''xor_rax()
                    emit_sys_exit()''')

    # walk_range: delegate tail-call jump  emit(233) = jmp rel32
    kit = one(kit, '''                            leave()
                            emit(233)
                            dja: here()
                            emit4(0)
                            addp(dja, "rel", del_target)''', '''                            leave()
                            emit4(a64_b0())
                            dja: here() - 4
                            addp(dja, "rel", del_target)''')

    # Runtime helpers need unchecked access to their own headers. User
    # arithmetic remains checked even when the portable runtime is spliced.
    kit = one(kit, '        dbg_active: peek_i64(task_user, 16 + fi * 8)\n',
                   '        dbg_active: peek_i64(task_user, 16 + fi * 8)\n        a64_check_current: 0\n        if dbg_active is 1\n            if unsafe_mode is 0\n                if a64_source_unsafe is 0\n                    a64_check_current: 1\n')
    warning = r'(?m)^                    # Native twins intentionally save no source locals:[\s\S]*?(?=                    if saw_str is 1\n)'
    kit, count = re.subn(warning, '', kit)
    assert count == 1, 'obsolete register warning block'

    # DEBUG: per-task walk probe
    kit = one(kit, '''    walk_lo: 0
    walk_hi: _sov_list_len(names)''', '''    walk_lo: 0
    walk_hi: _sov_list_len(names)
    dbg_i: 0''')
    kit = one(kit, '''    fi: wa
    as long as fi < wb
        if prof_mode is 1''', '''    fi: wa
    as long as fi < wb
        if prof_mode is 1''')

    # post-walk: emit the output program's overflow-trap stub once
    # (the x86 chain emits it from leave(); the arm64 walk_range
    # epilogue does not, so it lands here, after used_tr is final
    # and before write_elf snapshots clen).
    kit = one(kit, '''    mark("p-wend")
    # Register the native context switch before lowering its callers.
    if kern_mode is 1
        emit_tswitch()
    if has_vm is 0
        emit_used()''', '''    mark("p-wend")
    a64_emit_abi_wrappers()
    if has_vm is 0
        emit_used()
    if used_tr is 1
        emit_trap_stub()''')

    # stub_diet's [0,41) startup deletion is x86-layout-specific (the cut
    # window, the 15/41 constants and the glob/grel liveness scan all
    # describe the x86 argc/argv stub and patch kinds); the arm64 startup
    # uses a64gl patches of a different size, so the compaction would
    # misjudge liveness and shift early fn_offs negative. Off for arm64.
    kit = one(kit, '''    mark("p-stub")
    if sxe_mode is 0
        stub_diet()''', '''    mark("p-stub")''')

    # no_frame/isfib select x86 twin entry shapes (volatile-only native
    # bodies without frames).  The twin gate is closed on arm64, so both
    # flags would only skip the frame patch and the real body walk of
    # the tasks they match; every task takes the full arm64 frame.
    kit = kit.replace('''                    no_frame: 0
                    if fargs + floc < 6
                        if starts(walk_nm, "_sov_") is 0
                            no_frame: 1''', '''                    no_frame: 0
                    if fargs + floc < 6
                        if starts(walk_nm, "_sov_") is 0
                            no_frame: 0''')
    kit = kit.replace('''                    isfib: fiblike(walk_nm, ps, peek_i64(bodies, 16 + fi * 8))
                    if isfib is 1
                        fn_save_n: 1
                        no_frame: 1''', '''                    isfib: 0
                    if isfib is 1
                        fn_save_n: 1
                        no_frame: 1''')

    # walk_range's implicit task-0 exit (x86 xor edi/push 60/pop rax/sysc)
    kit = kit.replace('''                    emit(49)
                    emit(255)
                    emit(106)
                    emit(60)
                    emit(88)
                    sysc()''', '''                    xor_rax()
                    emit_sys_exit()''')

    # thin_main entry jump (x86 jmp rel32)
    kit = kit.replace('''                emit_pie_walk()
                emit(233)
                tjmp: here()
                emit4(0)
                addp(tjmp, "rel", entry_nm)''', '''                emit_pie_walk()
                emit4(a64_b0())
                tjmp: here() - 4
                addp(tjmp, "rel", entry_nm)''')

    # syntax_fast_assignment's literal-zero fast paths (x86 register-home
    # zeroing): scratch zero store into the frame slot
    kit = kit.replace('''                        if sx_zl < 5
                            if prof_mode is 1 -> syntax_stmt_roots: syntax_stmt_roots + 1
                            cset(sx_var, 0)
                            if sx_zl is 0
                                emit3(72, 49, 219)
                            if not
                                emit2(77, 49)
                                emit(192 + 9 * (sx_zl + 3))
                            sx_zi: cn_lookup(sx_var)''', '''                        if sx_zl < 5
                            if prof_mode is 1 -> syntax_stmt_roots: syntax_stmt_roots + 1
                            cset(sx_var, 0)
                            a64_num_x(9, 0)
                            emit4(a64_str_x(9, 28, sx_zl * 8))
                            sx_zi: cn_lookup(sx_var)''')
    kit = kit.replace('''                        if leaf8 is 1 and sx_zl < 9
                            if prof_mode is 1 -> syntax_stmt_roots: syntax_stmt_roots + 1
                            cset(sx_var, 0)
                            emit2(77, 49)
                            emit(192 + 9 * (sx_zl - 5))
                            sx_zi: cn_lookup(sx_var)''', '''                        if leaf8 is 1 and sx_zl < 9
                            if prof_mode is 1 -> syntax_stmt_roots: syntax_stmt_roots + 1
                            cset(sx_var, 0)
                            a64_num_x(9, 0)
                            emit4(a64_str_x(9, 28, sx_zl * 8))
                            sx_zi: cn_lookup(sx_var)''')

    kit = kit.replace('ns: (_sov_list_len(locals) + 1) * 8',
                      'ns: ((_sov_list_len(locals) + 2) / 2) * 16')
    # walk_range epilogue: frame patch + canary + wipe + restores
    kit = one(kit, '''                        put(pro_at, ns)
                        if fw_on is 1
                            if isfib is 0
                                canary_check()
                                xor_rax()
                                restores()
                                frame_wipe()
                                emit(201)
                                ret()
                                fw_done: 1
                            fwi: 0
                            as long as fwi < _sov_list_len(fw_pos)
                                put(peek_i64(fw_pos, 16 + fwi * 8), ns + fn_save_n * 8)
                                fwi: fwi + 1
                        chi: 0
                        as long as chi < _sov_list_len(cd_at)
                            put(peek_i64(cd_at, 16 + chi * 8), 8 - ns - fn_save_n * 8)
                            chi: chi + 1
                        cd_at: 0''', '''                        a64_pro_patch(pro_at, ns)
                        if fw_on is 1
                            if isfib is 0
                                canary_check()
                                xor_rax()
                                frame_wipe()
                                restores()
                                ret()
                                fw_done: 1
                        chi: 0
                        as long as chi < _sov_list_len(cd_at)
                            a64_ldr12_patch(peek_i64(cd_at, 16 + chi * 8), ns - 8)
                            chi: chi + 1
                        cd_at: 0''')

    # walk_range entry exit
    kit = one(kit, '''                        if not
                            if need_priv is 1
                                emit_stack_wipe()
                            emit(49)
                            emit(255)
                            if rax_small is 1
                                emit(176)
                                emit(60)
                            if not
                                emit_sys_num(60)
                            emit_sys_do()''', '''                        if need_priv is 1
                            emit_stack_wipe()
                        xor_rax()
                        emit_sys_exit()''')

    kit = one(kit, '                                ret()\n        if par_child is 1',
                   '                                ret()\n                    if no_frame is 0\n                        a64_apply_frame(ns)\n        if par_child is 1')
    # write_elf: arm64 machine id + no dynamic relocs + arm64 finalizer
    kit = one(kit, '    poke2(flat, 18, 62)\n', f'    poke2(flat, 18, 183)\n')
    kit = one(kit, '    rel_n: _sov_flat_pass(0, flat_tbl)\n', '    rel_n: 0\n')
    kit = one(kit, '''    rel_at: _sov_flat_pass(1, flat_tbl)
    had_err: peek_i64(flat_tbl, 16)
    mark("5a-flat0")
    if had_err is 1
        return
''', '''    dummy: fn_sync()
    dummy: gn_sync()
    dummy: a64_fixup_apply(flat, BASE + dva, str_addr, glob_addr)
    if had_err is 1
        return
''')
    # branding byte (OSABI) for the target
    if brand is not None:
        marker = '    dummy: _sov_set_byte(flat, 7, 3)\n'
        if marker in kit:
            kit = one(kit, marker, f'    dummy: _sov_set_byte(flat, 7, {brand})\n')
        else:
            at = kit.index('    w: _sov_write_n(path, flat, filesz)')
            kit = kit[:at] + f'    dummy: _sov_set_byte(flat, 7, {brand})\n' + kit[at:]

    for mp in []:
        pat = f'    mark("{mp}")\n'
        if pat in kit:
            kit = kit.replace(pat, pat + f'    print "probe: {mp}"\n', 1)
    # drop the x86 twin unsafe-module blobs the linux kit pulls locally
    for local in ['c0parse_native.sov', 'uscan_native.sov', 'front_native.sov',
                  'statements_native.sov',
                  'stmt_native.sov', 'syntax_native.sov', 'basescan_native.sov',
                  'collect_native.sov', 'cxread_native.sov', 'dce_native.sov',
                  'dlitter_native.sov', 'dstores_native.sov', 'flatpatch_native.sov',
                  'inl2_native.sov', 'kgrow_native.sov', 'licm_native.sov',
                  'linesfast_native.sov', 'listfind_native.sov', 'lord_native.sov',
                  'stbuild_native.sov', 'emit_native.sov', 'deadblob_1000.sov',
                  'deadblob_2000.sov', 'deadblob_2439.sov', 'test_blob.sov',
                  'ln_v.sov', 'wtest2']:
        kit = re.sub(r'(?m)^include ' + re.escape(local) + r'\n', '', kit)

    # x86 kernel control-register helpers and the flat boot-ELF layout
    # belong to the x86 kernel kit. Retained AArch64 application drivers
    # keep their existing orchestration and reject that output mode.
    kit = kit.replace('    ca_put("read_cr4")\n', '')
    kit = kit.replace('    # Register the native context switch before lowering its callers.\n    if kern_mode is 1\n        emit_tswitch()\n', '')
    kit = kit.replace('    if need_priv is 1\n        emit_crash_handler()\n', '    if need_priv is 1\n        emit_crash_handler()\n    if kern_mode is 1\n        emit_tswitch()\n')
    kit = kit.replace('    # The boot stub copies kernel ELF bytes as a flat image. Keep loadable\n    # file offsets equal to virtual offsets, including small kernel images.\n    if kern_mode is 1\n        padto: 4096\n', '')

    # append kit-new tasks
    for name in kit_new:
        kit += '\n' + kit_tasks[name].rstrip() + '\n'

    kit = re.sub(r'(?m)^( +)rdi_imm\(0\)\n\1emit_sys_num\(60\)\n\1emit_sys_do\(\)', lambda m: m[1]+'xor_rax()\n'+m[1]+'emit_sys_exit()', kit)
    out = root / 'compilers' / target / 'compiler.sov'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('# unsafe-module\n# Generated complete arm64 driver by '
                   'tools/build_arm64_port.py.  Machine-emitter task names\n'
                   '# carry the a64fw_ twin firewall (TWIN_FIREWALL in this\n'
                   '# script) so the Linux bootstrap driver cannot plant x86\n'
                   '# machine twins over the arm64 emitters.\n' + apply_firewall(kit))
    return {'source_bytes': out.stat().st_size,
            'source_sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
            'kit_new_tasks': kit_new}

# ---------------------------------------------------------------- main

def kit_level_names(root):
    kit = (root / 'compilers/linux/compiler.sov').read_text()
    kit = inline_driver_includes(kit, root / 'compilers/linux')
    kitdefs = set(m.group(1) for m in re.finditer(r'(?m)^([a-z_0-9]+)(\s+[^\n]*)?:', kit))
    cxdefs = set()
    for i in range(1, 8):
        cxdefs |= set(m.group(1) for m in re.finditer(
            r'(?m)^([a-z_0-9]+)(\s+[^\n]*)?:', (root / f'compilers/shared/cx86_p{i}.sov').read_text()))
    core = parse_tasks(CORE) | parse_tasks(CARM2_STUBS)
    return {n for n in core if n in kitdefs} - cxdefs


def main():
    raise SystemExit("Retired frontend derivation; use tools/fast/port_arm64.py")
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=pathlib.Path, default=ROOT)
    parser.add_argument('--target', default='linux/arm64')
    args = parser.parse_args()
    root = args.root.resolve()
    receipt = {'schema': 1, 'target': args.target,
                'carm2': build_carm2(root, kit_level_names(root)),
                'driver': derive_kit(root, args.target, 0, 2, 3)}
    print(json.dumps(receipt, indent=2)[:1200])

if __name__ == '__main__':
    raise SystemExit(main())
