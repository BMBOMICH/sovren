format ELF64 executable 3
entry _start
ARENA   = 256 shl 20
CODE_AT = 16 shl 20
HASHSIZE = 1 shl 16
HASHMASK = HASHSIZE - 1
DATA_AT = 32 shl 20
SYMS_AT = 48 shl 20
FWD_AT = 50 shl 20
POOL_AT = 128 shl 20
IC_AT = 80 shl 20
CHG_AT = 96 shl 20
BLK_AT = 112 shl 20
CT_AT = 4 shl 20
CT_N = 1024
MAC_REC = 256
MAC_AT = CT_AT + (CT_N * 32)
MAC_REC_SHIFT = 8
MAC_MAX = 32
MACB_AT = MAC_AT + (MAC_MAX * MAC_REC)
MAC_LV_SHIFT = 12
MAC_LV_MAX = 8
SUB_AT = 8
NAME_AT = 576
SCR_AT = 1536
SCR_LEN = 960
FWD_MAX = (IC_AT - FWD_AT) / 64
ACT_AT = IC_AT
FCACHE_AT = 88 shl 20
SC_MIN   = 1 shl 16
SC_GATE  = 96 shl 10
SCW_GATE = 1 shl 19
SCW_STACK = 65536
SC_SIDE  = 1024
SC_HIST  = 1024
SC_MAXS  = 1 shl 20
SC_SIDEB = IC_AT
SC_HISTB = IC_AT + (SC_SIDE shl 4)
TEXT_ORG = 0x401000
DATA_ORG = 0x400000
PAGE     = 0x1000
O_KIND  = 0
O_REG   = 8
O_W     = 16
O_IMM   = 24
O_SYM   = 32
O_SYML  = 40
O_MBASE = 48
O_HB    = 56
O_MIDX  = 64
O_MSCL  = 72
O_MDSP  = 80
O_RIP   = 88
O_A32   = 96
O_NEG   = 104
SYS_read   = 0
SYS_write  = 1
SYS_open   = 2
SYS_close  = 3
SYS_lseek  = 8
SYS_mmap   = 9
SYS_madvise = 28
MAP_PRIVATE = 2
MAP_FIXED   = 0x10
MAP_ANON    = 0x20
PROT_READ   = 1
PROT_RW     = 3
SYS_exit   = 60
SYS_munmap = 11
SYS_clone  = 56
SYS_sched_getaffinity = 204
SYS_wait4  = 61
SEEK_SET = 0
SEEK_END = 2
SIGCHLD  = 17
MAP_SHARED  = 1
macro mput {
        mov     [rbx], dil
        inc     rbx
}
macro m_pad4 {
        xor     edi, edi
        call    sa_putd4
}
macro mword {
        local fast, fast_end, slow_start, slow_loop, done
        mov rdx, r13
        cmp byte [has_avx2], 0
        je slow_start
fast:
        cmp r13, r12
        jae done
        vmovdqu xmm0, [r13]
        vpand xmm1, xmm0, xmm12
        vpsrlw xmm0, xmm0, 4
        vpand xmm0, xmm0, xmm12
        vpshufb xmm1, xmm15, xmm1
        vpshufb xmm0, xmm14, xmm0
        vpand xmm1, xmm1, xmm0
        vpcmpgtb xmm1, xmm1, xmm13
        vpmovmskb eax, xmm1
        xor eax, 0xffff
        jnz fast_end
        add r13, 16
        cmp r13, r12
        jb fast
        mov r13, r12
        jmp done
fast_end:
        bsf eax, eax
        add r13, rax
        cmp r13, r12
        jbe done
        mov r13, r12
        jmp done
slow_start:
        lea rsi, [sa_cls]
slow_loop:
        cmp r13, r12
        jae done
        movzx eax, byte [r13]
        test byte [rsi + rax], 1
        jz done
        inc r13
        jmp slow_loop
done:
        mov rax, r13
        sub rax, rdx
        mov r8, [rdx]
        and r8, [mask_tbl + rax*8]
}
macro mskip {
        local   next, take, done
        cmp     r13, r12
        jae     done
next:
        movzx   eax, byte [r13]
        cmp     al, ' '
        je      take
        cmp     al, 9
        jne     done
take:
        inc     r13
        cmp     r13, r12
        jb      next
done:
}
macro m_form reg, rm {
        push    rdi
        call    sa_size_pfx
        mov     rdi, reg
        lea     rsi, [rm]
        call    sa_rex
        pop     rdi
        m_op_modrm reg, rm
}
macro m_op_modrm reg, rm {
        mput
        mov     rdi, reg
        lea     rsi, [rm]
        jmp     sa_modrm
}
macro m_form_more reg, rm {
        push    rdi
        call    sa_size_pfx
        mov     rdi, reg
        lea     rsi, [rm]
        call    sa_rex
        pop     rdi
        mput
        mov     rdi, reg
        lea     rsi, [rm]
        call    sa_modrm
}
macro m_head_acc {
        push    rdi
        call    sa_size_pfx
        mov     rdi, -1
        xor     rsi, rsi
        call    sa_rex
        pop     rdi
        mput
}
macro m_form_ib {
        m_form_more  [tb_slash], op1
        mov     rdi, [op2 + O_IMM]
        mput
}
segment readable executable
_start:
        mov     eax, SYS_mmap
        xor     edi, edi
        mov     esi, ARENA
        mov     edx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        syscall
        cmp     rax, 0
        jl      quit1
        mov     [arena], rax
        lea     rbx, [rax + CODE_AT]
        mov     [code_base], rbx
        mov     qword [code_len], 0
        mov     [out_base], rbx
        mov     [out_ptr], rbx
        lea     rax, [code_len]
        mov     [out_lenp], rax
        mov     rax, [arena]
        lea     rbx, [rax + DATA_AT]
        mov     [data_base], rbx
        mov     qword [data_len], 0
        mov     rax, [arena]
        lea     rbx, [rax + SYMS_AT]
        mov     [sym_base], rbx
        mov     qword [sym_use], 0
        mov     qword [sym_slots], HASHSIZE
        mov     qword [sym_size], HASHSIZE * 16
        mov     qword [sym_mask], HASHMASK
        mov     qword [sym_shift], 64 - 16
        mov     rax, [arena]
        lea     rbx, [rax + FWD_AT]
        mov     [fwd_base], rbx
        mov     qword [fwd_n], 0
        mov     rax, [arena]
        lea     rbx, [rax + CHG_AT]
        mov     [chg_base], rbx
        mov     qword [chg_n], 0
        lea     rbx, [rax + BLK_AT]
        mov     [blk_base], rbx
        lea     rbx, [rax + ACT_AT]
        mov     [active_base], rbx
        lea     rbx, [rax + FCACHE_AT]
        mov     [fwd_cache_base], rbx
        lea     rbx, [rax + CT_AT]
        mov     [ct_base], rbx
        add     rbx, CT_N * 32
        mov     [ct_end], rbx
        lea     rbx, [rax + MAC_AT]
        mov     [mac_base], rbx
        lea     rbx, [rax + MACB_AT]
        mov     [mac_arena], rbx
        lea     rbx, [rax + POOL_AT]
        mov     [pool_base], rbx
        add     rbx, ARENA - POOL_AT
        mov     [pool_end], rbx
        mov     eax, 1
        cpuid
        test    ecx, 1 shl 27
        jz      cpu_done
        xor     ecx, ecx
        xgetbv
        and     eax, 6
        cmp     eax, 6
        jne     cpu_done
        mov     eax, 7
        xor     ecx, ecx
        cpuid
        test    ebx, 1 shl 5
        jz      cpu_done
        mov     byte [has_avx2], 1
        vmovdqu xmm12, [w_nib_mask]
        vpxor   xmm13, xmm13, xmm13
        vmovdqu xmm14, [w_hi_tbl]
        vmovdqu xmm15, [w_lo_tbl]
cpu_done:
        mov     rdi, [rsp + 16]
        test    rdi, rdi
        jz      quit1
        xor     esi, esi
        xor     edx, edx
        mov     eax, SYS_open
        syscall
        cmp     rax, 0
        jl      quit1
        mov     [src_fd], rax
        mov     eax, SYS_lseek
        mov     rdi, [src_fd]
        mov     esi, SEEK_SET
        mov     edx, SEEK_END
        syscall
        cmp     rax, 0
        jl      quit1
        mov     [src_len], rax
        xor     edi, edi
        mov     rsi, [src_len]
        add     rsi, PAGE * 2
        mov     edx, PROT_RW
        mov     r10d, MAP_PRIVATE or MAP_ANON
        mov     r8, -1
        xor     r9d, r9d
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      src_read
        mov     r13, rax
        lea     rdi, [r13 + PAGE]
        mov     rsi, [src_len]
        mov     edx, PROT_READ
        mov     r10d, MAP_PRIVATE or MAP_FIXED
        mov     r8, [src_fd]
        xor     r9d, r9d
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      src_read
        add     r13, PAGE
        mov     [src_base], r13
        jmp     src_done
src_read:
        mov     eax, SYS_lseek
        mov     rdi, [src_fd]
        mov     esi, SEEK_SET
        xor     edx, edx
        syscall
        cmp     rax, 0
        jl      quit1
        mov     rdx, [src_len]
        cmp     rdx, CODE_AT
        jbe     sr_size
        mov     rdx, CODE_AT
sr_size:
        mov     eax, SYS_read
        mov     rdi, [src_fd]
        mov     rsi, [arena]
        add     rsi, PAGE
        syscall
        cmp     rax, 0
        jle     quit1
        cmp     rax, [src_len]
        jl      sr_big
        mov     rax, [arena]
        add     rax, PAGE
        mov     [src_base], rax
        jmp     src_done
sr_big:
        lea     rsi, [err_src]
        mov     edx, err_src_len
        jmp     sa_err_line
src_done:
        mov     eax, SYS_close
        mov     rdi, [src_fd]
        syscall
hp_done:
        mov     qword [sym_use], 0
        mov     rcx, 8192
        mov     rax, [src_len]
sym_scale:
        cmp     rax, 512 shl 10
        jbe     sym_scaled
        cmp     rcx, HASHSIZE
        jae     sym_scaled
        shr     rax, 1
        add     rcx, rcx
        jmp     sym_scale
sym_scaled:
        mov     [sym_slots], rcx
        mov     [sym_init_slots], rcx
        mov     rdx, rcx
        shl     rdx, 4
        mov     [sym_size], rdx
        mov     [sym_init_size], rdx
        mov     rax, [arena]
        lea     rdi, [rax + SYMS_AT]
        mov     [sym_base], rdi
        mov     [sym_init_base], rdi
        lea     rax, [rcx - 1]
        mov     [sym_mask], rax
        mov     [sym_init_mask], rax
        bsr     rdx, rcx
        mov     rax, 64
        sub     rax, rdx
        mov     [sym_shift], rax
        mov     [sym_init_shift], rax
        call    rs_build
        jmp     sym_ready
cc_scan:
        mov     byte [cc_ran], 1
        mov     qword [sym_shift2], 3
        mov     rsi, [src_base]
        mov     rcx, [src_len]
        shr     rcx, 3
        jz      cc_tail
        xor     eax, eax
        mov     r8, 0x3a3a3a3a3a3a3a3a
        mov     r9, 0x0101010101010101
        mov     r10, 0x8080808080808080
cc_w:
        mov     rdx, [rsi]
        xor     rdx, r8
        mov     r11, rdx
        sub     rdx, r9
        not     r11
        and     rdx, r11
        and     rdx, r10
        shr     rdx, 7
        imul    rdx, r9
        shr     rdx, 56
        add     rax, rdx
        add     rsi, 8
        dec     rcx
        jnz     cc_w
cc_tail:
        mov     rcx, [src_len]
        and     rcx, 7
        jz      cc_done
cc_b:
        cmp     byte [rsi], ':'
        jne     cc_bn
        inc     rax
cc_bn:
        inc     rsi
        dec     rcx
        jnz     cc_b
cc_done:
        mov     [sc_colons], rax
        mov     rdx, rax
        shr     rdx, 3
        add     rax, rdx
        inc     rax
        cmp     rax, [sym_slots]
        jae     cc_up
        mov     rax, [sym_slots]
        jmp     cc_slots
cc_up:
        dec     rax
        bsr     rcx, rax
        inc     rcx
        mov     eax, 1
        shl     rax, cl
cc_slots:
        shl     rax, 4
        cmp     rax, [sym_size]
        jbe     cc_none
        ret
cc_none:
        xor     eax, eax
        ret
sym_ready:
        nop
        nop
        nop
        nop
        nop
sr_go:
        mov     rbx, [code_base]
        call    sa_run
        call    sa_relax
        call    size_up
        call    do_patch
        mov     rdi, [rsp + 24]
        test    rdi, rdi
        jnz     have_name
        lea     rdi, [out_name]
have_name:
        call    write_out
        xor     edi, edi
        jmp     quit
quit1:
        mov     edi, 1
quit:
        mov     eax, SYS_exit
        syscall
sa_full:
        lea     rsi, [err_full]
        mov     edx, err_full_len
        jmp     sa_err_line
so_bad_addr:
        lea     rsi, [err_addr]
        mov     edx, err_addr_len
        jmp     sa_err_line
sa_range:
        lea     rsi, [err_range]
        mov     edx, err_range_len
        jmp     sa_err_line
sa_err_put:
        mov     eax, SYS_write
        mov     edi, 2
        syscall
        ret
sa_err_line:
        call    sa_err_put
        lea     rsi, [err_nl]
        mov     edx, 1
        jmp     sa_err_tail
sa_err_two:
        push    r8
        push    rcx
        call    sa_err_put
        pop     rdx
        pop     rsi
        call    sa_err_put
        lea     rsi, [err_nl]
        mov     edx, 1
        jmp     sa_err_tail
sa_err_whole:
        mov     r8, [line_beg]
        mov     rcx, [line_len]
        jmp     sa_err_two
sa_err_rng:
        cmp     rcx, r8
        jae     er_rng_ok
        mov     rcx, r8
er_rng_ok:
        sub     rcx, r8
        ret
sa_err_name:
        mov     r8, [rbx]
        mov     rcx, [rbx + 8]
        mov     rax, [rbx + 56]
        mov     [err_rec], rax
        mov     byte [err_here], 1
        jmp     sa_err_two
sa_err_no:
        mov     rsi, [src_base]
        mov     rcx, 1
        test    rax, rax
        jz      en_digits
en_l:
        cmp     byte [rsi], 10
        jne     en_next
        inc     rcx
en_next:
        inc     rsi
        dec     rax
        jnz     en_l
en_digits:
        lea     rdi, [err_num + 24]
        mov     rax, rcx
        mov     r8d, 10
en_div:
        xor     edx, edx
        div     r8
        add     dl, '0'
        dec     rdi
        mov     [rdi], dl
        test    rax, rax
        jnz     en_div
        lea     rdx, [err_num + 24]
        sub     rdx, rdi
        mov     rsi, rdi
        jmp     sa_err_put
sa_err_tail:
        mov     r9, r13
        cmp     byte [err_here], 0
        je      et_where
        mov     r9, [err_rec]
et_where:
        cmp     byte [src_live], 0
        je      et_write
        sub     r9, [src_base]
        js      et_write
        lea     rsi, [err_at]
        mov     edx, err_at_len
        call    sa_err_put
        mov     rax, r9
        call    sa_err_no
        lea     rsi, [err_close]
        mov     edx, err_close_len
et_write:
        mov     eax, SYS_write
        mov     edi, 2
        syscall
        mov     edi, 1
        jmp     quit
sa_run:
        mov     r14, [src_base]
        mov     r15, r14
        add     r15, [src_len]
        mov     byte [src_live], 1
        cmp     byte [has_avx2], 0
        jne     run_avx
        align 16                            ; a hot loop: on a line of its own
line_top:
        cmp     r14, r15
        jae     run_done
        mov     r13, r14
scan:
        cmp     r14, r15
        jae     line_ready
        cmp     byte [r14], 10
        je      line_ready
        inc     r14
        jmp     scan
line_ready:
        mov     r12, r14
        lea     r14, [r14 + 1]
        cmp     r13, r12
        jae     line_top
        cmp     byte [r12 - 1], 13
        jne     cr_ok
        dec     r12
cr_ok:
        mov     al, [r13]
        cmp     al, ';'
        je      line_top
        call    sa_line
        jmp     line_top
run_done:
        call    sa_flush
        call    sc_run_done
        ret
run_avx:
        vpbroadcastb ymm3, byte [nl_ch]
        vpbroadcastb ymm4, byte [sp_ch]
        vpbroadcastb ymm5, byte [tab_ch]
        xor     eax, eax
        mov     rcx, r15
        sub     rcx, 64
        cmovae  rax, rcx
        mov     [nl_lim], rax
        align 16                            ; a hot loop: on a line of its own
line_a_top:
        cmp     r14, r15
        jae     run_done
        mov     r13, r14
        cmp     r14, [nl_lim]
        ja      scan_a_tail
        align 16                            ; a hot loop: on a line of its own
scan_a:
        vmovdqu ymm0, [r14]
        vmovdqu ymm1, [r14 + 32]
        vpcmpeqb ymm0, ymm0, ymm3
        vpcmpeqb ymm1, ymm1, ymm3
        vpmovmskb eax, ymm0
        vpmovmskb ecx, ymm1
        shl     rcx, 32
        or      rax, rcx
        jnz     hit_a
        add     r14, 64
        cmp     r14, [nl_lim]
        jbe     scan_a
scan_a_tail:
        cmp     r14, r15
        jae     line_a_ready
        cmp     byte [r14], 10
        je      line_a_ready
        inc     r14
        jmp     scan_a_tail
hit_a:
        bsf     rax, rax
        add     r14, rax
line_a_ready:
        mov     r12, r14
        lea     r14, [r14 + 1]
        cmp     r13, r12
        jae     line_a_top
        cmp     byte [r12 - 1], 13
        jne     cr_a_ok
        dec     r12
cr_a_ok:
        mov     al, [r13]
        cmp     al, ';'
        je      line_a_top
        call    db_or_line
        jmp     line_a_top
sa_trim:
        lea     rsi, [sa_cls]
        cmp     byte [has_avx2], 0
        je      trim_l
        mov     rax, r12
        sub     rax, r13
        cmp     rax, 16
        jb      trim_l
        vmovdqu ymm2, [r13]
        vpcmpeqb ymm6, ymm2, ymm4
        vpcmpeqb ymm2, ymm2, ymm5
        vpor    ymm2, ymm2, ymm6
        vpmovmskb eax, ymm2
        not     eax
        test    eax, eax
        jnz     trim_l_avx
        add     r13, 16
trim_l:
        cmp     r13, r12
        jae     trim_end
        movzx   eax, byte [r13]
        test    byte [rsi + rax], 4
        jz      trim_r
        inc     r13
        jmp     trim_l
trim_l_avx:
        bsf     eax, eax
        add     r13, rax
trim_r:
        cmp     r13, r12
        jae     trim_end
        movzx   eax, byte [r12 - 1]
        test    byte [rsi + rax], 4
        jz      trim_end
        dec     r12
        jmp     trim_r
trim_end:
        ret
        align 16                            ; a hot loop: on a line of its own
sa_line:
        mov     r8, r12
        sub     r8, r13
sl_slow:
        mov     [line_beg], r13
        mov     [line_len], r8
        call    sa_trim
sl_trimmed:
        mov     al, [r13]
        cmp     al, ';'
        je      line_end
        mword
        cmp     byte [r13], ':'
        je      sa_define
        mov     [mn_len], rax
        mov     rsi, r13
        sub     rsi, rax
        mov     [mn_ptr], rsi
        mov     [mn_key], r8
        test    rax, rax
        jz      st_go
        mov     byte [line_ok], 1
        mov     rdx, [fwd_n]
        mov     [line_fwd], rdx
        mov     [line_ptr], rbx
        call    sa_stmt_hot
        jmp     st_check
sa_define:
        mov     byte [line_ok], 0
        mov     rdi, r13
        sub     rdi, rax
        mov     rdx, rax
        call    sa_sym_define
        inc     r13
        cmp     r13, r12
        jae     line_end
        call    sa_trim
        jmp     sa_line
        nop
        nop
        nop
        nop
        nop
        nop
        nop
st_go:
        mov     byte [line_ok], 1
        mov     rax, [fwd_n]
        mov     [line_fwd], rax
        mov     [line_ptr], rbx
        mov     rax, [mn_len]
        call    sa_stmt_word
st_check:
        cmp     byte [line_ok], 0
        je      line_end
        cmp     rbx, [line_ptr]
        je      st_err_line
        mov     rax, [line_arg]
        cmp     rax, r12
        jae     st_check_done
        cmp     byte [rax], ';'
        je      st_check_done
        jmp     st_err_trail
st_check_done:
        cmp     byte [line_ok], 0
        je      line_end
        mov     rax, [fwd_n]
        cmp     rax, [line_fwd]
        je      line_end
        call    sa_tails
        jmp     line_end
line_end:
        ret
sa_stmt:
        mword
        mov     [mn_key], r8
        jmp     stmt_read
sa_stmt_word:
stmt_read:
        test    rax, rax
        jnz     stmt_have
        cmp     r13, r12
        jae     stmt_blank
        jmp     st_err_line
stmt_blank:
        mov     byte [line_ok], 0
        jmp     stmt_end
stmt_have:
        mov     [mn_len], rax
        mov     rsi, r13
        sub     rsi, rax
        mov     [mn_ptr], rsi
sa_stmt_hot:
stmt_have_go:
        mov     r8, rax
        cmp     r8, 3
        jne     stmt_try_lock
        mov     ecx, [rsi]
        and     ecx, 0xffffff
        cmp     ecx, 'rep'
        jne     stmt_not_rep
        mov     edi, 0xf3
        mput
        jmp     stmt_prefix
stmt_try_lock:
        cmp     r8, 4
        jne     stmt_not_rep
        mov     ecx, [rsi]
        cmp     ecx, 'lock'
        jne     stmt_not_rep
        mov     edi, 0xf0
        mput
        jmp     stmt_prefix
stmt_prefix:
        call    sa_skip
        call    sa_word
        test    rax, rax
        jz      stmt_end
        mov     [mn_len], rax
        mov     rsi, r13
        sub     rsi, rax
        mov     [mn_ptr], rsi
        mov     [mn_key], r8
stmt_not_rep:
        mskip
        cmp     r8, 2
        je      stmt_dir
        cmp     r8, 5
        je      stmt_dir
        cmp     r8, 7
        jne     stmt_insn
stmt_dir:
        call    sa_directive
        jnc     stmt_insn
        mov     byte [line_ok], 0
        jmp     stmt_end
stmt_insn:
        call    sa_insn
stmt_end:
        ret
st_err_args:
        lea     rsi, [err_args]
        mov     edx, err_args_len
        jmp     sa_err_line
st_err_line:
        mov     r8, r13
        mov     rcx, r12
        call    sa_err_rng
        lea     rsi, [err_line]
        mov     edx, err_line_len
        jmp     sa_err_two
st_err_trail:
        mov     r8, [line_arg]
        mov     rcx, r12
        call    sa_err_rng
        lea     rsi, [err_trail]
        mov     edx, err_trail_len
        jmp     sa_err_two
sa_word:
        mov     rdx, r13
        cmp     byte [has_avx2], 0
        je      w_slow_start
        align 16                            ; a hot loop: on a line of its own
w_fast:
        cmp     r13, r12
        jae     w_done
        vmovdqu xmm0, [r13]
        vpand   xmm1, xmm0, xmm12
        vpsrlw  xmm0, xmm0, 4
        vpand   xmm0, xmm0, xmm12
        vpshufb xmm1, xmm15, xmm1
        vpshufb xmm0, xmm14, xmm0
        vpand   xmm1, xmm1, xmm0
        vpcmpgtb xmm1, xmm1, xmm13
        vpmovmskb eax, xmm1
        xor     eax, 0xffff
        jnz     w_fast_end
        add     r13, 16
        cmp     r13, r12
        jb      w_fast
        mov     r13, r12
        jmp     w_done
w_fast_end:
        bsf     eax, eax
        add     r13, rax
        cmp     r13, r12
        jbe     w_done
        mov     r13, r12
        jmp     w_done
w_slow_start:
        lea     rsi, [sa_cls]
w_loop:
        cmp     r13, r12
        jae     w_done
        movzx   eax, byte [r13]
        test    byte [rsi + rax], 1
        jz      w_done
        inc     r13
        jmp     w_loop
w_done:
        mov     rax, r13
        sub     rax, rdx
        mov     r8, [rdx]
        and     r8, [mask_tbl + rax*8]
        ret
sa_skip:
        lea     rsi, [sa_cls]
sk_loop:
        cmp     r13, r12
        jae     sk_end
        movzx   eax, byte [r13]
        test    byte [rsi + rax], 4
        jz      sk_end
        inc     r13
        jmp     sk_loop
sk_end:
        ret
        align 16                            ; a hot loop: on a line of its own
sa_put:
        mov     [rbx], dil
        inc     rbx
        ret
        align 16                            ; a hot loop: on a line of its own
sa_putw:
        mov     [rbx], di
        add     rbx, 2
        ret
        align 16                            ; a hot loop: on a line of its own
sa_putd4:
        mov     [rbx], edi
        add     rbx, 4
        ret
sa_putq:
        mov     [rbx], rdi
        add     rbx, 8
        ret
sa_ck_val:
        test    r8, r8
        jz      ck_val_pos
        mov     rdx, 1
        shl     rdx, cl
        neg     rdx
        cmp     rdi, rdx
        jge     ck_val_ok
        jmp     sa_range
ck_val_pos:
        mov     rdx, 1
        shl     rdx, cl
        dec     rdx
        cmp     rdi, rdx
        jbe     ck_val_ok
        jmp     sa_range
ck_val_ok:
        ret
sa_ck_sext:
        movsxd  rax, edi
        cmp     rax, rdi
        jne     sa_range
        ret
sa_putimm:
        mov     rdx, rdi
        shr     rdx, 8
        jz      pi_go
        mov     r8, [op2 + O_NEG]
        mov     rax, [o_w]
        cmp     rax, 8
        je      pi_c8
        cmp     rax, 16
        je      pi_c16
        cmp     rax, 32
        je      pi_c32
        call    sa_ck_sext
        jmp     pi_go
pi_c8:
        mov     ecx, 8
        jmp     pi_ck
pi_c16:
        mov     ecx, 16
        jmp     pi_ck
pi_c32:
        mov     ecx, 32
pi_ck:
        call    sa_ck_val
pi_go:
        mov     rax, [o_w]
        cmp     rax, 8
        je      sa_put
        cmp     rax, 16
        je      sa_putw
        jmp     sa_putd4
sa_flush:
        mov     [out_ptr], rbx
        mov     rax, rbx
        sub     rax, [out_base]
        mov     rcx, [out_lenp]
        mov     [rcx], rax
        ret
sa_tally:
        mov     rbx, [out_ptr]
        jmp     sa_flush
sa_here:
        mov     rax, rbx
        sub     rax, [out_base]
        ret
sa_tails:
        mov     rax, [fwd_n]
        mov     r8, [line_fwd]
        cmp     rax, r8
        jbe     tl_done
        mov     rcx, rbx
        sub     rcx, [out_base]
        shl     r8, 6
        add     r8, [fwd_base]
        align 16                            ; a hot loop: on a line of its own
tl_l:
        cmp     qword [r8 + 32], 1
        je      tl_dist
        cmp     qword [r8 + 32], 7
        je      tl_dist
        cmp     qword [r8 + 32], 12
        jne     tl_next
tl_dist:
        mov     rdx, rcx
        sub     rdx, [r8 + 16]
        sub     rdx, 4
        mov     [r8 + 48], rdx
tl_next:
        add     r8, 64
        dec     rax
        cmp     rax, [line_fwd]
        ja      tl_l
tl_done:
        ret
sa_name_look:
        mov     r10, [rsi + O_SYM]
        test    r10, r10
        jz      nl_no
        mov     r11, [rsi + O_SYML]
nl_probe:
        push    rsi
        push    r8
        push    r10
        push    r11
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        call    sa_sym_find
        mov     r9, rax
        mov     r10, rdx
        pop     r11
        pop     r10
        pop     r8
        pop     rsi
        cmp     r9, -1
        je      nl_no
        test    r10, r10
        jnz     nl_no
        add     r9, [rsi + O_MDSP]
        stc
        ret
nl_no:
        clc
        ret
sa_try_short:
        push    r9
        push    r10
        push    r11
        push    rdi
        push    rsi
        call    sa_here
        add     rax, 2
        mov     r10, r9
        sub     r10, rax
        mov     r8d, 5
        cmp     r10, 381
        jg      ts_far
        cmp     r10, -381
        jl      ts_far
        cmp     r10, 128
        jge     ts_no
        cmp     r10, -128
        jl      ts_no
        pop     rsi
        pop     rdi
        mput
        mov     [rbx], r10b
        inc     rbx
        mov     rcx, rax
        sub     rcx, 1
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        mov     r8, 9
        call    sa_fix
        pop     r11
        pop     r10
        pop     r9
        stc
        ret
ts_far:
        mov     r8d, 12
ts_no:
        pop     rsi
        pop     rdi
        pop     r11
        pop     r10
        pop     r9
        clc
        ret
