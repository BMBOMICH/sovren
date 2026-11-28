        .text
/* void frt_print_int(long v)  -- writes decimal + '\n' to stdout */
        .globl frt_print_int
frt_print_int:
        push %rbp
        mov  %rsp,%rbp
        sub  $80,%rsp
        mov  %rdi,%rax
        lea  -2(%rbp),%rsi
        movb $10,(%rsi)
        mov  $1,%r8
        xor  %r9d,%r9d
        test %rax,%rax
        jns  1f
        neg  %rax
        mov  $1,%r9d
1:      mov  $10,%rcx
2:      xor  %rdx,%rdx
        div  %rcx
        add  $48,%dl
        dec  %rsi
        mov  %dl,(%rsi)
        inc  %r8
        test %rax,%rax
        jnz  2b
        test %r9d,%r9d
        jz   3f
        dec  %rsi
        movb $45,(%rsi)
        inc  %r8
3:      mov  %r8,%rdx
        mov  $1,%edi
        mov  $1,%eax
        syscall
        leave
        ret
/* void frt_print_str(const char *p, long len) */
        .globl frt_print_str
frt_print_str:
        mov  %rsi,%rdx
        mov  %rdi,%rsi
        mov  $1,%edi
        mov  $1,%eax
        syscall
        ret
/* long frt_atoi(const char *p) */
        .globl frt_atoi
frt_atoi:
        xor  %eax,%eax
        xor  %ecx,%ecx
        test %rdi,%rdi
        jz   3f
4:      movzbl (%rdi),%edx
        test %dl,%dl
        jz   3f
        cmp  $45,%dl
        jne  5f
        mov  $1,%ecx
        inc  %rdi
        jmp  4b
5:      cmp  $48,%dl
        jb   3f
        cmp  $57,%dl
        ja   3f
        sub  $48,%dl
        imul $10,%rax,%rax
        movzbl %dl,%edx
        add  %rdx,%rax
        inc  %rdi
        jmp  4b
3:      test %ecx,%ecx
        jz   6f
        neg  %rax
6:      ret
/* void *frt_alloc(long n) */
        .globl frt_alloc
frt_alloc:
        /* Fresh, zeroed process heap. No allocations are reused. */
        test %rdi,%rdi
        js .alloc_fail
        add $31,%rdi
        jc .alloc_fail
        and $-16,%rdi
        mov %rdi,%rdx
        mov .heap_next(%rip),%rax
        add %rax,%rdx
        jc .alloc_fail
        cmp .heap_end(%rip),%rdx
        jbe .alloc_take
        push %rdi
        /* One process-local arena covers the self-hosting compiler's globals,
           scratch records and output buffers. MAP_NORESERVE keeps untouched
           capacity virtual. */
        mov $134217728,%rsi
        cmp %rdi,%rsi
        cmovb %rdi,%rsi
        push %rsi
        xor  %edi,%edi
        mov  $3,%edx
        mov  $16418,%r10d
        mov  $-1,%r8
        xor  %r9d,%r9d
        mov  $9,%eax
        syscall
        pop %rsi
        pop %rdi
        test %rax,%rax
        js .alloc_fail
        lea (%rax,%rsi),%rdx
        mov %rdx,.heap_end(%rip)
        lea (%rax,%rdi),%rdx
.alloc_take:
        mov %rdx,.heap_next(%rip)
        add $16,%rax
        ret
.alloc_fail:
        mov $1,%edi
        mov $60,%eax
        syscall
        ud2
        .p2align 3
.heap_next: .quad 0
.heap_end: .quad 0
/* void frt_exit(long code) */
        .globl frt_exit
frt_exit:
        mov  %rdi,%rdi
        mov  $60,%eax
        syscall
        ret
/* void frt_print_text(const char *p) -- NUL-terminated text plus newline */
        .globl frt_print_text
frt_print_text:
        mov %rdi,%rsi
        xor %edx,%edx
        test %rsi,%rsi
        jz 2f
1:      cmpb $0,(%rsi,%rdx)
        je 2f
        inc %rdx
        jmp 1b
2:      mov $1,%edi
        mov $1,%eax
        syscall
        lea .print_newline(%rip),%rsi
        mov $1,%edx
        mov $1,%edi
        mov $1,%eax
        syscall
        ret
.print_newline: .byte 10
