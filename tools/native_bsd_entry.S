.text
.hidden bp_dispatch
.global bp_syscall_entry
.hidden bp_syscall_entry
bp_syscall_entry:
 push %rbp
 mov %rsp,%rbp
 push %rdi
 push %rsi
 push %rdx
 push %r10
 push %r8
 push %r9
 and $-16,%rsp
 sub $16,%rsp
 mov -48(%rbp),%r11
 mov %r11,0(%rsp)
 mov %rax,%rdi
 mov -8(%rbp),%rsi
 mov -16(%rbp),%rdx
 mov -24(%rbp),%rcx
 mov -32(%rbp),%r8
 mov -40(%rbp),%r9
 call bp_dispatch
 lea -48(%rbp),%rsp
 pop %r9
 pop %r8
 pop %r10
 pop %rdx
 pop %rsi
 pop %rdi
 pop %rbp
 ret
.section .note.GNU-stack,"",@progbits