sa_known:
        mov     [rbx], r9d
        add     rbx, 4
        movzx   r8d, dil
        call    sa_here
        sub     rax, 4
        mov     rcx, rax
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        jmp     sa_fix
sa_reserved:
        mov     r9, rdx
        cmp     r9, 2
        jb      rs_no
        cmp     r9, 8
        ja      rs_no
        mov     rax, [rdi]
        mov     rcx, 0x2020202020202020
        or      rax, rcx
        mov     rcx, [mask_tbl + r9*8]
        and     rax, rcx
        mov     r8, rax
        mov     rcx, 3925094386898075157
        imul    rax, rcx
        shr     rax, 56
        mov     r9, rax
        mov     rcx, rax
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 2
        lea     rcx, [sa_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      rs_words
rs_mn:
        movzx   eax, word [rcx]
        lea     rsi, [tbl + rax]
        cmp     r8, [rsi]
        je      rs_yes
        add     rcx, 2
        dec     edx
        jnz     rs_mn
rs_words:
        mov     rcx, r9
        shl     rcx, 3
        lea     rcx, [res_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      rs_no
rs_w_l:
        movzx   eax, byte [rcx]
        cmp     r8, [res_tbl + rax*8]
        je      rs_yes
        inc     rcx
        dec     edx
        jnz     rs_w_l
rs_no:
        clc
        ret
rs_yes:
        stc
        ret
res_tbl:
        dq 0x0000000000006264, 0x0000000000007764, 0x0000000000006464, 0x0000000000007164
        dq 0x00000073656d6974, 0x0000006c6562616c, 0x0000006e67696c61, 0x006e6f6974636573
        dq 0x00746e656d676573, 0x006564756c636e69, 0x000000000067726f, 0x0000000000757165
        dq 0x0000000000646e65, 0x0000000062736572, 0x0000000077736572, 0x0000000064736572
        dq 0x0000000071736572, 0x0000746165706572, 0x0000006f7263616d, 0x0000006375727473
        dq 0x006c617574726976, 0x0000000000646c66, 0x0000000000747366, 0x0000000070747366
        dq 0x0000000064646166, 0x0000000062757366, 0x000000006c756d66, 0x0000000076696466
        dq 0x0000000031646c66, 0x000000007a646c66, 0x00000000646c6966, 0x0000007074736966
        dq 0x0000007763747366, 0x0000777374736e66, 0x00000074696e6966, 0x0000007469617766
        dq 0x0000000074696177, 0x000000006d6f6366, 0x000000696d6f6366, 0x000070696d6f6366
        dq 0x0000000074737466, 0x0000000068637866, 0x0000000073626166, 0x0000000073686366
        dq 0x0000007472717366, 0x000000006e697366, 0x00000000736f6366, 0x0000006e61747066
        dq 0x00006e6174617066, 0x00000078326c7966, 0x00766e6574736e66, 0x0000007763646c66
        dq 0x0000006565726666, 0x00000064726f7771, 0x0000000064766f6d, 0x0000000071766f6d
        dq 0x0000006264646170, 0x0000007764646170, 0x0000006464646170, 0x0000006262757370
        dq 0x000000716c6c7370, 0x000000716c727370, 0x00000000646e6170, 0x0000000000726f70
        dq 0x00000000726f7870, 0x0000776c6c756d70, 0x627773736b636170, 0x627773756b636170
        dq 0x0000737061766f6d, 0x0000737075766f6d, 0x0000007373766f6d, 0x0000006473766f6d
        dq 0x0000617164766f6d, 0x0000757164766f6d, 0x0000007370646461, 0x0000007373646461
        dq 0x00000073706c756d, 0x00000073736c756d, 0x0000007370627573, 0x0000007370766964
        dq 0x0000737074727173, 0x000000737078616d, 0x00000073706e696d, 0x0000007370706d63
        dq 0x0073707165706d63, 0x0000007370646e61, 0x000000007370726f, 0x0000007370726f78
        dq 0x000073706e646e61, 0x7373326973747663, 0x6473326973747663, 0x6973327373747663
        dq 0x007373696d6f6375, 0x006473696d6f6375, 0x00007373696d6f63, 0x00006473696d6f63
        dq 0x0000737066756873, 0x73706c6b63706e75, 0x0000646675687370, 0x0000626675687370
        dq 0x626b736d766f6d70, 0x007370746e766f6d, 0x007164746e766f6d, 0x00727363786d646c
        dq 0x00727363786d7473, 0x00737061766f6d76, 0x00737075766f6d76, 0x0000737064646176
        dq 0x0000737364646176, 0x000073706c756d76, 0x0000737062757376, 0x0000737076696476
        dq 0x00007370726f7876, 0x6c6c616f72657a76, 0x6473696d6f637576, 0x627165706d637076
        dq 0x0062667568737076, 0x00757164766f6d76, 0x000000646e617076, 0x00000000726f7076
        dq 0x000000726f787076, 0x0000000000006e69, 0x000000000074756f, 0x00000000706f6f6c
        dq 0x00000065706f6f6c, 0x0000656e706f6f6c, 0x0000007a7863726a, 0x0000007a7863656a
        dq 0x0000007265746e65, 0x0000007061777362, 0x0000000074616c78, 0x0000006274616c78
        dq 0x6863746566657270, 0x0000000000616161, 0x0000000000646161, 0x00000000006d6161
        dq 0x0000000000736161, 0x0000000000616164, 0x0000000000736164, 0x000000006c707261
        dq 0x000000646e756f62, 0x000000000072616c, 0x00000000006c736c, 0x000000007464676c
        dq 0x000000007464696c, 0x0000000074646773, 0x0000000074646973, 0x0000000074646c73
        dq 0x0000000000727473, 0x000000000072746c, 0x0000000072726576, 0x0000000077726576
        dq 0x0000000064766e69, 0x000064766e696277, 0x000000636d706472, 0x0000006562766f6d
        dq 0x0000003233637263, 0x0000000078636461, 0x00000000786f6461, 0x000000006e646e61
        dq 0x0000007274786562, 0x0000000069736c62, 0x00006b736d736c62, 0x0000000072736c62
        dq 0x0000000069687a62, 0x00000000786c756d, 0x0000000070656470, 0x0000000074786570
        dq 0x0000000078726f72, 0x0000000078726173, 0x00000000786c6873, 0x0000000078726873
        dq 0x0000746572737973, 0x0000736770617773, 0x0000000073746c63, 0x0000646e61726472
        dq 0x0000646565736472, 0x0000657661737866, 0x00726f7473727866, 0x0000006576617378
        dq 0x0000726f74737278, 0x00000000636c6173, 0x0000003631657375, 0x0000003233657375
        dq 0x0000000000006669, 0x0000000065736c65, 0x000000656c696877, 0x0000000074706572
        dq 0x00000074726f6873, 0x00000064726f7774, 0x00000064726f7766, 0x00000064726f7770
        dq 0x0000000000727470, 0x000000007261656e, 0x0000000000726166, 0x0000000000707564
        dq 0x0000000000646f6d, 0x00000000656c6966, 0x0000000064616f6c, 0x00000065726f7473
        dq 0x0000000000007564, 0x0000000000007064, 0x0000000000007464, 0x0000000000006272
        dq 0x0000000000007772, 0x0000000000006472, 0x0000000000007172, 0x0000000070616568
        dq 0x0000007972746e65, 0x000063696c627570, 0x0000006e72747865, 0x0065726f74736572
        dq 0x0000006567727570, 0x0000656e69666564, 0x0000000000007165, 0x0079616c70736964
        dq 0x0000747265737361, 0x0000000000727265, 0x000074616d726f66
res_idx:
        db 2, 31, 211, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 152, 0, 0, 0, 0, 0, 0
        db 1, 151, 0, 0, 0, 0, 0, 0
        db 2, 7, 12, 0, 0, 0, 0, 0
        db 1, 9, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 134, 169, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 187, 193, 0, 0, 0, 0, 0
        db 1, 57, 0, 0, 0, 0, 0, 0
        db 1, 163, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 36, 0, 0, 0, 0, 0, 0
        db 1, 39, 0, 0, 0, 0, 0, 0
        db 1, 52, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 215, 0, 0, 0, 0, 0, 0
        db 1, 136, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 181, 0, 0, 0, 0, 0, 0
        db 3, 79, 132, 201, 0, 0, 0, 0
        db 1, 101, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 4, 43, 69, 118, 155, 0, 0, 0
        db 2, 140, 161, 0, 0, 0, 0, 0
        db 1, 96, 0, 0, 0, 0, 0, 0
        db 1, 82, 0, 0, 0, 0, 0, 0
        db 1, 8, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 68, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 148, 0, 0, 0, 0, 0, 0
        db 1, 63, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 44, 0, 0, 0, 0, 0, 0
        db 2, 73, 84, 0, 0, 0, 0, 0
        db 1, 139, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 117, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 28, 0, 0, 0, 0, 0, 0
        db 1, 95, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 4, 49, 89, 98, 196, 0, 0, 0
        db 1, 197, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 5, 19, 61, 78, 121, 217, 0, 0
        db 1, 178, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 122, 0, 0, 0, 0, 0, 0
        db 1, 87, 0, 0, 0, 0, 0, 0
        db 1, 10, 0, 0, 0, 0, 0, 0
        db 1, 29, 0, 0, 0, 0, 0, 0
        db 1, 119, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 46, 0, 0, 0, 0, 0, 0
        db 1, 188, 0, 0, 0, 0, 0, 0
        db 1, 50, 0, 0, 0, 0, 0, 0
        db 1, 150, 0, 0, 0, 0, 0, 0
        db 1, 94, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 21, 0, 0, 0, 0, 0, 0
        db 2, 34, 41, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 146, 0, 0, 0, 0, 0, 0
        db 1, 76, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 99, 208, 0, 0, 0, 0, 0
        db 1, 35, 0, 0, 0, 0, 0, 0
        db 1, 103, 0, 0, 0, 0, 0, 0
        db 1, 18, 0, 0, 0, 0, 0, 0
        db 1, 93, 0, 0, 0, 0, 0, 0
        db 1, 54, 0, 0, 0, 0, 0, 0
        db 1, 171, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 108, 0, 0, 0, 0, 0, 0
        db 2, 83, 209, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 104, 0, 0, 0, 0, 0, 0
        db 2, 145, 176, 0, 0, 0, 0, 0
        db 1, 199, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 4, 13, 22, 72, 212, 0, 0, 0
        db 1, 204, 0, 0, 0, 0, 0, 0
        db 1, 129, 0, 0, 0, 0, 0, 0
        db 1, 59, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 1, 216, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 109, 0, 0, 0, 0, 0, 0
        db 1, 127, 0, 0, 0, 0, 0, 0
        db 4, 91, 158, 173, 194, 0, 0, 0
        db 1, 205, 0, 0, 0, 0, 0, 0
        db 1, 124, 0, 0, 0, 0, 0, 0
        db 1, 100, 0, 0, 0, 0, 0, 0
        db 1, 168, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 2, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 184, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 200, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 137, 0, 0, 0, 0, 0, 0
        db 2, 55, 112, 0, 0, 0, 0, 0
        db 3, 15, 56, 203, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 58, 62, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 70, 0, 0, 0, 0, 0, 0
        db 3, 75, 189, 210, 0, 0, 0, 0
        db 1, 0, 0, 0, 0, 0, 0, 0
        db 2, 20, 192, 0, 0, 0, 0, 0
        db 1, 114, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 167, 0, 0, 0, 0, 0, 0
        db 1, 190, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 97, 126, 159, 0, 0, 0, 0
        db 1, 206, 0, 0, 0, 0, 0, 0
        db 2, 174, 177, 0, 0, 0, 0, 0
        db 2, 26, 123, 0, 0, 0, 0, 0
        db 1, 185, 0, 0, 0, 0, 0, 0
        db 2, 51, 85, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 3, 0, 0, 0, 0, 0, 0
        db 1, 130, 0, 0, 0, 0, 0, 0
        db 1, 157, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 154, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 47, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 16, 182, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 164, 0, 0, 0, 0, 0, 0
        db 1, 153, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 17, 191, 0, 0, 0, 0, 0
        db 2, 45, 172, 0, 0, 0, 0, 0
        db 2, 32, 149, 0, 0, 0, 0, 0
        db 3, 30, 115, 120, 0, 0, 0, 0
        db 2, 128, 198, 0, 0, 0, 0, 0
        db 1, 33, 0, 0, 0, 0, 0, 0
        db 1, 180, 0, 0, 0, 0, 0, 0
        db 2, 135, 218, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 207, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 113, 0, 0, 0, 0, 0, 0
        db 1, 141, 0, 0, 0, 0, 0, 0
        db 1, 183, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 81, 0, 0, 0, 0, 0, 0
        db 1, 92, 0, 0, 0, 0, 0, 0
        db 3, 116, 138, 147, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 5, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 105, 0, 0, 0, 0, 0, 0
        db 3, 42, 64, 110, 0, 0, 0, 0
        db 1, 162, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 142, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 40, 165, 0, 0, 0, 0, 0
        db 1, 214, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 60, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 106, 111, 0, 0, 0, 0, 0
        db 1, 144, 0, 0, 0, 0, 0, 0
        db 1, 66, 0, 0, 0, 0, 0, 0
        db 1, 48, 0, 0, 0, 0, 0, 0
        db 2, 67, 133, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 4, 80, 107, 0, 0, 0, 0
        db 1, 125, 0, 0, 0, 0, 0, 0
        db 5, 6, 23, 74, 102, 179, 0, 0
        db 1, 186, 0, 0, 0, 0, 0, 0
        db 1, 166, 0, 0, 0, 0, 0, 0
        db 2, 38, 53, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 65, 0, 0, 0, 0, 0, 0
        db 1, 143, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 25, 0, 0, 0, 0, 0, 0
        db 1, 14, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 156, 0, 0, 0, 0, 0, 0
        db 1, 170, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 71, 131, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 195, 0, 0, 0, 0, 0, 0
        db 2, 160, 213, 0, 0, 0, 0, 0
        db 1, 77, 0, 0, 0, 0, 0, 0
        db 1, 11, 0, 0, 0, 0, 0, 0
        db 1, 27, 0, 0, 0, 0, 0, 0
        db 2, 90, 175, 0, 0, 0, 0, 0
        db 1, 37, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 24, 88, 202, 0, 0, 0, 0
        db 1, 86, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
macro pstep back, full {
        add     rax, 16
        mov     rdx, rax
        sub     rdx, [sym_base]
        cmp     rdx, [sym_size]
        jb      back
        mov     rax, [sym_base]
        cmp     rax, [sym_probe0]
        jne     back
        jmp     full
}
sa_key:
        cmp     r11, 8
        ja      sk_long
        mov     rdx, [r10]
        and     rdx, [mask_tbl + r11*8]
        ret
sk_long:
        mov     rdx, r10
        bts     rdx, 63
        ret
sa_ihash:
        test    rdx, rdx
        js      ih_long
        mov     rax, rdx
        mov     rcx, 0x9e3779b97f4a7c15
        imul    rax, rcx
        mov     rcx, [sym_shift]
        shr     rax, cl
        ret
ih_long:
        btr     rdx, 63
        mov     rax, [rdx]
        lea     rcx, [rdx + r11 - 8]
        mov     r8, [rcx]
        rol     r8, 29
        xor     rax, r8
        imul    rax, [ih_fib]
        add     rax, r11
        mov     rcx, [sym_shift]
        shr     rax, cl
        ret
sa_sym_define:
        cmp     byte [sc_on], 0
        jne     sc_define
sd_plain:
        mov     r10, rdi
        mov     r11, rdx
        cmp     r11, 8
        jbe     sd_short
        call    sa_hold
        mov     r10, rdi
sd_short:
        cmp     r11, 2
        jb      sd_word
        cmp     r11, 8
        ja      sd_word
        mov     rdx, [r10]
        and     rdx, [mask_tbl + r11*8]
        call    sa_ihash
        and     rax, [sym_mask]
        shl     rax, 4
        add     rax, [sym_base]
        db      0x0f, 0x18, 0x08
sd_word:
        cmp     r11, 2
        jb      sd_again
        cmp     r11, 8
        ja      sd_again
        mov     rax, [r10]
        mov     rcx, 0x2020202020202020
        or      rax, rcx
        and     eax, 0x1fff
        cmp     byte [res_bit + rax], 0
        je      sd_again
        mov     rax, [r10]
        mov     rcx, 0x2020202020202020
        or      rax, rcx
        mov     rcx, [mask_tbl + r11*8]
        and     rax, rcx
        mov     r8, rax
        mov     rcx, 3925094386898075157
        imul    rax, rcx
        shr     rax, 56
        mov     r9, rax
        lea     rcx, [rax + rax*2]
        shl     rcx, 2
        lea     rcx, [sa_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      sd_words
sd_mn:
        movzx   eax, word [rcx]
        lea     rsi, [tbl + rax]
        cmp     r8, [rsi]
        je      sd_reserved
        add     rcx, 2
        dec     edx
        jnz     sd_mn
sd_words:
        mov     rcx, r9
        shl     rcx, 3
        lea     rcx, [res_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      sd_again
sd_w_l:
        movzx   eax, byte [rcx]
        cmp     r8, [res_tbl + rax*8]
        je      sd_reserved
        inc     rcx
        dec     edx
        jnz     sd_w_l
sd_after_res:
        cmp     byte [sc_preslot], 0
        jne     sd_slot_write
sd_again:
        mov     rax, [sym_use]
        inc     rax
        mov     rcx, [sym_slots]
        mov     rdx, rcx
        mov     rsi, [sym_slots]
        mov     rcx, [sym_shift2]
        shr     rdx, cl
        add     rax, rdx
        cmp     rax, rsi
        jae     sa_sym_grow
        cmp     r11, 8
        ja      sd_keylong
        mov     rdx, [r10]
        and     rdx, [mask_tbl + r11*8]
        mov     r9, rdx
        mov     rax, rdx
        mov     rcx, 0x9e3779b97f4a7c15
        imul    rax, rcx
        mov     rcx, [sym_shift]
        shr     rax, cl
        jmp     sd_hashed
sd_keylong:
        mov     rdx, r10
        bts     rdx, 63
        mov     r9, rdx
        call    sa_ihash
sd_hashed:
        and     rax, [sym_mask]
        shl     rax, 4
        add     rax, [sym_base]
        mov     [sym_probe0], rax
        cmp     byte [sc_on], 0
        jne     sc_probe
        test    r9, r9
        js      sd_probe_long
sd_probe:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      sd_put
        cmp     rcx, r9
        je      sd_dup
sd_ck_next:
        pstep   sd_probe, sa_sym_grow
sd_ck_next_long:
        pstep   sd_probe_long, sa_sym_grow
sd_probe_long:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      sd_put
        test    rcx, rcx
        jns     sd_ck_next_long
        cmp     [rax + 12], r11w
        jne     sd_ck_next_long
        btr     rcx, 63
        mov     rsi, rcx
        mov     rdi, r10
        mov     rdx, r11
        mov     r8, rax
        call    sa_same
        test    eax, eax
        mov     rax, r8
        jz      sd_ck_next_long
sd_dup:
        lea     rsi, [err_dup]
        mov     edx, err_dup_len
        mov     r8, r10
        mov     rcx, r11
        jmp     sa_err_two
sd_put:
        mov     [rax], r9
        mov     rcx, rbx
        sub     rcx, [out_base]
        mov     [rax + 8], ecx
        mov     [rax + 12], r11w
        movzx   edx, byte [sect]
        mov     [rax + 14], dl
        inc     qword [sym_use]
sd_done:
        ret
sd_reserved:
        lea     rsi, [err_res]
        mov     edx, err_res_len
        mov     r8, r10
        mov     rcx, r11
        jmp     sa_err_two
sa_sym_find:
        push    r12
        mov     r10, rdi
        mov     r11, rdx
        call    sa_key
        mov     r9, rdx
        call    sa_ihash
        and     rax, [sym_mask]
        shl     rax, 4
        add     rax, [sym_base]
        xor     r12d, r12d
        cmp     r11, 8
        ja      sf_long
        align 16                            ; a hot loop: on a line of its own
sf_probe:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      sf_miss
        cmp     rcx, r9
        je      sf_hit
macro fstep back, miss {
        add     rax, 16
        inc     r12
        cmp     r12, [sym_slots]
        jae     miss
        mov     rdx, rax
        sub     rdx, [sym_base]
        cmp     rdx, [sym_size]
        jb      back
        mov     rax, [sym_base]
        jmp     back
}
sf_next:
        fstep   sf_probe, sf_miss
sf_next_long:
        fstep   sf_long, sf_miss
sf_long:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      sf_miss
        test    rcx, rcx
        jns     sf_next_long
        cmp     [rax + 12], r11w
        jne     sf_next_long
        btr     rcx, 63
        mov     rsi, rcx
        mov     rdi, r10
        mov     rdx, r11
        mov     r8, rax
        call    sa_same
        test    eax, eax
        mov     rax, r8
        jnz     sf_hit
        jmp     sf_next_long
sf_hit:
        mov     [sym_hit], rax
        movzx   edx, byte [rax + 14]
        mov     eax, [rax + 8]
        pop     r12
        ret
sf_miss:
        mov     qword [sym_hit], 0
        mov     rax, -1
        pop     r12
        ret
sa_sym_grow:
        push    r10
        push    r11
        cmp     byte [sc_on], 0
        jne     sc_grow_rebuild
        cmp     byte [cc_ran], 0
        jne     sg_double
        call    sc_head
        test    eax, eax
        jz      sg_double
        mov     [sym_newsize], rax
        mov     rsi, rax
        jmp     sg_map
sg_double:
        mov     esi, dword [sym_size]
        add     esi, esi
        mov     [sym_newsize], rsi
sg_map:
        mov     eax, SYS_mmap
        xor     edi, edi
        mov     edx, 3
        mov     r10d, 0x22
        cmp     rsi, 1 shl 20
        jb      sg_nopop
        mov     r10d, 0x8022
sg_nopop:
        mov     r8, -1
        xor     r9d, r9d
        syscall
        cmp     rax, 0
        jl      sg_full
        mov     [sym_newbase], rax
        mov     rdi, [sym_base]
        mov     rsi, rdi
        add     rsi, [sym_size]
        mov     rax, [sym_newbase]
        mov     [sym_base], rax
        mov     rax, [sym_newsize]
        mov     [sym_size], rax
        shr     rax, 4
        mov     [sym_slots], rax
        dec     rax
        mov     [sym_mask], rax
        mov     rcx, 64
        bsr     rdx, [sym_slots]
        sub     rcx, rdx
        mov     [sym_shift], rcx
sg_l:
        mov     rdx, [rdi]
        test    rdx, rdx
        jz      sg_next
        cmp     rdx, 1
        je      sg_next
        movzx   r11d, word [rdi + 12]
        call    sa_ihash
        and     rax, [sym_mask]
        shl     rax, 4
        add     rax, [sym_base]
sg_ins:
        cmp     qword [rax], 0
        je      sg_put
        add     rax, 16
        mov     rdx, rax
        sub     rdx, [sym_base]
        cmp     rdx, [sym_size]
        jb      sg_ins
        mov     rax, [sym_base]
        jmp     sg_ins
sg_put:
        mov     rcx, [rdi]
        mov     [rax], rcx
        mov     rcx, [rdi + 8]
        mov     [rax + 8], rcx
sg_next:
        add     rdi, 16
        cmp     rdi, rsi
        jb      sg_l
        call    sc_after
        pop     r11
        pop     r10
        jmp     sd_again
sg_full:
        pop     r11
        pop     r10
        jmp     sa_full
sa_same:
        cmp     rdx, 8
        ja      sm_long
        mov     rax, [rsi]
        xor     rax, [rdi]
        test    rax, [mask_tbl + rdx*8]
        jnz     sm_no
        mov     eax, 1
        ret
sm_long:
        xor     ecx, ecx
sm_l:
        cmp     rcx, rdx
        jae     sm_yes
        mov     al, [rsi + rcx]
        cmp     al, [rdi + rcx]
        jne     sm_no
        inc     rcx
        jmp     sm_l
sm_yes:
        mov     eax, 1
        ret
sm_no:
        xor     eax, eax
        ret
sa_num:
        xor     eax, eax
        xor     r9d, r9d
        cmp     byte [r13], '-'
        jne     sa_num.p
        mov     r9d, 1
        inc     r13
sa_num.p:
        cmp     byte [r13], '+'
        jne     sa_num.d
        inc     r13
sa_num.d:
        cmp     byte [r13], 39
        je      sa_num.c
        mov     r10d, 10
        cmp     byte [r13], '0'
        jne     sa_num.f10
        mov     cl, [r13 + 1]
        or      cl, 32
        cmp     cl, 'x'
        jne     sa_num.f10
        add     r13, 2
        mov     r10d, 16
        jmp     sa_num.l
        align 16                            ; a hot path: on a line of its own
sa_num.f10:
        mov     rdx, [r13]
        mov     rax, rdx
        mov     rcx, 0x3030303030303030
        sub     rax, rcx
        mov     rcx, 0x4646464646464646
        add     rcx, rdx
        or      rcx, rax
        mov     rdx, 0x8080808080808080
        test    rcx, rdx
        jnz     num_f10_short
        xor     eax, eax
        jmp     sa_num.l
num_f10_short:
        and     rcx, rdx
        bsf     rcx, rcx
        shr     ecx, 3
        jz      num_f10_none
        add     r13, rcx
        bswap   rax
        mov     ecx, [sh_tbl + rcx*4]
        shr     rax, cl
        mov     rcx, rax
        shr     rcx, 8
        imul    rcx, rcx, 10
        add     rax, rcx
        and     rax, [n_odd]
        mov     rcx, rax
        and     rax, [n_16]
        shr     rcx, 16
        and     rcx, [n_16]
        imul    rcx, rcx, 100
        add     rax, rcx
        mov     rdx, rax
        shr     rdx, 32
        imul    rdx, rdx, 625
        shl     rdx, 4
        mov     eax, eax
        add     rax, rdx
        jmp     sa_num.out
num_f10_none:
        xor     eax, eax
        jmp     sa_num.out
sa_num.l:
        movzx   edx, byte [r13]
        sub     edx, '0'
        cmp     edx, 9
        ja      sa_num.slow
        cmp     r10d, 10
        jne     sa_num.any
        lea     rcx, [rax + rax*4]
        add     rcx, rcx
        jc      sa_num.big
        add     rcx, rdx
        jc      sa_num.big
        mov     rax, rcx
        inc     r13
        jmp     sa_num.l
sa_num.any:
        mov     rcx, rdx
        mov     rdx, 0
        mul     r10
        test    rdx, rdx
        jnz     sa_num.big
        add     rax, rcx
        jc      sa_num.big
        inc     r13
        jmp     sa_num.l
sa_num.big:
        jmp     sa_range
sa_num.slow:
        add     edx, '0'
        call    sa_dval
        cmp     edx, 0
        jl      sa_num.out
        cmp     rdx, r10
        jae     sa_num.out
        imul    rax, r10
        add     rax, rdx
        inc     r13
        jmp     sa_num.l
sa_num.out:
        test    r9d, r9d
        jz      sa_num.ret
        neg     rax
sa_num.ret:
        ret
sa_num.c:
        inc     r13
        xor     eax, eax
        xor     r10d, r10d
sn_c_l:
        cmp     r13, r12
        jae     sa_num_quote
        movzx   edx, byte [r13]
        cmp     dl, 39
        je      sn_c_end
        cmp     r10d, 8
        jae     sa_num_many
        shl     rax, 8
        or      rax, rdx
        inc     r10d
        inc     r13
        jmp     sn_c_l
sn_c_end:
        inc     r13
        test    r10d, r10d
        jz      sa_num.ret
        bswap   rax
        mov     ecx, 8
        sub     ecx, r10d
        shl     ecx, 3
        shr     rax, cl
        ret
sa_num_many:
        lea     rsi, [err_many]
        mov     edx, err_many_len
        jmp     sa_err_line
sa_num_quote:
        lea     rsi, [err_quote]
        mov     edx, err_quote_len
        jmp     sa_err_line
sh_tbl:     dd 64, 56, 48, 40, 32, 24, 16, 8
n_odd:      dq 0x00ff00ff00ff00ff
n_16:       dq 0x0000ffff0000ffff
sa_dval:
        cmp     dl, '0'
        jb      dv.no
        cmp     dl, '9'
        ja      dv.a
        movzx   edx, dl
        sub     edx, '0'
        ret
dv.a:
        or      dl, 32
        cmp     dl, 'a'
        jb      dv.no
        cmp     dl, 'f'
        ja      dv.no
        movzx   edx, dl
        sub     edx, 'a' - 10
        ret
dv.no:
        mov     edx, -1
        ret
sa_directive:
        mov     rax, [mn_len]
        cmp     rax, 2
        jne     d_try5
        mov     rsi, [mn_ptr]
        movzx   ecx, word [rsi]
        cmp     cx, 'db'
        je      sa_d_db
        cmp     cx, 'dw'
        je      sa_d_dw
        cmp     cx, 'dd'
        je      sa_d_dd
        cmp     cx, 'dq'
        je      sa_d_dq
d_try5:
        cmp     rax, 5
        jne     d_try3
        mov     rsi, [mn_ptr]
        mov     ecx, [rsi]
        cmp     ecx, 'time'
        je      sa_d_times
d_try3:
        cmp     rax, 7
        jne     sa_d_no
        mov     rsi, [mn_ptr]
        mov     ecx, [rsi]
        cmp     ecx, 'sect'
        je      sa_d_section
        cmp     ecx, 'segm'
        je      sa_d_section
        jmp     sa_d_no
sa_d_section:
        cmp     r13, r12
        jae     sd_bad
        cmp     byte [r13], ';'
        je      sd_bad
        mov     rdx, r13
        align 16                            ; a hot loop: on a line of its own
sd_l:
        cmp     rdx, r12
        jae     sd_text
        mov     al, [rdx]
        cmp     al, 'w'
        jne     sd_try_d
        mov     eax, [rdx]
        cmp     eax, 'writ'
        je      sd_data
        jmp     sd_next
sd_try_d:
        cmp     al, 'd'
        jne     sd_try_b
        mov     eax, [rdx]
        cmp     eax, 'data'
        je      sd_data
        jmp     sd_next
sd_try_b:
        cmp     al, 'b'
        jne     sd_next
        mov     ax, [rdx]
        cmp     ax, 'bs'
        je      sd_data
sd_next:
        inc     rdx
        jmp     sd_l
sd_bad:
        lea     rsi, [err_sect]
        mov     edx, err_sect_len
        jmp     sa_err_line
sd_text:
        mov     byte [sect], 0
        mov     r8, [code_base]
        lea     r9, [code_len]
        jmp     sd_open
sd_data:
        mov     byte [sect], 1
        mov     r8, [data_base]
        lea     r9, [data_len]
sd_open:
        call    sa_flush
        mov     rbx, r8
        mov     [out_base], rbx
        mov     [out_ptr], rbx
        mov     [out_lenp], r9
        stc
        ret
sa_d_times:
        cmp     r13, r12
        jae     td_bad
        mov     rbp, r13
        call    sa_num
        cmp     r13, rbp
        je      td_bad
        test    rax, rax
        js      td_bad
        mov     [times_n], rax
        call    sa_skip
        cmp     r13, r12
        jae     td_done_line
        cmp     byte [r13], ';'
        je      td_bad
        mov     [times_body], r13
td_loop:
        cmp     qword [times_n], 0
        jle     td_done
        mov     rax, [fwd_n]
        mov     [line_fwd], rax
        mov     r13, [times_body]
        push    qword [times_n]
        push    qword [times_body]
        call    sa_stmt
        pop     qword [times_body]
        pop     qword [times_n]
        mov     rax, [fwd_n]
        cmp     rax, [line_fwd]
        je      td_next
        call    sa_tails
td_next:
        dec     qword [times_n]
        jmp     td_loop
td_done:
        mov     r13, r12
        mov     byte [line_ok], 1
        stc
        ret
td_done_line:
        mov     r13, r12
        jmp     td_done
td_bad:
        jmp     st_err_line
sa_d_no:
        clc
        ret
sa_d_db:
        mov     r11d, 1
        jmp     sa_d_bytes
sa_d_dw:
        mov     r11d, 2
        jmp     sa_d_bytes
sa_d_dd:
        mov     r11d, 4
        jmp     sa_d_bytes
sa_d_dq:
        mov     r11d, 8
        align 16                            ; a hot loop: on a line of its own
sa_d_bytes:
        call    sa_skip
        cmp     r13, r12
        jae     d_b_arg
        cmp     byte [r13], ';'
        je      d_b_arg
        mov     al, [r13]
        cmp     al, 34
        je      sa_d_str
        cmp     al, 39
        je      sa_d_str
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'not'
        jne     d_b_head
        mov     ecx, 3
        call    ex_wend
        jz      d_b_ex_val
d_b_head:
        mov     cl, al
        or      cl, 32
        sub     cl, 'a'
        cmp     cl, 25
        jbe     d_b_name
        cmp     al, '_'
        je      d_b_name
d_b_ex_val:
        mov     rdi, r13
        call    sa_num
        mov     r10, rax
        mskip
        cmp     r13, r12
        jae     d_b_plain
        cmp     byte [r13], ','
        je      d_b_plain
        cmp     byte [r13], ';'
        je      d_b_plain
        mov     r13, rdi
        push    r11
        call    sa_expr
        pop     r11
        xor     r9d, r9d
        test    rax, rax
        sets    r9b
        jmp     d_b_fit
d_b_plain:
        mov     rax, r10
        jmp     d_b_fit
d_b_const:
        mov     r13, rdi
        push    r11
        call    sa_expr
        pop     r11
        xor     r9d, r9d
        test    rax, rax
        sets    r9b
d_b_fit:
        push    rax
        push    r9
        mskip
        cmp     r13, r12
        jae     df_no
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'dup'
        jne     df_no
        add     r13, 3
        mskip
        cmp     r13, r12
        jae     df_bad
        cmp     byte [r13], '('
        jne     df_bad
        inc     r13
        cmp     qword [d_dup_lv], 0
        jne     df_bad
        pop     r9
        pop     r10
        test    r10, r10
        js      df_bad
        jz      df_zero
        push    r13
        push    r10
        inc     qword [d_dup_lv]
        jmp     sa_d_bytes
df_zero:
        mov     ecx, 1
df_zero_l:
        cmp     r13, r12
        jae     df_bad
        movzx   eax, byte [r13]
        inc     r13
        cmp     al, '('
        jne     df_zero_c
        inc     ecx
        jmp     df_zero_l
df_zero_c:
        cmp     al, ')'
        jne     df_zero_l
        dec     ecx
        jnz     df_zero_l
        jmp     d_b_next
df_bad:
        pop     r9
        pop     rax
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        jmp     sa_err_whole
df_no:
        pop     r9
        pop     rax
df_fit:
        cmp     r11d, 8
        je      d_b_fits
        mov     rdi, rax
        mov     ecx, r11d
        shl     ecx, 3
        mov     r8, r9
        call    sa_ck_val
d_b_fits:
        cmp     r11d, 1
        je      d_emit1
        cmp     r11d, 2
        je      d_emit2
        cmp     r11d, 4
        je      d_emit4
        mov     rdi, rax
        call    sa_putq
        jmp     d_b_next
d_emit1:
        mov     edi, eax
        mput
        jmp     d_b_next
d_emit2:
        mov     rdi, rax
        call    sa_putw
        jmp     d_b_next
d_emit4:
        mov     rdi, rax
        call    sa_putd4
        jmp     d_b_next
d_b_name:
        call    sa_word
        mov     rdi, r13
        sub     rdi, rax
        mov     rdx, rax
        push    rdx
        push    rdi
        push    r11
        mov     r10, rdi
        mov     r11, rdx
        call    sa_ct_find
        pop     r11
        pop     rdi
        pop     rdx
        jc      d_b_const
        cmp     r11d, 4
        jb      d_b_range
        xor     r9d, r9d
        mskip
        cmp     r13, r12
        jae     d_b_name_fix
        mov     al, [r13]
        cmp     al, '+'
        je      d_b_name_add
        cmp     al, '-'
        jne     d_b_name_fix
d_b_name_add:
        mov     al, [r13 + 1]
        mov     cl, al
        or      cl, 32
        sub     cl, 'a'
        cmp     cl, 25
        jb      d_b_expr
        cmp     al, '_'
        je      d_b_expr
        push    rdi
        push    rdx
        call    sa_num
        mov     r9, rax
        pop     rdx
        pop     rdi
d_b_name_fix:
        cmp     r11d, 8
        jne     d_b_name_32
        mov     r8d, 3
        jmp     d_b_name_emit
d_b_name_32:
        mov     r8d, 2
d_b_name_emit:
        call    sa_here
        mov     rcx, rax
        call    sa_fix
        cmp     r11d, 4
        jne     d_b_name_pad8
        m_pad4
        jmp     d_b_next
d_b_name_pad8:
        xor     edi, edi
        call    sa_putq
        jmp     d_b_next
d_b_range:
        jmp     sa_range
d_b_expr:
        lea     rsi, [err_expr]
        mov     edx, err_expr_len
        jmp     sa_err_line
sa_d_str:
        mov     r9b, [r13]
        inc     r13
d_s_l:
        cmp     r13, r12
        jae     d_s_open
        mov     al, [r13]
        cmp     al, r9b
        je      d_s_end
        mov     edi, eax
        mput
        inc     r13
        jmp     d_s_l
d_s_end:
        inc     r13
d_b_next:
        call    sa_skip
        cmp     r13, r12
        jae     d_b_done
        cmp     byte [r13], ';'
        je      d_b_done
        cmp     byte [r13], ')'
        jne     d_b_comma
        cmp     qword [d_dup_lv], 0
        jne     d_b_dup_end
d_b_comma:
        cmp     byte [r13], ','
        jne     d_b_extra
        inc     r13
        jmp     sa_d_bytes
d_b_dup_end:
        mov     r10, [rsp]
        dec     r10
        jz      d_b_dup_out
        mov     [rsp], r10
        mov     r13, [rsp + 8]
        jmp     sa_d_bytes
d_b_dup_out:
        add     rsp, 16
        dec     qword [d_dup_lv]
        inc     r13
        jmp     d_b_next
d_b_done:
        cmp     qword [d_dup_lv], 0
        jne     db_unclosed
        stc
        ret
db_unclosed:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        jmp     sa_err_whole
d_b_arg:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        mov     r8, r13
        mov     rcx, r12
        jmp     sa_err_two
d_b_extra:
        mov     r8, r13
        mov     rcx, r12
        call    sa_err_rng
        lea     rsi, [err_extra]
        mov     edx, err_extra_len
        jmp     sa_err_two
d_s_open:
        lea     rsi, [err_quote]
        mov     edx, err_quote_len
        jmp     sa_err_line
sa_operand:
        push    rbx
        push    rbp
        mov     rbx, rdi
        mov     qword [rbx + O_KIND], 0
        mov     qword [rbx + O_REG], -1
        mov     qword [rbx + O_W], 0
        mov     qword [rbx + O_IMM], 0
        mov     qword [rbx + O_SYM], 0
        mov     qword [rbx + O_SYML], 0
        mov     qword [rbx + O_MBASE], -1
        mov     qword [rbx + O_HB], 0
        mov     qword [rbx + O_MIDX], -1
        mov     qword [rbx + O_MSCL], 0
        mov     qword [rbx + O_MDSP], 0
        mov     qword [rbx + O_RIP], 0
        mov     qword [rbx + O_A32], 0
        mov     qword [rbx + O_NEG], 0
        mskip
        cmp     r13, r12
        jae     so_done
        cmp     byte [r13], ';'
        je      so_done
        mov     rbp, r13
        mword
        test    rax, rax
        jz      so_back
        mov     rsi, r13
        sub     rsi, rax
        mov     rdx, rax
        mov     [o_wlen], rax
        cmp     rdx, 4
        jb      so_not_kw
        cmp     rdx, 5
        ja      so_not_kw
        mov     rcx, r13
        lea     r9, [sa_cls]
so_peek:
        cmp     rcx, r12
        jae     so_not_kw
        movzx   eax, byte [rcx]
        test    byte [r9 + rax], 4
        jz      so_peek_done
        inc     rcx
        jmp     so_peek
so_peek_done:
        cmp     al, '['
        jne     so_not_kw
        cmp     rdx, 4
        jne     so_kw5
        mov     eax, [rsi]
        cmp     eax, 'byte'
        je      so_kw8
        cmp     eax, 'word'
        je      so_kw16
        jmp     so_not_kw
so_kw5:
        cmp     rdx, 5
        jne     so_not_kw
        mov     eax, [rsi]
        cmp     eax, 0x726f7764
        jne     so_kw5q
        cmp     byte [rsi + 4], 'd'
        je      so_kw32
        jmp     so_not_kw
so_kw5q:
        cmp     eax, 0x726f7771
        jne     so_not_kw
        cmp     byte [rsi + 4], 'd'
        je      so_kw64
so_not_kw:
        mov     al, [rsi]
        cmp     al, '0'
        jb      so_have_word
        cmp     al, '9'
        jbe     so_back
so_have_word:
        cmp     r9, 3
        jne     so_hw_reg
        mov     eax, [rbp]
        and     eax, 0xffffff
        cmp     eax, 'not'
        jne     so_hw_reg
        mov     r13, rbp
        jmp     so_not_val
so_hw_reg:
        mov     rbp, rsi
        mov     r9, rdx
        jmp     so_v_reg
so_kw8:
        mov     qword [rbx + O_W], 8
        call    sa_skip
        jmp     so_mem
so_kw16:
        mov     qword [rbx + O_W], 16
        call    sa_skip
        jmp     so_mem
so_kw32:
        mov     qword [rbx + O_W], 32
        call    sa_skip
        jmp     so_mem
so_kw64:
        mov     qword [rbx + O_W], 64
        call    sa_skip
        jmp     so_mem
so_back:
        mov     r13, rbp
so_mem:
        cmp     byte [r13], '['
        je      so_is_mem
        cmp     byte [r13], '-'
        je      so_v_sign
        cmp     byte [r13], '+'
        je      so_v_sign
        cmp     byte [r13], '0'
        jb      so_v_word
        cmp     byte [r13], '9'
        jbe     so_number
        jmp     so_v_word
so_v_sign:
        mov     rcx, r13
so_v_sign_peek:
        inc     rcx
        movzx   eax, byte [rcx]
        cmp     al, ' '
        je      so_v_sign_peek
        cmp     al, 9
        je      so_v_sign_peek
        cmp     al, '0'
        jb      so_v_expr
        cmp     al, '9'
        jbe     so_v_word
        jmp     so_v_expr
so_v_word:
        cmp     byte [r13], 'n'
        jne     so_v_word_go
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'not'
        jne     so_v_word_go
        mov     ecx, 3
        call    ex_wend
        jz      so_not_val
so_v_word_go:
        call    sa_word
        test    rax, rax
        jz      so_number
        mov     rsi, r13
        sub     rsi, rax
        mov     rdx, rax
        mov     rbp, rsi
        mov     r9, rdx
so_v_reg:
        call    sa_reg_key
        cmp     rax, -1
        jne     so_v_reg_go
        mov     r10, rbp
        mov     r11, r9
        call    sa_ct_find
        jc      so_v_const
        jmp     so_name
so_v_reg_go:
        mov     qword [rbx + O_KIND], 1
        cmp     rdx, 128
        jne     so_v_reg_y
        mov     qword [rbx + O_KIND], 4
        jmp     so_v_reg_code
so_v_reg_y:
        cmp     rdx, 256
        jne     so_v_reg_code
        mov     qword [rbx + O_KIND], 5
so_v_reg_code:
        test    rax, 32
        jz      so_v_reg_lo
        mov     qword [rbx + O_HB], 1
so_v_reg_lo:
        and     rax, 15
        mov     [rbx + O_REG], rax
        test    rdx, rdx
        jz      so_done
        mov     [rbx + O_W], rdx
        jmp     so_done
so_v_const:
        mov     r11, rax
        mskip
        cmp     r13, r12
        jae     so_v_plain
        movzx   ecx, byte [r13]
        cmp     byte [ex_stop + rcx], 0
        je      so_v_expr
so_v_plain:
        xor     r9d, r9d
        test    r11, r11
        sets    r9b
        mov     qword [rbx + O_KIND], 2
        mov     [rbx + O_IMM], r11
        mov     [rbx + O_NEG], r9
        jmp     so_done
so_v_expr:
        mov     r13, rbp
        call    sa_expr
        xor     r9d, r9d
        test    rax, rax
        sets    r9b
        mov     qword [rbx + O_KIND], 2
        mov     [rbx + O_IMM], rax
        mov     [rbx + O_NEG], r9
        jmp     so_done
so_name:
        mov     qword [rbx + O_KIND], 2
        mov     [rbx + O_SYM], rbp
        mov     [rbx + O_SYML], r9
        mskip
        cmp     r13, r12
        jae     so_done
        mov     al, [r13]
        cmp     al, '+'
        je      so_name_add
        cmp     al, '-'
        jne     so_done
so_name_add:
        call    sa_num
        mov     [rbx + O_NEG], r9
        add     [rbx + O_MDSP], rax
        jmp     so_done
so_number:
        mov     r13, rbp
        call    sa_num
        movzx   ecx, byte [r13]
        cmp     byte [ex_stop + rcx], 0
        jne     so_num_plain
        mov     r13, rbp
        call    sa_expr
        xor     r9d, r9d
        test    rax, rax
        sets    r9b
so_not_val:
        mov     r13, rbp
        call    sa_expr
        xor     r9d, r9d
        test    rax, rax
        sets    r9b
        mov     qword [rbx + O_KIND], 2
        mov     [rbx + O_IMM], rax
        mov     [rbx + O_NEG], r9
        jmp     so_done
so_num_plain:
        mov     qword [rbx + O_KIND], 2
        mov     [rbx + O_IMM], rax
        mov     [rbx + O_NEG], r9
        jmp     so_done
so_is_mem:
        inc     r13
        mov     qword [rbx + O_KIND], 3
        mov     byte [o_seen], 0
        align 16                            ; a hot loop: on a line of its own
so_mem_loop:
        mskip
        cmp     r13, r12
        jae     so_bad_addr
        cmp     byte [r13], ']'
        je      so_mem_end
        mov     [o_sgnpos], r13
        mov     qword [o_sign], 1
        mov     al, [r13]
        cmp     al, '+'
        jne     so_sign_m
        inc     r13
        jmp     so_sign_more
so_sign_m:
        cmp     al, '-'
        jne     so_sign_none
        neg     qword [o_sign]
        inc     r13
so_sign_more:
        mskip
        mov     al, [r13]
        cmp     al, '+'
        je      so_sign_step
        cmp     al, '-'
        jne     so_sign_took
        neg     qword [o_sign]
so_sign_step:
        inc     r13
        jmp     so_sign_more
so_sign_took:
        mov     byte [o_seen], 0
        jmp     so_sign_done
so_sign_none:
        cmp     byte [o_seen], 0
        jne     so_bad_addr
so_sign_done:
        call    sa_skip
        mov     rbp, r13
        cmp     byte [r13], '0'
        jb      so_m_word
        cmp     byte [r13], '9'
        jbe     so_mem_num
so_m_word:
        mov     rbp, r13
        cmp     byte [r13], '('
        je      so_mem_term_x
        call    sa_word
        test    rax, rax
        jz      so_bad_addr
        mov     rsi, r13
        sub     rsi, rax
        mov     rdx, rax
        mov     r9, rax
        cmp     rdx, 3
        jne     so_mem_reg
        cmp     r8, 'rip'
        je      so_mem_rip
        mov     rax, 'eip'
        and     rax, 0xffffff
        cmp     r8, rax
        jne     so_mem_reg
        mov     qword [o_a32], 1
        mov     qword [o_aw], 32
so_mem_rip:
        mov     byte [o_ripw], 1
        cmp     qword [rbx + O_MBASE], -1
        jne     so_bad_addr
        cmp     qword [rbx + O_MIDX], -1
        jne     so_bad_addr
        mov     qword [rbx + O_RIP], 1
        jmp     so_mem_have
so_mem_reg:
        call    sa_reg_key
        cmp     rax, -1
        jne     so_mem_is_reg
        mov     r10, rsi
        mov     r11, r9
        call    sa_ct_find
        jc      so_mem_const
        cmp     qword [rbx + O_SYM], 0
        jne     so_bad_addr
        mov     rsi, rbp
        mov     r9, r13
        sub     r9, rbp
        jmp     so_mem_sym
so_mem_const:
        mov     r10, rax
        mskip
        cmp     r13, r12
        jae     so_mem_const_v
        movzx   ecx, byte [r13]
        cmp     byte [ex_stop + rcx], 0
        je      so_mem_term_x
so_mem_const_v:
        mov     rax, r10
        imul    rax, [o_sign]
        add     [rbx + O_MDSP], rax
        jmp     so_mem_have
so_mem_term_x:
        mov     r13, [o_sgnpos]
        call    sa_expr
        add     [rbx + O_MDSP], rax
        jmp     so_mem_have
so_mem_is_reg:
        cmp     qword [o_sign], 0
        js      so_bad_addr
        mov     r8, rax
        cmp     edx, 64
        je      so_mem_w64
        cmp     edx, 32
        jne     so_bad_addr
        cmp     qword [o_aw], 64
        je      so_bad_addr
        mov     qword [o_aw], 32
        mov     qword [o_a32], 1
        jmp     so_mem_reg_w
so_mem_w64:
        cmp     qword [o_aw], 32
        je      so_bad_addr
        mov     qword [o_aw], 64
so_mem_reg_w:
        cmp     byte [o_ripw], 0
        jne     so_bad_addr
        call    sa_skip
        cmp     byte [r13], '*'
        jne     so_mem_reg_plain
        inc     r13
        call    sa_skip
        call    sa_num
        cmp     rax, 1
        je      so_mem_reg_plain
        cmp     rax, 2
        je      so_mem_scaled
        cmp     rax, 4
        je      so_mem_scaled
        cmp     rax, 8
        jne     so_bad_addr
so_mem_scaled:
        mov     [rbx + O_MIDX], r8
        mov     [rbx + O_MSCL], rax
        mov     qword [rbx + O_RIP], 0
        jmp     so_mem_have
so_mem_reg_plain:
        cmp     qword [rbx + O_MBASE], -1
        jne     so_mem_idx
        mov     [rbx + O_MBASE], r8
        mov     qword [rbx + O_RIP], 0
        jmp     so_mem_have
so_mem_idx:
        mov     [rbx + O_MIDX], r8
        mov     qword [rbx + O_RIP], 0
so_mem_have:
        mov     byte [o_seen], 1
        jmp     so_mem_loop
so_mem_sym:
        cmp     qword [o_sign], 0
        js      so_bad_addr
        mov     [rbx + O_SYM], rsi
        mov     [rbx + O_SYML], r9
        xor     eax, eax
        cmp     qword [rbx + O_MBASE], -1
        jne     so_mem_sym_set
        cmp     qword [rbx + O_MIDX], -1
        jne     so_mem_sym_set
        inc     eax
so_mem_sym_set:
        mov     [rbx + O_RIP], rax
        jmp     so_mem_have
so_mem_num:
        mov     r13, rbp
        call    sa_num
        mov     [rbx + O_NEG], r9
        mov     r10, rax
        mskip
        cmp     r13, r12
        jae     so_mem_num_v
        movzx   ecx, byte [r13]
        cmp     byte [ex_stop + rcx], 0
        je      so_mem_term_x
so_mem_num_v:
        mov     rax, r10
        imul    rax, [o_sign]
        add     [rbx + O_MDSP], rax
        jmp     so_mem_have
so_mem_end:
        cmp     byte [o_seen], 0
        je      so_bad_addr
        inc     r13
        mov     rax, [rbx + O_MIDX]
        cmp     rax, -1
        je      so_done
        cmp     rax, 4
        jne     so_end_double
        cmp     qword [rbx + O_MBASE], -1
        je      so_bad_addr
so_end_double:
        cmp     qword [rbx + O_MSCL], 2
        jne     so_end_pair
        cmp     qword [rbx + O_MBASE], -1
        jne     so_end_pair
        mov     [rbx + O_MBASE], rax
        mov     qword [rbx + O_MSCL], 1
so_end_pair:
        cmp     qword [rbx + O_MSCL], 1
        ja      so_done
        mov     rcx, [rbx + O_MBASE]
        cmp     rax, 4
        jne     so_end_rbp
        cmp     rcx, -1
        je      so_done
        cmp     rcx, 4
        je      so_done
        jmp     so_end_swap
so_end_rbp:
        cmp     rcx, 5
        jne     so_done
        cmp     rax, 5
        je      so_done
so_end_swap:
        mov     [rbx + O_MBASE], rax
        mov     [rbx + O_MIDX], rcx
so_done:
        pop     rbp
        pop     rbx
        ret
sa_reg_key:
zr_hash:
        mov     rax, r8
        mov     rcx, 14181476777654086739
        imul    rax, rcx
        shr     rax, 56
        shl     rax, 3
        lea     rcx, [rg_idx + rax]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      zr_no
zr_cand:
        movzx   eax, word [rcx]
        lea     rdi, [reg_tbl + rax]
        cmp     r8, [rdi]
        je      zr_hit
        add     rcx, 2
        dec     edx
        jnz     zr_cand
zr_no:
        mov     rax, -1
        xor     edx, edx
        ret
zr_hit:
        movzx   eax, byte [rdi + 9]
        movzx   edx, word [rdi + 10]
        ret
sa_size_pfx:
        cmp     qword [o_a32], 0
        je      zp_w
        mov     edi, 0x67
        mput
zp_w:
        cmp     qword [o_w], 16
        jne     zp_done
        mov     edi, 0x66
        mput
zp_done:
        ret
sa_rex:
        xor     r8d, r8d
        cmp     qword [o_w], 64
        jne     zx_now
        or      r8d, 8
zx_now:
        mov     rax, rdi
        sub     rax, 8
        cmp     rax, 7
        ja      zx_nor
        or      r8d, 4
zx_nor:
        test    rsi, rsi
        jz      zx_force
        mov     rax, [rsi + O_KIND]
        cmp     rax, 3
        je      zx_mem
        mov     rax, [rsi + O_REG]
        cmp     rax, 8
        jb      zx_force
        cmp     rax, 15
        ja      zx_force
        or      r8d, 1
        jmp     zx_force
zx_mem:
        mov     rax, [rsi + O_MBASE]
        cmp     rax, 8
        jb      zx_nob
        cmp     rax, 15
        ja      zx_nob
        or      r8d, 1
zx_nob:
        mov     rax, [rsi + O_MIDX]
        cmp     rax, 8
        jb      zx_force
        cmp     rax, 15
        ja      zx_force
        or      r8d, 2
zx_force:
        cmp     qword [op1 + O_KIND], 1
        jne     zx_f2
        cmp     qword [op1 + O_W], 8
        jne     zx_f2
        cmp     qword [op1 + O_REG], 4
        jb      zx_f2
        cmp     qword [op1 + O_HB], 0
        jne     zx_f2
        or      r8d, 0x40
zx_f2:
        cmp     qword [op2 + O_KIND], 1
        jne     zx_emit
        cmp     qword [op2 + O_W], 8
        jne     zx_emit
        cmp     qword [op2 + O_REG], 4
        jb      zx_emit
        cmp     qword [op2 + O_HB], 0
        jne     zx_emit
        or      r8d, 0x40
zx_emit:
        test    r8d, r8d
        jz      zx_done
        cmp     qword [op1 + O_HB], 0
        jne     zx_hb
        cmp     qword [op2 + O_HB], 0
        jne     zx_hb
        or      r8d, 0x40
        mov     edi, r8d
        mput
zx_done:
        ret
zx_hb:
        lea     rsi, [err_hb]
        mov     edx, err_hb_len
        jmp     sa_err_whole
sa_hold:
        mov     rax, [src_base]
        cmp     rdi, rax
        jb      sa_h_copy
        add     rax, [src_len]
        cmp     rdi, rax
        jb      sa_h_out
sa_h_copy:
        mov     rax, [pool_base]
        add     rax, [pool_n]
        lea     rcx, [rax + rdx]
        cmp     rcx, [pool_end]
        ja      sa_h_full
        sub     rcx, [pool_base]
        mov     [pool_n], rcx
        push    rsi
        mov     rsi, rdi
        mov     rdi, rax
        push    rdi
        mov     rcx, rdx
        rep movsb
        pop     rax
        pop     rsi
        mov     rdi, rax
sa_h_out:
        ret
sa_h_full:
        lea     rsi, [err_full]
        mov     edx, err_full_len
        jmp     sa_err_line
sa_fix:
        push    rax
        push    rcx
        call    sa_hold
        pop     rcx
        pop     rax
        mov     rsi, [fwd_base]
        mov     rax, [fwd_n]
        shl     rax, 6
        add     rsi, rax
        mov     [rsi], rdi
        mov     [rsi + 8], rdx
        mov     [rsi + 16], rcx
        movzx   rax, byte [sect]
        mov     [rsi + 24], rax
        mov     [rsi + 32], r8
        mov     [rsi + 40], r9
        mov     [rsi + 56], r13
        mov     qword [rsi + 48], 0
        mov     rax, [fwd_n]
        inc     rax
        mov     [fwd_n], rax
        cmp     r8, 5
        ja      fx_not_branch
        cmp     r8, 4
        jb      fx_not_branch
        inc     qword [relax_n]
fx_not_branch:
        cmp     rax, [fwd_max]
        jae     sa_fwd_grow
        ret
sa_fwd_grow:
        mov     esi, dword [fwd_max]
        shl     esi, 7
        mov     [fwd_new], rsi
        mov     eax, SYS_mmap
        xor     edi, edi
        mov     edx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        syscall
        cmp     rax, 0
        jl      sa_full
        mov     rsi, [fwd_base]
        mov     rdi, rax
        mov     [fwd_base], rax
        mov     rcx, [fwd_n]
        shl     rcx, 3
        rep     movsq
        mov     rax, [fwd_new]
        shr     rax, 6
        mov     [fwd_max], rax
        ret
sa_sym_fix:
        movzx   r8d, dil
        call    sa_here
        mov     rcx, rax
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        mov     r9, [rsi + O_MDSP]
        call    sa_fix
        m_pad4
        ret
sa_sym_fix_d:
        movzx   r8d, dil
        call    sa_here
        mov     rcx, rax
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        call    sa_fix
        m_pad4
        ret
sa_disp:
        push    r12
        mov     r12, rsi
        mov     rax, [r12 + O_RIP]
        test    rax, rax
        jz      zd_plain
        cmp     qword [r12 + O_SYM], 0
        je      zd_plain
        mov     r9, [r12 + O_MDSP]
        mov     rsi, r12
        mov     edi, 1
        call    sa_sym_fix_d
        pop     r12
        ret
zd_plain:
        cmp     qword [r12 + O_SYM], 0
        je      zd_imm
        mov     r9, [r12 + O_MDSP]
        mov     rsi, r12
        mov     edi, 2
        call    sa_sym_fix_d
        pop     r12
        ret
zd_imm:
        mov     rdi, [r12 + O_MDSP]
        call    sa_ck_sext
        call    sa_putd4
        pop     r12
        ret
sa_modrm:
        push    r12
        push    rbp
        mov     r12, rsi
        mov     rbp, rdi
        mov     rax, [r12 + O_KIND]
        cmp     rax, 3
        je      zm_mem
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 0xc0
        mov     rcx, [r12 + O_REG]
        and     rcx, 7
        or      rax, rcx
        mov     edi, eax
        mput
        jmp     zm_done
zm_mem:
        mov     rax, [r12 + O_RIP]
        test    rax, rax
        jz      zm_base
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 5
        mov     edi, eax
        mput
        mov     rsi, r12
        call    sa_disp
        jmp     zm_done
zm_base:
        mov     rax, [r12 + O_MBASE]
        cmp     rax, -1
        jne     zm_have_base
        cmp     qword [r12 + O_MIDX], -1
        jne     zm_sib
        jmp     zm_abs
zm_have_base:
        mov     rcx, [r12 + O_MIDX]
        cmp     rcx, -1
        jne     zm_sib
        mov     r8, rax
        and     r8, 7
        cmp     qword [r12 + O_SYM], 0
        jne     zm_d32
        mov     rdx, [r12 + O_MDSP]
        cmp     r8, 4
        je      zm_sib
        cmp     r8, 5
        jne     zm_pick
        test    rdx, rdx
        jz      zm_d8
zm_pick:
        test    rdx, rdx
        jz      zm_d0
        cmp     rdx, -128
        jl      zm_d32
        cmp     rdx, 127
        jg      zm_d32
zm_d8:
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 0x40
        or      rax, r8
        mov     edi, eax
        mput
        mov     rdi, [r12 + O_MDSP]
        mput
        jmp     zm_done
zm_d0:
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, r8
        mov     edi, eax
        mput
        jmp     zm_done
zm_d32:
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 0x80
        or      rax, r8
        mov     edi, eax
        mput
        mov     rsi, r12
        call    sa_disp
        jmp     zm_done
zm_sib:
        mov     rax, [r12 + O_MBASE]
        mov     rcx, [r12 + O_MIDX]
        mov     rdx, [r12 + O_MDSP]
        xor     r8d, r8d
        cmp     rax, -1
        je      zm_sib_mod
        mov     r8, rax
        and     r8, 7
zm_sib_mod:
        xor     r9d, r9d
        cmp     rax, -1
        je      zm_sib_mod0
        cmp     qword [r12 + O_SYM], 0
        jne     zm_sib_big
        test    rdx, rdx
        jnz     zm_sib_disp
        cmp     r8, 5
        je      zm_sib_d8
        jmp     zm_sib_pick
zm_sib_disp:
        cmp     rdx, -128
        jl      zm_sib_big
        cmp     rdx, 127
        jg      zm_sib_big
zm_sib_d8:
        mov     r9, 0x40
        jmp     zm_sib_pick
zm_sib_big:
        mov     r9, 0x80
        jmp     zm_sib_pick
zm_sib_mod0:
        xor     r9d, r9d
zm_sib_pick:
        mov     r10, [r12 + O_MDSP]
        xor     r11d, r11d
        cmp     qword [r12 + O_MIDX], -1
        jne     zm_sib_go
        cmp     rax, -1
        jne     zm_sib_go
        mov     r11, 1
zm_sib_go:
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 4
        or      rax, r9
        test    r11, r11
        jz      zm_sib_put
        or      rax, 0
zm_sib_put:
        mov     edi, eax
        mput
        mov     rax, [r12 + O_MSCL]
        cmp     rax, 8
        jne     zm_sc4
        mov     rdx, 3
        jmp     zm_sc
zm_sc4:
        cmp     rax, 4
        jne     zm_sc2
        mov     rdx, 2
        jmp     zm_sc
zm_sc2:
        cmp     rax, 2
        jne     zm_sc1
        mov     rdx, 1
        jmp     zm_sc
zm_sc1:
        xor     edx, edx
zm_sc:
        mov     [o_sc], rdx
        mov     rax, rdx
        shl     rax, 6
        mov     rcx, [r12 + O_MIDX]
        cmp     rcx, -1
        je      zm_no_index
        and     rcx, 7
        shl     rcx, 3
        or      rax, rcx
        jmp     zm_base_bits
zm_no_index:
        or      rax, 0x20
zm_base_bits:
        mov     rcx, [r12 + O_MBASE]
        cmp     rcx, -1
        je      zm_base_none
        and     rcx, 7
        or      rax, rcx
        jmp     zm_sib_emit
zm_base_none:
        or      rax, 5
zm_sib_emit:
        mov     edi, eax
        push    rax
        mput
        pop     rax
        cmp     qword [r12 + O_MBASE], -1
        je      zm_sib_full
        test    r9, r9
        jz      zm_done
        cmp     r9, 0x80
        je      zm_sib_d32
        mov     edi, [r12 + O_MDSP]
        mput
        jmp     zm_done
zm_sib_d32:
        mov     rsi, r12
        call    sa_disp
        jmp     zm_done
zm_sib_full:
        mov     rsi, r12
        call    sa_disp
        jmp     zm_done
zm_abs:
        cmp     qword [r12 + O_SYM], 0
        jne     zm_abs_sib
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 5
        mov     edi, eax
        mput
        mov     r9, [r12 + O_MDSP]
        call    sa_here
        mov     rcx, rax
        xor     edi, edi
        xor     edx, edx
        mov     r8d, 7
        call    sa_fix
        m_pad4
        jmp     zm_done
zm_abs_sib:
        mov     rax, rbp
        and     rax, 7
        shl     rax, 3
        or      rax, 4
        mov     edi, eax
        mput
        mov     edi, 0x25
        mput
        mov     rsi, r12
        call    sa_disp
zm_done:
        pop     rbp
        pop     r12
        ret
sa_eqw:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jz      zw_ok
        mov     rdx, [op2 + O_W]
        test    rdx, rdx
        jz      zw_ok
        cmp     rax, rdx
        jne     es_bad
zw_ok:
        ret
sa_branch_num:
        test    r8b, r8b
        jz      bn_no
        cmp     byte [sect], 0
        jne     bn_no
        mov     r9, [rsi + O_IMM]
        cmp     r9, TEXT_ORG
        jb      bn_no
        call    sa_here
        add     rax, 2
        add     rax, TEXT_ORG
        mov     r10, r9
        sub     r10, rax
        cmp     r10, 127
        jg      bn_no
        cmp     r10, -128
        jl      bn_no
        mov     edi, r8d
        mput
        call    sa_here
        mov     rcx, rax
        xor     edi, edi
        xor     edx, edx
        mov     r8d, 8
        call    sa_fix
        mov     edi, r10d
        mput
        stc
        ret
bn_no:
        clc
        ret
sa_pickw:
        cmp     qword [op1 + O_KIND], 2
        je      zk_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     zk_have
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     zk_have
        lea     rsi, [err_size]
        mov     edx, err_size_len
        jmp     sa_err_line
zk_bad:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        jmp     sa_err_line
zk_have:
        mov     qword [o_w], rax
        ret
sa_insn:
        mov     qword [o_a32], 0
        mov     qword [o_aw], 0
        mov     byte [o_ripw], 0
        mov     qword [op2 + O_KIND], 0
        mov     qword [op3 + O_KIND], 0
        lea     rdi, [op1]
        call    sa_operand
        mskip
        cmp     byte [r13], ','
        jne     si_scan
        inc     r13
        lea     rdi, [op2]
        call    sa_operand
        mskip
        cmp     byte [r13], ','
        jne     si_scan
        inc     r13
        lea     rdi, [op3]
        call    sa_operand
        mskip
si_scan:
        mov     [line_arg], r13
        mov     rbp, [mn_key]
        mov     rdx, [mn_len]
si_hash:
        mov     rax, rbp
        mov     rcx, 3925094386898075157
        imul    rax, rcx
        shr     rax, 56
        lea     rax, [rax + rax*2]
        shl     rax, 2
        lea     rcx, [sa_idx + rax]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      zi_none
zi_cand:
        movzx   eax, word [rcx]
        lea     rsi, [tbl + rax]
        cmp     rbp, [rsi]
        jne     zi_next
        movzx   eax, byte [rsi + 8]
        cmp     rax, [mn_len]
        je      zi_found
zi_next:
        add     rcx, 2
        dec     edx
        jnz     zi_cand
        jmp     zi_none
zi_found:
        movzx   eax, byte [rsi + 9]
        movzx   ecx, byte [rsi + 10]
        lea     rdi, [rsi + 11]
        mov     r8, [rdi]
        mov     [tb_bytes], r8
        movzx   r8d, byte [rsi + 17]
        mov     [tb_slash], r8
        movzx   r8d, byte [rsi + 18]
        mov     [tb_alt], r8
        mov     [tb_fam], rax
        mov     [tb_n], rcx
        jmp     si_dispatch
si_dispatch:
        movzx   r8d, byte [fam_ops + rax]
        xor     edx, edx
        cmp     qword [op1 + O_KIND], 0
        je      si_have
        inc     edx
        cmp     qword [op2 + O_KIND], 0
        je      si_have
        inc     edx
        cmp     qword [op3 + O_KIND], 0
        je      si_have
        inc     edx
si_have:
        mov     ecx, r8d
        and     ecx, 15
        cmp     edx, ecx
        jb      st_err_args
        shr     r8d, 4
        cmp     edx, r8d
        ja      st_err_args
si_go:
        cmp     rax, VEX_FAM
        je      si_vec
        cmp     qword [op1 + O_KIND], 4
        jae     es_bad
        cmp     qword [op2 + O_KIND], 4
        jae     es_bad
        cmp     qword [op3 + O_KIND], 4
        jae     es_bad
si_vec:
        mov     rdx, sa_famtbl
        jmp     qword [rdx + rax*8]
zi_none:
        jmp     pp_stmt
zi_data:
        mov     r13, [line_beg]
        call    sa_skip
        call    sa_word
        call    sa_skip
        cmp     r13, r12
        jae     zi_none_err
        call    sa_word
        cmp     rax, 2
        jne     zi_none_err
        mov     rsi, r13
        sub     rsi, rax
        mov     r9d, 1
        mov     cx, [rsi]
        cmp     cx, 'db'
        je      zi_none_data
        mov     r9d, 2
        cmp     cx, 'dw'
        je      zi_none_data
        mov     r9d, 4
        cmp     cx, 'dd'
        je      zi_none_data
        mov     r9d, 8
        cmp     cx, 'dq'
        jne     zi_none_err
zi_none_data:
        mov     rdi, [mn_ptr]
        mov     rdx, [mn_len]
        push    r9
        call    sa_sym_define
        pop     r11
        mov     byte [line_ok], 0
        jmp     sa_d_bytes
zi_none_err:
        lea     rsi, [err_insn]
        mov     edx, err_insn_len
        call    sa_err_put
        mov     rsi, [mn_ptr]
        mov     rdx, [mn_len]
        call    sa_err_put
        lea     rsi, [err_nl]
        mov     edx, 1
        jmp     sa_err_tail
sa_e_none:
        lea     rsi, [tb_bytes]
        xor     rcx, rcx
ze_loop:
        cmp     rcx, [tb_n]
        jae     ze_done
        movzx   edi, byte [rsi + rcx]
        push    rcx
        push    rsi
        mput
        pop     rsi
        pop     rcx
        inc     rcx
        jmp     ze_loop
ze_done:
        ret
sa_e_one:
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, [tb_bytes]
        cmp     rax, 8
        jne     ze_op
        mov     rcx, [tb_n]
        cmp     rcx, 2
        jb      ze_op
        shr     rdi, 8
ze_op:
        movzx   edi, dil
        m_form  [tb_slash], op1
sa_e_arith:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      ea_imm
        mov     rax, [op1 + O_KIND]
        cmp     rax, 2
        je      ea_acc
        call    sa_eqw
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, [tb_bytes]
        shr     rdi, 24
        cmp     rax, 8
        jne     ea_rr
        dec     rdi
ea_rr:
        cmp     qword [op2 + O_KIND], 3
        je      ea_rr_mem
        movzx   edi, dil
        m_form  [op2 + O_REG], op1
ea_rr_mem:
        add     dil, 2
        movzx   edi, dil
        m_form  [op1 + O_REG], op2
        align 16                            ; a hot loop: on a line of its own
ea_acc:
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, [tb_bytes]
        shr     rdi, 24
        add     rdi, 4
        cmp     rax, 8
        jne     ea_acc_go
        dec     rdi
ea_acc_go:
        movzx   edi, dil
        m_head_acc
        cmp     qword [op2 + O_SYM], 0
        jne     ea_acc_sym
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putimm
ea_acc_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op2]
        mov     edi, 2
        jmp     sa_sym_fix
ea_imm:
        call    sa_pickw
        mov     rax, [o_w]
        cmp     qword [op2 + O_SYM], 0
        jne     ea_imm_ck
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      ea_imm_ck
        mov     r8, [op2 + O_NEG]
        mov     ecx, eax
        cmp     rax, 64
        jne     ea_imm_ckb
        call    sa_ck_sext
        jmp     ea_imm_ck
ea_imm_ckb:
        call    sa_ck_val
ea_imm_ck:
        mov     rax, [o_w]
        cmp     rax, 8
        je      ea_i8
        cmp     qword [op2 + O_SYM], 0
        jne     ea_i32
        mov     rcx, [op2 + O_IMM]
        cmp     rax, 16
        jne     ea_fit32
        movsx   rcx, cx
        jmp     ea_fit
ea_fit32:
        cmp     rax, 32
        jne     ea_fit
        movsxd  rcx, ecx
ea_fit:
        cmp     rcx, 127
        jg      ea_i32
        cmp     rcx, -128
        jl      ea_i32
        mov     rdi, [tb_bytes]
        shr     rdi, 16
        movzx   edi, dil
        m_form_ib
        ret
ea_i32:
        cmp     qword [op1 + O_KIND], 1
        jne     ea_i32_go
        cmp     qword [op1 + O_REG], 0
        jne     ea_i32_go
        jmp     ea_acc
ea_i32_go:
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        movzx   edi, dil
        m_form_more  [tb_slash], op1
        cmp     qword [op2 + O_SYM], 0
        jne     ea_i32_sym
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putimm
ea_i32_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op2]
        mov     edi, 2
        jmp     sa_sym_fix
ea_i8:
        cmp     qword [op2 + O_SYM], 0
        jne     sa_range
        cmp     qword [op1 + O_KIND], 1
        jne     ea_i8_go
        cmp     qword [op1 + O_REG], 0
        jne     ea_i8_go
        cmp     qword [op2 + O_SYM], 0
        je      ea_acc
ea_i8_go:
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        m_form_ib
        ret
sa_e_rel:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 2
        je      er_distance
        cmp     rax, 3
        jne     er_reg
        cmp     qword [op1 + O_W], 64
        jne     es_nosize
er_reg:
        mov     qword [o_w], 32
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        movzx   edi, dil
        m_form  [tb_slash], op1
er_distance:
        cmp     qword [op1 + O_SYM], 0
        jne     er_dist_sym
        movzx   r8d, byte [tb_bytes]
        cmp     r8d, 0xe9
        je      er_dist_jmp
        xor     r8d, r8d
        jmp     er_dist_try
er_dist_jmp:
        add     r8d, 2
er_dist_try:
        lea     rsi, [op1]
        call    sa_branch_num
        jc      er_dist_done
        jmp     er_plain
er_dist_done:
        ret
er_dist_sym:
        lea     rsi, [op1]
        call    sa_name_look
        jnc     er_dist_open
        cmp     byte [tb_bytes], 0xe9
        jne     er_dist_call
        mov     edi, 0xeb
        call    sa_try_short
        jc      er_dist_done
        mov     edi, 0xe9
        mput
        lea     rsi, [op1]
        mov     edi, r8d
        call    sa_known
        ret
er_dist_call:
        mov     edi, 0xe8
        mput
        lea     rsi, [op1]
        mov     edi, 12
        call    sa_known
        ret
er_dist_open:
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        mput
        call    sa_here
        mov     rcx, rax
        lea     rsi, [op1]
        mov     rdi, [rsi + O_SYM]
        mov     rdx, [rsi + O_SYML]
        mov     r8, 4
        cmp     byte [tb_bytes], 0xe9
        je      er_tagged
        mov     r8, 1
er_tagged:
        mov     r9, [rsi + O_MDSP]
        call    sa_fix
        m_pad4
        ret
er_plain:
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        mput
        jmp     sa_num_dist
sa_num_dist:
        mov     r9, [op1 + O_IMM]
        call    sa_here
        mov     rcx, rax
        xor     edi, edi
        xor     edx, edx
        mov     r8d, 7
        call    sa_fix
        m_pad4
        ret
sa_e_mov:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      mv_reg_dst
        cmp     rax, 3
        je      mv_mem_dst
        jmp     es_bad
mv_reg_dst:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      em_val_reg
        cmp     rax, 3
        je      em_load_from_mem
        cmp     rax, 1
        je      em_store
        ret
mv_mem_dst:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      em_val_mem_sel
        cmp     rax, 1
        je      em_store
        ret
em_load_from_mem:
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, 0x8b
        cmp     rax, 8
        jne     em_load_go
        mov     rdi, 0x8a
em_load_go:
        m_form  [op1 + O_REG], op2
em_store:
        call    sa_eqw
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, 0x89
        cmp     rax, 8
        jne     em_store_go
        mov     rdi, 0x88
em_store_go:
        m_form  [op2 + O_REG], op1
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      em_val_reg
em_val_mem_sel:
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, 0xc7
        cmp     rax, 8
        jne     em_val_mem_go
        mov     rdi, 0xc6
em_val_mem_go:
        m_form_more  0, op1
        jmp     em_val_tail
em_val_reg:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     em_val_reg_w
        mov     rax, 32
em_val_reg_w:
        mov     qword [o_w], rax
        cmp     rax, 64
        je      em_val_64
        cmp     rax, 8
        je      em_val_reg8
        call    sa_size_pfx
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     rdi, [op1 + O_REG]
        and     rdi, 7
        add     rdi, 0xb8
        mput
        jmp     em_val_tail
em_val_reg8:
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     rdi, [op1 + O_REG]
        and     rdi, 7
        add     rdi, 0xb0
        mput
        jmp     em_val_tail
em_val_64:
        cmp     qword [op1 + O_SYM], 0
        jne     em_val_64_c7
        mov     rax, [op2 + O_IMM]
        cmp     rax, 0x7fffffff
        jg      em_val_64_b8
        cmp     rax, -0x80000000
        jl      em_val_64_b8
em_val_64_c7:
        mov     qword [o_w], 64
        mov     edi, 0xc7
        m_form_more  0, op1
        jmp     em_val_tail
em_val_64_b8:
        mov     qword [o_w], 64
        call    sa_size_pfx
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     rdi, [op1 + O_REG]
        and     rdi, 7
        add     rdi, 0xb8
        mput
        cmp     qword [op2 + O_SYM], 0
        jne     em_val_64_sym
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putq
em_val_64_sym:
        lea     rsi, [op2]
        mov     edi, 3
        jmp     sa_sym_fix
em_val_tail:
        cmp     qword [op2 + O_SYM], 0
        jne     em_val_sym
        cmp     qword [o_w], 64
        je      em_val_q
        cmp     qword [o_w], 8
        je      em_val_b
        cmp     qword [o_w], 16
        je      em_val_w
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 32
        jz      sa_putd4
        mov     r8, [op2 + O_NEG]
        mov     ecx, 32
        call    sa_ck_val
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putd4
em_val_q:
        mov     rdi, [op2 + O_IMM]
        call    sa_ck_sext
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putd4
em_val_w:
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 16
        jz      em_val_w_go
        mov     r8, [op2 + O_NEG]
        mov     ecx, 16
        call    sa_ck_val
        mov     rdi, [op2 + O_IMM]
em_val_w_go:
        push    rdi
        mput
        pop     rdi
        shr     rdi, 8
        mput
        ret
em_val_b:
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      em_val_b_go
        mov     r8, [op2 + O_NEG]
        mov     ecx, 8
        call    sa_ck_val
        mov     rdi, [op2 + O_IMM]
em_val_b_go:
        mput
        ret
em_val_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op2]
        mov     edi, 2
        jmp     sa_sym_fix
sa_e_test:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      et_imm
        call    sa_pickw
        mov     rax, [o_w]
        mov     rdi, 0x85
        cmp     rax, 8
        jne     et_rr
        mov     rdi, 0x84
et_rr:
        call    sa_eqw
        cmp     qword [op2 + O_KIND], 3
        je      et_rr_mem
        m_form  [op2 + O_REG], op1
et_rr_mem:
        m_form  [op1 + O_REG], op2
et_imm:
        call    sa_pickw
        mov     rax, [o_w]
        cmp     qword [op2 + O_SYM], 0
        jne     et_imm_ck
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      et_imm_ck
        mov     r8, [op2 + O_NEG]
        mov     ecx, eax
        cmp     rax, 64
        jne     et_imm_ckb
        call    sa_ck_sext
        jmp     et_imm_ck
et_imm_ckb:
        call    sa_ck_val
et_imm_ck:
        mov     rax, [o_w]
        cmp     qword [op1 + O_KIND], 1
        jne     et_long
        cmp     qword [op1 + O_REG], 0
        jne     et_long
        mov     rdi, 0xa9
        cmp     rax, 8
        jne     et_acc
        mov     rdi, 0xa8
et_acc:
        movzx   edi, dil
        m_head_acc
        cmp     qword [op2 + O_SYM], 0
        jne     et_acc_sym
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putimm
et_acc_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op2]
        mov     edi, 2
        jmp     sa_sym_fix
