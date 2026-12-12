/* Inline unsigned u64 decimal formatter. write_call is patched to the shared
 * EINTR/short-write-safe write routine; this fragment has no private syscall. */
.text
.global sov_unsigned_begin
.global sov_unsigned_write_call
sov_unsigned_begin:
    sub sp,sp,#48
    add x1,sp,#47
    mov w9,#10
    strb w9,[x1]
    mov x2,#1
    mov x5,#10
.Ldigits:
    udiv x6,x0,x5
    msub x7,x6,x5,x0
    add w7,w7,#48
    strb w7,[x1,#-1]!
    add x2,x2,#1
    mov x0,x6
    cbnz x0,.Ldigits
sov_unsigned_write_call:
    bl external_write_all
    add sp,sp,#48
.section .note.GNU-stack,"",@progbits
