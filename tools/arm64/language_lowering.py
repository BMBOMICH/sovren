"""Complete shared AArch64 builtins and printing/termination semantics."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
BUILTINS = '''    # Complete portable raw-write, absolute-value and byte-swap builtins.
    if _sov_str_eq(name, "_sov_byte_at") is 1
        a64_num_x(9, 4096)
        emit4(a64_cmp_reg(1, 9))
        small: a64fw_jl()
        emit4(a64_add_x9_x1_x2())
        emit4(a64_ldrb_w(0, 9, 0))
        done: a64fw_jmp()
        a64fw_patch(small)
        a64fw_xor_rax()
        a64fw_patch(done)
        return 0
    if _sov_str_eq(name, "poke_raw64") is 1
        emit4(a64_add_x9_x1_x2())
        emit4(a64_str_x(3, 9, 0))
        emit4(a64_mov_reg(0, 1))
        return 0
    if _sov_str_eq(name, "poke_raw32") is 1
        emit4(a64_add_x9_x1_x2())
        emit4(a64_str_w(3, 9, 0))
        emit4(a64_mov_reg(0, 1))
        return 0
    if _sov_str_eq(name, "poke_raw16") is 1
        emit4(a64_add_x9_x1_x2())
        emit4(a64_strh_w(3, 9, 0))
        emit4(a64_mov_reg(0, 1))
        return 0
    if _sov_str_eq(name, "iabs") is 1
        emit4(a64_mov_reg(0, 1))
        emit4(a64_cmp_imm(0, 0))
        positive: a64fw_jge()
        emit4(a64_sub_reg(0, 31, 0))
        a64fw_patch(positive)
        return 0
    if _sov_str_eq(name, "bswap64") is 1
        emit4(3670019104)
        return 0
'''
PRINT = '''
# Text markings preserve the word's value: small and negative words print
# numerically, while AArch64 strings occupy the mapped address range.
a64_emit_print_value:
    a64_num_x(9, 4096)
    emit4(a64_cmp_reg(1, 9))
    numeric: a64fw_jl()
    calln("_sov_print")
    done: a64fw_jmp()
    a64fw_patch(numeric)
    used_pi: 1
    calln("_sov_print_int")
    emit_write_lit("\\n")
    a64fw_patch(done)
    a64fw_xor_rax()
    return 0
'''

def fix_shared(text):
    if 'a64_emit_print_value:' not in text:
        text = text.replace('calln("_sov_print")', 'a64_emit_print_value()') + PRINT
    else:
        text = text.split('\n# Text markings preserve the word', 1)[0] + PRINT
    text = re.sub(r'(?m)^( +)rdi_imm\(0\)\n\1emit_sys_num\(60\)\n\1emit_sys_do\(\)',
                  lambda m: m[1]+'a64fw_xor_rax()\n'+m[1]+'emit_sys_exit()', text)
    return text

