.text
.global bp_syscall_entry
.hidden bp_syscall_entry
.hidden bp_dispatch
bp_syscall_entry:
 stp x29,x30,[sp,#-16]!
 mov x29,sp
 mov x6,x5
 mov x5,x4
 mov x4,x3
 mov x3,x2
 mov x2,x1
 mov x1,x0
 mov x0,x8
 bl bp_dispatch
 ldp x29,x30,[sp],#16
 ret
.section .note.GNU-stack,"",@progbits
