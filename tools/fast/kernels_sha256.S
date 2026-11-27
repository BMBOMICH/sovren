# Portable SHA-256 compression, FIPS 180-4. SysV arguments:
# rdi = 8-word state, rsi = input blocks, rdx = block count, rcx = 64-word K.
# CPUID selects BMI2 RORX or baseline x86-64 integer rotations. Eight rounds
# rotate
# register names instead of copying the eight state words every round.
    .section .text.k_sha256_sw,"ax",@progbits
    .macro S_ROUND off, a, b, c, d, e, f, g, h, bmi=0, preadd=0
    # W + K + old h runs alongside the dependent Sigma1 rotations.
    addl \off(%rsp,%rdi,4), \h
    .if !\preadd
    addl \off(%r15,%rdi,4), \h
    .endif
    .if \bmi
    rorx $6, \e, %r12d
    rorx $11, \e, %r13d
    xorl %r13d, %r12d
    rorx $25, \e, %r13d
    xorl %r13d, %r12d
    .else
    movl \e, %r12d
    movl \e, %r13d
    rorl $6, %r12d
    rorl $11, %r13d
    xorl %r13d, %r12d
    movl \e, %r13d
    rorl $25, %r13d
    xorl %r13d, %r12d
    .endif
    movl \f, %r13d
    xorl \g, %r13d
    andl \e, %r13d
    xorl \g, %r13d
    addl %r13d, \h
    addl %r12d, \h
    addl \h, \d
    .if \bmi
    rorx $2, \a, %r12d
    rorx $13, \a, %r13d
    xorl %r13d, %r12d
    rorx $22, \a, %r13d
    xorl %r13d, %r12d
    .else
    movl \a, %r12d
    movl \a, %r13d
    rorl $2, %r12d
    rorl $13, %r13d
    xorl %r13d, %r12d
    movl \a, %r13d
    rorl $22, %r13d
    xorl %r13d, %r12d
    .endif
    movl \a, %r13d
    andl \b, %r13d
    movl \a, %r14d
    xorl \b, %r14d
    andl \c, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, \h
    .endm
    .globl k_sha256_sw
    .type k_sha256_sw,@function
k_sha256_sw:
    endbr64
    pushq %rbx
    pushq %rbp
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $288, %rsp
    movq %rdi, %rbp
    movq %rcx, %r15
    movq %rsi, 256(%rsp)
    movq %rdx, 264(%rsp)
    testq %rdx, %rdx
    jle .Lsha_done
    movl $0, 272(%rsp)
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb .Lsha_block
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $256, %ebx
    jz .Lsha_block
    movl $1, 272(%rsp)
    # The packed schedule uses only SSSE3 XMM state. OSXSAVE/YMM are not
    # required; baseline and BMI2-only machines keep their scalar schedules.
    movl $1, %eax
    cpuid
    testl $512, %ecx
    jz .Lsha_block
    movl $2, 272(%rsp)
.Lsha_block:
    cmpl $2, 272(%rsp)
    je .Lsha_vector_block
    movq 256(%rsp), %rsi
    xorl %edi, %edi
.Lsha_load:
    movl (%rsi,%rdi,4), %eax
    bswap %eax
    movl %eax, (%rsp,%rdi,4)
    incl %edi
    cmpl $16, %edi
    jne .Lsha_load
    cmpl $0, 272(%rsp)
    jne .Lsha_schedule_bmi2
.Lsha_schedule:
    movl -8(%rsp,%rdi,4), %eax
    movl %eax, %edx
    rorl $17, %eax
    rorl $19, %edx
    xorl %edx, %eax
    movl -8(%rsp,%rdi,4), %edx
    shrl $10, %edx
    xorl %edx, %eax
    movl -60(%rsp,%rdi,4), %ebx
    movl %ebx, %ecx
    rorl $7, %ebx
    rorl $18, %ecx
    xorl %ecx, %ebx
    movl -60(%rsp,%rdi,4), %ecx
    shrl $3, %ecx
    xorl %ecx, %ebx
    addl %ebx, %eax
    addl -28(%rsp,%rdi,4), %eax
    addl -64(%rsp,%rdi,4), %eax
    movl %eax, (%rsp,%rdi,4)
    incl %edi
    cmpl $64, %edi
    jne .Lsha_schedule
    jmp .Lsha_load_state
.Lsha_schedule_bmi2:
    movl -8(%rsp,%rdi,4), %edx
    rorx $17, %edx, %eax
    rorx $19, %edx, %ecx
    shrl $10, %edx
    xorl %ecx, %eax
    xorl %edx, %eax
    movl -60(%rsp,%rdi,4), %edx
    rorx $7, %edx, %ebx
    rorx $18, %edx, %ecx
    shrl $3, %edx
    xorl %ecx, %ebx
    xorl %edx, %ebx
    addl %ebx, %eax
    addl -28(%rsp,%rdi,4), %eax
    addl -64(%rsp,%rdi,4), %eax
    movl %eax, (%rsp,%rdi,4)
    incl %edi
    cmpl $64, %edi
    jne .Lsha_schedule_bmi2