et_long:
        mov     rdi, 0xf7
        cmp     rax, 8
        jne     et_i
        mov     rdi, 0xf6
et_i:
        m_form_more  0, op1
        cmp     qword [op2 + O_SYM], 0
        jne     et_i_sym
        mov     rdi, [op2 + O_IMM]
        jmp     sa_putimm
et_i_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op2]
        mov     edi, 2
        jmp     sa_sym_fix
sa_e_pp:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      ep_reg
        cmp     rax, 3
        je      ep_mem
        movzx   eax, byte [tb_bytes]
        and     eax, 0xf8
        cmp     eax, 0x50
        jne     es_bad
        cmp     qword [op1 + O_SYM], 0
        jne     ep_v32
        mov     rax, [op1 + O_IMM]
        cmp     rax, 127
        jg      ep_v32
        cmp     rax, -128
        jl      ep_v32
        mov     edi, 0x6a
        mput
        mov     rdi, [op1 + O_IMM]
        mput
        ret
ep_v32:
        mov     edi, 0x68
        mput
        cmp     qword [op1 + O_SYM], 0
        jne     ep_v32_sym
        mov     rdi, [op1 + O_IMM]
        call    sa_ck_sext
        mov     rdi, [op1 + O_IMM]
        jmp     sa_putd4
