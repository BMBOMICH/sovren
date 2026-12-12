.text
.global pe_syscall_entry
pe_syscall_entry:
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
#ifndef PE_OUTPUT_SERVICES
 cmp $9,%eax
 je pe_alloc
 cmp $11,%eax
 je pe_free
 cmp $10,%eax
 je pe_protect
#endif
 pushq $-38
 popq %rax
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
#ifndef PE_OUTPUT_SERVICES
pe_alloc:
 cmp $34,%r10d
 je 1f
 cmp $16418,%r10d
 jne pe_invalid
1:
 test %rdi,%rdi
 jnz pe_invalid
 cmp $3,%edx
 jne pe_invalid
 cmp $-1,%r8
 jne pe_invalid
 test %r9,%r9
 jnz pe_invalid
 xor %ecx,%ecx
 mov %rsi,%rdx
 mov $0x3000,%r8d
 mov $4,%r9d
 .byte 0xff,0x15
 .global pe_fix_alloc
 pe_fix_alloc: .long 0
 test %rax,%rax
 jz pe_nomem
 jmp pe_done
pe_free:
 test %rsi,%rsi
 jz pe_invalid
 mov %rdi,%rcx
 xor %edx,%edx
 mov $0x8000,%r8d
 .byte 0xff,0x15
 .global pe_fix_free
 pe_fix_free: .long 0
 test %eax,%eax
 jz pe_io
 xor %eax,%eax
 jmp pe_done
pe_protect:
 mov $1,%r8d
 test %edx,%edx
 jz 1f
 mov $4,%r8d
 cmp $3,%edx
 jne pe_invalid
1:
 mov %rdi,%rcx
 mov %rsi,%rdx
 lea 48(%rsp),%r9
 .byte 0xff,0x15
 .global pe_fix_protect
 pe_fix_protect: .long 0
 test %eax,%eax
 jz pe_io
 xor %eax,%eax
 jmp pe_done
pe_nomem:
 pushq $-12
 popq %rax
 jmp pe_done
#endif
pe_badfd:
 pushq $-9
 popq %rax
 jmp pe_done
pe_invalid:
 pushq $-22
 popq %rax
 jmp pe_done
pe_io:
 pushq $-5
 popq %rax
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
