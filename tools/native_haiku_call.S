/* Haiku AMD64: six registers plus the native stack argument slots. */
.text
.global hk_raw9
.hidden hk_raw9
.type hk_raw9,@function
hk_raw9:
 mov %rdi,%rax
 mov %rsi,%rdi
 mov %rdx,%rsi
 mov %rcx,%rdx
 mov %r8,%r10
 mov %r9,%r8
 mov 8(%rsp),%r9
 sub $32,%rsp
 mov 48(%rsp),%r11
 mov %r11,8(%rsp)
 mov 56(%rsp),%r11
 mov %r11,16(%rsp)
 mov 64(%rsp),%r11
 mov %r11,24(%rsp)
 syscall
 add $32,%rsp
 ret
.section .note.GNU-stack,"",@progbits