ep_v32_sym:
        lea     rsi, [op1]
        mov     edi, 2
        jmp     sa_sym_fix
ep_reg:
        mov     rax, [op1 + O_REG]
        cmp     rax, 8
        jb      ep_rgo
        mov     edi, 0x41
        mput
ep_rgo:
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        mov     rax, [op1 + O_REG]
        and     rax, 7
        add     edi, eax
        mput
        ret
ep_mem:
        mov     rax, [op1 + O_W]
        cmp     rax, 16
        je      ep_mem_w
        test    rax, rax
        jz      es_nosize
        xor     eax, eax
ep_mem_w:
        mov     qword [o_w], rax
        mov     rdi, 0xff
        cmp     qword [tb_slash], 0
        jne     ep_mgo
        mov     rdi, 0x8f
ep_mgo:
        push    rdi
        mov     rdi, [tb_alt]
        lea     rsi, [op1]
        call    sa_rex
        pop     rdi
        mput
        mov     rdi, [tb_alt]
        lea     rsi, [op1]
        jmp     sa_modrm
sa_e_jcc:
        cmp     qword [op1 + O_KIND], 2
        jne     es_bad
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        sub     edi, 0x10
        mov     r8d, edi
        lea     rsi, [op1]
        cmp     qword [rsi + O_SYM], 0
        jne     ej_long
        call    sa_branch_num
        jc      ej_done
        lea     rsi, [op1]
        call    sa_name_look
        jnc     ej_long
        mov     edi, r8d
        call    sa_try_short
        jc      ej_done
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        mput
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        movzx   edi, dil
        mput
        lea     rsi, [op1]
        mov     edi, r8d
        call    sa_known
        ret
ej_long:
        mov     rdi, [tb_bytes]
        movzx   edi, dil
        mput
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        movzx   edi, dil
        mput
        call    sa_here
        mov     rcx, rax
        lea     rsi, [op1]
        mov     rdi, [rsi + O_SYM]
        test    rdi, rdi
        jz      sa_num_dist
        mov     rdx, [rsi + O_SYML]
        mov     r8, 4
        mov     r9, [rsi + O_MDSP]
        call    sa_fix
        m_pad4
ej_done:
        ret
sa_e_lea:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        cmp     qword [op2 + O_KIND], 3
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     el_w
        mov     rax, 64
el_w:
        mov     qword [o_w], rax
        mov     edi, 0x8d
        m_form  [op1 + O_REG], op2
sa_e_movx:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      es_bad
        cmp     rax, 3
        jne     ex_kind_ok
        cmp     qword [op2 + O_W], 0
        je      es_nosize
ex_kind_ok:
        mov     rax, [op2 + O_W]
        cmp     rax, 16
        ja      es_bad
        mov     rdx, [op1 + O_W]
        cmp     rdx, rax
        jbe     es_bad
        cmp     rax, 8
        je      ex_b
        mov     rdi, [tb_bytes]
        shr     rdi, 8
        jmp     ex_go
ex_b:
        mov     rdi, [tb_bytes]
ex_go:
        movzx   edi, dil
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     ex_w
        mov     rax, 32
ex_w:
        mov     qword [o_w], rax
        push    rdi
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x0f
        mput
        pop     rdi
        m_op_modrm  [op1 + O_REG], op2
sa_e_imul2:
        mov     rax, [op2 + O_KIND]
        test    rax, rax
        jz      ei2_one
        cmp     rax, 2
        jne     ei2_two
        lea     rdi, [op3]
        lea     rsi, [op2]
        mov     ecx, 16
        rep     movsq
        lea     rdi, [op2]
        lea     rsi, [op1]
        mov     ecx, 16
        rep     movsq
        jmp     sa_e_imul3
ei2_two:
        cmp     qword [op3 + O_KIND], 0
        jne     sa_e_imul3
        call    sa_eqw
        call    sa_pickw
        cmp     qword [o_w], 0
        jne     ei2_go
        mov     qword [o_w], 64
ei2_go:
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x0f
        mput
        mov     edi, 0xaf
        m_op_modrm  [op1 + O_REG], op2
ei2_one:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 2
        jne     ei2_one_ok
        cmp     qword [op1 + O_SYM], 0
        je      es_bad
ei2_one_ok:
        call    sa_pickw
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     ei2_one_w
        mov     rax, 64
ei2_one_w:
        mov     qword [o_w], rax
        call    sa_size_pfx
        mov     edi, 5
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0xf7
        mput
        mov     edi, 5
        lea     rsi, [op1]
        jmp     sa_modrm
sa_e_shift:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 2
        je      es_bad
        cmp     rax, 3
        jne     es_kind_ok
        cmp     qword [op1 + O_W], 0
        je      es_nosize
es_kind_ok:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 1
        je      es_cl
        cmp     rax, 2
        jne     es_bad
        mov     rcx, [op2 + O_IMM]
        movzx   ecx, cl
        cmp     ecx, 1
        jne     es_imm
es_one:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     es_one_w
        mov     rax, 32
es_one_w:
        mov     qword [o_w], rax
        mov     rdi, [tb_bytes]
        shr     rdi, 32
        cmp     rax, 8
        jne     es_one_go
        shr     rdi, 8
es_one_go:
        movzx   edi, dil
        m_form  [tb_slash], op1
es_imm:
        cmp     qword [op2 + O_SYM], 0
        jne     sa_range
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      es_imm_ck
        mov     r8, [op2 + O_NEG]
        mov     ecx, 8
        call    sa_ck_val
es_imm_ck:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     es_imm_w
        mov     rax, 32
es_imm_w:
        mov     qword [o_w], rax
        cmp     rax, 8
        jne     es_imm_64
        movzx   edi, byte [tb_bytes + 1]
        jmp     es_imm_p
es_imm_64:
        movzx   edi, byte [tb_bytes]
es_imm_p:
        m_form_ib
        ret
es_nosize:
        lea     rsi, [err_size]
        mov     edx, err_size_len
        jmp     sa_err_line
es_bad:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        jmp     sa_err_line
es_cl:
        cmp     qword [op2 + O_W], 8
        jne     es_bad
        cmp     qword [op2 + O_REG], 1
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     es_cl_w
        mov     rax, 32
es_cl_w:
        mov     qword [o_w], rax
        movzx   edi, byte [tb_bytes + 2]
        cmp     rax, 8
        jne     es_cl_go
        movzx   edi, byte [tb_bytes + 3]
es_cl_go:
        m_form  [tb_slash], op1
sa_e_setcc:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        jne     es_set_mem
        cmp     qword [op1 + O_W], 8
        jne     es_bad
        jmp     es_set_go
es_set_mem:
        cmp     rax, 3
        jne     es_bad
        cmp     qword [op1 + O_W], 0
        je      es_set_go
        cmp     qword [op1 + O_W], 8
        jne     es_bad
es_set_go:
        mov     qword [o_w], 8
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        mput
        movzx   edi, byte [tb_bytes + 1]
        mput
        xor     edi, edi
        lea     rsi, [op1]
        jmp     sa_modrm
sa_e_cmov:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        cmp     qword [op2 + O_KIND], 2
        je      es_bad
        call    sa_eqw
        call    sa_pickw
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x0f
        mput
        movzx   edi, byte [tb_bytes + 1]
        m_op_modrm  [op1 + O_REG], op2
sa_e_imul3:
        call    sa_eqw
        call    sa_pickw
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     ei3_w
        mov     rax, 32
