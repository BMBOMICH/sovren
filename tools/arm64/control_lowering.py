"""Replace exception-frame x86 residue in maintained AArch64 lowering."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[2]
HELPERS='''
# AArch64 exception frames: handler, predecessor, x28, SP and LR.
a64_try_enter:
    emit4(a64_add_imm(11, 31, 0))
    emit4(a64_sub_imm(31, 31, 48))
    emit4(a64_str_x(11, 31, 24))
    emit4(a64_str_x(28, 31, 16))
    emit4(a64_str_x(30, 31, 32))
    load_glob("err_top")
    emit4(a64_str_x(0, 31, 8))
    at: here()
    emit4(268435465)
    emit4(a64_reg_movz(10, 0, 0))
    emit4(a64_reg_movk(10, 0, 1))
    emit4(a64_add_reg(9, 9, 10))
    emit4(a64_str_x(9, 31, 0))
    emit4(a64_add_imm(0, 31, 0))
    store_glob("err_top")
    return at
a64_try_target at target:
    delta: target - at
    a64_put32(at + 4, a64_reg_movz(10, band(delta, 65535), 0))
    a64_put32(at + 8, a64_reg_movk(10, band(bshr(delta, 16), 65535), 1))
    return 0
a64_try_end:
    load_glob("err_top")
    emit4(a64_mov_reg(11, 0))
    emit4(a64_ldr_x(0, 11, 8))
    store_glob("err_top")
    emit4(a64_ldr_x(9, 11, 24))
    emit4(a64_add_imm(31, 9, 0))
    return 0
a64_raise:
    store_glob("err_val")
    load_glob("err_top")
    emit4(a64_mov_reg(11, 0))
    emit4(a64_cbz0(11))
    none: here() - 4
    emit4(a64_ldr_x(0, 11, 8))
    store_glob("err_top")
    emit4(a64_ldr_x(12, 11, 0))
    emit4(a64_ldr_x(28, 11, 16))
    emit4(a64_ldr_x(9, 11, 24))
    emit4(a64_ldr_x(30, 11, 32))
    emit4(a64_add_imm(31, 9, 0))
    emit4(3592356224)
    a64fw_patch(none)
    load_glob("err_val")
    a64fw_mov_rdi_rax()
    used_pi: 1
    calln("_sov_print_int")
    emit_write_lit("\\n")
    a64_num_x(0, 1)
    emit_sys_exit()
    return 0
'''
def rewrite(text):
    enter=re.compile(r'(?m)^( +)(?:a64fw_)?emit2\(84, 85\)\n.*?^\1store_glob\("err_top"\)\n',re.S|re.M)
    text,n=enter.subn(lambda m:m[1]+'ta: a64_try_enter()\n',text)
    assert n==1,('try-enter',n)
    end=re.compile(r'(?m)^( +)load_glob\("err_top"\)\n.*?^\1tb: (?:a64fw_)?jmp\(\)\n.*?^ +put\(peek_i64\(br, 16 \+ last \* 8\), here\(\) - \(peek_i64\(br, 16 \+ last \* 8\) \+ 4\)\)\n',re.S|re.M)
    # Limit the search to the except branch; its indentation was already
    # damaged in the original fragments and must not encompass try-enter.
    a=text.index('if wid is kid_except',text.index('if wid is kid_try'))
    before,tail=text[:a],text[a:]
    tail,n=end.subn(lambda m:m[1]+'a64_try_end()\n'+m[1]+'tb: a64fw_jmp()\n'+m[1]+'bs: _sov_list_set(bs, last, tb)\n'+m[1]+'a64_try_target(peek_i64(br, 16 + last * 8), here())\n',tail,count=1)
    assert n==1,('try-end',n)
    text=before+tail
    a=text.index('if wid is kid_raise',text.index('if wid is kid_try'))
    before,tail=text[:a],text[a:]
    raise_block=re.compile(r'(?m)^( +)store_glob\("err_val"\)\n.*?^\1emit_sys_exit\(\)\n',re.S|re.M)
    tail,n=raise_block.subn(lambda m:m[1]+'a64_raise()\n',tail,count=1)
    assert n==1,('raise',n)
    return before+tail+'\n'+HELPERS
if __name__=='__main__':
    for name in ['carm2.sov','carm2_darwin.sov']:
        path=ROOT/'compilers/shared'/name
        text=path.read_text()
        if 'a64_try_enter:' not in text:path.write_text(rewrite(text))
        if name=='carm2_darwin.sov':(ROOT/'library'/name).write_text(path.read_text())
        print('Repaired',name,flush=True)
