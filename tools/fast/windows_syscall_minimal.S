.text
.global pe_syscall_entry
pe_syscall_entry:
 # Safe, no-runtime images have no memory-management syscall surface.
 # The compiler selects the full bridge when runtime or unsafe code is used.
 push %rbp
 mov %rsp,%rbp
 push %rdi
 push %rsi
 push %rdx
 push %r10
 push %r8
 push %r9
 and $-16,%rsp
 sub $64,%rsp
 cmp $1,%eax
 je pe_write
 cmp $60,%eax
 je pe_exit
 cmp $231,%eax
 je pe_exit
 cmp $318,%eax
 je pe_entropy
 mov $-38,%rax
 jmp pe_done
pe_write:
 cmp $1,%edi
 je 1f
 cmp $2,%edi
 jne pe_badfd
 mov $-12,%ecx
 jmp 2f
1: mov $-11,%ecx
2:
 .byte 0xff,0x15
 .global pe_fix_handle
pe_fix_handle: .long 0
 mov %rax,%rcx
 mov -16(%rbp),%rdx
 mov -24(%rbp),%r8
 mov %r8,%rax
 shr $32,%rax
 jnz pe_invalid
 lea 48(%rsp),%r9
 movq $0,32(%rsp)
 .byte 0xff,0x15
 .global pe_fix_write
pe_fix_write: .long 0
 test %eax,%eax
 jz pe_io
 mov 48(%rsp),%eax
 jmp pe_done
pe_exit:
 mov %edi,%ecx
 .byte 0xff,0x15
 .global pe_fix_exit
pe_fix_exit: .long 0
 ud2
pe_entropy:
 test $-4,%edx
 jnz pe_invalid
 mov %rsi,%rax
 shr $32,%rax
 jnz pe_invalid
 mov %rdi,%rcx
 mov %esi,%edx
 .byte 0xff,0x15
 .global pe_fix_entropy
pe_fix_entropy: .long 0
 test %al,%al
 jz pe_io
 mov -16(%rbp),%rax
 jmp pe_done
pe_badfd:
 mov $-9,%rax
 jmp pe_done
pe_invalid:
 mov $-22,%rax
 jmp pe_done
pe_io:
 mov $-5,%rax
pe_done:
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