ei3_w:
        mov     qword [o_w], rax
        cmp     rax, 8
        je      es_bad
        cmp     qword [op3 + O_SYM], 0
        jne     ei3_i32
        mov     rdi, [op3 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      ei3_pick
        mov     r8, [op3 + O_NEG]
        mov     ecx, eax
        cmp     rax, 64
        jne     ei3_ck
        call    sa_ck_sext
        jmp     ei3_pick
ei3_ck:
        call    sa_ck_val
ei3_pick:
        mov     rcx, [op3 + O_IMM]
        cmp     rax, 16
        jne     ei3_pick32
        movsx   rcx, cx
        jmp     ei3_small
ei3_pick32:
        cmp     rax, 32
        jne     ei3_small
        movsxd  rcx, ecx
ei3_small:
        cmp     rcx, 127
        jg      ei3_i32
        cmp     rcx, -128
        jl      ei3_i32
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x6b
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_modrm
        mov     rdi, [op3 + O_IMM]
        mput
        ret
ei3_i32:
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x69
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_modrm
        cmp     qword [op3 + O_SYM], 0
        jne     ei3_i32_sym
        mov     rdi, [op3 + O_IMM]
        cmp     qword [o_w], 16
        je      sa_putw
        jmp     sa_putd4
ei3_i32_sym:
        cmp     qword [o_w], 32
        jb      sa_range
        lea     rsi, [op3]
        mov     edi, 2
        jmp     sa_sym_fix
sa_e_int:
        cmp     qword [op1 + O_KIND], 2
        jne     es_bad
        cmp     qword [op1 + O_SYM], 0
        jne     es_bad
        mov     rdi, [op1 + O_IMM]
        cmp     rdi, 255
        ja      sa_range
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, [op1 + O_IMM]
        mput
        ret
sa_e_bt_r:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      sa_e_bt_i
        call    sa_eqw
        call    sa_pickw
        call    sa_size_pfx
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        mput
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        jmp     sa_modrm
sa_e_bt_i:
        cmp     qword [op2 + O_SYM], 0
        jne     sa_range
        mov     rdi, [op2 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      bt_i_ck
        mov     r8, [op2 + O_NEG]
        mov     ecx, 8
        call    sa_ck_val
bt_i_ck:
        call    sa_pickw
        call    sa_size_pfx
        mov     rdi, [tb_slash]
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        mput
        mov     edi, 0xba
        mput
        mov     rdi, [tb_slash]
        lea     rsi, [op1]
        call    sa_modrm
        mov     rdi, [op2 + O_IMM]
        mput
        ret
sa_e_0f2:
        movzx   r9d, byte [tb_bytes + 1]
        cmp     r9d, 4
        je      e0f_shld
        cmp     r9d, 1
        je      e0f_rm_reg
        cmp     r9d, 2
        je      e0f_rm_only
        cmp     r9d, 3
        je      e0f_mem_reg
        cmp     r9d, 5
        je      e0f_one_rm
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      es_bad
        test    rax, rax
        jz      es_bad
        call    sa_eqw
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     e0f_r_w
        mov     rax, 32
e0f_r_w:
        cmp     rax, 8
        je      es_bad
        cmp     qword [op3 + O_KIND], 0
        jne     es_bad
        mov     qword [o_w], rax
        movzx   edi, byte [tb_bytes]
        mov     r10, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_0f_head
        m_op_modrm  [op1 + O_REG], op2
e0f_rm_reg:
        cmp     qword [op2 + O_KIND], 1
        jne     es_bad
        cmp     qword [op1 + O_KIND], 2
        je      es_bad
        call    sa_eqw
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     e0f_x_w
        mov     rax, 32
e0f_x_w:
        cmp     qword [op3 + O_KIND], 0
        jne     es_bad
        mov     qword [o_w], rax
        movzx   edi, byte [tb_bytes]
        cmp     rax, 8
        jne     e0f_x_pre
        movzx   edi, byte [tb_bytes + 3]
e0f_x_pre:
        mov     r10, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_0f_head
        m_op_modrm  [op2 + O_REG], op1
e0f_mem_reg:
        cmp     qword [op2 + O_KIND], 1
        jne     es_bad
        cmp     qword [op1 + O_KIND], 3
        jne     es_bad
        call    sa_eqw
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     e0f_m_w
        mov     rax, 32
e0f_m_w:
        cmp     qword [op3 + O_KIND], 0
        jne     es_bad
        cmp     rax, 16
        jbe     es_bad
        mov     qword [o_w], rax
        movzx   edi, byte [tb_bytes]
        mov     r10, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_0f_head
        m_op_modrm  [op2 + O_REG], op1
e0f_rm_only:
        cmp     qword [op1 + O_KIND], 3
        jne     es_bad
        mov     rax, [op1 + O_W]
        movzx   ecx, byte [tb_bytes + 5]
        test    ecx, ecx
        jz      e0f_c_wide
        cmp     ecx, 1
        jne     e0f_c_chk
        test    rax, rax
        jz      e0f_c_wide
        jmp     es_bad
e0f_c_chk:
        test    rax, rax
        jz      e0f_c_wide
        cmp     rax, rcx
        jne     es_bad
e0f_c_wide:
        cmp     qword [op2 + O_KIND], 0
        jne     es_bad
        movzx   edi, byte [tb_bytes + 2]
        test    edi, edi
        jz      e0f_c_nomp
        mput
e0f_c_nomp:
        mov     r10, [tb_slash]
        lea     rsi, [op1]
        call    sa_0f_head_only
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, [tb_slash]
        lea     rsi, [op1]
        jmp     sa_modrm
e0f_one_rm:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      e0f_o_reg
        cmp     rax, 3
        jne     es_bad
        test    byte [tb_bytes + 3], 1
        jz      es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jz      es_bad
        jmp     e0f_o_have
e0f_o_reg:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     e0f_o_have
        mov     rax, 32
e0f_o_have:
        cmp     rax, 8
        je      es_bad
        movzx   ecx, byte [tb_bytes + 5]
        test    ecx, ecx
        jz      e0f_o_go
        cmp     rax, rcx
        jb      es_bad
e0f_o_go:
        mov     qword [o_w], rax
        cmp     qword [op2 + O_KIND], 0
        jne     es_bad
        test    byte [tb_bytes + 3], 2
        jz      e0f_o_keep
        mov     qword [o_w], 32
e0f_o_keep:
        call    sa_size_pfx
        movzx   edi, byte [tb_bytes + 2]
        test    edi, edi
        jz      e0f_o_nomp
        mput
e0f_o_nomp:
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        mput
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, [tb_slash]
        lea     rsi, [op1]
        jmp     sa_modrm
e0f_shld:
        cmp     qword [op2 + O_KIND], 1
        jne     es_bad
        cmp     qword [op1 + O_KIND], 2
        je      es_bad
        cmp     qword [op3 + O_KIND], 0
        je      es_bad
        call    sa_eqw
        call    sa_pickw
        mov     rax, [o_w]
e0f_s_w:
        cmp     rax, 8
        je      es_bad
        mov     qword [o_w], rax
        movzx   edi, byte [tb_bytes]
        cmp     qword [op3 + O_KIND], 1
        jne     e0f_s_imm
        cmp     qword [op3 + O_W], 8
        jne     es_bad
        cmp     qword [op3 + O_REG], 1
        jne     es_bad
        movzx   edi, byte [tb_bytes + 3]
        mov     r10, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_0f_head
        mput
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        jmp     sa_modrm
e0f_s_imm:
        cmp     qword [op3 + O_SYM], 0
        jne     sa_range
        mov     rdi, [op3 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      e0f_s_go
        mov     r8, [op3 + O_NEG]
        mov     ecx, 8
        call    sa_ck_val
e0f_s_go:
        movzx   edi, byte [tb_bytes]
        mov     r10, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_0f_head
        mput
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_modrm
        mov     rdi, [op3 + O_IMM]
        mput
        ret
sa_0f_head:
        movzx   eax, byte [tb_bytes + 2]
        push    rdi
        push    rax
        call    sa_size_pfx
        pop     rax
        test    eax, eax
        jz      e0f_h_nomp
        mov     edi, eax
        mput
e0f_h_nomp:
        pop     rdi
        push    rdi
        mov     rdi, r10
        call    sa_rex
        mov     edi, 0x0f
        mput
        pop     rdi
        ret
sa_0f_head_only:
        mov     rdi, r10
        call    sa_rex
        mov     edi, 0x0f
        mput
        ret
sa_e_movsxd:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        cmp     qword [op1 + O_W], 64
        jne     es_bad
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      es_bad
        mov     rcx, [op2 + O_W]
        test    rcx, rcx
        jz      exd_w_ok
        cmp     rcx, 32
        jne     es_bad
exd_w_ok:
        mov     qword [o_w], 64
        mov     rax, [op1 + O_W]
        test    rax, rax
        jz      exd_go
        mov     qword [o_w], rax
exd_go:
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x63
        m_op_modrm  [op1 + O_REG], op2
sa_e_ret:
        cmp     qword [op1 + O_KIND], 0
        jne     re_imm
        mov     edi, 0xc3
        mput
        ret
re_imm:
        cmp     qword [op1 + O_KIND], 2
        jne     es_bad
        cmp     qword [op1 + O_SYM], 0
        jne     es_bad
        mov     rdi, [op1 + O_IMM]
        cmp     rdi, 0xffff
        ja      sa_range
        test    rdi, rdi
        jnz     re_imm_go
        mov     edi, 0xc3
        mput
        ret
re_imm_go:
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, [op1 + O_IMM]
        push    rdi
        mput
        pop     rdi
        shr     rdi, 8
        mput
        ret
sa_e_nop:
        cmp     qword [op1 + O_KIND], 0
        jne     en_long
        mov     edi, 0x90
        mput
        ret
en_long:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      en_kind_ok
        cmp     rax, 3
        jne     es_bad
en_kind_ok:
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     en_have
        mov     rax, 32
en_have:
        cmp     rax, 16
        jb      es_bad
        mov     [o_w], rax
        call    sa_size_pfx
        mov     rax, [o_w]
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        mput
        mov     edi, 0x1f
        mput
        xor     edi, edi
        lea     rsi, [op1]
        jmp     sa_modrm
sa_e_xchg:
        call    sa_eqw
        call    sa_pickw
        cmp     qword [op2 + O_KIND], 2
        je      es_bad
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        jne     ex_mem
        mov     rax, [op2 + O_KIND]
        cmp     rax, 1
        jne     ex_mem
        cmp     qword [o_w], 8
        je      ex_mem
        mov     rax, [op1 + O_REG]
        test    rax, rax
        jz      ex_acc
        mov     rax, [op2 + O_REG]
        test    rax, rax
        jnz     ex_mem
ex_acc:
        mov     rax, [op1 + O_REG]
        test    rax, rax
        jnz     ex_acc_one
        lea     rsi, [op2]
        jmp     ex_acc_two
ex_acc_one:
        lea     rsi, [op1]
ex_acc_two:
        mov     rax, [rsi + O_REG]
        mov     rdx, rax
        mov     rdi, rax
        call    sa_size_pfx
        xor     edi, edi
        call    sa_rex
        mov     rdi, rdx
        and     rdi, 7
        add     rdi, 0x90
        mput
        ret
ex_mem:
        mov     rax, [op2 + O_KIND]
        cmp     rax, 1
        jne     ex_store
        mov     rax, [op1 + O_KIND]
        cmp     rax, 1
        je      ex_store
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        mov     rax, rdi
        mov     rdx, rax
        call    sa_size_pfx
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x87
        cmp     qword [o_w], 8
        jne     ex_put_a
        mov     edi, 0x86
ex_put_a:
        mput
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        jmp     sa_modrm
ex_store:
        call    sa_size_pfx
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        mov     edi, 0x87
        cmp     qword [o_w], 8
        jne     ex_put_b
        mov     edi, 0x86
ex_put_b:
        m_op_modrm  [op1 + O_REG], op2
sa_e_bswap:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        cmp     qword [op2 + O_KIND], 0
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     bs_w
        mov     rax, 32
bs_w:
        cmp     rax, 16
        jbe     es_bad
        mov     qword [o_w], rax
        xor     edi, edi
        lea     rsi, [op1]
        call    sa_rex
        mov     edi, 0x0f
        call    sa_put
        mov     rdi, [op1 + O_REG]
        and     edi, 7
        add     edi, 0xc8
        call    sa_put
        ret
sa_e_loop:
        cmp     qword [op1 + O_KIND], 2
        jne     es_bad
        call    sa_here
        movzx   ecx, byte [tb_bytes + 1]
        add     rcx, 2
        add     rax, rcx
        add     rax, TEXT_ORG
        mov     r10, rax
        cmp     qword [op1 + O_SYM], 0
        jne     el_name
        mov     r9, [op1 + O_IMM]
        sub     r9, r10
        cmp     r9, 127
        jg      sa_range
        cmp     r9, -128
        jl      sa_range
        movzx   edi, byte [tb_bytes + 1]
        test    edi, edi
        jz      el_op
        mput
el_op:
        movzx   edi, byte [tb_bytes]
        mput
        mov     rdi, r9
        mput
        call    sa_here
        mov     rcx, rax
        sub     rcx, 1
        mov     r9, [op1 + O_IMM]
        xor     edi, edi
        xor     edx, edx
        mov     r8d, 8
        call    sa_fix
        ret
el_name:
        movzx   edi, byte [tb_bytes + 1]
        test    edi, edi
        jz      el_op2
        mput
el_op2:
        movzx   edi, byte [tb_bytes]
        mput
        xor     edi, edi
        mput
        call    sa_here
        mov     rcx, rax
        sub     rcx, 1
        mov     rdi, [op1 + O_SYM]
        mov     rdx, [op1 + O_SYML]
        mov     r9, [op1 + O_MDSP]
        mov     r8d, 10
        call    sa_fix
        ret
sa_e_0f38:
        movzx   r9d, byte [tb_bytes + 3]
        cmp     r9d, 1
        je      e38_crc
        cmp     r9d, 2
        je      e38_movbe
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      es_bad
        test    rax, rax
        jz      es_bad
        cmp     qword [op3 + O_KIND], 0
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     e38_0_w
        mov     rax, 32
e38_0_w:
        cmp     rax, 16
        jbe     es_bad
        mov     qword [o_w], rax
        mov     rcx, [op2 + O_W]
        test    rcx, rcx
        jz      e38_0_go
        cmp     rcx, rax
        jne     es_bad
e38_0_go:
        movzx   edi, byte [tb_bytes + 2]
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        call    e38_esc
        movzx   edi, byte [tb_bytes + 1]
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        jmp     sa_modrm
e38_crc:
        cmp     qword [op1 + O_KIND], 1
        jne     es_bad
        cmp     qword [op3 + O_KIND], 0
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     e38_c_d
        mov     rax, 32
e38_c_d:
        cmp     rax, 16
        jbe     es_bad
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      es_bad
        test    rax, rax
        jz      es_bad
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     e38_c_w
        cmp     qword [op2 + O_KIND], 1
        jne     es_bad
        mov     rax, 32
e38_c_w:
        cmp     rax, 8
        je      e38_c_byte
        movzx   ecx, byte [tb_bytes + 1]
        jmp     e38_c_go
e38_c_byte:
        movzx   ecx, byte [tb_bytes + 4]
e38_c_go:
        mov     qword [o_w], rax
        call    sa_size_pfx
        movzx   edi, byte [tb_bytes + 2]
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        call    e38_esc
        mov     edi, ecx
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        jmp     sa_modrm
e38_movbe:
        cmp     qword [op1 + O_KIND], 1
        jne     e38_m_store
        cmp     qword [op2 + O_KIND], 3
        jne     es_bad
        mov     rax, [op1 + O_W]
        test    rax, rax
        jnz     e38_m_lw
        mov     rax, 32
e38_m_lw:
        movzx   ecx, byte [tb_bytes + 1]
        jmp     e38_m_go
e38_m_store:
        cmp     qword [op1 + O_KIND], 3
        jne     es_bad
        cmp     qword [op2 + O_KIND], 1
        jne     es_bad
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     e38_m_sw
        mov     rax, 32
e38_m_sw:
        movzx   ecx, byte [tb_bytes + 4]
e38_m_go:
        cmp     rax, 8
        je      es_bad
        mov     qword [o_w], rax
        mov     rdx, [op1 + O_KIND]
        cmp     rdx, 3
        jne     e38_m_reg
        mov     rdx, [op1 + O_W]
        jmp     e38_m_chk
e38_m_reg:
        mov     rdx, [op2 + O_W]
e38_m_chk:
        test    rdx, rdx
        jz      e38_m_out
        cmp     rdx, rax
        jne     es_bad
e38_m_out:
        call    sa_size_pfx
        mov     rdi, [op1 + O_KIND]
        cmp     rdi, 1
        jne     e38_m_st_go
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        call    sa_rex
        call    e38_esc
        mov     edi, ecx
        mput
        mov     rdi, [op1 + O_REG]
        lea     rsi, [op2]
        jmp     sa_modrm
e38_m_st_go:
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        call    sa_rex
        call    e38_esc
        mov     edi, ecx
        mput
        mov     rdi, [op2 + O_REG]
        lea     rsi, [op1]
        jmp     sa_modrm
e38_esc:
        mov     edi, 0x0f
        mput
        movzx   edi, byte [tb_bytes]
        test    edi, edi
        jz      e38_noesc
        mput
e38_noesc:
        ret
sa_e_vex:
        mov     qword [vx_ib], 0
        movzx   eax, byte [tb_bytes + 3]
        cmp     rax, 2
        je      vx_shift
        cmp     rax, 3
        je      vx_movmsk
        movzx   eax, byte [tb_bytes + 1]
        mov     [vx_opc], rax
        xor     eax, eax
        mov     [vx_vvvv], rax
        mov     rax, [op1 + O_KIND]
        cmp     rax, 3
        je      vx_st
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        mov     rcx, [op1 + O_REG]
        mov     [vx_regf], rcx
        mov     r10, [op1 + O_W]
        mov     rax, [op2 + O_KIND]
        cmp     rax, 2
        je      vx_bad
        test    rax, rax
        jz      vx_bad
        cmp     rax, 3
        je      vx_src_place
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        mov     rcx, r10
        cmp     qword [tb_alt], 0
        je      vx_w_ok
        mov     rcx, 128
vx_w_ok:
        cmp     qword [op3 + O_KIND], 0
        jne     vx_three
        cmp     qword [op2 + O_W], rcx
        jne     vx_bad
        lea     rsi, [op2]
        jmp     vx_tail
vx_three:
        cmp     qword [op2 + O_W], rcx
        jne     vx_bad
        mov     rcx, [op2 + O_REG]
        mov     [vx_vvvv], rcx
        mov     rax, [op3 + O_KIND]
        cmp     rax, 3
        je      vx_rm
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        cmp     qword [op3 + O_W], r10
        jne     vx_bad
        lea     rsi, [op3]
        jmp     vx_tail
vx_src_place:
        mov     rax, [tb_alt]
        test    rax, rax
        jnz     vx_narrow
        mov     rax, [op2 + O_W]
        test    rax, rax
        jnz     vx_bad
        lea     rsi, [op2]
        jmp     vx_tail
vx_narrow:
        mov     rdx, [op2 + O_W]
        test    rdx, rdx
        jz      vx_narrow_go
        cmp     rdx, rax
        jne     vx_bad
vx_narrow_go:
        lea     rsi, [op2]
        jmp     vx_tail
vx_rm:
        mov     rax, [op3 + O_W]
        test    rax, rax
        jnz     vx_bad
        lea     rsi, [op3]
        jmp     vx_tail
vx_st:
        movzx   eax, byte [tb_bytes + 5]
        test    eax, eax
        jz      vx_bad
        mov     [vx_opc], rax
        mov     rax, [op2 + O_KIND]
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        mov     rcx, [op2 + O_REG]
        mov     [vx_regf], rcx
        mov     r10, [op2 + O_W]
        lea     rsi, [op1]
vx_tail:
        cmp     qword [o_a32], 0
        je      vx_pfx
        mov     edi, 0x67
        mput
vx_pfx:
        mov     rdi, rsi
        call    vx_rxb
        mov     rcx, [vx_regf]
        shr     rcx, 3
        and     ecx, 1
        xor     ecx, 1
        shl     ecx, 7
        mov     r11d, r8d
        and     r11d, 3
        xor     r11d, 3
        shl     r11d, 5
        or      r11d, r9d
        or      r11d, ecx
        mov     rax, [vx_vvvv]
        not     eax
        and     eax, 15
        shl     eax, 3
        cmp     r10, 256
        jne     vx_nol
        or      eax, 4
vx_nol:
        movzx   edx, byte [tb_bytes + 2]
        and     edx, 3
        or      eax, edx
        cmp     r9d, 1
        jne     vx_three_byte
        test    r8d, r8d
        jnz     vx_three_byte
        or      eax, ecx
        mov     edi, 0xc5
        mput
        mov     edi, eax
        mput
        jmp     vx_op
vx_three_byte:
        mov     edi, 0xc4
        mput
        mov     edi, r11d
        mput
        mov     edi, eax
        mput
vx_op:
        movzx   edi, byte [vx_opc]
        mput
        mov     rdi, [vx_regf]
        and     rdi, 7
        mov     rax, [vx_ib]
        call    sa_modrm
        cmp     qword [vx_ib], 0
        je      vx_done
        mov     rdi, [vx_count]
        mput
vx_done:
        ret
vx_bad:
        jmp     es_bad
vx_shift:
        mov     rax, [op1 + O_KIND]
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        mov     rcx, [op1 + O_REG]
        mov     [vx_vvvv], rcx
        mov     r10, [op1 + O_W]
        mov     rax, [op2 + O_KIND]
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        cmp     qword [op2 + O_W], r10
        jne     vx_bad
        cmp     qword [op3 + O_KIND], 2
        jne     vx_bad
        mov     rdi, [op3 + O_IMM]
        mov     rdx, rdi
        shr     rdx, 8
        jz      vx_shift_ck
        mov     r8, [op3 + O_NEG]
        mov     ecx, 8
        call    sa_ck_val
vx_shift_ck:
        mov     [vx_count], rdi
        mov     qword [vx_ib], 1
        movzx   eax, byte [tb_bytes + 4]
        mov     [vx_regf], rax
        movzx   eax, byte [tb_bytes + 1]
        mov     [vx_opc], rax
        lea     rsi, [op2]
        jmp     vx_tail
vx_movmsk:
        cmp     qword [op1 + O_KIND], 1
        jne     vx_bad
        mov     rax, [op1 + O_W]
        cmp     rax, 32
        je      vx_mm_w
        cmp     rax, 64
        jne     vx_bad
vx_mm_w:
        mov     rcx, [op1 + O_REG]
        mov     [vx_regf], rcx
        mov     rax, [op2 + O_KIND]
        cmp     rax, 4
        jb      vx_bad
        cmp     rax, 5
        ja      vx_bad
        mov     r10, [op2 + O_W]
        movzx   eax, byte [tb_bytes + 1]
        mov     [vx_opc], rax
        xor     eax, eax
        mov     [vx_vvvv], rax
        lea     rsi, [op2]
        jmp     vx_tail
vx_rxb:
        xor     r8d, r8d
        movzx   r9d, byte [tb_bytes]
        mov     rax, [rdi + O_KIND]
        cmp     rax, 3
        je      vx_rx_mem
        mov     rax, [rdi + O_REG]
        cmp     rax, 8
        jb      vx_rx_done
        cmp     rax, 15
        ja      vx_rx_done
        or      r8d, 1
vx_rx_done:
        ret
vx_rx_mem:
        mov     rax, [rdi + O_MBASE]
        cmp     rax, 8
        jb      vx_rx_idx
        cmp     rax, 15
        ja      vx_rx_idx
        or      r8d, 1
vx_rx_idx:
        mov     rax, [rdi + O_MIDX]
        cmp     rax, 8
        jb      vx_rx_done
        cmp     rax, 15
        ja      vx_rx_done
        or      r8d, 2
        ret
fam_ops:
        db 0x00, 0x11, 0x22, 0x11, 0x22, 0x22, 0x11, 0x11
        db 0x22, 0x22, 0x31, 0x22, 0x11, 0x22, 0x33, 0x11
        db 0x22, 0x22, 0x22, 0x10, 0x22, 0x10, 0x31, 0x11
        db 0x11, 0x22, 0x32
sa_famtbl:
        dq sa_e_none, sa_e_one, sa_e_arith, sa_e_rel
        dq sa_e_mov, sa_e_test, sa_e_pp, sa_e_jcc
        dq sa_e_lea, sa_e_movx, sa_e_imul2, sa_e_shift
        dq sa_e_setcc, sa_e_cmov, sa_e_imul3, sa_e_int
        dq sa_e_bt_r, sa_e_bt_i, sa_e_movsxd, sa_e_ret
        dq sa_e_xchg, sa_e_nop, sa_e_0f2, sa_e_bswap
        dq sa_e_loop, sa_e_0f38, sa_e_vex
ex_stop:
        times 9 db 1
        db 0
        times 6 db 1
        times 16 db 1
        db 0,1,1,1,1,1,1,1,0,1,0,0,1,0,1,0
        times 16 db 1
        times 32 db 1
        times 26 db 0
        db 1,1,1,1,1,1
        times 64 db 1
        times 64 db 1
tbl:
        dq 0x0000000000646461
        db 3, 2, 3, 0x80, 0x81, 0x83, 1, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000646e61
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x21, 0, 0, 4, 4
        db 0, 0, 0, 0, 0
        dq 0x0000000000636461
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x11, 0, 0, 2, 2
        db 0, 0, 0, 0, 0
        dq 0x0000000078636461
        db 4, 0x19, 2, 0x38, 0xf6, 0x66, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000786f6461
        db 4, 0x19, 2, 0x38, 0xf6, 0xf3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000667362
        db 3, 0x16, 2, 0xbc, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000727362
        db 3, 0x16, 2, 0xbd, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000007462
        db 2, 0x10, 1, 0xa3, 0, 0, 0, 0, 0, 4, 4
        db 0, 0, 0, 0, 0
        dq 0x0000000000737462
        db 3, 0x10, 1, 0xab, 0, 0, 0, 0, 0, 5, 5
        db 0, 0, 0, 0, 0
        dq 0x0000000000727462
        db 3, 0x10, 1, 0xb3, 0, 0, 0, 0, 0, 6, 6
        db 0, 0, 0, 0, 0
        dq 0x0000000000637462
        db 3, 0x10, 1, 0xbb, 0, 0, 0, 0, 0, 7, 7
        db 0, 0, 0, 0, 0
        dq 0x0000007061777362
        db 5, 0x17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000065716463
        db 4, 0, 2, 0x48, 0x98, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006f7163
        db 3, 0, 2, 0x48, 0x99, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000716463
        db 3, 0, 1, 0x99, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000647763
        db 3, 0, 2, 0x66, 0x99, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006469757063
        db 5, 0, 2, 0x0f, 0xa2, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000706d63
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x39, 0, 0, 7, 7
        db 0, 0, 0, 0, 0
        dq 0x0000000000636c63
        db 3, 0, 1, 0xf8, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000696c63
        db 3, 0, 1, 0xfa, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000646c63
        db 3, 0, 1, 0xfc, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000636d63
        db 3, 0, 1, 0xf5, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006273706d63
        db 5, 0, 1, 0xa6, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007173706d63
        db 5, 0, 2, 0x48, 0xa7, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0067686378706d63
        db 7, 0x16, 2, 0xb1, 1, 0, 0xb0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x006873756c666c63
        db 7, 0x16, 1, 0xae, 2, 0, 0, 0, 8, 7, 0
        db 0, 0, 0, 0, 0
        dq 0x00000065766f6d63
        db 5, 0x0d, 0, 0x0f, 0x44, 0, 0, 0, 0, 0, 4
        db 0, 0, 0, 0, 0
        dq 0x0000007a766f6d63
        db 5, 0x0d, 0, 0x0f, 0x44, 0, 0, 0, 0, 0, 4
        db 0, 0, 0, 0, 0
        dq 0x0000656e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x45, 0, 0, 0, 0, 0, 5
        db 0, 0, 0, 0, 0
        dq 0x0000006c766f6d63
        db 5, 0x0d, 0, 0x0f, 0x4c, 0, 0, 0, 0, 0, 0x0c
        db 0, 0, 0, 0, 0
        dq 0x00000067766f6d63
        db 5, 0x0d, 0, 0x0f, 0x4f, 0, 0, 0, 0, 0, 0x0f
        db 0, 0, 0, 0, 0
        dq 0x00000062766f6d63
        db 5, 0x0d, 0, 0x0f, 0x42, 0, 0, 0, 0, 0, 2
        db 0, 0, 0, 0, 0
        dq 0x00000061766f6d63
        db 5, 0x0d, 0, 0x0f, 0x47, 0, 0, 0, 0, 0, 7
        db 0, 0, 0, 0, 0
        dq 0x0000656c766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4e, 0, 0, 0, 0, 0, 0x0e
        db 0, 0, 0, 0, 0
        dq 0x00006567766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4d, 0, 0, 0, 0, 0, 0x0d
        db 0, 0, 0, 0, 0
        dq 0x000000006c6c6163
        db 4, 3, 2, 0xe8, 0xff, 0, 0, 0, 0, 2, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006f766f6d63
        db 5, 0x0d, 0, 0x0f, 0x40, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00006f6e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x41, 0, 0, 0, 0, 0, 1
        db 0, 0, 0, 0, 0
        dq 0x0065616e766f6d63
        db 7, 0x0d, 0, 0x0f, 0x42, 0, 0, 0, 0, 0, 2
        db 0, 0, 0, 0, 0
        dq 0x00000063766f6d63
        db 5, 0x0d, 0, 0x0f, 0x42, 0, 0, 0, 0, 0, 2
        db 0, 0, 0, 0, 0
        dq 0x0000626e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x43, 0, 0, 0, 0, 0, 3
        db 0, 0, 0, 0, 0
        dq 0x00006561766f6d63
        db 6, 0x0d, 0, 0x0f, 0x43, 0, 0, 0, 0, 0, 3
        db 0, 0, 0, 0, 0
        dq 0x0000636e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x43, 0, 0, 0, 0, 0, 3
        db 0, 0, 0, 0, 0
        dq 0x00007a6e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x45, 0, 0, 0, 0, 0, 5
        db 0, 0, 0, 0, 0
        dq 0x00006562766f6d63
        db 6, 0x0d, 0, 0x0f, 0x46, 0, 0, 0, 0, 0, 6
        db 0, 0, 0, 0, 0
        dq 0x0000616e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x46, 0, 0, 0, 0, 0, 6
        db 0, 0, 0, 0, 0
        dq 0x0065626e766f6d63
        db 7, 0x0d, 0, 0x0f, 0x47, 0, 0, 0, 0, 0, 7
        db 0, 0, 0, 0, 0
        dq 0x00000073766f6d63
        db 5, 0x0d, 0, 0x0f, 0x48, 0, 0, 0, 0, 0, 8
        db 0, 0, 0, 0, 0
        dq 0x0000736e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x49, 0, 0, 0, 0, 0, 9
        db 0, 0, 0, 0, 0
        dq 0x00000070766f6d63
        db 5, 0x0d, 0, 0x0f, 0x4a, 0, 0, 0, 0, 0, 0x0a
        db 0, 0, 0, 0, 0
        dq 0x00006570766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4a, 0, 0, 0, 0, 0, 0x0a
        db 0, 0, 0, 0, 0
        dq 0x0000706e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4b, 0, 0, 0, 0, 0, 0x0b
        db 0, 0, 0, 0, 0
        dq 0x00006f70766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4b, 0, 0, 0, 0, 0, 0x0b
        db 0, 0, 0, 0, 0
        dq 0x0065676e766f6d63
        db 7, 0x0d, 0, 0x0f, 0x4c, 0, 0, 0, 0, 0, 0x0c
        db 0, 0, 0, 0, 0
        dq 0x00006c6e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4d, 0, 0, 0, 0, 0, 0x0d
        db 0, 0, 0, 0, 0
        dq 0x0000676e766f6d63
        db 6, 0x0d, 0, 0x0f, 0x4e, 0, 0, 0, 0, 0, 0x0e
        db 0, 0, 0, 0, 0
        dq 0x00656c6e766f6d63
        db 7, 0x0d, 0, 0x0f, 0x4f, 0, 0, 0, 0, 0, 0x0f
        db 0, 0, 0, 0, 0
        dq 0x0000000063616c63
        db 4, 0, 3, 0x0f, 1, 0xca, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000062776c63
        db 4, 0x16, 1, 0xae, 2, 0x66, 0, 0, 8, 6, 0
        db 0, 0, 0, 0, 0
        dq 0x65746f6d65646c63
        db 8, 0x16, 1, 0x1c, 2, 0, 0, 0, 8, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000003233637263
        db 5, 0x19, 2, 0x38, 0xf1, 0xf2, 1, 0xf0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000636564
        db 3, 1, 2, 0xff, 0xfe, 0, 0, 0, 0, 1, 1
        db 0, 0, 0, 0, 0
        dq 0x0000000000766964
        db 3, 1, 2, 0xf7, 0xf6, 0, 0, 0, 0, 6, 6
        db 0, 0, 0, 0, 0
        dq 0x0034367262646e65
        db 7, 0, 4, 0xf3, 0x0f, 0x1e, 0xfa, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000736d6d65
        db 4, 0, 2, 0x0f, 0x77, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0032337262646e65
        db 7, 0, 4, 0xf3, 0x0f, 0x1e, 0xfb, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007469617766
        db 5, 0, 1, 0x9b, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000657661737866
        db 6, 0x16, 1, 0xae, 2, 0, 0, 0, 1, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00726f7473727866
        db 7, 0x16, 1, 0xae, 2, 0, 0, 0, 1, 1, 0
        db 0, 0, 0, 0, 0
        dq 0x0000636573746567
        db 6, 0, 2, 0x0f, 0x37, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000746c68
        db 3, 0, 1, 0xf4, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000033746e69
        db 4, 0, 1, 0xcc, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000636e69
        db 3, 1, 2, 0xff, 0xfe, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000006c756d69
        db 4, 0x0a, 2, 0xaf, 0xf7, 0, 0, 0, 0, 5, 5
        db 0, 0, 0, 0, 0
        dq 0x0000000076696469
        db 4, 1, 2, 0xf7, 0xf6, 0, 0, 0, 0, 7, 7
        db 0, 0, 0, 0, 0
        dq 0x000000326c756d69
        db 5, 0x0a, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000746e69
        db 3, 0x0f, 1, 0xcd, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000336c756d69
        db 5, 0x0e, 2, 0x6b, 0x69, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000031746e69
        db 4, 0, 1, 0xf1, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007174657269
        db 5, 0, 2, 0x48, 0xcf, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000706d6a
        db 3, 3, 2, 0xe9, 0xff, 0, 0, 0, 0, 4, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000656a
        db 2, 7, 2, 0x0f, 0x84, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000656e6a
        db 3, 7, 2, 0x0f, 0x85, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000007a6a
        db 2, 7, 2, 0x0f, 0x84, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000007a6e6a
        db 3, 7, 2, 0x0f, 0x85, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000006c6a
        db 2, 7, 2, 0x0f, 0x8c, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000676a
        db 2, 7, 2, 0x0f, 0x8f, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000656c6a
        db 3, 7, 2, 0x0f, 0x8e, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000065676a
        db 3, 7, 2, 0x0f, 0x8d, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000626a
        db 2, 7, 2, 0x0f, 0x82, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000616a
        db 2, 7, 2, 0x0f, 0x87, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000065626a
        db 3, 7, 2, 0x0f, 0x86, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000065616a
        db 3, 7, 2, 0x0f, 0x83, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000736a
        db 2, 7, 2, 0x0f, 0x88, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000736e6a
        db 3, 7, 2, 0x0f, 0x89, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000706a
        db 2, 7, 2, 0x0f, 0x8a, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000706e6a
        db 3, 7, 2, 0x0f, 0x8b, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000006f6a
        db 2, 7, 2, 0x0f, 0x80, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006f6e6a
        db 3, 7, 2, 0x0f, 0x81, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000000636a
        db 2, 7, 2, 0x0f, 0x82, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000636e6a
        db 3, 7, 2, 0x0f, 0x83, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000065616e6a
        db 4, 7, 2, 0x0f, 0x82, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000626e6a
        db 3, 7, 2, 0x0f, 0x83, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000616e6a
        db 3, 7, 2, 0x0f, 0x86, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000065626e6a
        db 4, 7, 2, 0x0f, 0x87, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000065706a
        db 3, 7, 2, 0x0f, 0x8a, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006f706a
        db 3, 7, 2, 0x0f, 0x8b, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000065676e6a
        db 4, 7, 2, 0x0f, 0x8c, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006c6e6a
        db 3, 7, 2, 0x0f, 0x8d, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000676e6a
        db 3, 7, 2, 0x0f, 0x8e, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000656c6e6a
        db 4, 7, 2, 0x0f, 0x8f, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007a7863726a
        db 5, 0x18, 1, 0xe3, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007a7863656a
        db 5, 0x18, 1, 0xe3, 0x67, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000657661656c
        db 5, 0, 1, 0xc9, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000000061656c
        db 3, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000006668616c
        db 4, 0, 1, 0x9f, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065636e65666c
        db 6, 0, 3, 0x0f, 0xae, 0xe8, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006273646f6c
        db 5, 0, 1, 0xac, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007173646f6c
        db 5, 0, 2, 0x48, 0xad, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000746e637a6c
        db 5, 0x16, 2, 0xbd, 0, 0xf3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000706f6f6c
        db 4, 0x18, 1, 0xe2, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000065706f6f6c
        db 5, 0x18, 1, 0xe1, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000656e706f6f6c
        db 6, 0x18, 1, 0xe0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006c756d
        db 3, 1, 2, 0xf7, 0xf6, 0, 0, 0, 0, 4, 4
        db 0, 0, 0, 0, 0
        dq 0x0000000000766f6d
        db 3, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000787a766f6d
        db 5, 9, 2, 0xb6, 0xb7, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007873766f6d
        db 5, 9, 2, 0xbe, 0xbf, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065636e65666d
        db 6, 0, 3, 0x0f, 0xae, 0xf0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006273766f6d
        db 5, 0, 1, 0xa4, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007173766f6d
        db 5, 0, 2, 0x48, 0xa5, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007773766f6d
        db 5, 0, 2, 0x66, 0xa5, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000647873766f6d
        db 6, 0x12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000069746e766f6d
        db 6, 0x16, 2, 0xc3, 3, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00726f74696e6f6d
        db 7, 0, 3, 0x0f, 1, 0xc8, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000746961776d
        db 5, 0, 3, 0x0f, 1, 0xc9, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006562766f6d
        db 5, 0x19, 2, 0x38, 0xf0, 0, 2, 0xf1, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000706f6e
        db 3, 0x15, 1, 0x90, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000746f6e
        db 3, 1, 2, 0xf7, 0xf6, 0, 0, 0, 0, 2, 2
        db 0, 0, 0, 0, 0
        dq 0x000000000067656e
        db 3, 1, 2, 0xf7, 0xf6, 0, 0, 0, 0, 3, 3
        db 0, 0, 0, 0, 0
        dq 0x000000000000726f
        db 2, 2, 3, 0x80, 0x81, 0x83, 9, 0, 0, 1, 1
        db 0, 0, 0, 0, 0
        dq 0x0000000068737570
        db 4, 6, 1, 0x50, 0, 0, 0, 0, 0, 6, 6
        db 0, 0, 0, 0, 0
        dq 0x0000000000706f70
        db 3, 6, 1, 0x58, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000716668737570
        db 6, 0, 1, 0x9c, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007166706f70
        db 5, 0, 1, 0x9d, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006668737570
        db 5, 0, 2, 0x66, 0x9c, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006573756170
        db 5, 0, 2, 0xf3, 0x90, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000746e63706f70
        db 6, 0x16, 2, 0xb8, 0, 0xf3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x006769666e6f6370
        db 7, 0, 3, 0x0f, 1, 0xc5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0065746972777470
        db 7, 0x16, 1, 0xae, 5, 0xf3, 1, 0, 0x20, 4, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000746572
        db 3, 0x13, 1, 0xc2, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006c6f72
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000726f72
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 1, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006c6372
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 2, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000726372
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 3, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006373746472
        db 5, 0, 2, 0x0f, 0x31, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000072736d6472
        db 5, 0, 2, 0x0f, 0x32, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000006e746572
        db 4, 0x13, 1, 0xc2, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000066746572
        db 4, 0, 1, 0xcb, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000706373746472
        db 6, 0, 3, 0x0f, 1, 0xf9, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000636d706472
        db 5, 0, 2, 0x0f, 0x33, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000646e61726472
        db 6, 0x16, 1, 0xc7, 5, 0, 0, 0, 0, 6, 0
        db 0, 0, 0, 0, 0
        dq 0x0000646565736472
        db 6, 0x16, 1, 0xc7, 5, 0, 0, 0, 0, 7, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006469706472
        db 5, 0x16, 1, 0xc7, 5, 0xf3, 2, 0, 0x40, 7, 0
        db 0, 0, 0, 0, 0
        dq 0x6573616273666472
        db 8, 0x16, 1, 0xae, 5, 0xf3, 0, 0, 0x20, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x006c6c6163737973
        db 7, 0, 2, 0x0f, 5, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000627573
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x29, 0, 0, 5, 5
        db 0, 0, 0, 0, 0
        dq 0x00000000006c6873
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 4, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000006c6173
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 4, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000726873
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 5, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000726173
        db 3, 0x0b, 6, 0xc1, 0xc0, 0xd3, 0xd2, 0xd1, 0xd0, 7, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000637473
        db 3, 0, 1, 0xf9, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000697473
        db 3, 0, 1, 0xfb, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000647473
        db 3, 0, 1, 0xfd, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000066686173
        db 4, 0, 1, 0x9e, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x7265746e65737973
        db 8, 0, 2, 0x0f, 0x34, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0074697865737973
        db 7, 0, 2, 0x0f, 0x35, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065636e656673
        db 6, 0, 3, 0x0f, 0xae, 0xf8, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000062736f7473
        db 5, 0, 1, 0xaa, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000071736f7473
        db 5, 0, 2, 0x48, 0xab, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000064736f7473
        db 5, 0, 1, 0xab, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006273616373
        db 5, 0, 1, 0xae, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007173616373
        db 5, 0, 2, 0x48, 0xaf, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000646c6873
        db 4, 0x16, 3, 0xa4, 4, 0, 0xa5, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000064726873
        db 4, 0x16, 3, 0xac, 4, 0, 0xad, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000626273
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x19, 0, 0, 3, 3
        db 0, 0, 0, 0, 0
        dq 0x000000656e746573
        db 5, 0x0c, 2, 0x0f, 0x95, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000065746573
        db 4, 0x0c, 2, 0x0f, 0x94, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000007a746573
        db 4, 0x0c, 2, 0x0f, 0x94, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000006c746573
        db 4, 0x0c, 2, 0x0f, 0x9c, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000067746573
        db 4, 0x0c, 2, 0x0f, 0x9f, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000062746573
        db 4, 0x0c, 2, 0x0f, 0x92, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000061746573
        db 4, 0x0c, 2, 0x0f, 0x97, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000656c746573
        db 5, 0x0c, 2, 0x0f, 0x9e, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006567746573
        db 5, 0x0c, 2, 0x0f, 0x9d, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006562746573
        db 5, 0x0c, 2, 0x0f, 0x96, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006561746573
        db 5, 0x0c, 2, 0x0f, 0x93, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000736e746573
        db 5, 0x0c, 2, 0x0f, 0x99, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000006f746573
        db 4, 0x0c, 2, 0x0f, 0x90, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006f6e746573
        db 5, 0x0c, 2, 0x0f, 0x91, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065616e746573
        db 6, 0x0c, 2, 0x0f, 0x92, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000063746573
        db 4, 0x0c, 2, 0x0f, 0x92, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000626e746573
        db 5, 0x0c, 2, 0x0f, 0x93, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000636e746573
        db 5, 0x0c, 2, 0x0f, 0x93, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000007a6e746573
        db 5, 0x0c, 2, 0x0f, 0x95, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000616e746573
        db 5, 0x0c, 2, 0x0f, 0x96, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065626e746573
        db 6, 0x0c, 2, 0x0f, 0x97, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000073746573
        db 4, 0x0c, 2, 0x0f, 0x98, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000070746573
        db 4, 0x0c, 2, 0x0f, 0x9a, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006570746573
        db 5, 0x0c, 2, 0x0f, 0x9a, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000706e746573
        db 5, 0x0c, 2, 0x0f, 0x9b, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006f70746573
        db 5, 0x0c, 2, 0x0f, 0x9b, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000065676e746573
        db 6, 0x0c, 2, 0x0f, 0x9c, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006c6e746573
        db 5, 0x0c, 2, 0x0f, 0x9d, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000676e746573
        db 5, 0x0c, 2, 0x0f, 0x9e, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000656c6e746573
        db 6, 0x0c, 2, 0x0f, 0x9f, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000746572737973
        db 6, 0, 2, 0x0f, 7, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000736770617773
        db 6, 0, 3, 0x0f, 1, 0xf8, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000063617473
        db 4, 0, 3, 0x0f, 1, 0xcb, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000074736574
        db 4, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000746e637a74
        db 5, 0x16, 2, 0xbc, 0, 0xf3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000326475
        db 3, 0, 2, 0x0f, 0x0b, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x726f74696e6f6d75
        db 8, 0x16, 1, 0xae, 5, 0xf3, 0, 0, 0x20, 6, 0
        db 0, 0, 0, 0, 0
        dq 0x00006c6c61636d76
        db 6, 0, 3, 0x0f, 1, 0xc1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00757164766f6d76
        db 7, 0x1a, 6, 1, 0x6f, 2, 1, 0, 0x7f, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000726f787076
        db 5, 0x1a, 6, 1, 0xef, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x000000646e617076
        db 5, 0x1a, 6, 1, 0xdb, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000000726f7076
        db 4, 0x1a, 6, 1, 0xeb, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x627165706d637076
        db 8, 0x1a, 6, 1, 0x74, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x627467706d637076
        db 8, 0x1a, 6, 1, 0x64, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0062667568737076
        db 7, 0x1a, 6, 2, 0, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x6364616f72627076
        db 12, 0x1a, 6, 2, 0x78, 1, 1, 0, 0, 0, 8
        db 0, 0, 0, 0, 0
        dq 0x6b736d766f6d7076
        db 9, 0x1a, 6, 1, 0xd7, 1, 3, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000776c72737076
        db 6, 0x1a, 6, 1, 0x71, 1, 2, 2, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x00000072736d7277
        db 5, 0, 2, 0x0f, 0x30, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x64766e696f6e6277
        db 8, 0, 3, 0xf3, 0x0f, 9, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000074696177
        db 4, 0, 1, 0x9b, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x6573616273667277
        db 8, 0x16, 1, 0xae, 5, 0xf3, 0, 0, 0x20, 2, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000000726f78
        db 3, 2, 3, 0x80, 0x81, 0x83, 0x31, 0, 0, 6, 6
        db 0, 0, 0, 0, 0
        dq 0x0000000067686378
        db 4, 0x14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000000064646178
        db 4, 0x16, 2, 0xc1, 1, 0, 0xc0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000766274656778
        db 6, 0, 3, 0x0f, 1, 0xd0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000766274657378
        db 6, 0, 3, 0x0f, 1, 0xd1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006274616c78
        db 5, 0, 1, 0xd7, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0
        dq 0x0000006576617378
        db 5, 0x16, 1, 0xae, 2, 0, 0, 0, 1, 4, 0
        db 0, 0, 0, 0, 0
        dq 0x0000726f74737278
        db 6, 0x16, 1, 0xae, 2, 0, 0, 0, 1, 5, 0
        db 0, 0, 0, 0, 0
sa_idx:
        db 1, 8, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 208, 11, 104, 19, 96, 21, 0, 0, 0, 0, 0
        db 1, 16, 11, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 21, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 120, 12, 152, 22, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 192, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 144, 0, 208, 14, 0, 0, 0, 0, 0, 0, 0
        db 2, 128, 1, 176, 10, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 144, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 72, 15, 8, 22, 0, 0, 0, 0, 0, 0, 0
        db 1, 184, 17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 104, 7, 96, 15, 0, 0, 0, 0, 0, 0, 0
        db 3, 128, 16, 224, 16, 144, 21, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 200, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 56, 1, 168, 12, 24, 21, 0, 0, 0, 0, 0
        db 1, 64, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 16, 8, 240, 9, 0, 0, 0, 0, 0, 0, 0
        db 2, 192, 6, 208, 8, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 16, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 40, 5, 56, 19, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 136, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 128, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 24, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 232, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 216, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 152, 7, 16, 20, 0, 0, 0, 0, 0, 0, 0
        db 1, 216, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 216, 6, 48, 18, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 120, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 96, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 32, 4, 40, 11, 0, 0, 0, 0, 0, 0, 0
        db 1, 136, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 72, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 192, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 21, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 192, 0, 144, 3, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 24, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 216, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 160, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 176, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 224, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 0, 6, 56, 10, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 200, 10, 184, 20, 0, 0, 0, 0, 0, 0, 0
        db 3, 120, 9, 184, 14, 224, 19, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 48, 6, 152, 19, 0, 0, 0, 0, 0, 0, 0
        db 2, 248, 13, 208, 17, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 200, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 232, 2, 96, 9, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 22, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 224, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 8, 19, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 24, 15, 40, 17, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 232, 8, 168, 21, 128, 22, 0, 0, 0, 0, 0
        db 1, 8, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 5, 8, 1, 184, 2, 8, 13, 176, 13, 192, 21, 0
        db 1, 248, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 200, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 152, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 152, 16, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 80, 10, 128, 10, 0, 0, 0, 0, 0, 0, 0
        db 3, 96, 0, 200, 16, 64, 20, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 88, 11, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 128, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 136, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 128, 7, 160, 11, 0, 0, 0, 0, 0, 0, 0
        db 3, 0, 0, 80, 1, 192, 3, 0, 0, 0, 0, 0
        db 1, 248, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 120, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 192, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 24, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 248, 7, 64, 14, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 136, 17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 144, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 8, 16, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 56, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 64, 8, 208, 20, 0, 0, 0, 0, 0, 0, 0
        db 1, 216, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 104, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 72, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 64, 11, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 168, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 232, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 104, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 40, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 72, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 88, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 224, 10, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 64, 5, 232, 14, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 6, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 200, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 144, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 72, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 248, 16, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 168, 6, 40, 20, 0, 0, 0, 0, 0, 0, 0
        db 2, 72, 18, 168, 18, 0, 0, 0, 0, 0, 0, 0
        db 3, 224, 1, 0, 21, 72, 21, 0, 0, 0, 0, 0
        db 2, 32, 7, 80, 19, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 224, 22, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 120, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 56, 13, 200, 19, 0, 0, 0, 0, 0, 0, 0
        db 2, 224, 4, 136, 5, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 160, 8, 152, 10, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 160, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 208, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 120, 21, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 216, 3, 8, 10, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 22, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 152, 13, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 168, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 24, 6, 216, 9, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 19, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 88, 8, 240, 18, 0, 0, 0, 0, 0, 0, 0
        db 2, 88, 5, 232, 17, 0, 0, 0, 0, 0, 0, 0
        db 1, 88, 17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 184, 8, 32, 13, 248, 19, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 56, 16, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 232, 11, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 144, 12, 160, 17, 0, 0, 0, 0, 0, 0, 0
        db 2, 144, 18, 104, 22, 0, 0, 0, 0, 0, 0, 0
        db 1, 176, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 184, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 120, 15, 32, 16, 0, 0, 0, 0, 0, 0, 0
        db 1, 96, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 104, 1, 112, 11, 0, 0, 0, 0, 0, 0, 0
        db 3, 0, 3, 56, 22, 200, 22, 0, 0, 0, 0, 0
        db 1, 16, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 168, 3, 184, 11, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 208, 2, 64, 17, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 3, 40, 8, 168, 9, 192, 18, 0, 0, 0, 0, 0
        db 2, 104, 16, 128, 19, 0, 0, 0, 0, 0, 0, 0
        db 2, 56, 7, 160, 20, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 96, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 96, 3, 248, 4, 0, 0, 0, 0, 0, 0, 0
        db 2, 240, 12, 216, 21, 0, 0, 0, 0, 0, 0, 0
        db 2, 24, 9, 48, 15, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 104, 4, 88, 14, 0, 0, 0, 0, 0, 0, 0
        db 3, 176, 1, 136, 11, 176, 19, 0, 0, 0, 0, 0
        db 1, 160, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 136, 20, 176, 22, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 24, 18, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 72, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 88, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 152, 1, 176, 16, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 17, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 120, 6, 32, 10, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 40, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
mask_tbl:
        dq 0x0, 0xff, 0xffff, 0xffffff, 0xffffffff, 0xffffffffff
        dq 0xffffffffffff, 0xffffffffffffff, 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
        dq 0xffffffffffffffff
sa_cls:
        db 0,0,0,0,0,0,0,0,0,84,16,0,0,16,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 84,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0
        db 3,3,3,3,3,3,3,3,3,3,32,0,0,64,0,0
        db 1,9,9,9,9,9,9,9,9,9,9,9,9,9,9,9
        db 9,9,9,9,9,9,9,9,9,9,9,64,0,0,0,1
        db 0,9,9,9,9,9,9,9,9,9,9,9,9,9,9,9
        db 9,9,9,9,9,9,9,9,9,9,9,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
        align 16
w_hi_tbl:
        db 0, 0, 0x20, 1, 2, 0x44, 8, 0x10, 0, 0, 0, 0, 0, 0, 0, 0
w_lo_tbl:
        db 0x17, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1f, 0x1e, 0x0a, 0x0a, 0x0a, 0x2a, 0x4a
w_nib_mask:
        times 16 db 0x0f
reg_tbl:
        dq 0x0000000000006c61
        db 2, 0
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000006861
        db 2, 36
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000007861
        db 2, 0
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000006c62
        db 2, 3
        dw 8
        db 0, 0, 0, 0
        dq 0x00000000006c7062
        db 3, 5
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000006862
        db 2, 39
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000007862
        db 2, 3
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000007062
        db 2, 5
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000006c63
        db 2, 1
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000006863
        db 2, 37
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000007863
        db 2, 1
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000006c64
        db 2, 2
        dw 8
        db 0, 0, 0, 0
        dq 0x00000000006c6964
        db 3, 7
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000006864
        db 2, 38
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000007864
        db 2, 2
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000006964
        db 2, 7
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000786165
        db 3, 0
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000786365
        db 3, 1
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000786465
        db 3, 2
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000786265
        db 3, 3
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000707365
        db 3, 4
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000706265
        db 3, 5
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000697365
        db 3, 6
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000696465
        db 3, 7
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000623872
        db 3, 8
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000623972
        db 3, 9
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062303172
        db 4, 10
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062313172
        db 4, 11
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062323172
        db 4, 12
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062333172
        db 4, 13
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062343172
        db 4, 14
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000062353172
        db 4, 15
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000773872
        db 3, 8
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000773972
        db 3, 9
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077303172
        db 4, 10
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077313172
        db 4, 11
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077323172
        db 4, 12
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077333172
        db 4, 13
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077343172
        db 4, 14
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000077353172
        db 4, 15
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000643872
        db 3, 8
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000643972
        db 3, 9
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064303172
        db 4, 10
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064313172
        db 4, 11
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064323172
        db 4, 12
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064333172
        db 4, 13
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064343172
        db 4, 14
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000064353172
        db 4, 15
        dw 32
        db 0, 0, 0, 0
        dq 0x0000000000786172
        db 3, 0
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000786372
        db 3, 1
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000786472
        db 3, 2
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000786272
        db 3, 3
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000707372
        db 3, 4
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000706272
        db 3, 5
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000697372
        db 3, 6
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000696472
        db 3, 7
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000003872
        db 2, 8
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000003972
        db 2, 9
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000303172
        db 3, 10
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000313172
        db 3, 11
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000323172
        db 3, 12
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000333172
        db 3, 13
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000343172
        db 3, 14
        dw 64
        db 0, 0, 0, 0
        dq 0x0000000000353172
        db 3, 15
        dw 64
        db 0, 0, 0, 0
        dq 0x00000000006c7073
        db 3, 4
        dw 8
        db 0, 0, 0, 0
        dq 0x00000000006c6973
        db 3, 6
        dw 8
        db 0, 0, 0, 0
        dq 0x0000000000007073
        db 2, 4
        dw 16
        db 0, 0, 0, 0
        dq 0x0000000000006973
        db 2, 6
        dw 16
        db 0, 0, 0, 0
        dq 0x00000000306d6d78
        db 4, 16
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000316d6d78
        db 4, 17
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000326d6d78
        db 4, 18
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000336d6d78
        db 4, 19
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000346d6d78
        db 4, 20
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000356d6d78
        db 4, 21
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000366d6d78
        db 4, 22
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000376d6d78
        db 4, 23
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000386d6d78
        db 4, 24
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000396d6d78
        db 4, 25
        dw 128
        db 0, 0, 0, 0
        dq 0x00000030316d6d78
        db 5, 26
        dw 128
        db 0, 0, 0, 0
        dq 0x00000031316d6d78
        db 5, 27
        dw 128
        db 0, 0, 0, 0
        dq 0x00000032316d6d78
        db 5, 28
        dw 128
        db 0, 0, 0, 0
        dq 0x00000033316d6d78
        db 5, 29
        dw 128
        db 0, 0, 0, 0
        dq 0x00000034316d6d78
        db 5, 30
        dw 128
        db 0, 0, 0, 0
        dq 0x00000035316d6d78
        db 5, 31
        dw 128
        db 0, 0, 0, 0
        dq 0x00000000306d6d79
        db 4, 32
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000316d6d79
        db 4, 33
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000326d6d79
        db 4, 34
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000336d6d79
        db 4, 35
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000346d6d79
        db 4, 36
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000356d6d79
        db 4, 37
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000366d6d79
        db 4, 38
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000376d6d79
        db 4, 39
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000386d6d79
        db 4, 40
        dw 256
        db 0, 0, 0, 0
        dq 0x00000000396d6d79
        db 4, 41
        dw 256
        db 0, 0, 0, 0
        dq 0x00000030316d6d79
        db 5, 42
        dw 256
        db 0, 0, 0, 0
        dq 0x00000031316d6d79
        db 5, 43
        dw 256
        db 0, 0, 0, 0
        dq 0x00000032316d6d79
        db 5, 44
        dw 256
        db 0, 0, 0, 0
        dq 0x00000033316d6d79
        db 5, 45
        dw 256
        db 0, 0, 0, 0
        dq 0x00000034316d6d79
        db 5, 46
        dw 256
        db 0, 0, 0, 0
        dq 0x00000035316d6d79
        db 5, 47
        dw 256
        db 0, 0, 0, 0
rg_idx:
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 160, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 208, 4, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 192, 4, 0, 6, 0, 0, 0
        db 1, 176, 4, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 128, 1, 160, 4, 0, 0, 0
        db 1, 176, 2, 0, 0, 0, 0, 0
        db 1, 144, 4, 0, 0, 0, 0, 0
        db 1, 224, 4, 0, 0, 0, 0, 0
        db 1, 128, 4, 0, 0, 0, 0, 0
        db 2, 176, 1, 160, 3, 0, 0, 0
        db 1, 112, 4, 0, 0, 0, 0, 0
        db 2, 144, 0, 176, 0, 0, 0, 0
        db 1, 96, 4, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 4, 0, 0, 0, 0, 0
        db 1, 96, 2, 0, 0, 0, 0, 0
        db 1, 64, 4, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 192, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 3, 0, 0, 0, 0, 0
        db 3, 80, 1, 0, 3, 16, 6, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 4, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 32, 2, 48, 4, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 96, 0, 0, 0, 0, 0, 0
        db 2, 64, 0, 224, 2, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 6, 0, 0, 0, 0, 0
        db 2, 224, 1, 208, 3, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 0, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 0, 2, 0, 4, 0, 0, 0
        db 3, 80, 0, 128, 0, 144, 2, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 160, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 160, 1, 0, 0, 0, 0, 0
        db 1, 48, 6, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 80, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 128, 2, 0, 0, 0, 0, 0
        db 1, 208, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 208, 1, 192, 3, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 16, 0, 48, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 32, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 64, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 4, 0, 0, 0, 0, 0
        db 2, 240, 0, 144, 3, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 112, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 3, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 16, 3, 0, 0, 0, 0, 0
        db 1, 16, 1, 0, 0, 0, 0, 0
        db 1, 224, 0, 0, 0, 0, 0, 0
        db 2, 0, 0, 112, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 96, 3, 0, 0, 0, 0, 0
        db 1, 192, 2, 0, 0, 0, 0, 0
        db 1, 96, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 192, 1, 176, 3, 0, 0, 0
        db 1, 208, 5, 0, 0, 0, 0, 0
        db 1, 192, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 176, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 112, 2, 160, 5, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 144, 5, 0, 0, 0, 0, 0
        db 1, 224, 5, 0, 0, 0, 0, 0
        db 1, 128, 5, 0, 0, 0, 0, 0
        db 1, 32, 4, 0, 0, 0, 0, 0
        db 1, 112, 5, 0, 0, 0, 0, 0
        db 2, 208, 0, 128, 3, 0, 0, 0
        db 1, 96, 5, 0, 0, 0, 0, 0
        db 1, 144, 1, 0, 0, 0, 0, 0
        db 1, 80, 5, 0, 0, 0, 0, 0
        db 1, 64, 3, 0, 0, 0, 0, 0
        db 1, 64, 5, 0, 0, 0, 0, 0
        db 1, 64, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 5, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 48, 3, 0, 0, 0, 0, 0
        db 1, 48, 1, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 1, 240, 2, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 2, 240, 1, 224, 3, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
        db 0, 0, 0, 0, 0, 0, 0, 0
VEX_FAM = 26
write_out:
        push    rbx
        mov     rbx, rdi
        mov     eax, SYS_open
        mov     rdi, rbx
        mov     esi, 0x241
        mov     edx, 0x1ed
        syscall
        cmp     rax, 0
        jl      quit1
        mov     r12, rax
        call    hdr_fill
        lea     rsi, [hdr]
        mov     edx, 0x1000
        call    wo_put
        mov     rsi, [code_base]
        mov     rdx, [text_size]
        call    wo_put
        mov     eax, SYS_lseek
        mov     rdi, r12
        mov     rsi, [data_off]
        xor     edx, edx
        syscall
        mov     rsi, [data_base]
        mov     rdx, [data_size]
        call    wo_put
        mov     eax, SYS_close
        mov     rdi, r12
        syscall
        pop     rbx
        ret
wo_put:
        test    rdx, rdx
        jz      wo_done
wo_more:
        mov     eax, 1
        mov     rdi, r12
        syscall
        test    rax, rax
        jle     quit1
        add     rsi, rax
        sub     rdx, rax
        jnz     wo_more
wo_done:
        ret
hdr_fill:
        lea     rdi, [hdr]
        xor     eax, eax
        mov     ecx, 0x1000 / 4
        rep stosd
        lea     rdi, [hdr]
        mov     rax, 0x10102464c457f
        mov     [rdi], rax
        mov     word [rdi + 16], 2
        mov     word [rdi + 18], 0x3e
        mov     dword [rdi + 20], 1
        mov     qword [rdi + 24], TEXT_ORG
        mov     rcx, [entry_sym]
        test    rcx, rcx
        jz      hf_entry
        movzx   edx, byte [rcx + 14]
        test    rdx, rdx
        jnz     hf_entry
        mov     eax, [rcx + 8]
        add     rax, TEXT_ORG
        lea     rdi, [hdr]
        mov     [rdi + 24], rax
hf_entry:
        lea     rdi, [hdr]
        mov     qword [rdi + 32], 64
        mov     word [rdi + 52], 64
        mov     word [rdi + 54], 56
        mov     word [rdi + 56], 2
        mov     word [rdi + 58], 64
        lea     rdi, [hdr + 64]
        mov     dword [rdi], 1
        mov     dword [rdi + 4], 5
        mov     qword [rdi + 8], PAGE
        mov     qword [rdi + 16], TEXT_ORG
        mov     qword [rdi + 24], TEXT_ORG
        mov     rax, [text_size]
        mov     [rdi + 32], rax
        mov     [rdi + 40], rax
        mov     qword [rdi + 48], PAGE
        lea     rdi, [hdr + 120]
        mov     dword [rdi], 1
        mov     dword [rdi + 4], 6
        mov     rax, [data_off]
        mov     [rdi + 8], rax
        add     rax, DATA_ORG
        mov     [rdi + 16], rax
        mov     [rdi + 24], rax
        mov     rax, [data_size]
        mov     [rdi + 32], rax
        mov     [rdi + 40], rax
        mov     qword [rdi + 48], PAGE
        ret
size_up:
        call    sa_tally
        mov     rax, [code_len]
        mov     [text_size], rax
        mov     rax, [data_len]
        mov     [data_size], rax
        mov     rax, [pad_n]
        test    rax, rax
        jz      su_nopad
        mov     rcx, [pad_end]
        cmp     qword [pad_sect], 0
        jne     su_pad_data
        cmp     rcx, [code_len]
        jne     su_nopad
        sub     [text_size], rax
        jmp     su_nopad
su_pad_data:
        cmp     rcx, [data_len]
        jne     su_nopad
        sub     [data_size], rax
su_nopad:
        mov     rax, [text_size]
        add     rax, 0xfff
        and     rax, 0xfffffffffffff000
        add     rax, 0x1000
        mov     [data_off], rax
        ret
sa_shift_at:
        mov     rax, rdi
        mov     rcx, [chg_n]
        test    rcx, rcx
        jz      sh_ret
        mov     rsi, [blk_base]
        mov     rdx, rdi
        shr     rdx, 6
        mov     r10d, [rsi + rdx * 8]
        mov     ecx, [rsi + rdx * 8 + 4]
        mov     r11d, [rsi + rdx * 8 + 12]
        mov     rsi, [chg_base]
sh_scan:
        cmp     rcx, r11
        jae     sh_done
        mov     rdx, rcx
        shl     rdx, 4
        cmp     dword [rsi + rdx], edi
        ja      sh_done
        movsxd  rdx, dword [rsi + rdx + 4]
        add     r10, rdx
        inc     rcx
        jmp     sh_scan
sh_done:
        movsxd  rax, r10d
        add     rax, rdi
sh_ret:
        ret
sa_chg_build:
        mov     qword [chg_n], 0
        mov     rsi, [chg_base]
        mov     r15, [active_base]
        mov     r8, [active_n]
        test    r8, r8
        jz      cb_ret
        xor     r13d, r13d
        align 16
cb_l:
        mov     rdx, [r15]
        mov     rdi, [code_base]
        mov     r9, [rdx + 16]
        mov     rax, r9
        add     rax, r13
        mov     [r15 + 8], rax
        movzx   r10d, byte [rdi + r9 - 1]
        mov     r11d, [rdi + r9]
        mov     edi, 0xeb
        mov     r12d, 3
        cmp     r10d, 0xe9
        je      cb_cut
        lea     edi, [r10d - 0x10]
        mov     r12d, 4
cb_cut:
        lea     r9, [r9 + 4]
        mov     [rsi], r9d
        neg     r12d
        mov     [rsi + 4], r12d
        movsxd  rax, r12d
        add     r13, rax
        mov     [rsi + 8], r11d
        mov     [rsi + 12], edi
        add     rsi, 16
        inc     qword [chg_n]
        add     r15, 16
        dec     r8
        jnz     cb_l
cb_ret:
        ret
sa_chg_table:
        mov     rsi, [chg_base]
        mov     rdi, [blk_base]
        mov     r8, [code_len]
        add     r8, 64
        shr     r8, 6
        inc     r8
        xor     r9d, r9d
        xor     r10d, r10d
        mov     r11, [chg_n]
        xor     ecx, ecx
        align 16                            ; a hot loop: on a line of its own
bt_l:
        cmp     rcx, r8
        jae     bt_done
        mov     rax, rcx
        shl     rax, 6
bt_skip:
        cmp     r9, r11
        jae     bt_fill
        mov     rdx, r9
        shl     rdx, 4
        cmp     dword [rsi + rdx], eax
        jae     bt_fill
        movsxd  rdx, dword [rsi + rdx + 4]
        add     r10, rdx
        inc     r9
        jmp     bt_skip
bt_fill:
        mov     [rdi + rcx * 8], r10d
        mov     [rdi + rcx * 8 + 4], r9d
        inc     rcx
        jmp     bt_l
bt_done:
        ret
sa_relax:
        call    sa_tally
        lea     rdi, [ent_buf]
        mov     rdx, [ent_len]
        call    sa_sym_find
        mov     rax, [sym_hit]
        mov     [entry_sym], rax
        mov     rax, [fwd_n]
        test    rax, rax
        jz      rx_done
        mov     qword [active_n], 0
        mov     rbx, [fwd_base]
        mov     rbp, rax
        mov     r15, [fwd_cache_base]
        mov     r12, [active_base]
        align 16
rx_mark:
        mov     rdi, [rbx]
        mov     rdx, [rbx + 8]
        call    sa_sym_find
        mov     rcx, [sym_hit]
        mov     [r15], rcx
        cmp     qword [rbx + 32], 4
        jne     rx_mark_next
        cmp     rax, -1
        je      rx_mark_plain
        test    rdx, rdx
        jnz     rx_mark_plain
        add     rax, [rbx + 40]
        mov     [rbx + 40], rax
        mov     r10, rax
        sub     r10, [rbx + 16]
        sub     r10, 4
        cmp     r10, 381
        jg      rx_mark_far
        cmp     r10, -381
        jl      rx_mark_far
        mov     rdi, [code_base]
        add     rdi, [rbx + 16]
        mov     [rdi], eax
        mov     qword [rbx + 32], 5
        mov     [r12], rbx
        mov     qword [r12 + 8], 0
        add     r12, 16
        inc     qword [active_n]
        jmp     rx_mark_next
rx_mark_far:
        mov     qword [rbx + 32], 12
        jmp     rx_mark_next
rx_mark_plain:
        mov     qword [rbx + 32], 1
rx_mark_next:
        add     r15, 8
        add     rbx, 64
        dec     rbp
        jnz     rx_mark
        cmp     qword [active_n], 0
        je      rx_done
        align 16
rx_pass:
        call    sa_chg_build
        call    sa_chg_table
        xor     r14d, r14d
        mov     r15, [active_base]
        mov     r12, r15
        mov     rbp, [active_n]
        align 16
rx_l:
        mov     rbx, [r15]
        mov     rdi, [code_base]
        add     rdi, [rbx + 16]
        mov     edi, [rdi]
        call    sa_shift_at
        mov     r13, rax
        mov     rax, [r15 + 8]
        add     rax, 4
        sub     r13, rax
        mov     rdi, [code_base]
        mov     rdx, [rbx + 16]
        movzx   ecx, byte [rdi + rdx - 1]
        mov     edx, 3
        cmp     ecx, 0xe9
        je      rx_l_fit
        mov     edx, 4
rx_l_fit:
        add     r13, rdx
        cmp     r13, 128
        jge     rx_l_grow
        cmp     r13, -128
        jl      rx_l_grow
        mov     [r12], rbx
        mov     rax, [r15 + 8]
        mov     [r12 + 8], rax
        add     r12, 16
        jmp     rx_l_next
rx_l_grow:
        mov     qword [rbx + 32], 12
        inc     r14d
rx_l_next:
        add     r15, 16
        dec     rbp
        jnz     rx_l
        mov     rax, r12
        sub     rax, [active_base]
        shr     rax, 4
        mov     [active_n], rax
        test    r14d, r14d
        jnz     rx_pass
        mov     r8, [chg_n]
        test    r8, r8
        jz      rx_done
        mov     rsi, [chg_base]
        mov     rdi, [code_base]
        mov     r9, [code_len]
        xor     r8, r8
        xor     r11d, r11d
        align 16
mx_l:
        cmp     r8, [chg_n]
        jae     rx_done_move
        mov     r10, r8
        shl     r10, 4
        mov     eax, [rsi + r10]
        movsxd  rcx, dword [rsi + r10 + 4]
        lea     rdx, [r8 + 1]
        cmp     rdx, [chg_n]
        jae     mx_to_end
        shl     rdx, 4
        mov     r12d, [rsi + rdx]
        jmp     mx_span
mx_to_end:
        mov     r12, r9
mx_span:
        sub     r12, rax
        add     r11, rcx
        test    rcx, rcx
        jz      mx_next
        lea     rbx, [rdi + rax]
        mov     rsi, rbx
        lea     rdi, [rbx + r11]
        cmp     r12, 64
        jae     mx_rep
        cmp     r12, 8
        jb      mx_tail
mx_word:
        mov     rax, [rsi]
        mov     [rdi], rax
        add     rsi, 8
        add     rdi, 8
        sub     r12, 8
        cmp     r12, 8
        jae     mx_word
mx_tail:
        test    r12, r12
        jz      mx_moved
mx_byte:
        mov     al, [rsi]
        mov     [rdi], al
        inc     rsi
        inc     rdi
        dec     r12
        jnz     mx_byte
mx_moved:
        mov     rdi, [code_base]
        mov     rsi, [chg_base]
        jmp     mx_next
mx_rep:
        mov     rcx, r12
        rep     movsb
        mov     rdi, [code_base]
        mov     rsi, [chg_base]
mx_next:
        inc     r8
        jmp     mx_l
rx_done_move:
        add     [code_len], r11
        cmp     byte [sect], 0
        jne     rx_len_done
        add     [out_ptr], r11
rx_len_done:
        mov     rbx, [fwd_base]
        mov     rbp, [fwd_n]
        xor     r8d, r8d
        mov     rsi, [chg_base]
        mov     r9, [chg_n]
        test    r9, r9
        jz      rx_w_done
        xor     ebp, ebp
        align 16
rx_w_l:
        mov     r14, r8
        shl     r14, 4
        mov     edi, [rsi + r14 + 8]
        call    sa_shift_at
        mov     r12, rax
        mov     r13d, [rsi + r14]
        sub     r13, 4
        add     r13, rbp
        mov     rdi, [code_base]
        mov     ecx, [rsi + r14 + 12]
        cmp     ecx, 0xeb
        jne     rx_write_jcc
        mov     [rdi + r13 - 1], cl
        mov     rcx, r12
        sub     rcx, r13
        sub     rcx, 1
        mov     [rdi + r13], cl
        jmp     rx_write_next
rx_write_jcc:
        mov     [rdi + r13 - 2], cl
        mov     rcx, r12
        sub     rcx, r13
        mov     [rdi + r13 - 1], cl
rx_write_next:
        movsxd  rax, dword [rsi + r14 + 4]
        add     rbp, rax
        inc     r8
        cmp     r8, r9
        jb      rx_w_l
rx_w_done:
rx_done:
        call    sa_pos_cache
        ret
sa_pos_cache:
        mov     rbx, [fwd_base]
        mov     rbp, [fwd_n]
        mov     rsi, [chg_base]
        xor     r8d, r8d
        xor     r10d, r10d
        mov     r9, [chg_n]
pc_l:
        test    rbp, rbp
        jz      pc_done
        mov     rax, [rbx + 16]
        cmp     qword [rbx + 24], 0
        jne     pc_store
pc_chg:
        cmp     r8, r9
        jae     pc_shift
        mov     rdx, r8
        shl     rdx, 4
        mov     ecx, [rsi + rdx]
        cmp     rcx, rax
        ja      pc_shift
        movsxd  rcx, dword [rsi + rdx + 4]
        add     r10, rcx
        inc     r8
        jmp     pc_chg
pc_shift:
        add     rax, r10
pc_store:
        mov     [rbx + 16], rax
        add     rbx, 64
        dec     rbp
        jmp     pc_l
pc_done:
        ret
do_patch:
        mov     rbx, [fwd_base]
        mov     r15, [fwd_cache_base]
        mov     rbp, [fwd_n]
        test    rbp, rbp
        jz      dp_done
        align 16                            ; a hot loop: on a line of its own
dp_l:
        cmp     qword [rbx + 32], 5
        je      dp_next
        cmp     qword [rbx + 32], 9
        je      dp_late
        cmp     qword [rbx + 32], 12
        je      dp_known
        cmp     qword [rbx + 32], 7
        je      dp_num
        cmp     qword [rbx + 32], 8
        je      dp_short
        cmp     qword [rbx + 32], 10
        je      dp_sn
        mov     rcx, [r15]
        test    rcx, rcx
        jnz     dp_name_cached
        mov     r10, [rbx]
        mov     r11, [rbx + 8]
        call    sa_ct_find
        jnc     dp_undef
        add     rax, [rbx + 40]
        jmp     dp_name_ok
dp_name_cached:
        movzx   r8d, byte [rcx + 14]
        mov     eax, [rcx + 8]
        jmp     dp_name_sym
dp_name_sym:
        mov     r9, [rbx + 40]
        test    r8, r8
        jnz     dp_name_data
        add     rax, r9
        mov     rdi, rax
        call    sa_shift_at
        add     rax, TEXT_ORG
        jmp     dp_name_ok
dp_name_data:
        add     rax, r9
        add     rax, DATA_ORG
        add     rax, [data_off]
dp_name_ok:
        mov     r9, [rbx + 24]
        mov     r11, [rbx + 16]
        test    r9, r9
        jnz     dp_place_data
        mov     rdi, [code_base]
        add     rdi, r11
        jmp     dp_kind
dp_place_data:
        mov     rdi, [data_base]
        add     rdi, r11
dp_kind:
        mov     r10, [rbx + 32]
        cmp     r10, 1
        je      dp_rel
        cmp     r10, 3
        je      dp_abs64
        mov     [rdi], eax
        jmp     dp_next
dp_abs64:
        mov     [rdi], rax
        jmp     dp_next
dp_short:
        mov     r9, [rbx + 40]
        sub     r9, TEXT_ORG
        mov     r11, [rbx + 16]
        mov     rdi, [code_base]
        add     rdi, r11
        mov     rax, r9
        sub     rax, r11
        sub     rax, 1
        sub     rax, [rbx + 48]
        mov     [rdi], al
        jmp     dp_next
dp_late:
        cmp     qword [chg_n], 0
        je      dp_next
        mov     rdi, [rbx + 40]
        call    sa_shift_at
        mov     r9, rax
        mov     rax, [rbx + 16]
        mov     rdi, [code_base]
        mov     rcx, r9
        sub     rcx, rax
        dec     rcx
        mov     [rdi + rax], cl
        jmp     dp_next
dp_sn:
        mov     rcx, [r15]
        test    rcx, rcx
        jz      dp_undef
        movzx   r8d, byte [rcx + 14]
        mov     eax, [rcx + 8]
        mov     r9, [rbx + 40]
        test    r8, r8
        jnz     dp_sn_data
        add     rax, r9
        mov     rdi, rax
        call    sa_shift_at
        add     rax, TEXT_ORG
        jmp     dp_sn_go
dp_sn_data:
        add     rax, r9
        add     rax, DATA_ORG
        add     rax, [data_off]
dp_sn_go:
        mov     r9, rax
        mov     r11, [rbx + 16]
        mov     rax, r9
        sub     rax, TEXT_ORG
        sub     rax, r11
        sub     rax, 1
        movsx   rcx, al
        cmp     rax, rcx
        jne     dp_far
        mov     rdi, [code_base]
        add     rdi, r11
        mov     [rdi], al
        jmp     dp_next
dp_far:
        lea     rsi, [err_range]
        mov     edx, err_range_len
        jmp     sa_err_name
dp_known:
        mov     r9, [rbx + 40]
        mov     rdi, r9
        call    sa_shift_at
        mov     r9, rax
        mov     rax, [rbx + 16]
        mov     rdi, [code_base]
        add     rdi, rax
        add     r9, TEXT_ORG
        add     rax, TEXT_ORG
        add     rax, 4
        add     rax, [rbx + 48]
        sub     r9, rax
        mov     [rdi], r9d
        jmp     dp_next
dp_num:
        mov     rax, [rbx + 40]
        mov     r9, [rbx + 24]
        test    r9, r9
        jnz     dp_num_data
        mov     r11, [rbx + 16]
        mov     rdi, [code_base]
        add     rdi, r11
        jmp     dp_rel
dp_num_data:
        mov     r11, [rbx + 16]
        mov     rdi, [data_base]
        add     rdi, r11
dp_rel:
        mov     r9, [rbx + 24]
        test    r9, r9
        jnz     dp_rel_data
        mov     r9, TEXT_ORG
        jmp     dp_rel_go
dp_rel_data:
        mov     r9, [data_off]
        add     r9, DATA_ORG
dp_rel_go:
        add     r9, r11
        add     r9, 4
        add     r9, [rbx + 48]
        sub     rax, r9
        mov     [rdi], eax
dp_next:
        add     r15, 8
        add     rbx, 64
        dec     rbp
        jnz     dp_l
dp_done:
        ret
dp_undef:
        lea     rsi, [err_undef]
        mov     edx, err_undef_len
        jmp     sa_err_name
sa_ct_find:
ct_look:
        call    sa_key
        mov     r8, rdx
        call    sa_ihash
        and     rax, CT_N - 1
        shl     rax, 5
        add     rax, [ct_base]
        mov     rdi, CT_N
ct_probe:
        mov     rcx, [rax + 8]
        test    rcx, rcx
        jz      ct_absent
        cmp     rcx, r11
        jne     ct_next
        cmp     r11, 8
        ja      ct_long
        cmp     [rax], r8
        je      ct_hit
        jmp     ct_next
ct_long:
        push    rax
        push    rdi
        mov     rdi, r10
        mov     rsi, [rax + 16]
        mov     rdx, r11
        call    sa_same
        pop     rdi
        pop     rcx
        test    eax, eax
        mov     rax, rcx
        jz      ct_next
ct_hit:
        mov     rax, [rax + 24]
        stc
        ret
ct_next:
        add     rax, 32
        cmp     rax, [ct_end]
        jb      ct_step
        mov     rax, [ct_base]
ct_step:
        dec     rdi
        jnz     ct_probe
ct_absent:
ct_none:
        clc
        ret
sa_ct_def:
        call    sa_key
        mov     r8, rdx
        call    sa_ihash
        and     rax, CT_N - 1
        shl     rax, 5
        add     rax, [ct_base]
        mov     rdi, CT_N
ct_d_l:
        mov     rcx, [rax + 8]
        test    rcx, rcx
        jz      ct_d_put
        cmp     rcx, r11
        jne     ct_d_next
        cmp     r11, 8
        ja      ct_d_long
        cmp     [rax], r8
        je      ct_d_over
        jmp     ct_d_next
ct_d_long:
        push    rax
        push    rdi
        mov     rdi, r10
        mov     rsi, [rax + 16]
        mov     rdx, r11
        call    sa_same
        pop     rdi
        pop     rcx
        test    eax, eax
        mov     rax, rcx
        jz      ct_d_next
ct_d_over:
        mov     [rax + 24], r9
        ret
ct_d_put:
        mov     [rax], r8
        mov     [rax + 8], r11
        mov     [rax + 16], r10
        mov     [rax + 24], r9
        ret
ct_d_next:
        add     rax, 32
        cmp     rax, [ct_end]
        jb      ct_d_step
        mov     rax, [ct_base]
ct_d_step:
        dec     rdi
        jnz     ct_d_l
        lea     rsi, [err_full]
        mov     edx, err_full_len
        jmp     sa_err_line
sa_expr:
        cmp     qword [ex_depth], 0
        jne     ex_in
        mov     qword [ex_neg], 0
        cmp     byte [r13], '-'
        jne     ex_in
        mov     qword [ex_neg], 1
ex_in:
        inc     qword [ex_depth]
        call    sa_ex_l8
        dec     qword [ex_depth]
        ret
sa_ex_l8:
        mskip
        cmp     r13, r12
        jae     ex_l8_term
        movzx   ecx, byte [r13]
        cmp     cl, '-'
        jne     ex_l8_plus
        inc     r13
        call    sa_ex_l9
        neg     rax
        xor     byte [ex_sg], 1
        jmp     ex_l8_go
ex_l8_plus:
        cmp     cl, '+'
        jne     ex_l8_term
        inc     r13
ex_l8_term:
        call    sa_ex_l9
ex_l8_go:
        push    rax
ex_add_l:
        mskip
        cmp     r13, r12
        jae     ex_add_out
        movzx   ecx, byte [r13]
        cmp     cl, '+'
        je      ex_add_go
        cmp     cl, '-'
        jne     ex_add_out
        inc     r13
        call    sa_ex_l9
        pop     rcx
        sub     rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_add_l
ex_add_go:
        inc     r13
        call    sa_ex_l9
        pop     rcx
        add     rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_add_l
ex_add_out:
        pop     rax
        ret
sa_ex_l9:
        call    sa_ex_l10
        push    rax
ex_mul_l:
        mskip
        cmp     r13, r12
        jae     ex_mul_out
        movzx   ecx, byte [r13]
        cmp     cl, '*'
        je      ex_mul_go
        cmp     cl, '/'
        jne     ex_mul_out
        inc     r13
        call    sa_ex_l10
        mov     rcx, rax
        pop     rax
        test    rcx, rcx
        jz      ex_zero
        cqo
        idiv    rcx
        test    rax, rax
        sets    [ex_sg]
        push    rax
        jmp     ex_mul_l
ex_mul_go:
        inc     r13
        call    sa_ex_l10
        pop     rcx
        imul    rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_mul_l
ex_mul_out:
        pop     rax
        ret
sa_ex_l10:
        call    sa_ex_l11
        push    rax
ex_mod_l:
        mskip
        cmp     r13, r12
        jae     ex_mod_out
        cmp     byte [r13], 'm'
        jne     ex_mod_out
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'mod'
        jne     ex_mod_out
        mov     ecx, 3
        call    ex_wend
        jnz     ex_mod_out
        add     r13, 3
        call    sa_ex_l11
        mov     rcx, rax
        pop     rax
        test    rcx, rcx
        jz      ex_zero
        cqo
        idiv    rcx
        test    rdx, rdx
        sets    [ex_sg]
        push    rdx
        jmp     ex_mod_l
ex_mod_out:
        pop     rax
        ret
sa_ex_l11:
        call    sa_ex_l12
        push    rax
ex_bo_l:
        mskip
        cmp     r13, r12
        jae     ex_bo_out
        mov     ecx, [r13]
        mov     eax, ecx
        and     ecx, 0xffffff
        cmp     ecx, 'and'
        je      ex_bo_and
        cmp     ecx, 'xor'
        je      ex_bo_xor
        and     eax, 0xffff
        cmp     eax, 'or'
        jne     ex_bo_out
        mov     ecx, 2
        call    ex_wend
        jnz     ex_bo_out
        add     r13, 2
        call    sa_ex_l12
        pop     rcx
        or      rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_bo_l
ex_bo_and:
        mov     ecx, 3
        call    ex_wend
        jnz     ex_bo_out
        add     r13, 3
        call    sa_ex_l12
        pop     rcx
        and     rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_bo_l
ex_bo_xor:
        mov     ecx, 3
        call    ex_wend
        jnz     ex_bo_out
        add     r13, 3
        call    sa_ex_l12
        pop     rcx
        xor     rcx, rax
        test    rcx, rcx
        sets    [ex_sg]
        push    rcx
        jmp     ex_bo_l
ex_bo_out:
        pop     rax
        ret
sa_ex_l12:
        call    sa_ex_l13
        movzx   r11d, byte [ex_sg]
        push    r11
        push    rax
ex_sh_l:
        mskip
        cmp     r13, r12
        jae     ex_sh_out
        cmp     byte [r13], 's'
        jne     ex_sh_out
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'shl'
        je      ex_sh_go
        cmp     ecx, 'shr'
        jne     ex_sh_out
        mov     ecx, 3
        call    ex_wend
        jnz     ex_sh_out
        add     r13, 3
        call    sa_ex_l13
        mov     rcx, rax
        pop     rax
        pop     r11
        cmp     rcx, 64
        jae     ex_shr_far
        test    r11, r11
        jnz     ex_shr_sar
        shr     rax, cl
        jmp     ex_sh_next
ex_shr_sar:
        sar     rax, cl
        jmp     ex_sh_next
ex_shr_far:
        test    r11, r11
        jz      ex_sh_zero
        sar     rax, 63
        jmp     ex_sh_next
ex_sh_zero:
        xor     eax, eax
        jmp     ex_sh_next
ex_sh_go:
        mov     ecx, 3
        call    ex_wend
        jnz     ex_sh_out
        add     r13, 3
        call    sa_ex_l13
        mov     rcx, rax
        pop     rax
        pop     r11
        test    rcx, rcx
        jz      ex_sh_next
        cmp     rcx, 64
        jae     ex_shl_far
        mov     r9, r11
        neg     r9
        xor     r9, rax
        mov     r10, r9
        shl     r10, cl
        shr     r10, cl
        cmp     r10, r9
        jne     ex_shift_over
        shl     rax, cl
        jmp     ex_sh_next
ex_shl_far:
        test    rax, rax
        jz      ex_sh_zero
        cmp     rax, -1
        jne     ex_shift_over
        jmp     ex_sh_zero
ex_shift_over:
        jmp     sa_range
ex_sh_next:
        push    r11
        push    rax
        jmp     ex_sh_l
ex_sh_out:
        pop     rax
        pop     r11
        ret
ex_wend:
        lea     rsi, [sa_cls]
        movzx   eax, byte [r13 + rcx]
        test    byte [rsi + rax], 1
        ret
sa_ex_l13:
        mskip
        cmp     r13, r12
        jae     ex_n_val
        cmp     byte [r13], 'n'
        jne     ex_n_val
        mov     ecx, [r13]
        and     ecx, 0xffffff
        cmp     ecx, 'not'
        jne     ex_n_val
        mov     ecx, 3
        call    ex_wend
        jnz     ex_n_val
        add     r13, 3
        call    sa_ex_l13
        not     rax
        xor     byte [ex_sg], 1
        ret
ex_n_val:
        jmp     sa_ex_un
sa_ex_un:
        mskip
        cmp     r13, r12
        jae     ex_un_val
        movzx   ecx, byte [r13]
        cmp     cl, '-'
        je      ex_un_minus
        cmp     cl, '+'
        je      ex_un_plus
ex_un_val:
        jmp     sa_ex_val
ex_un_minus:
        inc     r13
        call    sa_ex_l9
        neg     rax
        xor     byte [ex_sg], 1
        ret
ex_un_plus:
        inc     r13
        jmp     sa_ex_l9
sa_ex_val:
        mskip
        cmp     r13, r12
        jae     ex_val_bad
        movzx   ecx, byte [r13]
        cmp     cl, '('
        je      ex_val_paren
        cmp     cl, 39
        je      ex_val_num
        cmp     cl, '0'
        jb      ex_val_name
        cmp     cl, '9'
        jbe     ex_val_num
ex_val_name:
        call    sa_word
        test    rax, rax
        jz      ex_val_bad
        mov     r10, r13
        sub     r10, rax
        mov     r11, rax
        call    sa_ct_find
        jnc     ex_val_bad
        mov     byte [ex_sg], 0
        test    rax, rax
        sets    [ex_sg]
        ret
ex_val_num:
        call    sa_num
        mov     [ex_sg], r9b
        ret
ex_val_paren:
        inc     r13
        call    sa_expr
        mov     r11, rax
        mskip
        cmp     r13, r12
        jae     ex_val_bad
        cmp     byte [r13], ')'
        jne     ex_val_bad
        inc     r13
        mov     rax, r11
        ret
ex_val_bad:
        lea     rsi, [err_expr]
        mov     edx, err_expr_len
        jmp     sa_err_line
ex_zero:
        lea     rsi, [err_zero]
        mov     edx, err_zero_len
        jmp     sa_err_line
pp_stmt:
        mov     r13, [line_beg]
        call    sa_skip
        call    sa_word
        mov     r10, rax
        mov     rsi, r13
        sub     rsi, rax
        mov     [pp_wp], rsi
        mov     [pp_wl], rax
        call    sa_skip
        cmp     byte [r13], '='
        je      pp_const
        cmp     r10, 5
        je      pp_w5
        cmp     r10, 6
        je      pp_w6
        jmp     pp_word2
pp_w5:
        mov     rsi, [pp_wp]
        mov     ecx, [rsi]
        cmp     ecx, 'macr'
        jne     pp_w5_entry
        cmp     byte [rsi + 4], 'o'
        je      pp_macro
pp_w5_entry:
        cmp     ecx, 'entr'
        jne     pp_w5_align
        cmp     byte [rsi + 4], 'y'
        je      pp_entry
pp_w5_align:
        cmp     ecx, 'alig'
        jne     pp_word2
        cmp     byte [rsi + 4], 'n'
        je      pp_align
pp_w6:
        mov     rsi, [pp_wp]
        mov     ecx, [rsi]
        cmp     ecx, 'form'
        jne     pp_w6_repeat
        cmp     word [rsi + 4], 'at'
        je      pp_format
pp_w6_repeat:
        cmp     ecx, 'repe'
        jne     pp_word2
        cmp     word [rsi + 4], 'at'
        je      pp_repeat
pp_word2:
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        call    sa_skip
        cmp     r13, r12
        jae     pp_mac_look
        cmp     byte [r13], ';'
        je      pp_mac_look
        call    sa_word
        cmp     rax, 5
        jne     pp_mac_look
        mov     rsi, r13
        sub     rsi, rax
        mov     ecx, [rsi]
        cmp     ecx, 'macr'
        jne     pp_mac_look
        cmp     byte [rsi + 4], 'o'
        je      pp_macro_named
pp_mac_look:
        mov     r10, [pp_wp]
        mov     r11, [pp_wl]
        call    sa_mac_find
        jc      pp_line_done
        jmp     zi_data
pp_const:
        mov     rdi, [pp_wp]
        mov     rdx, [pp_wl]
        call    sa_reserved
        jc      pp_name_res
        mov     r10, [pp_wp]
        mov     r11, [pp_wl]
        inc     r13
        call    sa_expr
        mov     r9, rax
        mov     r10, [pp_wp]
        mov     r11, [pp_wl]
        call    sa_ct_def
        jmp     pp_line_done
pp_name_res:
        lea     rsi, [err_res]
        mov     edx, err_res_len
        mov     r8, [pp_wp]
        mov     rcx, [pp_wl]
        jmp     sa_err_two
pp_format:
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        call    sa_skip
        call    sa_word
        cmp     rax, 5
        jne     pp_arg_bad
        mov     rsi, r13
        sub     rsi, rax
        mov     ecx, [rsi]
        cmp     ecx, 'ELF6'
        jne     pp_arg_bad
        cmp     byte [rsi + 4], '4'
        jne     pp_arg_bad
        call    sa_skip
        call    sa_word
        cmp     rax, 10
        jne     pp_arg_bad
        mov     rsi, r13
        sub     rsi, rax
        mov     ecx, [rsi]
        cmp     ecx, 'exec'
        jne     pp_arg_bad
        mov     ecx, [rsi + 4]
        cmp     ecx, 'utab'
        jne     pp_arg_bad
        mov     cx, [rsi + 8]
        cmp     cx, 'le'
        jne     pp_arg_bad
        call    sa_skip
        cmp     r13, r12
        jae     pp_arg_bad
        cmp     byte [r13], '3'
        jne     pp_arg_bad
        inc     r13
        jmp     pp_line_end
pp_entry:
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        call    sa_skip
        call    sa_word
        test    rax, rax
        jz      pp_arg_bad
        cmp     rax, 16
        ja      pp_arg_bad
        mov     rsi, r13
        sub     rsi, rax
        lea     rdi, [ent_buf]
        mov     [ent_len], rax
        mov     rcx, rax
        rep movsb
        jmp     pp_line_end
pp_line_end:
        mskip
        cmp     r13, r12
        jae     pp_line_done
        cmp     byte [r13], ';'
        je      pp_line_done
        lea     rsi, [err_trail]
        mov     edx, err_trail_len
        jmp     sa_err_line
pp_line_done:
        mov     byte [line_ok], 0
        jmp     stmt_end
pp_macro:
        call    sa_word
        test    rax, rax
        jz      pp_arg_bad
        mov     r10, r13
        sub     r10, rax
        mov     r11, rax
        jmp     pm_have
pp_macro_named:
        mov     r10, [pp_wp]
        mov     r11, [pp_wl]
pm_have:
        push    rbp
        push    r15
        mov     rax, [mac_n]
        cmp     rax, MAC_MAX
        jae     pm_bad
        mov     r15, rax
        shl     r15, MAC_REC_SHIFT
        add     r15, [mac_base]
        mov     [r15 + 16], r10
        mov     [r15 + 8], r11
        mov     rdx, [r10]
        cmp     r11, 8
        ja      pm_word
        and     rdx, [mask_tbl + r11*8]
pm_word:
        mov     [r15], rdx
        mov     qword [r15 + 40], 0
pm_par:
        call    sa_skip
        cmp     r13, r12
        jae     pm_bad
        movzx   eax, byte [r13]
        cmp     al, '{'
        je      pm_body
        cmp     al, ';'
        je      pm_bad
        cmp     qword [r15 + 40], 4
        jae     pm_bad
        mov     rbp, r13
        call    sa_word
        test    rax, rax
        jz      pm_bad
        mov     rsi, r13
        sub     rsi, rax
        mov     rcx, [r15 + 40]
        shl     rcx, 4
        lea     rcx, [r15 + rcx + 48]
        mov     [rcx], rsi
        mov     [rcx + 8], rax
        inc     qword [r15 + 40]
        call    sa_skip
        cmp     r13, r12
        jae     pm_bad
        movzx   eax, byte [r13]
        cmp     al, ','
        je      pm_comma
        cmp     al, '{'
        jne     pm_bad
        jmp     pm_body
pm_comma:
        inc     r13
        jmp     pm_par
pm_body:
        lea     r10, [r13 + 1]
        mov     [r15 + 24], r10
        mov     r11, [src_base]
        add     r11, [src_len]
        mov     r9d, 1
pm_scan:
        cmp     r10, r11
        jae     pm_bad
        movzx   eax, byte [r10]
        cmp     al, '}'
        je      pm_close
        cmp     al, '{'
        je      pm_open
        cmp     al, ';'
        je      pm_comment
        cmp     al, 39
        je      pm_quote
        inc     r10
        jmp     pm_scan
pm_open:
        inc     r9d
        inc     r10
        jmp     pm_scan
pm_comment:
        cmp     r10, r11
        jae     pm_bad
        cmp     byte [r10], 10
        je      pm_scan
        inc     r10
        jmp     pm_comment
pm_quote:
        inc     r10
pm_quote_l:
        cmp     r10, r11
        jae     pm_bad
        movzx   eax, byte [r10]
        inc     r10
        cmp     al, 39
        je      pm_scan
        cmp     al, 10
        jne     pm_quote_l
        jmp     pm_scan
pm_close:
        dec     r9d
        jz      pm_closed
        inc     r10
        jmp     pm_scan
pm_closed:
        mov     [r15 + 32], r10
        inc     qword [mac_n]
        mov     rax, r10
pm_eol:
        cmp     rax, r11
        jae     pm_after
        cmp     byte [rax], 10
        je      pm_after
        inc     rax
        jmp     pm_eol
pm_after:
        mov     r13, [r15 + 32]
        inc     r13
pm_tail:
        cmp     r13, rax
        jae     pm_tail_ok
        movzx   ecx, byte [r13]
        cmp     cl, ';'
        je      pm_tail_ok
        cmp     cl, ' '
        je      pm_tail_next
        cmp     cl, 9
        jne     pm_bad
pm_tail_next:
        inc     r13
        jmp     pm_tail
pm_tail_ok:
        mov     r14, rax
        cmp     r14, r11
        jae     pm_done
        inc     r14
pm_done:
        pop     r15
        pop     rbp
        jmp     pp_line_done
pm_bad:
        lea     rsi, [err_mac]
        mov     edx, err_mac_len
        mov     r8, [r15 + 16]
        mov     rcx, [r15 + 8]
        jmp     sa_err_two
pp_align:
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        call    sa_skip
        cmp     r13, r12
        jae     pp_arg_bad
        mov     rbp, r13
        call    sa_num
        cmp     r13, rbp
        je      pp_arg_bad
        mov     rcx, rax
        dec     rcx
        test    rcx, rax
        jnz     pp_arg_bad
        test    rax, rax
        jz      pp_arg_bad
        call    sa_skip
        cmp     r13, r12
        jae     pa_count
        cmp     byte [r13], ';'
        jne     pp_arg_bad
pa_count:
        mov     rdx, rbx
        mov     r9d, 0x90
        cmp     byte [sect], 0
        jne     pa_data
        sub     rdx, [code_base]
        add     rdx, TEXT_ORG
        jmp     pa_mask
pa_data:
        sub     rdx, [data_base]
        add     rdx, DATA_ORG
        xor     r9d, r9d
pa_mask:
        dec     rax
        mov     rcx, rdx
        neg     rcx
        and     rcx, rax
        jz      pp_line_done
        mov     r10, rcx
        mov     [pad_n], rcx
        movzx   eax, byte [sect]
        mov     [pad_sect], rax
        mov     rax, rbx
        sub     rax, [out_base]
        add     rax, rcx
        mov     [pad_end], rax
        mov     rdx, 0x0101010101010101
        imul    rdx, r9
pa_fill:
        cmp     r10, 8
        jb      pa_bytes
        mov     rdi, rdx
        call    sa_putq
        sub     r10, 8
        jmp     pa_fill
pa_bytes:
        test    r10, r10
        jz      pp_line_done
        mov     edi, r9d
        mput
        dec     r10
        jmp     pa_bytes
pp_arg_bad:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        mov     r8, r13
        mov     rcx, r12
        call    sa_err_rng
        jmp     sa_err_two
sa_mac_find:
        cmp     qword [mac_n], 0
        je      mf_out
        mov     rax, [mac_base]
        mov     rcx, [mac_n]
        cmp     r11, 8
        ja      mf_letters
        mov     rdx, [r10]
        and     rdx, [mask_tbl + r11*8]
mf_walk:
        cmp     [rax + 8], r11
        jne     mf_next
        cmp     [rax], rdx
        je      mf_hit
mf_next:
        add     rax, MAC_REC
        dec     rcx
        jnz     mf_walk
mf_out:
        clc
        ret
mf_letters:
        cmp     [rax + 8], r11
        jne     mf_letters_next
        mov     rdi, r10
        mov     rsi, [rax + 16]
        mov     rdx, r11
        push    rax
        push    rcx
        call    sa_same
        mov     r9d, eax
        pop     rcx
        pop     rax
        test    r9d, r9d
        jnz     mf_hit
mf_letters_next:
        add     rax, MAC_REC
        dec     rcx
        jnz     mf_letters
        jmp     mf_out
mf_hit:
        mov     rsi, rax
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        mov     rax, [rsi + 24]
        mov     rdx, [rsi + 32]
        mov     rcx, 1
        mov     r8, [rsi + 40]
        lea     rdi, [rsi + 48]
        mov     rsi, r13
        call    sa_mac_run
        stc
        ret
sa_mac_run:
        test    rcx, rcx
        jz      smr_none
        push    rbp
        push    r12
        push    r13
        push    r14
        push    r15
        sub     rsp, 56
        mov     [rsp], rax
        mov     [rsp + 8], rdx
        mov     [rsp + 16], rcx
        mov     rax, [mac_lv]
        inc     rax
        cmp     rax, MAC_LV_MAX
        ja      mr_deep
        mov     [mac_lv], rax
        shl     rax, MAC_LV_SHIFT
        add     rax, [mac_arena]
        mov     [rsp + 24], rax
        mov     qword [rax], 0
        test    r8, r8
        jz      mr_copy
        mov     r15, rax
        mov     r13, rsi
        call    sa_mac_args
mr_copy:
        mov     rax, [rsp]
        mov     [rsp + 32], rax
mr_line:
        mov     rcx, [rsp + 32]
        cmp     rcx, [rsp + 8]
        jae     mr_next
        mov     rdx, rcx
mr_scan:
        cmp     rdx, [rsp + 8]
        jae     mr_found
        cmp     byte [rdx], 10
        je      mr_found
        inc     rdx
        jmp     mr_scan
mr_found:
        lea     rax, [rdx + 1]
        mov     [rsp + 32], rax
        call    sa_sub_line
        test    rdx, rdx
        jz      mr_line
        mov     r13, rax
        mov     r12, rdx
        add     r12, rax
        mov     r8, rdx
        call    sl_slow
        jmp     mr_line
mr_next:
        dec     qword [rsp + 16]
        jnz     mr_copy
        dec     qword [mac_lv]
        add     rsp, 56
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbp
        ret
smr_none:
        ret
mr_deep:
        lea     rsi, [err_deep]
        mov     edx, err_deep_len
        jmp     sa_err_line
sa_mac_args:
        push    rbx
        push    rbp
        push    r14
        mov     rbp, r8
        xor     r14d, r14d
        lea     rbx, [r15 + SUB_AT]
ma_loop:
        call    sa_skip
        cmp     r13, r12
        jae     ma_last
        cmp     byte [r13], ';'
        je      ma_last
        mov     rsi, r13
ma_scan:
        cmp     r13, r12
        jae     ma_end
        cmp     byte [r13], ','
        je      ma_end
        cmp     byte [r13], ';'
        je      ma_end
        inc     r13
        jmp     ma_scan
ma_end:
        cmp     r14, rbp
        jae     ma_bad
        mov     rax, r14
        shl     rax, 4
        lea     rax, [rdi + rax]
        mov     r10, [rax]
        mov     r11, [rax + 8]
        mov     [rbx], r10
        mov     [rbx + 8], r11
        mov     r10, rsi
        mov     r11, r13
        sub     r11, r10
ma_trim:
        test    r11, r11
        jz      ma_put
        movzx   eax, byte [r10 + r11 - 1]
        cmp     al, ' '
        je      ma_cut
        cmp     al, 9
        jne     ma_put
ma_cut:
        dec     r11
        jmp     ma_trim
        test    r11, r11
        jz      ma_bad
ma_put:
        mov     [rbx + 16], r10
        mov     [rbx + 24], r11
        add     rbx, 32
        inc     qword [r15]
        inc     r14
        cmp     r13, r12
        jae     ma_done
        cmp     byte [r13], ','
        jne     ma_done
        inc     r13
        jmp     ma_loop
ma_last:
        cmp     r14, rbp
        jb      ma_bad
ma_done:
        pop     r14
        pop     rbp
        pop     rbx
        ret
ma_bad:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        mov     r8, [rdi]
        mov     rcx, [rdi + 8]
        jmp     sa_err_two
sa_sub_line:
        push    rbx
        push    rbp
        push    r12
        push    r13
        push    r14
        push    r15
        mov     r13, rdx
        mov     r15, rcx
        mov     rax, [mac_lv]
        shl     rax, MAC_LV_SHIFT
        add     rax, [mac_arena]
        mov     r14, rax
        mov     rbp, rax
        add     rbp, SCR_AT
        mov     rbx, rbp
        lea     r12, [sa_cls]
        mov     rsi, r15
sr_look:
        cmp     rsi, r13
        jae     sr_none
        movzx   eax, byte [rsi]
        test    byte [r12 + rax], 4
        jz      sr_look_head
        inc     rsi
        jmp     sr_look
sr_look_head:
        cmp     al, ';'
        je      sr_none
        mov     r9, r13
        sub     r9, rsi
        cmp     r9, 5
        jb      sr_loop
        mov     eax, [rsi]
        cmp     eax, 'loca'
        jne     sr_loop
        cmp     byte [rsi + 4], 'l'
        jne     sr_loop
        lea     rax, [rsi + 5]
        cmp     rax, r13
        jae     sr_locals
        movzx   edx, byte [rax]
        test    byte [r12 + rdx], 1
        jz      sr_locals
sr_loop:
        cmp     r15, r13
        jae     sr_done
        movzx   eax, byte [r15]
        test    byte [r12 + rax], 1
        jnz     sr_word
        cmp     al, 39
        je      sr_string
        cmp     al, ';'
        je      sr_rest
        call    sr_put
        inc     r15
        jmp     sr_loop
sr_rest:
        cmp     r15, r13
        jae     sr_done
        movzx   eax, byte [r15]
        call    sr_put
        inc     r15
        jmp     sr_rest
sr_string:
        movzx   eax, byte [r15]
        call    sr_put
        inc     r15
sr_string_l:
        cmp     r15, r13
        jae     sr_done
        movzx   eax, byte [r15]
        call    sr_put
        inc     r15
        cmp     al, 39
        jne     sr_string_l
        jmp     sr_loop
sr_word:
        mov     r10, r15
sr_word_l:
        cmp     r15, r13
        jae     sr_word_end
        movzx   eax, byte [r15]
        test    byte [r12 + rax], 1
        jz      sr_word_end
        inc     r15
        jmp     sr_word_l
sr_word_end:
        mov     r11, r15
        sub     r11, r10
        mov     r8, [r14]
        test    r8, r8
        jz      sr_verbatim
        lea     rdx, [r14 + SUB_AT]
sr_try:
        cmp     [rdx + 8], r11
        jne     sr_tnext
        cmp     r11, 8
        ja      sr_tletters
        mov     rax, [rdx]
        mov     rax, [rax]
        xor     rax, [r10]
        test    rax, [mask_tbl + r11*8]
        jz      sr_hit
        jmp     sr_tnext
sr_tletters:
        push    r8
        push    rdx
        mov     rdi, [rdx]
        mov     rsi, r10
        mov     rdx, r11
        call    sa_same
        pop     rdx
        pop     r8
        test    eax, eax
        jnz     sr_hit
sr_tnext:
        add     rdx, 32
        dec     r8
        jnz     sr_try
sr_verbatim:
        mov     rcx, r10
        mov     rdx, r11
        call    sr_copy
        jmp     sr_loop
sr_hit:
        mov     rcx, [rdx + 16]
        mov     rdx, [rdx + 24]
        call    sr_copy
        jmp     sr_loop
sr_locals:
        mov     r15, rsi
        add     r15, 5
        call    sa_sub_locals
sr_none:
        xor     edx, edx
        mov     rax, rbp
        jmp     sr_out
sr_done:
        mov     rax, rbp
        mov     rdx, rbx
        sub     rdx, rbp
        mov     byte [rbx], 10
sr_out:
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbp
        pop     rbx
        ret
sr_put:
        mov     r9, rbp
        add     r9, SCR_LEN
        cmp     rbx, r9
        jae     sr_too_long
        mov     [rbx], al
        inc     rbx
        ret
sr_copy:
        test    rdx, rdx
        jz      sr_copy_out
        mov     r9, rbp
        add     r9, SCR_LEN
        mov     rax, rbx
        add     rax, rdx
        cmp     rax, r9
        ja      sr_too_long
        mov     r9, rdx
sr_copy_l:
        mov     al, [rcx]
        mov     [rbx], al
        inc     rcx
        inc     rbx
        dec     r9
        jnz     sr_copy_l
sr_copy_out:
        ret
sr_too_long:
        lea     rsi, [err_long]
        mov     edx, err_long_len
        jmp     sa_err_line
sa_sub_locals:
        push    r13
        push    r14
        push    r15
sl_loop:
sl_s1:
        cmp     r15, r13
        jae     sl_done
        movzx   eax, byte [r15]
        cmp     al, ' '
        je      sl_s2
        cmp     al, 9
        jne     sl_head
sl_s2:
        inc     r15
        jmp     sl_s1
sl_head:
        cmp     al, ';'
        je      sl_done
        mov     r10, r15
sl_w:
        cmp     r15, r13
        jae     sl_w_end
        movzx   eax, byte [r15]
        test    byte [r12 + rax], 1
        jz      sl_w_end
        inc     r15
        jmp     sl_w
sl_w_end:
        mov     r11, r15
        sub     r11, r10
        test    r11, r11
        jz      sl_done
        cmp     r11, 24
        ja      sl_bad
        mov     rax, [r14]
        cmp     rax, 16
        jae     sl_bad
        mov     r9, rax
        shl     r9, 5
        lea     rbx, [r14 + r9 + SUB_AT]
        mov     [rbx], r10
        mov     [rbx + 8], r11
        mov     r9, rax
        imul    r9, r9, 40
        lea     rbp, [r14 + r9 + NAME_AT]
        mov     word [rbp], 0x2e2e
        mov     rax, [mac_seq]
        inc     rax
        mov     [mac_seq], rax
        dec     rax
        lea     r9, [rbp + 2]
        call    sl_num
        mov     byte [r9], '_'
        inc     r9
        mov     rcx, r10
        mov     rdx, r11
sl_copy:
        test    rdx, rdx
        jz      sl_copied
        mov     al, [rcx]
        mov     [r9], al
        inc     rcx
        inc     r9
        dec     rdx
        jmp     sl_copy
sl_copied:
        sub     r9, rbp
        mov     [rbx + 16], rbp
        mov     [rbx + 24], r9
        inc     qword [r14]
sl_skip:
        cmp     r15, r13
        jae     sl_done
        movzx   eax, byte [r15]
        cmp     al, ' '
        je      sl_skip_n
        cmp     al, 9
        je      sl_skip_n
        cmp     al, ','
        je      sl_comma
        cmp     al, ';'
        je      sl_done
sl_bad:
        lea     rsi, [err_arg]
        mov     edx, err_arg_len
        mov     r8, r10
        mov     rcx, r11
        jmp     sa_err_two
sl_comma:
        inc     r15
        jmp     sl_loop
sl_skip_n:
        inc     r15
        jmp     sl_skip
sl_done:
        pop     r15
        pop     r14
        pop     r13
        ret
sl_num:
        sub     rsp, 32
        mov     r8, rsp
        mov     rcx, 10
sl_n_l:
        xor     edx, edx
        div     rcx
        add     dl, '0'
        mov     [r8], dl
        inc     r8
        test    rax, rax
        jnz     sl_n_l
sl_n_out:
        dec     r8
        mov     al, [r8]
        mov     [r9], al
        inc     r9
        cmp     r8, rsp
        ja      sl_n_out
        add     rsp, 32
        ret
pp_repeat:
        cmp     qword [mac_lv], 0
        jne     pr_bad
        mov     r13, [pp_wp]
        add     r13, [pp_wl]
        call    sa_skip
        cmp     r13, r12
        jae     pp_arg_bad
        mov     rbp, r13
        call    sa_num
        cmp     r13, rbp
        je      pp_arg_bad
        test    rax, rax
        js      pp_arg_bad
        push    rbp
        push    r12
        push    r13
        push    r14
        push    r15
        sub     rsp, 40
        mov     [rsp], rax
        mov     r10, r13
        mov     r11, [src_base]
        add     r11, [src_len]
pr_nl:
        cmp     r10, r11
        jae     pr_bad
        cmp     byte [r10], 10
        je      pr_nl_ok
        inc     r10
        jmp     pr_nl
pr_nl_ok:
        inc     r10
        mov     [rsp + 8], r10
        lea     r13, [sa_cls]
        xor     r9d, r9d
pr_scan:
        cmp     r10, r11
        jae     pr_bad
        mov     [rsp + 24], r10
        mov     rsi, r10
pr_blank:
        cmp     rsi, r11
        jae     pr_next
        movzx   eax, byte [rsi]
        test    byte [r13 + rax], 4
        jz      pr_head
        inc     rsi
        jmp     pr_blank
pr_head:
        cmp     al, ';'
        je      pr_next
        mov     eax, [rsi]
        cmp     eax, 'repe'
        jne     pr_end_word
        lea     rcx, [rsi + 4]
        cmp     rcx, r11
        jae     pr_next
        cmp     word [rsi + 4], 'at'
        jne     pr_next
        lea     rcx, [rsi + 6]
        cmp     rcx, r11
        jae     pr_deeper
        movzx   edx, byte [rcx]
        test    byte [r13 + rdx], 1
        jnz     pr_next
pr_deeper:
        inc     r9d
        jmp     pr_next
pr_end_word:
        mov     eax, [rsi]
        and     eax, 0xffffff
        cmp     eax, 'end'
        jne     pr_next
        lea     rcx, [rsi + 3]
        cmp     rcx, r11
        jae     pr_next
        movzx   edx, byte [rcx]
        test    byte [r13 + rdx], 1
        jnz     pr_next
        inc     rcx
pr_e_blank:
        cmp     rcx, r11
        jae     pr_next
        movzx   edx, byte [rcx]
        test    byte [r13 + rdx], 4
        jz      pr_e_word
        inc     rcx
        jmp     pr_e_blank
pr_e_word:
        lea     rdx, [rcx + 6]
        cmp     rdx, r11
        ja      pr_next
        cmp     dword [rcx], 'repe'
        jne     pr_next
        cmp     word [rcx + 4], 'at'
        jne     pr_next
        test    r9d, r9d
        jz      pr_closed
        dec     r9d
        jmp     pr_next
pr_closed:
        mov     rax, [rsp + 24]
        mov     [rsp + 16], rax
        mov     r14, rax
pr_c_nl:
        cmp     r14, r11
        jae     pr_run
        cmp     byte [r14], 10
        je      pr_c_out
        inc     r14
        jmp     pr_c_nl
pr_c_out:
        inc     r14
        mov     [pr_after], r14
pr_run:
        mov     rax, [rsp + 8]
        mov     rdx, [rsp + 16]
        mov     rcx, [rsp]
        xor     esi, esi
        xor     edi, edi
        xor     r8d, r8d
        call    sa_mac_run
        add     rsp, 40
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbp
        mov     r14, [pr_after]
        jmp     pp_line_done
pr_next:
        mov     r10, [rsp + 24]
pr_next_nl:
        cmp     r10, r11
        jae     pr_bad
        cmp     byte [r10], 10
        je      pr_next_out
        inc     r10
        jmp     pr_next_nl
pr_next_out:
        inc     r10
        jmp     pr_scan
pr_bad:
        lea     rsi, [err_rep]
        mov     edx, err_rep_len
        jmp     sa_err_line
        align 16                            ; a hot path: on a line of its own
db_or_line:
        mov     r8, r12
        sub     r8, r13
        mov     [line_beg], r13
        mov     [line_len], r8
        call    sa_trim
        mov     al, [r13]
        cmp     al, 'd'
        jne     sl_trimmed
        call    db_try
        jnc     sl_trimmed
        ret
        align 16                            ; a hot path: on a line of its own
db_try:
        push    r13
        push    rbx
        lea     rcx, [r13 + 1]
        cmp     rcx, r12
        jae     dbt_no
        movzx   eax, byte [r13 + 1]
        mov     r11d, 1
        cmp     al, 'b'
        je      dbt_d
        mov     r11d, 2
        cmp     al, 'w'
        je      dbt_d
        mov     r11d, 4
        cmp     al, 'd'
        je      dbt_d
        mov     r11d, 8
        cmp     al, 'q'
        jne     dbt_no
dbt_d:
        add     r13, 2
        cmp     r13, r12
        jae     dbt_no
        movzx   eax, byte [r13]
        cmp     al, ' '
        je      dbt_val
        cmp     al, 9
        jne     dbt_no
dbt_val:
        inc     r13
dbt_vsp:
        cmp     r13, r12
        jae     dbt_no
        movzx   eax, byte [r13]
        cmp     al, ' '
        je      dbt_val
        cmp     al, 9
        je      dbt_val
        sub     al, '0'
        cmp     al, 9
        ja      dbt_no
        call    sa_num
        mov     r9, rax
        cmp     r11d, 1
        je      dbt_e1
        cmp     r11d, 2
        je      dbt_e2
        cmp     r11d, 4
        je      dbt_e4
        mov     [rbx], r9
        add     rbx, 8
        jmp     dbt_tail
dbt_e1:
        cmp     r9, 255
        ja      dbt_no
        mov     [rbx], r9b
        inc     rbx
        jmp     dbt_tail
dbt_e2:
        cmp     r9, 65535
        ja      dbt_no
        mov     [rbx], r9w
        add     rbx, 2
        jmp     dbt_tail
dbt_e4:
        mov     rax, r9
        shr     rax, 32
        jnz     dbt_no
        mov     [rbx], r9d
        add     rbx, 4
dbt_tail:
        cmp     r13, r12
        jae     dbt_line
        movzx   eax, byte [r13]
        cmp     al, ' '
        je      dbt_tsp
        cmp     al, 9
        je      dbt_tsp
        cmp     al, ';'
        je      dbt_line
        cmp     al, ','
        jne     dbt_no
        jmp     dbt_val
dbt_tsp:
        inc     r13
        cmp     r13, r12
        jae     dbt_line
        movzx   eax, byte [r13]
        cmp     al, ' '
        je      dbt_tsp
        cmp     al, 9
        je      dbt_tsp
        cmp     al, ';'
        je      dbt_line
        cmp     al, ','
        jne     dbt_no
        jmp     dbt_val
dbt_line:
        lea     r14, [r12 + 1]
        add     rsp, 16
        stc
        ret
dbt_no:
        pop     rbx
        pop     r13
        clc
        ret
        align 16
        align 16
sc_walk:
        push    r12
        push    r13
        push    r14
        push    r15
        mov     rax, r13
        sub     rax, [src_base]
        jc      scw_b_inf
        cmp     rax, [src_len]
        jae     scw_b_inf
        mov     [sc_boun], rax
        jmp     scw_b_ok
scw_b_inf:
        mov     rax, 0xffffffff
        mov     [sc_boun], rax
scw_b_ok:
        mov     r11, [sc_colons]
        cmp     r11, 1024
        jae     scw_mm
        mov     r11d, 1024
scw_mm:
        mov     rsi, r11
        shl     rsi, 3
        sub     rsi, r11
        shl     rsi, 3
        mov     [sc_n], r11
        mov     rdx, 3
        mov     r10d, 0x8022
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scw_none
        mov     [sc_mm], rax
        mov     qword [sc_cnt], 0
        mov     qword [sc_rem], 0
        mov     r14, [src_base]
        mov     r15, r14
        add     r15, [src_len]
        xor     r10, r10
        xor     r9, r9
        call    scw_par
        cmp     byte [has_avx2], 0
        je      scw_stop
scw_top:
        cmp     r14, r15
        jae     scw_done
        mov     r13, r14
        cmp     r14, [nl_lim]
        ja      scw_tail
        align 16
scw_scan:
        vmovdqu ymm0, [r14]
        vpcmpeqb ymm0, ymm0, ymm3
        vpmovmskb eax, ymm0
        test    eax, eax
        jnz     scw_hit
        add     r14, 32
        cmp     r14, [nl_lim]
        jbe     scw_scan
scw_tail:
        cmp     r14, r15
        jae     scw_ready
        cmp     byte [r14], 10
        je      scw_ready
        inc     r14
        jmp     scw_tail
scw_hit:
        bsf     eax, eax
        add     r14, rax
scw_ready:
        mov     r12, r14
        lea     r14, [r14 + 1]
        jmp     scw_line
scw_stop:
        cmp     r14, r15
        jae     scw_done
        mov     r13, r14
scw_s:
        cmp     r14, r15
        jae     scw_sready
        cmp     byte [r14], 10
        je      scw_sready
        inc     r14
        jmp     scw_s
scw_sready:
        mov     r12, r14
        lea     r14, [r14 + 1]
        jmp     scw_line
scw_line:
        cmp     r13, r12
        jae     scw_next
        cmp     byte [r12 - 1], 13
        jne     scw_cr
        dec     r12
scw_cr:
        call    sa_skip
        cmp     r13, r12
        jae     scw_next
        cmp     byte [r13], ';'
        je      scw_next
        movzx   eax, byte [r13]
        test    byte [sa_cls + rax], 1
        jz      scw_next
        call    sa_word
        mov     r11, rax
        mov     rdi, r13
        sub     rdi, rax
        cmp     r13, r12
        jae     scw_next
        cmp     byte [r13], ':'
        je      scw_rec
        call    sa_skip
        cmp     r13, r12
        jae     scw_next
        movzx   eax, byte [r13]
        test    byte [sa_cls + rax], 1
        jz      scw_next
        call    sa_word
        cmp     rax, 2
        jne     scw_next
        movzx   ecx, word [r13 - 2]
        cmp     ecx, 'db'
        je      scw_rec
        cmp     ecx, 'dw'
        je      scw_rec
        cmp     ecx, 'dd'
        je      scw_rec
        cmp     ecx, 'dq'
        jne     scw_next
scw_rec:
        mov     rsi, rdi
        mov     rax, r11
        cmp     rax, 8
        ja      scw_long
        mov     r8, [rsi]
        and     r8, [mask_tbl + rax*8]
        jmp     scw_app
scw_long:
        mov     r8, rsi
        bts     r8, 63
scw_app:
        cmp     byte [sc_dead], 0
        jne     scw_next
        mov     rdx, [sc_n]
        cmp     r10, rdx
        jb      scw_room
        call    sc_grow_mm
        cmp     byte [sc_dead], 0
        jne     scw_next
scw_room:
        mov     rcx, [sc_mm]
        mov     rdx, r10
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        mov     [rcx + rdx], r8
        mov     [rcx + rdx + 8], r10d
        mov     [rcx + rdx + 16], ax
        mov     rdx, [sc_n]
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        add     rdx, rdx
        add     rdx, [sc_mm]
        lea     rdx, [rdx + r10*8]
        mov     rax, rsi
        sub     rax, [src_base]
        mov     [rdx], eax
        cmp     rax, [sc_boun]
        jbe     scw_cnt
        inc     r9
scw_cnt:
        inc     r10
scw_next:
        cmp     byte [has_avx2], 0
        jne     scw_top
        jmp     scw_stop
scw_done:
        mov     [sc_cnt], r10
        mov     [sc_rem], r9
        cmp     byte [sc_par], 0
        je      scw_fin
        call    scw_join
scw_fin:
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        ret
scw_none:
        xor     r9, r9
        mov     [sc_rem], r9
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        ret
sc_grow_mm:
        push    rax
        push    r8
        push    r9
        push    r10
        push    rsi
        mov     r11, [sc_n]
        mov     rdx, r11
        add     r11, r11
        mov     rsi, r11
        shl     rsi, 3
        sub     rsi, r11
        shl     rsi, 4
        push    rdx
        mov     edx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        pop     rdx
        cmp     rax, 0
        jl      scg_dead
        mov     rdi, rax
        push    rax
        mov     rsi, [sc_mm]
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        rep movsb
        mov     rsi, [sc_mm]
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        add     rcx, rcx
        add     rsi, rcx
        pop     rax
        mov     rdi, rax
        push    rax
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 4
        add     rcx, rcx
        add     rdi, rcx
        mov     rcx, rdx
        shl     rcx, 3
        rep movsb
        pop     rax
        mov     [sc_mm], rax
        add     rdx, rdx
        mov     [sc_n], rdx
scg_out:
        pop     rsi
        pop     r10
        pop     r9
        pop     r8
        pop     rax
        ret
scg_dead:
        mov     byte [sc_dead], 1
        jmp     scg_out
sc_bset:
        mov     rax, [sc_bm]
        mov     rcx, rdx
        shr     rcx, 6
        lea     rax, [rax + rcx*8]
        mov     rcx, rdx
        and     ecx, 63
        mov     rdx, 1
        shl     rdx, cl
        mov     rcx, [rax]
        or      rcx, rdx
        mov     [rax], rcx
        ret
        align 16
sc_first:
        mov     byte [sc_try], 0
        mov     qword [sc_next], 0
        mov     rax, 0xffffffff
        mov     [sc_nextoff], rax
        mov     rax, [sym_size]
        shr     rax, 3
        mov     rsi, rax
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scf_out
        mov     [sc_bm], rax
        mov     rax, [sym_use]
        shl     rax, 4
        mov     rsi, rax
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scf_out
        mov     [sc_pre], rax
        mov     rsi, 65536
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scf_out
        mov     [sc_log], rax
        mov     qword [sc_log_n], 0
        mov     qword [sc_log_cap], 4096
        mov     qword [sc_side_n], 0
        mov     rsi, [sym_base]
        mov     rdi, rsi
        add     rdi, [sym_size]
        mov     r8, [sc_pre]
        xor     r10, r10
scf_pw:
        cmp     rsi, rdi
        jae     scf_pw_done
        mov     rcx, [rsi]
        test    rcx, rcx
        jz      scf_pw_next
        cmp     rcx, 1
        je      scf_pw_next
        mov     r9, rcx
        mov     rdx, rsi
        sub     rdx, [sym_base]
        shr     rdx, 4
        call    sc_bset
        mov     rcx, r10
        shl     rcx, 4
        mov     [r8 + rcx], r9
        movzx   eax, word [rsi + 12]
        mov     [r8 + rcx + 8], rax
        inc     r10
scf_pw_next:
        add     rsi, 16
        jmp     scf_pw
scf_pw_done:
        mov     [sc_pre_n], r10
        call    sc_sort
        mov     rsi, [sc_mm]
        mov     r9, 1
scf_d:
        cmp     r9, [sc_cnt]
        jae     scf_d_ok
        mov     rdx, r9
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        mov     rax, [rsi + rdx + 8]
        mov     rcx, [rsi + rdx - 16]
        mov     r8, rax
        shr     r8, 32
        mov     r10, rcx
        shr     r10, 32
        cmp     r8, r10
        jne     scf_d_next
        mov     rax, [rsi + rdx]
        mov     rcx, [rsi + rdx - 24]
        cmp     rax, rcx
        je      scf_out
        test    rax, rcx
        jns     scf_d_next
        movzx   r11d, word [rsi + rdx + 16]
        movzx   r8d, word [rsi + rdx - 8]
        cmp     r8, r11
        jne     scf_d_next
        btr     rax, 63
        btr     rcx, 63
        push    rsi
        mov     rsi, rax
        mov     rdi, rcx
        mov     rdx, r11
        call    sa_same
        pop     rsi
        test    eax, eax
        jnz     scf_out
scf_d_next:
        inc     r9
        jmp     scf_d
scf_d_ok:
        mov     rsi, [sc_pre]
        xor     r9, r9
scf_p:
        cmp     r9, [sc_pre_n]
        jae     scf_p_ok
        mov     rcx, r9
        shl     rcx, 4
        mov     rdx, [rsi + rcx]
        mov     r11, [rsi + rcx + 8]
        call    sa_ihash
        and     rax, [sym_mask]
        mov     [sc_t0], rax
        mov     r8, 0
        mov     rcx, [sc_cnt]
scf_bs:
        cmp     r8, rcx
        jae     scf_p_next
        mov     r10, r8
        add     r10, rcx
        shr     r10, 1
        push    r10
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     rax, [sc_mm]
        mov     rax, [rax + r10 + 8]
        shr     rax, 32
        pop     r10
        cmp     rax, [sc_t0]
        jb      scf_bs_up
        ja      scf_bs_dn
        jmp     scf_grp
scf_bs_up:
        lea     r8, [r10 + 1]
        jmp     scf_bs
scf_bs_dn:
        mov     rcx, r10
        jmp     scf_bs
scf_grp:
        mov     rcx, [sc_mm]
scf_gw:
        test    r10, r10
        jz      scf_gc
        mov     rax, r10
        dec     rax
        lea     rax, [rax + rax*2]
        shl     rax, 3
        mov     rax, [rcx + rax + 8]
        shr     rax, 32
        cmp     rax, [sc_t0]
        jne     scf_gc
        dec     r10
        jmp     scf_gw
scf_gc:
        mov     rax, r10
        lea     rax, [rax + rax*2]
        shl     rax, 3
        mov     rax, [rcx + rax + 8]
        shr     rax, 32
        cmp     rax, [sc_t0]
        jne     scf_p_next
        mov     rax, r10
        lea     rax, [rax + rax*2]
        shl     rax, 3
        mov     rax, [rcx + rax]
        cmp     rax, rdx
        je      scf_out
        test    rax, rdx
        jns     scf_gc_next
        mov     r8, r10
        lea     r8, [r8 + r8*2]
        shl     r8, 3
        movzx   r8d, word [rcx + r8 + 16]
        cmp     r8, r11
        jne     scf_gc_next
        btr     rax, 63
        btr     rdx, 63
        push    rcx
        push    rsi
        mov     rsi, rax
        mov     rdi, rdx
        mov     rdx, r11
        call    sa_same
        pop     rsi
        pop     rcx
        test    eax, eax
        jnz     scf_out
scf_gc_next:
        inc     r10
        jmp     scf_gc
scf_p_next:
        inc     r9
        jmp     scf_p
scf_p_ok:
        mov     qword [sc_from], 0
        call    sc_fill
        mov     rax, [sc_mm]
        mov     rcx, [sc_n]
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        add     rcx, rcx
        add     rax, rcx
        xor     r9, r9
scf_st:
        cmp     r9, [sc_cnt]
        jae     scf_st_done
        mov     rdx, [rax + r9*8]
        mov     r8, rdx
        shr     r8, 32
        shl     r8, 4
        add     r8, [sym_base]
        mov     r10d, edx
        cmp     r10, [sc_boun]
        ja      scf_st_cl
        mov     qword [r8], 1
        jmp     scf_st_next
scf_st_cl:
        mov     rcx, 0xffffffff
        cmp     [sc_nextoff], rcx
        jne     scf_st_next
        mov     [sc_next], r9
        mov     [sc_nextoff], r10
scf_st_next:
        inc     r9
        jmp     scf_st
scf_st_done:
        mov     byte [sc_on], 1
scf_out:
        ret
        align 16
sc_sort:
        mov     rdi, [arena]
        add     rdi, SC_HISTB
        mov     ecx, SC_HIST shl 1
        xor     eax, eax
        rep stosd
        mov     rdi, [arena]
        add     rdi, SC_HISTB
        mov     rsi, [sc_mm]
        xor     r9, r9
        align 16
scs_c1:
        mov     r10, r9
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     r8, [rsi + r10]
        movzx   r11d, word [rsi + r10 + 16]
        test    r8, r8
        js      scs_c1l
        mov     rax, r8
        imul    rax, [ih_fib]
        mov     rcx, [sym_shift]
        shr     rax, cl
        jmp     scs_c1h
scs_c1l:
        mov     rdx, r8
        call    sa_ihash
scs_c1h:
        and     rax, [sym_mask]
        mov     [rsi + r10 + 12], eax
        mov     edx, eax
        and     edx, 1023
        inc     qword [rdi + rdx*8]
        inc     r9
        cmp     r9, [sc_cnt]
        jb      scs_c1
        mov     rax, [sc_mm]
        mov     rdx, [sc_n]
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        add     rax, rdx
        xor     r9, r9
scs_p1:
        cmp     r9, SC_HIST
        jae     scs_p1_done
        mov     rdx, [rdi + r9*8]
        mov     [rdi + r9*8], rax
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        add     rax, rdx
        inc     r9
        jmp     scs_p1
scs_p1_done:
        xor     r9, r9
        align 16
scs_s1:
        mov     r10, r9
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     rax, [rsi + r10]
        mov     r11, [rsi + r10 + 8]
        mov     r8, [rsi + r10 + 16]
        mov     rdx, r11
        shr     rdx, 32
        and     edx, 1023
        mov     rcx, [rdi + rdx*8]
        mov     [rcx], rax
        mov     [rcx + 8], r11
        mov     [rcx + 16], r8
        add     qword [rdi + rdx*8], 24
        inc     r9
        cmp     r9, [sc_cnt]
        jb      scs_s1
        mov     rdi, [arena]
        add     rdi, SC_HISTB
        mov     ecx, SC_HIST shl 1
        xor     eax, eax
        rep stosd
        mov     rdi, [arena]
        add     rdi, SC_HISTB
        mov     rsi, [sc_mm]
        mov     rax, [sc_n]
        lea     rax, [rax + rax*2]
        shl     rax, 3
        add     rsi, rax
        xor     r9, r9
scs_c2:
        mov     r10, r9
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     rdx, [rsi + r10 + 8]
        shr     rdx, 32
        shr     rdx, 10
        inc     qword [rdi + rdx*8]
        inc     r9
        cmp     r9, [sc_cnt]
        jb      scs_c2
        mov     rax, [sc_mm]
        xor     r9, r9
scs_p2:
        cmp     r9, SC_HIST
        jae     scs_p2_done
        mov     rdx, [rdi + r9*8]
        mov     [rdi + r9*8], rax
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        add     rax, rdx
        inc     r9
        jmp     scs_p2
scs_p2_done:
        xor     r9, r9
        align 16
scs_s2:
        mov     r10, r9
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     rax, [rsi + r10]
        mov     r11, [rsi + r10 + 8]
        mov     r8, [rsi + r10 + 16]
        mov     rdx, r11
        shr     rdx, 42
        mov     rcx, [rdi + rdx*8]
        mov     [rcx], rax
        mov     [rcx + 8], r11
        mov     [rcx + 16], r8
        add     qword [rdi + rdx*8], 24
        inc     r9
        cmp     r9, [sc_cnt]
        jb      scs_s2
        ret
        align 16
sc_fill:
        mov     rsi, [sc_mm]
        mov     r11, [sc_bm]
        mov     r9, [sc_from]
scb_l:
        cmp     r9, [sc_cnt]
        jae     scb_done
        mov     r10, r9
        lea     r10, [r10 + r10*2]
        shl     r10, 3
        mov     rax, [rsi + r10 + 8]
        mov     r8, rax
        shr     r8, 32
        mov     r10d, eax
        cmp     r10, [sc_from]
        jb      scb_next
        mov     rdx, r8
        align 16                            ; home, around the table
scb_w:
        mov     rax, rdx
        shr     rax, 6
        mov     rax, [r11 + rax*8]
        mov     rcx, rdx
        and     ecx, 63
        shr     rax, cl
        test    rax, 1
        jz      scb_take
        inc     rdx
        and     rdx, [sym_mask]
        jmp     scb_w
scb_take:
        mov     rax, [sc_mm]
        mov     rcx, [sc_n]
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        add     rcx, rcx
        add     rax, rcx
        lea     rax, [rax + r10*8]
        mov     rcx, rdx
        shl     rcx, 32
        mov     r8, [rax]
        or      rcx, r8
        mov     [rax], rcx
        mov     rax, rdx
        shr     rax, 6
        lea     rax, [r11 + rax*8]
        mov     rcx, rdx
        and     ecx, 63
        mov     r8, 1
        shl     r8, cl
        mov     rcx, [rax]
        or      rcx, r8
        mov     [rax], rcx
scb_next:
        inc     r9
        jmp     scb_l
scb_done:
        ret
sc_stones:
        mov     rax, [sc_mm]
        mov     rcx, [sc_n]
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        add     rcx, rcx
        add     rax, rcx
        mov     rdx, [sc_next]
sst_l:
        cmp     rdx, [sc_cnt]
        jae     sst_done
        mov     r8, [rax + rdx*8]
        mov     rcx, r8
        shr     rcx, 32
        shl     rcx, 4
        add     rcx, [sym_base]
        mov     qword [rcx], 1
        inc     rdx
        jmp     sst_l
sst_done:
        ret
sc_rebuild:
        mov     rax, [sym_size]
        shr     rax, 3
        mov     rsi, rax
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scr_off
        mov     [sc_bm], rax
        mov     rsi, [sym_base]
        mov     rdi, rsi
        add     rdi, [sym_size]
scr_w:
        cmp     rsi, rdi
        jae     scr_w_done
        mov     rcx, [rsi]
        test    rcx, rcx
        jz      scr_w_next
        cmp     rcx, 1
        je      scr_w_next
        mov     rdx, rsi
        sub     rdx, [sym_base]
        shr     rdx, 4
        call    sc_bset
scr_w_next:
        add     rsi, 16
        jmp     scr_w
scr_w_done:
        mov     rax, [sc_next]
        mov     [sc_from], rax
        call    sc_sort
        call    sc_fill
        ret
scr_off:
        mov     byte [sc_on], 0
        ret
        align 16
sc_probe:
        mov     [sym_probe0], rax
        test    r9, r9
        js      scp_long
scp_l:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      scp_empty
        cmp     rcx, r9
        je      sd_dup
scp_step:
        pstep   scp_red, sa_sym_grow
scp_step_long:
        pstep   scp_red, sa_sym_grow
scp_red:
        test    r9, r9
        js      scp_long
        jmp     scp_l
scp_empty:
        mov     rdi, rax
        mov     rdx, rax
        sub     rdx, [sym_base]
        shr     rdx, 4
        mov     rsi, [sc_bm]
        mov     r8, rdx
        shr     r8, 6
        mov     r8, [rsi + r8*8]
        mov     rcx, rdx
        and     ecx, 63
        shr     r8, cl
        test    r8, 1
        jnz     scp_red
        mov     rax, rdx
        shr     rax, 6
        lea     rax, [rsi + rax*8]
        mov     rcx, rdx
        and     ecx, 63
        mov     r8, 1
        shl     r8, cl
        mov     rcx, [rax]
        or      rcx, r8
        mov     [rax], rcx
        mov     [rdi], r9
        mov     rcx, rbx
        sub     rcx, [out_base]
        mov     [rdi + 8], ecx
        mov     [rdi + 12], r11w
        movzx   edx, byte [sect]
        mov     [rdi + 14], dl
        inc     qword [sym_use]
        jmp     sc_log_add
scp_long:
        mov     rcx, [rax]
        test    rcx, rcx
        jz      scp_empty
        test    rcx, rcx
        jns     scp_step_long
        cmp     [rax + 12], r11w
        jne     scp_step_long
        btr     rcx, 63
        mov     rsi, rcx
        mov     rdi, r10
        mov     rdx, r11
        mov     r8, rax
        call    sa_same
        test    eax, eax
        mov     rax, r8
        jz      scp_step_long
        jmp     sd_dup
sc_log_find:
        cmp     r11, 8
        ja      sclf_long
        xor     r8, r8
        mov     rcx, [sc_log_n]
sclf_m:
        cmp     r8, rcx
        jae     sclf_side
        mov     rax, r8
        add     rax, rcx
        shr     rax, 1
        mov     rdx, [sc_log]
        push    rax
        shl     rax, 4
        mov     rdx, [rdx + rax]
        pop     rax
        cmp     rdx, r9
        je      sclf_yes
        jb      sclf_up
        mov     rcx, rax
        jmp     sclf_m
sclf_up:
        lea     r8, [rax + 1]
        jmp     sclf_m
sclf_side:
        mov     rsi, [arena]
        add     rsi, SC_SIDEB
        xor     r8, r8
        mov     rcx, [sc_side_n]
sclf_s:
        cmp     r8, rcx
        jae     sclf_no
        mov     rax, r8
        add     rax, rcx
        shr     rax, 1
        mov     r10, rax
        shl     r10, 4
        mov     rdx, [rsi + r10]
        cmp     rdx, r9
        je      sclf_yes
        jb      sclf_sup
        mov     rcx, rax
        jmp     sclf_s
sclf_sup:
        lea     r8, [rax + 1]
        jmp     sclf_s
sclf_long:
        mov     rdi, [sc_log]
        xor     r8, r8
sclf_lm:
        cmp     r8, [sc_log_n]
        jae     sclf_ls
        mov     rcx, r8
        shl     rcx, 4
        mov     rdx, [rdi + rcx]
        test    rdx, rdx
        jns     sclf_lmn
        cmp     [rdi + rcx + 8], r11
        jne     sclf_lmn
        btr     rdx, 63
        push    rdi
        push    r8
        mov     rsi, rdx
        mov     rdi, r10
        mov     rdx, r11
        call    sa_same
        pop     r8
        pop     rdi
        test    eax, eax
        jnz     sclf_yes
sclf_lmn:
        inc     r8
        jmp     sclf_lm
sclf_ls:
        mov     rsi, [arena]
        add     rsi, SC_SIDEB
        xor     r8, r8
sclf_l2:
        cmp     r8, [sc_side_n]
        jae     sclf_no
        mov     rcx, r8
        shl     rcx, 4
        mov     rdx, [rsi + rcx]
        test    rdx, rdx
        jns     sclf_l2n
        cmp     [rsi + rcx + 8], r11
        jne     sclf_l2n
        btr     rdx, 63
        push    rsi
        push    r8
        mov     rsi, rdx
        mov     rdi, r10
        mov     rdx, r11
        call    sa_same
        pop     r8
        pop     rsi
        test    eax, eax
        jnz     sclf_yes
sclf_l2n:
        inc     r8
        jmp     sclf_l2
sclf_yes:
        mov     eax, 1
        ret
sclf_no:
        xor     eax, eax
        ret
sc_log_add:
        mov     rsi, [arena]
        add     rsi, SC_SIDEB
        xor     r8, r8
        mov     rcx, [sc_side_n]
scgl_s:
        cmp     r8, rcx
        jae     scgl_ins
        mov     rax, r8
        add     rax, rcx
        shr     rax, 1
        mov     r10, rax
        shl     r10, 4
        mov     rdx, [rsi + r10]
        cmp     rdx, r9
        jb      scgl_up
        mov     rcx, rax
        jmp     scgl_s
scgl_up:
        lea     r8, [rax + 1]
        jmp     scgl_s
scgl_ins:
        mov     rax, [sc_side_n]
scgl_mv:
        cmp     rax, r8
        jbe     scgl_put
        mov     r10, rax
        shl     r10, 4
        mov     rdx, [rsi + r10 - 16]
        mov     rcx, [rsi + r10 - 8]
        mov     [rsi + r10], rdx
        mov     [rsi + r10 + 8], rcx
        dec     rax
        jmp     scgl_mv
scgl_put:
        mov     r10, r8
        shl     r10, 4
        mov     [rsi + r10], r9
        mov     [rsi + r10 + 8], r11
        inc     qword [sc_side_n]
        cmp     qword [sc_side_n], SC_SIDE
        jb      scgl_done
        mov     rax, [sc_log_n]
        add     rax, [sc_side_n]
        cmp     rax, [sc_log_cap]
        jbe     scgl_cap
        mov     r11, [sc_log_cap]
        add     r11, r11
        shl     r11, 4
        push    rsi
        mov     rsi, r11
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        pop     rsi
        cmp     rax, 0
        jl      scgl_full
        mov     rdi, rax
        push    rax
        mov     rsi, [sc_log]
        mov     rcx, [sc_log_n]
        shl     rcx, 4
        rep movsb
        pop     rax
        mov     [sc_log], rax
        mov     rax, [sc_log_cap]
        add     rax, rax
        mov     [sc_log_cap], rax
scgl_cap:
        mov     r8, [sc_log_n]
        dec     r8
        mov     r9, [sc_side_n]
        dec     r9
        mov     r10, [sc_log_n]
        add     r10, [sc_side_n]
        dec     r10
        mov     rdi, [sc_log]
scgl_mtest:
        cmp     r10, 0
        jl      scgl_mend
scgl_m:
        cmp     r9, 0
        jl      scgl_mmain
        cmp     r8, 0
        jl      scgl_mside
        mov     rcx, r8
        shl     rcx, 4
        mov     rax, [rdi + rcx]
        mov     rcx, r9
        shl     rcx, 4
        mov     rdx, [rsi + rcx]
        cmp     rax, rdx
        jb      scgl_mside
        mov     rcx, r8
        shl     rcx, 4
        mov     rax, [rdi + rcx]
        mov     rdx, [rdi + rcx + 8]
        mov     rcx, r10
        shl     rcx, 4
        mov     [rdi + rcx], rax
        mov     [rdi + rcx + 8], rdx
        dec     r10
        dec     r8
        jmp     scgl_mtest
scgl_mside:
        mov     rcx, r9
        shl     rcx, 4
        mov     rax, [rsi + rcx]
        mov     rdx, [rsi + rcx + 8]
        mov     rcx, r10
        shl     rcx, 4
        mov     [rdi + rcx], rax
        mov     [rdi + rcx + 8], rdx
        dec     r10
        dec     r9
        jmp     scgl_mtest
scgl_mmain:
        cmp     r8, 0
        jl      scgl_mend
        mov     rcx, r8
        shl     rcx, 4
        mov     rax, [rdi + rcx]
        mov     rdx, [rdi + rcx + 8]
        mov     rcx, r10
        shl     rcx, 4
        mov     [rdi + rcx], rax
        mov     [rdi + rcx + 8], rdx
        dec     r10
        dec     r8
        jmp     scgl_mtest
scgl_mend:
        mov     rax, [sc_log_n]
        add     rax, [sc_side_n]
        mov     [sc_log_n], rax
        mov     qword [sc_side_n], 0
scgl_done:
        ret
scgl_full:
        jmp     sa_full
sd_slot_write:
        cmp     r11, 8
        ja      sdsl_long
        mov     r9, [r10]
        and     r9, [mask_tbl + r11*8]
        jmp     sdsl_key
sdsl_long:
        mov     r9, r10
        bts     r9, 63
sdsl_key:
        cmp     qword [sc_log_n], 0
        jne     sdsl_log
        cmp     qword [sc_side_n], 0
        jne     sdsl_log
        jmp     sdsl_write
sdsl_log:
        call    sc_log_find
        test    eax, eax
        jnz     sd_dup
sdsl_write:
        mov     rax, [sc_slot]
        mov     [rax], r9
        mov     rcx, rbx
        sub     rcx, [out_base]
        mov     [rax + 8], ecx
        mov     [rax + 12], r11w
        movzx   edx, byte [sect]
        mov     [rax + 14], dl
        inc     qword [sym_use]
        mov     byte [sc_preslot], 0
        ret
sc_define:
        mov     rax, rdi
        sub     rax, [src_base]
        jc      sd_plain
        cmp     rax, [src_len]
        jae     sd_plain
        cmp     rax, [sc_nextoff]
        jne     sd_plain
        mov     r10, rdi
        mov     r11, rdx
        mov     rcx, [sc_mm]
        mov     rdx, [sc_n]
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 4
        add     rcx, rdx
        mov     rdx, [sc_next]
        mov     rax, [rcx + rdx*8]
        inc     qword [sc_next]
        mov     rdx, [sc_next]
        cmp     rdx, [sc_cnt]
        jae     sc_de_end
        mov     edx, dword [rcx + rdx*8]
        mov     [sc_nextoff], rdx
        jmp     sc_de_ok
sc_de_end:
        mov     rdx, 0xffffffff
        mov     [sc_nextoff], rdx
sc_de_ok:
        mov     rdx, rax
        shr     rdx, 32
        shl     rdx, 4
        add     rdx, [sym_base]
        mov     [sc_slot], rdx
        mov     byte [sc_preslot], 1
        jmp     sd_word
sc_head:
        call    cc_scan
        mov     [sc_t0], rax
        mov     byte [sc_tried], 1
        cmp     qword [sc_colons], SC_GATE
        jb      sch_cc
        cmp     dword [src_len + 4], 0
        jne     sch_cc
        call    sc_walk
        cmp     qword [sc_rem], SC_MIN
        jb      sch_cc
        mov     rax, [sym_use]
        add     rax, [sc_cnt]
        mov     rdx, rax
        shr     rdx, 3
        add     rax, rdx
        inc     rax
        bsr     rcx, rax
        inc     rcx
        mov     rax, 1
        shl     rax, cl
        cmp     rax, SC_MAXS
        ja      sch_cc
        shl     rax, 4
        cmp     rax, [sym_size]
        jbe     sch_cc
        mov     byte [sc_try], 1
        ret
sch_cc:
        mov     rax, [sc_t0]
        ret
sc_grow_rebuild:
        mov     esi, dword [sym_size]
        add     esi, esi
        mov     [sym_newsize], rsi
        jmp     sg_map
sc_after:
        cmp     byte [sc_try], 0
        je      sca_rb
        call    sc_first
        ret
sca_rb:
        cmp     byte [sc_on], 0
        je      sca_out
        call    sc_rebuild
sca_out:
        ret
sc_run_done:
        cmp     byte [sc_on], 0
        je      srd_out
        call    sc_stones
srd_out:
        ret
        align 16
scw_par:
        push    rsi
        push    rdi
        push    r8
        push    r9
        push    r10
        push    r11
        call    scw_cores
        cmp     rax, 2
        jb      scw_p_out
        mov     r8, [src_base]
        mov     r9, [src_len]
        cmp     r9, SCW_GATE
        jb      scw_p_out
        mov     rax, r9
        imul    rax, rax, 153
        shr     rax, 8
        lea     rsi, [r8 + rax]
        lea     rdi, [r8 + r9]
scw_p_s:
        cmp     rsi, rdi
        jae     scw_p_out
        cmp     byte [rsi], 10
        je      scw_p_b
        inc     rsi
        jmp     scw_p_s
scw_p_b:
        inc     rsi
        mov     [wk_start], rsi
        mov     rax, rsi
        sub     rax, r8
        mov     rcx, [sc_colons]
        imul    rax, rcx
        xor     edx, edx
        mov     rcx, r9
        div     rcx
        add     rax, 1024
        mov     [wk_n], rax
        mov     rsi, rax
        shl     rsi, 3
        sub     rsi, rax
        shl     rsi, 3
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scw_p_out
        mov     [wk_mm], rax
        mov     qword [wk_cnt], 0
        mov     qword [wk_rem], 0
        mov     byte [wk_dead], 0
        mov     byte [wk_done], 0
        mov     rsi, SCW_STACK
        mov     rdx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        cmp     rax, 0
        jl      scw_p_unrec
        mov     [wk_stack], rax
        lea     rcx, [rax + SCW_STACK - 8]
        lea     rdx, [wk_body]
        mov     [rcx], rdx
        mov     rdi, 0x00050f00
        lea     rsi, [rax + SCW_STACK - 8]
        xor     edx, edx
        xor     r10d, r10d
        xor     r8d, r8d
        mov     eax, SYS_clone
        syscall
        test    eax, eax
        jnz     scw_p_dad
        ret
scw_p_dad:
        cmp     rax, 0
        jl      scw_p_nothr
        mov     r15, [wk_start]
        mov     byte [sc_par], 1
scw_p_out:
        pop     r11
        pop     r10
        pop     r9
        pop     r8
        pop     rdi
        pop     rsi
        ret
scw_p_nothr:
        mov     rdi, [wk_stack]
        mov     esi, SCW_STACK
        mov     eax, SYS_munmap
        syscall
        mov     rdi, [wk_mm]
        mov     rsi, [wk_n]
        imul    rsi, rsi, 56
        mov     eax, SYS_munmap
        syscall
        jmp     scw_p_out
scw_p_unrec:
        mov     rdi, [wk_mm]
        mov     rsi, [wk_n]
        imul    rsi, rsi, 56
        mov     eax, SYS_munmap
        syscall
        jmp     scw_p_out
scw_cores:
        mov     qword [scw_mask], 0
        xor     edi, edi
        mov     esi, 8
        lea     rdx, [scw_mask]
        mov     eax, SYS_sched_getaffinity
        syscall
        cmp     rax, 0
        jl      scw_co_one
        mov     rdx, [scw_mask]
        xor     ecx, ecx
scw_co_c:
        test    rdx, rdx
        jz      scw_co_d
        inc     ecx
        mov     r8, rdx
        dec     rdx
        and     rdx, r8
        jmp     scw_co_c
scw_co_d:
        mov     eax, ecx
        ret
scw_co_one:
        xor     eax, eax
        ret
wk_body:
        xor     r10d, r10d
        xor     r9d, r9d
        mov     r14, [wk_start]
        mov     r15, [src_base]
        add     r15, [src_len]
        cmp     byte [has_avx2], 0
        je      wkb_stop
        vpbroadcastb ymm3, byte [nl_ch]
        vmovdqu xmm12, [w_nib_mask]
        vpxor   xmm13, xmm13, xmm13
        vmovdqu xmm14, [w_hi_tbl]
        vmovdqu xmm15, [w_lo_tbl]
        align 16
wkb_top:
        cmp     r14, r15
        jae     wkb_done
        mov     r13, r14
        cmp     r14, [nl_lim]
        ja      wkb_tail
        align 16
wkb_scan:
        vmovdqu ymm0, [r14]
        vpcmpeqb ymm0, ymm0, ymm3
        vpmovmskb eax, ymm0
        test    eax, eax
        jnz     wkb_hit
        add     r14, 32
        cmp     r14, [nl_lim]
        jbe     wkb_scan
wkb_tail:
        cmp     r14, r15
        jae     wkb_ready
        cmp     byte [r14], 10
        je      wkb_ready
        inc     r14
        jmp     wkb_tail
wkb_hit:
        bsf     eax, eax
        add     r14, rax
wkb_ready:
        mov     r12, r14
        lea     r14, [r14 + 1]
        jmp     wkb_line
wkb_stop:
        cmp     r14, r15
        jae     wkb_done
        mov     r13, r14
wkb_s:
        cmp     r14, r15
        jae     wkb_sready
        cmp     byte [r14], 10
        je      wkb_sready
        inc     r14
        jmp     wkb_s
wkb_sready:
        mov     r12, r14
        lea     r14, [r14 + 1]
wkb_line:
        cmp     r13, r12
        jae     wkb_next
        cmp     byte [r12 - 1], 13
        jne     wkb_cr
        dec     r12
wkb_cr:
        call    sa_skip
        cmp     r13, r12
        jae     wkb_next
        cmp     byte [r13], ';'
        je      wkb_next
        movzx   eax, byte [r13]
        test    byte [sa_cls + rax], 1
        jz      wkb_next
        call    sa_word
        mov     r11, rax
        mov     rdi, r13
        sub     rdi, rax
        cmp     r13, r12
        jae     wkb_next
        cmp     byte [r13], ':'
        je      wkb_rec
        call    sa_skip
        cmp     r13, r12
        jae     wkb_next
        movzx   eax, byte [r13]
        test    byte [sa_cls + rax], 1
        jz      wkb_next
        call    sa_word
        cmp     rax, 2
        jne     wkb_next
        movzx   ecx, word [r13 - 2]
        cmp     ecx, 'db'
        je      wkb_rec
        cmp     ecx, 'dw'
        je      wkb_rec
        cmp     ecx, 'dd'
        je      wkb_rec
        cmp     ecx, 'dq'
        jne     wkb_next
wkb_rec:
        mov     rsi, rdi
        mov     rax, r11
        cmp     rax, 8
        ja      wkb_long
        mov     r8, [rsi]
        and     r8, [mask_tbl + rax*8]
        jmp     wkb_app
wkb_long:
        mov     r8, rsi
        bts     r8, 63
wkb_app:
        cmp     byte [wk_dead], 0
        jne     wkb_next
        mov     rdx, [wk_n]
        cmp     r10, rdx
        jb      wkb_room
        call    wkb_grow
        cmp     byte [wk_dead], 0
        jne     wkb_next
wkb_room:
        mov     rcx, [wk_mm]
        mov     rdx, r10
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        mov     [rcx + rdx], r8
        mov     [rcx + rdx + 8], r10d
        mov     [rcx + rdx + 16], ax
        mov     rdx, [wk_n]
        lea     rdx, [rdx + rdx*2]
        shl     rdx, 3
        add     rdx, rdx
        add     rdx, [wk_mm]
        lea     rdx, [rdx + r10*8]
        mov     rax, rsi
        sub     rax, [src_base]
        mov     [rdx], eax
        cmp     rax, [sc_boun]
        jbe     wkb_cnt
        inc     r9
wkb_cnt:
        inc     r10
wkb_next:
        cmp     byte [has_avx2], 0
        jne     wkb_top
        jmp     wkb_stop
wkb_done:
        mov     [wk_cnt], r10
        mov     [wk_rem], r9
        mov     byte [wk_done], 1
        xor     edi, edi
        mov     eax, SYS_exit
        syscall
wkb_grow:
        push    rax
        push    r8
        push    r9
        push    r10
        push    rsi
        mov     r11, [wk_n]
        mov     rdx, r11
        add     r11, r11
        mov     rsi, r11
        shl     rsi, 3
        sub     rsi, r11
        shl     rsi, 4
        push    rdx
        mov     edx, 3
        mov     r10d, 0x22
        mov     r8, -1
        xor     r9d, r9d
        xor     edi, edi
        mov     eax, SYS_mmap
        syscall
        pop     rdx
        cmp     rax, 0
        jl      wkg_dead
        mov     rdi, rax
        push    rax
        mov     rsi, [wk_mm]
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        rep     movsb
        mov     rsi, [wk_mm]
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 3
        add     rcx, rcx
        add     rsi, rcx
        pop     rax
        mov     rdi, rax
        push    rax
        mov     rcx, rdx
        lea     rcx, [rcx + rcx*2]
        shl     rcx, 4
        add     rcx, rcx
        add     rdi, rcx
        mov     rcx, rdx
        shl     rcx, 3
        rep     movsb
        pop     rax
        mov     [wk_mm], rax
        add     rdx, rdx
        mov     [wk_n], rdx
wkg_out:
        pop     rsi
        pop     r10
        pop     r9
        pop     r8
        pop     rax
        ret
wkg_dead:
        mov     byte [wk_dead], 1
        jmp     wkg_out
        align 16
scw_join:
        push    rcx
        push    rdx
        push    rsi
        push    rdi
        push    r8
        push    r9
        push    r10
        push    r11
scw_j_w:
        pause
        cmp     byte [wk_done], 0
        je      scw_j_w
scw_j_d:
        mov     r8, [wk_cnt]
        test    r8, r8
        jz      scw_j_none
        mov     r9, [sc_cnt]
        mov     rcx, [sc_n]
        lea     rax, [r9 + r8]
        cmp     rax, rcx
        jbe     scw_j_rm
scw_j_gr:
        call    sc_grow_mm
        cmp     byte [sc_dead], 0
        jne     scw_j_none
        jmp     scw_j_d
scw_j_rm:
        mov     rsi, [wk_mm]
        mov     rdi, [sc_mm]
        mov     rcx, r9
        imul    rcx, rcx, 24
        add     rdi, rcx
        mov     rcx, r8
        imul    rcx, rcx, 24
        push    rdi
        push    rcx
        rep     movsb
        pop     rcx
        pop     rdi
        mov     eax, r9d
        add     eax, r8d
scw_j_n:
        mov     [rdi + rcx - 16], eax
        sub     eax, 1
        sub     rcx, 24
        jnz     scw_j_n
        mov     rsi, [wk_mm]
        mov     rcx, [wk_n]
        imul    rcx, rcx, 48
        add     rsi, rcx
        mov     rdi, [sc_mm]
        mov     rcx, [sc_n]
        imul    rcx, rcx, 48
        add     rdi, rcx
        mov     rcx, r9
        imul    rcx, rcx, 8
        add     rdi, rcx
        mov     rcx, r8
        imul    rcx, rcx, 8
        rep     movsb
        add     [sc_cnt], r8
        mov     rax, [wk_rem]
        add     [sc_rem], rax
scw_j_none:
        mov     rdi, [wk_mm]
        test    rdi, rdi
        jz      scw_j_nm
        mov     rsi, [wk_n]
        imul    rsi, rsi, 56
        mov     eax, SYS_munmap
        syscall
scw_j_nm:
        mov     rdi, [wk_stack]
        test    rdi, rdi
        jz      scw_j_ns
        mov     esi, SCW_STACK
        mov     eax, SYS_munmap
        syscall
scw_j_ns:
        mov     byte [sc_par], 0
        pop     r11
        pop     r10
        pop     r9
        pop     r8
        pop     rdi
        pop     rsi
        pop     rdx
        pop     rcx
        ret
err_insn:       db "sa: unknown instruction: "
err_insn_len = 25
err_range:      db "sa: value out of range: "
err_range_len = 24
err_many:       db "sa: more than eight characters in a quoted constant: "
err_many_len = 52
err_expr:       db "sa: unsupported expression: "
err_expr_len = 28
err_addr:       db "sa: invalid address: "
err_addr_len = 21
err_undef:      db "sa: symbol not defined: "
err_undef_len = 24
err_res:        db "sa: name is reserved: "
err_res_len = 22
err_dup:        db "sa: symbol already defined: "
err_dup_len = 28
err_full:       db "sa: too many names to remember"
err_full_len = 30
err_src:        db "sa: the source is too big to map or read"
err_src_len = 40
err_size:       db "sa: operand size not specified: "
err_size_len = 32
err_arg:        db "sa: invalid argument: "
err_arg_len = 22
err_hb:         db "sa: no rex byte goes with a high byte register: "
err_hb_len = 48
err_extra:      db "sa: extra characters on line: "
err_extra_len = 30
err_quote:      db "sa: missing end quote: "
err_quote_len = 23
err_line:       db "sa: cannot make sense of the line: "
err_line_len = 34
err_at:         db " (line "
err_at_len = 7
err_close:      db ")", 10
err_close_len = 2
err_trail:      db "sa: unexpected text: "
err_trail_len = 21
err_args:       db "sa: too many operands"
err_args_len = 21
err_sect:       db "sa: segment not named: "
err_sect_len = 23
err_zero:       db "sa: division by zero: "
err_zero_len = 22
err_mac:        db "sa: a macro is not written as one: "
err_mac_len = 35
err_long:       db "sa: a line of a macro came out too long"
err_long_len = 39
err_deep:       db "sa: macros within macros go too deep"
err_deep_len = 36
err_rep:        db "sa: a repeat block is not written as one"
err_rep_len = 40
err_nl:         db 10
rs_build:
        xor     r8d, r8d
rsb_b:
        mov     rcx, r8
        imul    rcx, 12
        lea     rcx, [sa_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      rsb_words
rsb_mn:
        movzx   eax, word [rcx]
        lea     rsi, [tbl + rax]
        call    rsb_set
        add     rcx, 2
        dec     edx
        jnz     rsb_mn
rsb_words:
        mov     rcx, r8
        shl     rcx, 3
        lea     rcx, [res_idx + rcx]
        movzx   edx, byte [rcx]
        inc     rcx
        test    edx, edx
        jz      rsb_next
rsb_w:
        movzx   eax, byte [rcx]
        shl     eax, 3
        lea     rsi, [res_tbl + rax]
        call    rsb_set
        inc     rcx
        dec     edx
        jnz     rsb_w
rsb_next:
        inc     r8d
        cmp     r8d, 256
        jb      rsb_b
        mov     qword [sym_shift2], 1
        ret
rsb_set:
        mov     r9, [rsi]
        mov     r10, 0x2020202020202020
        or      r9, r10
        and     r9d, 0x1fff
        mov     byte [res_bit + r9], 1
        ret
segment readable writeable
arena:      dq 0
code_base:  dq 0
code_len:   dq 0
data_base:  dq 0
data_len:   dq 0
pool_base:  dq 0
pool_n:     dq 0
pool_end:   dq 0
sym_base:   dq 0
sym_use:    dq 0
sym_slots:  dq 0
sym_size:   dq 0
sym_shift:  dq 0
sym_init_base: dq 0
sym_init_slots: dq 0
sym_init_size: dq 0
sym_init_mask: dq 0
sym_init_shift: dq 0
ih_fib:     dq 0x9e3779b97f4a7c15
sym_mask:   dq 0
sym_newbase: dq 0
sym_newsize: dq 0
sym_probe0: dq 0
sym_hit:    dq 0
entry_sym:  dq 0
active_base: dq 0
active_n:   dq 0
fwd_cache_base: dq 0
sym_key:    dq 0
res_bit:    times 8192 db 0
sym_shift2: dq 0
cc_ran:     db 0
fwd_base:   dq 0
fwd_n:      dq 0
fwd_max:    dq FWD_MAX
fwd_new:    dq 0
chg_base:   dq 0
chg_n:      dq 0
blk_base:   dq 0
ct_base:    dq 0
ct_end:     dq 0
ent_buf:    db "_start"
            times 8 db 0
ent_len:    dq 6
ex_sg:      db 0
ex_depth:   dq 0
ex_neg:     dq 0
mac_n:      dq 0
mac_base:   dq 0
mac_arena:  dq 0
mac_lv:     dq 0
mac_seq:    dq 0
pr_after:   dq 0
pp_wp:      dq 0
pp_wl:      dq 0
src_live:   db 0
err_here:   db 0
err_rec:    dq 0
err_num:    times 24 db 0
relax_n:    dq 0
src_fd:     dq 0
src_base:   dq 0
src_len:    dq 0
out_base:   dq 0
out_ptr:    dq 0
out_lenp:   dq 0
sect:       db 0
line_ok:    db 0
line_fwd:   dq 0
line_arg:   dq 0
line_ptr:   dq 0
line_len:   dq 0
line_beg:   dq 0
nl_lim:     dq 0
nl_ch:      db 10
sp_ch:      db 32
tab_ch:     db 9
has_avx2:   db 0
mn_ptr:     dq 0
mn_len:     dq 0
mn_key:     dq 0
tb_bytes:   dq 0
vx_regf:    dq 0
vx_vvvv:    dq 0
vx_opc:     dq 0
vx_count:   dq 0
vx_ib:      dq 0
tb_n:       dq 0
tb_slash:   dq 0
tb_alt:     dq 0
tb_fam:     dq 0
o_w:        dq 0
o_a32:      dq 0
o_aw:       dq 0
o_ripw:     db 0
o_sign:     dq 0
o_sgnpos:   dq 0
o_seen:     db 0
o_wlen:     dq 0
o_sc:       dq 0
d_dup_lv:   dq 0
pad_n:      dq 0
pad_end:    dq 0
pad_sect:   dq 0
op1:        times 128 db 0
op2:        times 128 db 0
op3:        times 128 db 0
times_n:    dq 0
times_body: dq 0
times_sz:   dq 0
text_size:  dq 0
data_size:  dq 0
data_off:   dq 0
hdr:        times 4096 db 0
out_name:   times 4096 db 0
sc_on:       db 0
sc_tried:    db 0
sc_try:      db 0
sc_preslot:  db 0
sc_mm:       dq 0
sc_n:        dq 0
sc_cnt:      dq 0
sc_next:     dq 0
sc_nextoff:  dq 0
sc_slot:     dq 0
sc_bm:       dq 0
sc_pre:      dq 0
sc_pre_n:    dq 0
sc_log:      dq 0
sc_log_n:    dq 0
sc_log_cap:  dq 0
sc_side_n:   dq 0
sc_boun:     dq 0
sc_rem:      dq 0
sc_from:     dq 0
sc_colons:   dq 0
sc_t0:       dq 0
sc_dead:     db 0
sc_par:      db 0
wk_done:     db 0
wk_start:    dq 0
wk_mm:       dq 0
wk_n:        dq 0
wk_cnt:      dq 0
wk_rem:      dq 0
wk_dead:     db 0
wk_stack:    dq 0
scw_mask:    dq 0
