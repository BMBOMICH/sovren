/* LC_MAIN's ILP32 argv vector -> Sovren's 64-bit pointer slots.
 * Emitted immediately after the landing pad, before any task/runtime call.
 * x18 remains reserved. argv strings are borrowed; only the vector is copied.
 */
.text
.global mp_argv32
mp_argv32:
 add x9,x0,#1
 lsl x10,x9,#3
 add x10,x10,#15
 and x10,x10,#-16
 sub sp,sp,x10
 mov x10,sp
 mov x11,x1
1:
 ldr w12,[x11],#4
 str x12,[x10],#8
 subs x9,x9,#1
 b.ne 1b
 mov x1,sp
.section .note.GNU-stack,"",@progbits