.Lsha_load_state:
    movl 0(%rbp), %eax
    movl 4(%rbp), %ebx
    movl 8(%rbp), %ecx
    movl 12(%rbp), %edx
    movl 16(%rbp), %r8d
    movl 20(%rbp), %r9d
    movl 24(%rbp), %r10d
    movl 28(%rbp), %r11d
    xorl %edi, %edi
    cmpl $0, 272(%rsp)
    jne .Lsha_rounds_bmi2
    .p2align 4
.Lsha_rounds:
    S_ROUND 0,  %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d
    S_ROUND 4,  %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d
    S_ROUND 8,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d
    S_ROUND 12, %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d
    S_ROUND 16, %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx
    S_ROUND 20, %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx
    S_ROUND 24, %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx
    S_ROUND 28, %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax
    addl $8, %edi
    cmpl $64, %edi
    jne .Lsha_rounds
    jmp .Lsha_feed
    .p2align 4
.Lsha_rounds_bmi2:
    S_ROUND 0,  %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d, 1
    S_ROUND 4,  %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d, 1
    S_ROUND 8,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d,  %r9d, 1
    S_ROUND 12, %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx,  %r8d, 1
    S_ROUND 16, %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx,  %edx, 1
    S_ROUND 20, %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx,  %ecx, 1
    S_ROUND 24, %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax,  %ebx, 1
    S_ROUND 28, %ebx,  %ecx,  %edx,  %r8d,  %r9d,  %r10d, %r11d, %eax, 1
    addl $8, %edi
    cmpl $64, %edi
    jne .Lsha_rounds_bmi2
    jmp .Lsha_feed
    # Schedule four words in XMM registers, with exact four-word input
    # bounds. a..d are the preceding sixteen words in chronological order.
    .macro S_VECTOR_SCHEDULE a,b,c,d
    movdqa \b, %xmm4
    palignr $4, \a, %xmm4
    movdqa %xmm4, %xmm5
    movdqa %xmm4, %xmm6
    psrld $7, %xmm4
    pslld $25, %xmm5
    psrld $18, %xmm6
    pxor %xmm5, %xmm4
    movdqa \b, %xmm5
    palignr $4, \a, %xmm5
    movdqa %xmm5, %xmm7
    pslld $14, %xmm5
    psrld $3, %xmm7
    pxor %xmm6, %xmm4
    pxor %xmm5, %xmm4
    pxor %xmm7, %xmm4
    paddd \a, %xmm4
    movdqa \d, %xmm5
    palignr $4, \c, %xmm5
    paddd %xmm5, %xmm4
    movdqa \d, %xmm5
    psrldq $8, %xmm5
    S_SIGMA1
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm5
    pslldq $8, %xmm5
    S_SIGMA1
    paddd %xmm5, %xmm4
    movdqa %xmm4, \a
    .endm
    .macro S_SIGMA1
    movdqa %xmm5, %xmm6
    movdqa %xmm5, %xmm7
    movdqa %xmm5, %xmm8
    psrld $17, %xmm5
    pslld $15, %xmm6
    psrld $19, %xmm7
    pxor %xmm6, %xmm5
    pxor %xmm7, %xmm5
    movdqa %xmm8, %xmm6
    pslld $13, %xmm8
    psrld $10, %xmm6
    pxor %xmm8, %xmm5
    pxor %xmm6, %xmm5
    .endm
    .p2align 4
