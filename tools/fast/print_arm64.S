.text
.global sov_print_string, sov_print_integer, sov_print_failure_call
sov_print_string:
    bti c
    cmp x0, #1, lsl #12
    b.hs .Lvalid_text
    brk #0
.Lvalid_text:
    stp x29, x30, [sp, #-32]!
    mov x29, sp
    mov x1, x0
    mov x2, #0
.Lscan:
    ldrb w9, [x1, x2]
    cbz w9, .Lstring_write
    add x2, x2, #1
    b .Lscan
.Lstring_write:
    bl .Lwrite_all
    mov w9, #10
    strb w9, [sp, #16]
    add x1, sp, #16
    mov x2, #1
    bl .Lwrite_all
    ldp x29, x30, [sp], #32
    ret
sov_print_integer:
    bti c
    stp x29, x30, [sp, #-64]!
    mov x29, sp
    add x1, sp, #63
    mov w9, #10
    strb w9, [x1]
    mov x2, #1
    cmp x0, #0
    cneg x3, x0, mi
    cset w4, mi
    mov x5, #10
.Ldigits:
    udiv x6, x3, x5
    msub x7, x6, x5, x3
    add w7, w7, #48
    strb w7, [x1, #-1]!
    add x2, x2, #1
    mov x3, x6
    cbnz x3, .Ldigits
    cbz w4, .Lint_write
    mov w9, #45
    strb w9, [x1, #-1]!
    add x2, x2, #1
.Lint_write:
    bl .Lwrite_all
    ldp x29, x30, [sp], #64
    ret
.Lwrite_all:
    cbz x2, .Lwritten
.Lretry:
    mov x0, #1
    mov x8, #64
    svc #0
    cmn x0, #4
    b.eq .Lretry
    cmp x0, #0
    b.le .Lfailure
    add x1, x1, x0
    sub x2, x2, x0
    cbnz x2, .Lretry
.Lwritten:
    ret
.Lfailure:
    mov x0, #76
    str x0, [sp, #-16]!
sov_print_failure_call:
    nop
    add sp, sp, #16
    mov x8, #94
    svc #0
    brk #0
