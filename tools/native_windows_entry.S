.text
.hidden wp_dispatch,wp_start,wp_exception
.global wp_syscall_entry,wp_start_entry,wp_veh_entry
.global wp_api_syscall,wp_state_syscall,wp_api_start,wp_state_start,wp_state_veh
.hidden wp_syscall_entry,wp_start_entry,wp_veh_entry
wp_syscall_entry:
 endbr64
 push %rbp
 mov %rsp,%rbp
 push %rdi
 push %rsi
 push %rdx
 push %r10
 push %r8
 push %r9
 and $-16,%rsp
 sub $32,%rsp
 mov %r10,0(%rsp)
 mov %r8,8(%rsp)
 mov %r9,16(%rsp)
 mov %rdx,%r9
 mov %rsi,%r8
 mov %rdi,%rcx
 mov %rax,%rdx
 .byte 0x48,0x8d,0x35
wp_state_syscall: .long 0
 .byte 0x48,0x8d,0x3d
wp_api_syscall: .long 0
 call wp_dispatch
 lea -48(%rbp),%rsp
 pop %r9
 pop %r8
 pop %r10
 pop %rdx
 pop %rsi
 pop %rdi
 pop %rbp
 ret
wp_start_entry:
 endbr64
 push %rbp
 mov %rsp,%rbp
 and $-16,%rsp
 .byte 0x48,0x8d,0x35
wp_state_start: .long 0
 .byte 0x48,0x8d,0x3d
wp_api_start: .long 0
 lea 16(%rbp),%rdx
 call wp_start
 mov %rbp,%rsp
 pop %rbp
 ret
wp_veh_entry:
 endbr64
 push %rbp
 mov %rsp,%rbp
 push %rdi
 push %rsi
 and $-16,%rsp
 mov %rcx,%rdi
 .byte 0x48,0x8d,0x35
wp_state_veh: .long 0
 call wp_exception
 lea -16(%rbp),%rsp
 pop %rsi
 pop %rdi
 pop %rbp
 ret
/* Source tasks use the existing SysV register convention. The immutable
 * bridge reaches their entry through the same Windows CFG dispatch slot. */
.global wp_thread_entry,wp_thread_call,wp_cfg_thread
.hidden wp_thread_entry,wp_thread_main
wp_thread_entry:
 endbr64
 jmp wp_thread_main
.hidden wp_thread_call
wp_thread_call:
 endbr64
 sub $8,%rsp
 lea -8(%rsp),%rcx
 mov %rcx,(%rdx)
 mov %rdi,%rax
 mov %rsi,%rdi
 .byte 0xff,0x15
wp_cfg_thread: .long 0
 add $8,%rsp
 ret
.section .note.GNU-stack,"",@progbits