.Lsha_vector_block:
    movq 256(%rsp), %rsi
    movdqu .Lsha_byte_swap(%rip), %xmm15
    movdqu 0(%rsi), %xmm0
    pshufb %xmm15, %xmm0
    movdqa %xmm0, %xmm4
    paddd 0(%r15), %xmm4
    movdqu %xmm4, 0(%rsp)
    movdqu 16(%rsi), %xmm1
    pshufb %xmm15, %xmm1
    movdqa %xmm1, %xmm4
    paddd 16(%r15), %xmm4
    movdqu %xmm4, 16(%rsp)
    movdqu 32(%rsi), %xmm2
    pshufb %xmm15, %xmm2
    movdqa %xmm2, %xmm4
    paddd 32(%r15), %xmm4
    movdqu %xmm4, 32(%rsp)
    movdqu 48(%rsi), %xmm3
    pshufb %xmm15, %xmm3
    movdqa %xmm3, %xmm4
    paddd 48(%r15), %xmm4
    movdqu %xmm4, 48(%rsp)
    movl 0(%rbp), %eax
    movl 4(%rbp), %ebx
    movl 8(%rbp), %ecx
    movl 12(%rbp), %edx
    movl 16(%rbp), %r8d
    movl 20(%rbp), %r9d
    movl 24(%rbp), %r10d
    movl 28(%rbp), %r11d
    xorl %edi, %edi
    S_ROUND 0, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 4, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 8, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 12, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_ROUND 16, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 20, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 24, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 28, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_ROUND 32, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 36, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 40, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 44, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_ROUND 48, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 52, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 56, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 60, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm0,%xmm1,%xmm2,%xmm3
    movdqa %xmm0, %xmm4
    paddd 64(%r15), %xmm4
    movdqu %xmm4, 64(%rsp)
    S_ROUND 64, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 68, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 72, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 76, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm1,%xmm2,%xmm3,%xmm0
    movdqa %xmm1, %xmm4
    paddd 80(%r15), %xmm4
    movdqu %xmm4, 80(%rsp)
    S_ROUND 80, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 84, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 88, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 92, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm2,%xmm3,%xmm0,%xmm1
    movdqa %xmm2, %xmm4
    paddd 96(%r15), %xmm4
    movdqu %xmm4, 96(%rsp)
    S_ROUND 96, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 100, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 104, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 108, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm3,%xmm0,%xmm1,%xmm2
    movdqa %xmm3, %xmm4
    paddd 112(%r15), %xmm4
    movdqu %xmm4, 112(%rsp)
    S_ROUND 112, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 116, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 120, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 124, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm0,%xmm1,%xmm2,%xmm3
    movdqa %xmm0, %xmm4
    paddd 128(%r15), %xmm4
    movdqu %xmm4, 128(%rsp)
    S_ROUND 128, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 132, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 136, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 140, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm1,%xmm2,%xmm3,%xmm0
    movdqa %xmm1, %xmm4
    paddd 144(%r15), %xmm4
    movdqu %xmm4, 144(%rsp)
    S_ROUND 144, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 148, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 152, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 156, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm2,%xmm3,%xmm0,%xmm1
    movdqa %xmm2, %xmm4
    paddd 160(%r15), %xmm4
    movdqu %xmm4, 160(%rsp)
    S_ROUND 160, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 164, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 168, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 172, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm3,%xmm0,%xmm1,%xmm2
    movdqa %xmm3, %xmm4
    paddd 176(%r15), %xmm4
    movdqu %xmm4, 176(%rsp)
    S_ROUND 176, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 180, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 184, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 188, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm0,%xmm1,%xmm2,%xmm3
    movdqa %xmm0, %xmm4
    paddd 192(%r15), %xmm4
    movdqu %xmm4, 192(%rsp)
    S_ROUND 192, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 196, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 200, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 204, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm1,%xmm2,%xmm3,%xmm0
    movdqa %xmm1, %xmm4
    paddd 208(%r15), %xmm4
    movdqu %xmm4, 208(%rsp)
    S_ROUND 208, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 212, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 216, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 220, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    S_VECTOR_SCHEDULE %xmm2,%xmm3,%xmm0,%xmm1
    movdqa %xmm2, %xmm4
    paddd 224(%r15), %xmm4
    movdqu %xmm4, 224(%rsp)
    S_ROUND 224, %eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d, 1, 1
    S_ROUND 228, %r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d, 1, 1
    S_ROUND 232, %r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d, 1, 1
    S_ROUND 236, %r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d, 1, 1
    S_VECTOR_SCHEDULE %xmm3,%xmm0,%xmm1,%xmm2
    movdqa %xmm3, %xmm4
    paddd 240(%r15), %xmm4
    movdqu %xmm4, 240(%rsp)
    S_ROUND 240, %r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx, 1, 1
    S_ROUND 244, %edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx, 1, 1
    S_ROUND 248, %ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx, 1, 1
    S_ROUND 252, %ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax, 1, 1
    jmp .Lsha_feed
.Lsha_feed:
    addl %eax, 0(%rbp)
    addl %ebx, 4(%rbp)
    addl %ecx, 8(%rbp)
    addl %edx, 12(%rbp)
    addl %r8d, 16(%rbp)
    addl %r9d, 20(%rbp)
    addl %r10d, 24(%rbp)
    addl %r11d, 28(%rbp)
    addq $64, 256(%rsp)
    subq $1, 264(%rsp)
    jne .Lsha_block
.Lsha_done:
    pxor %xmm0, %xmm0
    pxor %xmm1, %xmm1
    pxor %xmm2, %xmm2
    pxor %xmm3, %xmm3
    pxor %xmm4, %xmm4
    pxor %xmm5, %xmm5
    pxor %xmm6, %xmm6
    pxor %xmm7, %xmm7
    pxor %xmm8, %xmm8
    # Fixed bounded scratch wipe; no compiler can remove these stores.
    xorl %eax, %eax
    xorl %edi, %edi
.Lsha_wipe:
    movq %rax, (%rsp,%rdi,8)
    incl %edi
    cmpl $36, %edi
    jne .Lsha_wipe
    addq $288, %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbp
    popq %rbx
    ret
    .p2align 4
.Lsha_byte_swap:
    .byte 3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12
    .size k_sha256_sw,.-k_sha256_sw
    .section .note.GNU-stack,"",@progbits
