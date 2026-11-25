    .text
    .globl k_mset
    .type k_mset,@function
k_mset:
    movq %rdi, %rax
    testq %rdx, %rdx
    jle 9f
    movd %esi, %xmm0
    vpbroadcastb %xmm0, %ymm0
    cmpq $8388608, %rdx
    jae 20f
10:
    testq %rdx, %rdx
    jz 9f
    movl %edi, %ecx
    andl $4095, %ecx
    movl $4096, %r8d
    subq %rcx, %r8
    cmpq %rdx, %r8
    jbe 11f
    movq %rdx, %r8
11:
    andq $-32, %r8
    jz 13f
    subq %r8, %rdx
12:
    vmovdqu %ymm0, (%rdi)
    addq $32, %rdi
    subq $32, %r8
    jnz 12b
    jmp 10b
13:
    testq %rdx, %rdx
    jz 9f
    movb %sil, (%rdi)
    incq %rdi
    decq %rdx
    jmp 10b
20:
    movl %edi, %ecx
    negl %ecx
    andl $31, %ecx
    jz 22f
21:
    movb %sil, (%rdi)
    incq %rdi
    decq %rdx
    decq %rcx
    jnz 21b
22:
    movq %rdx, %r8
    andq $-32, %r8
    jz 13b
    subq %r8, %rdx
23:
    vmovntdq %ymm0, (%rdi)
    addq $32, %rdi
    subq $32, %r8
    jnz 23b
    sfence
    jmp 10b
9:
    vzeroupper
    ret
    .size k_mset,.-k_mset

    .globl k_mcopy
    .type k_mcopy,@function
k_mcopy:
    movq %rdi, %rax
    testq %rdx, %rdx
    jle 9f
    cmpq $8388608, %rdx
    jb 10f
    movq %rdi, %rcx
    xorq %rsi, %rcx
    andl $31, %ecx
    jnz 10f
    movl %edi, %ecx
    negl %ecx
    andl $31, %ecx
    jz 22f
21:
    movb (%rsi), %r8b
    movb %r8b, (%rdi)
    incq %rdi
    incq %rsi
    decq %rdx
    decq %rcx
    jnz 21b
22:
    movq %rdx, %r8
    andq $-32, %r8
    jz 13f
    subq %r8, %rdx
23:
    vmovdqu (%rsi), %ymm0
    vmovntdq %ymm0, (%rdi)
    addq $32, %rdi
    addq $32, %rsi
    subq $32, %r8
    jnz 23b
    sfence
10:
    testq %rdx, %rdx
    jz 9f
    movl %edi, %ecx
    andl $4095, %ecx
    movl $4096, %r8d
    subq %rcx, %r8
    movl %esi, %ecx
    andl $4095, %ecx
    movl $4096, %r9d
    subq %rcx, %r9
    cmpq %r9, %r8
    jbe 11f
    movq %r9, %r8
11:
    cmpq %rdx, %r8
    jbe 12f
    movq %rdx, %r8
12:
    andq $-32, %r8
    jz 13f
    subq %r8, %rdx
14:
    vmovdqu (%rsi), %ymm0
    vmovdqu %ymm0, (%rdi)
    addq $32, %rdi
    addq $32, %rsi
    subq $32, %r8
    jnz 14b
    jmp 10b
13:
    testq %rdx, %rdx
    jz 9f
    movb (%rsi), %cl
    movb %cl, (%rdi)
    incq %rdi
    incq %rsi
    decq %rdx
    jmp 10b
9:
    vzeroupper
    ret
    .size k_mcopy,.-k_mcopy

    .globl k_str_eq
    .type k_str_eq,@function
k_str_eq:
    cmpq %rsi, %rdi
    je 7f
    vpxor %ymm3, %ymm3, %ymm3
1:
    movl %edi, %ecx
    andl $4095, %ecx
    cmpl $4064, %ecx
    ja 3f
    movl %esi, %ecx
    andl $4095, %ecx
    cmpl $4064, %ecx
    ja 3f
    vmovdqu (%rdi), %ymm0
    vmovdqu (%rsi), %ymm1
    vpcmpeqb %ymm0, %ymm1, %ymm2
    vpcmpeqb %ymm3, %ymm0, %ymm0
    vpmovmskb %ymm2, %ecx
    notl %ecx
    vpmovmskb %ymm0, %edx
    testl %edx, %edx
    jz 5f
    testl %ecx, %ecx
    jz 7f
    bsfl %edx, %edx
    bsfl %ecx, %ecx
    cmpl %edx, %ecx
    jbe 6f
    jmp 7f
5:
    testl %ecx, %ecx
    jnz 6f
    addq $32, %rdi
    addq $32, %rsi
    jmp 1b
3:
    movzbl (%rdi), %ecx
    movzbl (%rsi), %edx
    cmpl %edx, %ecx
    jne 6f
    testl %ecx, %ecx
    jz 7f
    incq %rdi
    incq %rsi
    movl %edi, %ecx
    andl $4095, %ecx
    testl %ecx, %ecx
    jnz 3b
    jmp 1b
6:
    vzeroupper
    xorl %eax, %eax
    ret
7:
    vzeroupper
    movl $1, %eax
    ret
    .size k_str_eq,.-k_str_eq


    .globl k_find
    .type k_find,@function
k_find:
    movq $-1, %rax
    testq %rsi, %rsi
    jle 9f
    movd %edx, %xmm0
    vpbroadcastb %xmm0, %ymm0
    xorl %r8d, %r8d
1:
    cmpq $32, %rsi
    jb 5f
    movl %edi, %ecx
    andl $4095, %ecx
    cmpl $4064, %ecx
    ja 3f
    vmovdqu (%rdi), %ymm1
    vpcmpeqb %ymm0, %ymm1, %ymm1
    vpmovmskb %ymm1, %ecx
    testl %ecx, %ecx
    jnz 4f
    addq $32, %rdi
    addq $32, %r8
    subq $32, %rsi
    jmp 1b
4:
    bsfl %ecx, %ecx
    movq %r8, %rax
    addq %rcx, %rax
    jmp 9f
3:
    testq %rsi, %rsi
    jz 9f
    movl %edi, %ecx
    andl $4095, %ecx
    cmpl $4064, %ecx
    jbe 1b
    cmpb %dl, (%rdi)
    je 8f
    incq %rdi
    incq %r8
    decq %rsi
    jmp 3b
5:
    testq %rsi, %rsi
    jz 9f
    cmpb %dl, (%rdi)
    je 8f
    incq %rdi
    incq %r8
    decq %rsi
    jmp 5b
8:
    movq %r8, %rax
9:
    vzeroupper
    ret
    .size k_find,.-k_find
    .section .note.GNU-stack,"",@progbits
