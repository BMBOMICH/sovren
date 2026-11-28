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
    # AVX2 also requires enabled XMM/YMM OS state.
    movl %ecx, %eax
    andl $0x18000000, %eax
    cmpl $0x18000000, %eax
    jne .Lsha_block
    xorl %ecx, %ecx
    xgetbv
    andl $6, %eax
    cmpl $6, %eax
    jne .Lsha_block
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $32, %ebx
    jz .Lsha_block
    movl $3, 272(%rsp)
.Lsha_block:
    cmpl $3, 272(%rsp)
    jne .Lsha_not_pair
    cmpq $2, 264(%rsp)
    jae .Lsha_avx2
    jmp .Lsha_vector_block
.Lsha_not_pair:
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
    # BMI2/SSSE3 software path: schedule four words while the independent
    # scalar state executes four rounds, sixteen rounds ahead of use.
    # All input loads remain the exact original four bounded groups.
    addl 0(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm1, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm0, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm0, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 4(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm0, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm3, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm2, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 8(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 12(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm0
    movdqa %xmm0, %xmm4
    paddd 64(%r15), %xmm4
    movdqu %xmm4, 64(%rsp)
    addl 16(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm2, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm1, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm1, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 20(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm1, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm0, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm3, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 24(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 28(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm1
    movdqa %xmm1, %xmm4
    paddd 80(%r15), %xmm4
    movdqu %xmm4, 80(%rsp)
    addl 32(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm3, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm2, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm2, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 36(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm2, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm1, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm0, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 40(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 44(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm2
    movdqa %xmm2, %xmm4
    paddd 96(%r15), %xmm4
    movdqu %xmm4, 96(%rsp)
    addl 48(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm0, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm3, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm3, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 52(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm3, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm2, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm1, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 56(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 60(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm3
    movdqa %xmm3, %xmm4
    paddd 112(%r15), %xmm4
    movdqu %xmm4, 112(%rsp)
    addl 64(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm1, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm0, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm0, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 68(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm0, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm3, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm2, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 72(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 76(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm0
    movdqa %xmm0, %xmm4
    paddd 128(%r15), %xmm4
    movdqu %xmm4, 128(%rsp)
    addl 80(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm2, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm1, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm1, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 84(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm1, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm0, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm3, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 88(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 92(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm1
    movdqa %xmm1, %xmm4
    paddd 144(%r15), %xmm4
    movdqu %xmm4, 144(%rsp)
    addl 96(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm3, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm2, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm2, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 100(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm2, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm1, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm0, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 104(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 108(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm2
    movdqa %xmm2, %xmm4
    paddd 160(%r15), %xmm4
    movdqu %xmm4, 160(%rsp)
    addl 112(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm0, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm3, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm3, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 116(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm3, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm2, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm1, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 120(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 124(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm3
    movdqa %xmm3, %xmm4
    paddd 176(%r15), %xmm4
    movdqu %xmm4, 176(%rsp)
    addl 128(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm1, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm0, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm0, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 132(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm0, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm3, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm2, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 136(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 140(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm0
    movdqa %xmm0, %xmm4
    paddd 192(%r15), %xmm4
    movdqu %xmm4, 192(%rsp)
    addl 144(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm2, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm1, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm1, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 148(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm1, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm0, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm3, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 152(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 156(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm1
    movdqa %xmm1, %xmm4
    paddd 208(%r15), %xmm4
    movdqu %xmm4, 208(%rsp)
    addl 160(%rsp), %r11d
    rorx $6, %r8d, %r12d
    movdqa %xmm3, %xmm4
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm2, %xmm4
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %r9d, %r13d
    xorl %r10d, %r13d
    movdqa %xmm4, %xmm6
    andl %r8d, %r13d
    xorl %r10d, %r13d
    psrld $7, %xmm4
    addl %r13d, %r11d
    addl %r12d, %r11d
    pslld $25, %xmm5
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    psrld $18, %xmm6
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm3, %xmm5
    movl %eax, %r13d
    andl %ebx, %r13d
    palignr $4, %xmm2, %xmm5
    movl %eax, %r14d
    xorl %ebx, %r14d
    movdqa %xmm5, %xmm7
    andl %ecx, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r11d
    psrld $3, %xmm7
    addl 164(%rsp), %r10d
    rorx $6, %edx, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %r8d, %r13d
    xorl %r9d, %r13d
    paddd %xmm2, %xmm4
    andl %edx, %r13d
    xorl %r9d, %r13d
    movdqa %xmm1, %xmm5
    addl %r13d, %r10d
    addl %r12d, %r10d
    palignr $4, %xmm0, %xmm5
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm1, %xmm5
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %r11d, %r13d
    andl %eax, %r13d
    movdqa %xmm5, %xmm6
    movl %r11d, %r14d
    xorl %eax, %r14d
    movdqa %xmm5, %xmm7
    andl %ebx, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %r10d
    psrld $17, %xmm5
    addl 168(%rsp), %r9d
    rorx $6, %ecx, %r12d
    pslld $15, %xmm6
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %edx, %r13d
    xorl %r8d, %r13d
    pxor %xmm7, %xmm5
    andl %ecx, %r13d
    xorl %r8d, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %r9d
    addl %r12d, %r9d
    pslld $13, %xmm8
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    psrld $10, %xmm6
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r10d, %r13d
    andl %r11d, %r13d
    paddd %xmm5, %xmm4
    movl %r10d, %r14d
    xorl %r11d, %r14d
    movdqa %xmm4, %xmm5
    andl %eax, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r9d
    movdqa %xmm5, %xmm6
    addl 172(%rsp), %r8d
    rorx $6, %ebx, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %ecx, %r13d
    xorl %edx, %r13d
    pslld $15, %xmm6
    andl %ebx, %r13d
    xorl %edx, %r13d
    psrld $19, %xmm7
    addl %r13d, %r8d
    addl %r12d, %r8d
    pxor %xmm6, %xmm5
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %r9d, %r13d
    andl %r10d, %r13d
    psrld $10, %xmm6
    movl %r9d, %r14d
    xorl %r10d, %r14d
    pxor %xmm8, %xmm5
    andl %r11d, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %r8d
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm2
    movdqa %xmm2, %xmm4
    paddd 224(%r15), %xmm4
    movdqu %xmm4, 224(%rsp)
    addl 176(%rsp), %edx
    rorx $6, %eax, %r12d
    movdqa %xmm0, %xmm4
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    palignr $4, %xmm3, %xmm4
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movdqa %xmm4, %xmm5
    movl %ebx, %r13d
    xorl %ecx, %r13d
    movdqa %xmm4, %xmm6
    andl %eax, %r13d
    xorl %ecx, %r13d
    psrld $7, %xmm4
    addl %r13d, %edx
    addl %r12d, %edx
    pslld $25, %xmm5
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    psrld $18, %xmm6
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm0, %xmm5
    movl %r8d, %r13d
    andl %r9d, %r13d
    palignr $4, %xmm3, %xmm5
    movl %r8d, %r14d
    xorl %r9d, %r14d
    movdqa %xmm5, %xmm7
    andl %r10d, %r14d
    xorl %r14d, %r13d
    pslld $14, %xmm5
    addl %r13d, %r12d
    addl %r12d, %edx
    psrld $3, %xmm7
    addl 180(%rsp), %ecx
    rorx $6, %r11d, %r12d
    pxor %xmm6, %xmm4
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm5, %xmm4
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    pxor %xmm7, %xmm4
    movl %eax, %r13d
    xorl %ebx, %r13d
    paddd %xmm3, %xmm4
    andl %r11d, %r13d
    xorl %ebx, %r13d
    movdqa %xmm2, %xmm5
    addl %r13d, %ecx
    addl %r12d, %ecx
    palignr $4, %xmm1, %xmm5
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    paddd %xmm5, %xmm4
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm2, %xmm5
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    psrldq $8, %xmm5
    movl %edx, %r13d
    andl %r8d, %r13d
    movdqa %xmm5, %xmm6
    movl %edx, %r14d
    xorl %r8d, %r14d
    movdqa %xmm5, %xmm7
    andl %r9d, %r14d
    xorl %r14d, %r13d
    movdqa %xmm5, %xmm8
    addl %r13d, %r12d
    addl %r12d, %ecx
    psrld $17, %xmm5
    addl 184(%rsp), %ebx
    rorx $6, %r10d, %r12d
    pslld $15, %xmm6
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    psrld $19, %xmm7
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %r11d, %r13d
    xorl %eax, %r13d
    pxor %xmm7, %xmm5
    andl %r10d, %r13d
    xorl %eax, %r13d
    movdqa %xmm8, %xmm6
    addl %r13d, %ebx
    addl %r12d, %ebx
    pslld $13, %xmm8
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    psrld $10, %xmm6
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm8, %xmm5
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    pxor %xmm6, %xmm5
    movl %ecx, %r13d
    andl %edx, %r13d
    paddd %xmm5, %xmm4
    movl %ecx, %r14d
    xorl %edx, %r14d
    movdqa %xmm4, %xmm5
    andl %r8d, %r14d
    xorl %r14d, %r13d
    pslldq $8, %xmm5
    addl %r13d, %r12d
    addl %r12d, %ebx
    movdqa %xmm5, %xmm6
    addl 188(%rsp), %eax
    rorx $6, %r9d, %r12d
    movdqa %xmm5, %xmm7
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    movdqa %xmm5, %xmm8
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    psrld $17, %xmm5
    movl %r10d, %r13d
    xorl %r11d, %r13d
    pslld $15, %xmm6
    andl %r9d, %r13d
    xorl %r11d, %r13d
    psrld $19, %xmm7
    addl %r13d, %eax
    addl %r12d, %eax
    pxor %xmm6, %xmm5
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    pxor %xmm7, %xmm5
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    movdqa %xmm8, %xmm6
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    pslld $13, %xmm8
    movl %ebx, %r13d
    andl %ecx, %r13d
    psrld $10, %xmm6
    movl %ebx, %r14d
    xorl %ecx, %r14d
    pxor %xmm8, %xmm5
    andl %edx, %r14d
    xorl %r14d, %r13d
    pxor %xmm6, %xmm5
    addl %r13d, %r12d
    addl %r12d, %eax
    paddd %xmm5, %xmm4
    movdqa %xmm4, %xmm3
    movdqa %xmm3, %xmm4
    paddd 240(%r15), %xmm4
    movdqu %xmm4, 240(%rsp)
    addl 192(%rsp), %r11d
    rorx $6, %r8d, %r12d
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movl %r9d, %r13d
    xorl %r10d, %r13d
    andl %r8d, %r13d
    xorl %r10d, %r13d
    addl %r13d, %r11d
    addl %r12d, %r11d
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movl %eax, %r13d
    andl %ebx, %r13d
    movl %eax, %r14d
    xorl %ebx, %r14d
    andl %ecx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r11d
    addl 196(%rsp), %r10d
    rorx $6, %edx, %r12d
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    movl %r8d, %r13d
    xorl %r9d, %r13d
    andl %edx, %r13d
    xorl %r9d, %r13d
    addl %r13d, %r10d
    addl %r12d, %r10d
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    movl %r11d, %r13d
    andl %eax, %r13d
    movl %r11d, %r14d
    xorl %eax, %r14d
    andl %ebx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r10d
    addl 200(%rsp), %r9d
    rorx $6, %ecx, %r12d
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    movl %edx, %r13d
    xorl %r8d, %r13d
    andl %ecx, %r13d
    xorl %r8d, %r13d
    addl %r13d, %r9d
    addl %r12d, %r9d
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    movl %r10d, %r13d
    andl %r11d, %r13d
    movl %r10d, %r14d
    xorl %r11d, %r14d
    andl %eax, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r9d
    addl 204(%rsp), %r8d
    rorx $6, %ebx, %r12d
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    movl %ecx, %r13d
    xorl %edx, %r13d
    andl %ebx, %r13d
    xorl %edx, %r13d
    addl %r13d, %r8d
    addl %r12d, %r8d
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    movl %r9d, %r13d
    andl %r10d, %r13d
    movl %r9d, %r14d
    xorl %r10d, %r14d
    andl %r11d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r8d
    addl 208(%rsp), %edx
    rorx $6, %eax, %r12d
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movl %ebx, %r13d
    xorl %ecx, %r13d
    andl %eax, %r13d
    xorl %ecx, %r13d
    addl %r13d, %edx
    addl %r12d, %edx
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movl %r8d, %r13d
    andl %r9d, %r13d
    movl %r8d, %r14d
    xorl %r9d, %r14d
    andl %r10d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %edx
    addl 212(%rsp), %ecx
    rorx $6, %r11d, %r12d
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    movl %eax, %r13d
    xorl %ebx, %r13d
    andl %r11d, %r13d
    xorl %ebx, %r13d
    addl %r13d, %ecx
    addl %r12d, %ecx
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    movl %edx, %r13d
    andl %r8d, %r13d
    movl %edx, %r14d
    xorl %r8d, %r14d
    andl %r9d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %ecx
    addl 216(%rsp), %ebx
    rorx $6, %r10d, %r12d
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    movl %r11d, %r13d
    xorl %eax, %r13d
    andl %r10d, %r13d
    xorl %eax, %r13d
    addl %r13d, %ebx
    addl %r12d, %ebx
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    movl %ecx, %r13d
    andl %edx, %r13d
    movl %ecx, %r14d
    xorl %edx, %r14d
    andl %r8d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %ebx
    addl 220(%rsp), %eax
    rorx $6, %r9d, %r12d
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    movl %r10d, %r13d
    xorl %r11d, %r13d
    andl %r9d, %r13d
    xorl %r11d, %r13d
    addl %r13d, %eax
    addl %r12d, %eax
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    movl %ebx, %r13d
    andl %ecx, %r13d
    movl %ebx, %r14d
    xorl %ecx, %r14d
    andl %edx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %eax
    addl 224(%rsp), %r11d
    rorx $6, %r8d, %r12d
    rorx $11, %r8d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r8d, %r13d
    xorl %r13d, %r12d
    movl %r9d, %r13d
    xorl %r10d, %r13d
    andl %r8d, %r13d
    xorl %r10d, %r13d
    addl %r13d, %r11d
    addl %r12d, %r11d
    addl %r11d, %edx
    rorx $2, %eax, %r12d
    rorx $13, %eax, %r13d
    xorl %r13d, %r12d
    rorx $22, %eax, %r13d
    xorl %r13d, %r12d
    movl %eax, %r13d
    andl %ebx, %r13d
    movl %eax, %r14d
    xorl %ebx, %r14d
    andl %ecx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r11d
    addl 228(%rsp), %r10d
    rorx $6, %edx, %r12d
    rorx $11, %edx, %r13d
    xorl %r13d, %r12d
    rorx $25, %edx, %r13d
    xorl %r13d, %r12d
    movl %r8d, %r13d
    xorl %r9d, %r13d
    andl %edx, %r13d
    xorl %r9d, %r13d
    addl %r13d, %r10d
    addl %r12d, %r10d
    addl %r10d, %ecx
    rorx $2, %r11d, %r12d
    rorx $13, %r11d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r11d, %r13d
    xorl %r13d, %r12d
    movl %r11d, %r13d
    andl %eax, %r13d
    movl %r11d, %r14d
    xorl %eax, %r14d
    andl %ebx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r10d
    addl 232(%rsp), %r9d
    rorx $6, %ecx, %r12d
    rorx $11, %ecx, %r13d
    xorl %r13d, %r12d
    rorx $25, %ecx, %r13d
    xorl %r13d, %r12d
    movl %edx, %r13d
    xorl %r8d, %r13d
    andl %ecx, %r13d
    xorl %r8d, %r13d
    addl %r13d, %r9d
    addl %r12d, %r9d
    addl %r9d, %ebx
    rorx $2, %r10d, %r12d
    rorx $13, %r10d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r10d, %r13d
    xorl %r13d, %r12d
    movl %r10d, %r13d
    andl %r11d, %r13d
    movl %r10d, %r14d
    xorl %r11d, %r14d
    andl %eax, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r9d
    addl 236(%rsp), %r8d
    rorx $6, %ebx, %r12d
    rorx $11, %ebx, %r13d
    xorl %r13d, %r12d
    rorx $25, %ebx, %r13d
    xorl %r13d, %r12d
    movl %ecx, %r13d
    xorl %edx, %r13d
    andl %ebx, %r13d
    xorl %edx, %r13d
    addl %r13d, %r8d
    addl %r12d, %r8d
    addl %r8d, %eax
    rorx $2, %r9d, %r12d
    rorx $13, %r9d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r9d, %r13d
    xorl %r13d, %r12d
    movl %r9d, %r13d
    andl %r10d, %r13d
    movl %r9d, %r14d
    xorl %r10d, %r14d
    andl %r11d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %r8d
    addl 240(%rsp), %edx
    rorx $6, %eax, %r12d
    rorx $11, %eax, %r13d
    xorl %r13d, %r12d
    rorx $25, %eax, %r13d
    xorl %r13d, %r12d
    movl %ebx, %r13d
    xorl %ecx, %r13d
    andl %eax, %r13d
    xorl %ecx, %r13d
    addl %r13d, %edx
    addl %r12d, %edx
    addl %edx, %r11d
    rorx $2, %r8d, %r12d
    rorx $13, %r8d, %r13d
    xorl %r13d, %r12d
    rorx $22, %r8d, %r13d
    xorl %r13d, %r12d
    movl %r8d, %r13d
    andl %r9d, %r13d
    movl %r8d, %r14d
    xorl %r9d, %r14d
    andl %r10d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %edx
    addl 244(%rsp), %ecx
    rorx $6, %r11d, %r12d
    rorx $11, %r11d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r11d, %r13d
    xorl %r13d, %r12d
    movl %eax, %r13d
    xorl %ebx, %r13d
    andl %r11d, %r13d
    xorl %ebx, %r13d
    addl %r13d, %ecx
    addl %r12d, %ecx
    addl %ecx, %r10d
    rorx $2, %edx, %r12d
    rorx $13, %edx, %r13d
    xorl %r13d, %r12d
    rorx $22, %edx, %r13d
    xorl %r13d, %r12d
    movl %edx, %r13d
    andl %r8d, %r13d
    movl %edx, %r14d
    xorl %r8d, %r14d
    andl %r9d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %ecx
    addl 248(%rsp), %ebx
    rorx $6, %r10d, %r12d
    rorx $11, %r10d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r10d, %r13d
    xorl %r13d, %r12d
    movl %r11d, %r13d
    xorl %eax, %r13d
    andl %r10d, %r13d
    xorl %eax, %r13d
    addl %r13d, %ebx
    addl %r12d, %ebx
    addl %ebx, %r9d
    rorx $2, %ecx, %r12d
    rorx $13, %ecx, %r13d
    xorl %r13d, %r12d
    rorx $22, %ecx, %r13d
    xorl %r13d, %r12d
    movl %ecx, %r13d
    andl %edx, %r13d
    movl %ecx, %r14d
    xorl %edx, %r14d
    andl %r8d, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %ebx
    addl 252(%rsp), %eax
    rorx $6, %r9d, %r12d
    rorx $11, %r9d, %r13d
    xorl %r13d, %r12d
    rorx $25, %r9d, %r13d
    xorl %r13d, %r12d
    movl %r10d, %r13d
    xorl %r11d, %r13d
    andl %r9d, %r13d
    xorl %r11d, %r13d
    addl %r13d, %eax
    addl %r12d, %eax
    addl %eax, %r8d
    rorx $2, %ebx, %r12d
    rorx $13, %ebx, %r13d
    xorl %r13d, %r12d
    rorx $22, %ebx, %r13d
    xorl %r13d, %r12d
    movl %ebx, %r13d
    andl %ecx, %r13d
    movl %ebx, %r14d
    xorl %ecx, %r14d
    andl %edx, %r14d
    xorl %r14d, %r13d
    addl %r13d, %r12d
    addl %r12d, %eax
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

    # Schedule four words in each 128-bit lane, sixteen rounds ahead.
    # The high lane belongs to the next complete input block.
    .macro S_PAIR off,x0,x1,x2,x3,a,b,c,d,e,f,g,h
    vpalignr $4,\x0,\x1,%ymm4
    vpsrld $7,%ymm4,%ymm5
    vpslld $25,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpsrld $18,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpslld $14,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpsrld $3,%ymm4,%ymm4
    vpxor %ymm4,%ymm5,%ymm5
    vpaddd %ymm5,\x0,\x0
    S_ROUND \off,\a,\b,\c,\d,\e,\f,\g,\h,1,1
    vpalignr $4,\x2,\x3,%ymm4
    vpaddd %ymm4,\x0,\x0
    vpsrldq $8,\x3,%ymm4
    vpsrld $17,%ymm4,%ymm5
    vpslld $15,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpsrld $19,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpslld $13,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    S_ROUND \off+4,\h,\a,\b,\c,\d,\e,\f,\g,1,1
    vpsrld $10,%ymm4,%ymm4
    vpxor %ymm4,%ymm5,%ymm5
    vpaddd %ymm5,\x0,\x0
    vpslldq $8,\x0,%ymm4
    vpsrld $17,%ymm4,%ymm5
    vpslld $15,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpsrld $19,%ymm4,%ymm6
    S_ROUND \off+8,\g,\h,\a,\b,\c,\d,\e,\f,1,1
    vpxor %ymm6,%ymm5,%ymm5
    vpslld $13,%ymm4,%ymm6
    vpxor %ymm6,%ymm5,%ymm5
    vpsrld $10,%ymm4,%ymm4
    vpxor %ymm4,%ymm5,%ymm5
    vpaddd %ymm5,\x0,\x0
    vbroadcasti128 \off+64(%r15),%ymm7
    vpaddd \x0,%ymm7,%ymm7
    vmovdqu %xmm7,\off+64(%rsp)
    vextracti128 $1,%ymm7,\off+320(%rsp)
    S_ROUND \off+12,\f,\g,\h,\a,\b,\c,\d,\e,1,1
    .endm
    jmp .Lsha_done
    # Only complete pairs enter; the final odd block keeps the bounded
    # SSSE3 path. The additional 512-byte schedule is wiped on every exit.
.Lsha_avx2:
    subq $512,%rsp
.Lsha_avx2_pair:
    movq 768(%rsp),%rsi
    vbroadcasti128 .Lsha_byte_swap(%rip),%ymm8
    vmovdqu 0(%rsi),%xmm0
    vinserti128 $1,64(%rsi),%ymm0,%ymm0
    vpshufb %ymm8,%ymm0,%ymm0
    vbroadcasti128 0(%r15),%ymm7
    vpaddd %ymm0,%ymm7,%ymm7
    vmovdqu %xmm7,0(%rsp)
    vextracti128 $1,%ymm7,256(%rsp)
    vmovdqu 16(%rsi),%xmm1
    vinserti128 $1,80(%rsi),%ymm1,%ymm1
    vpshufb %ymm8,%ymm1,%ymm1
    vbroadcasti128 16(%r15),%ymm7
    vpaddd %ymm1,%ymm7,%ymm7
    vmovdqu %xmm7,16(%rsp)
    vextracti128 $1,%ymm7,272(%rsp)
    vmovdqu 32(%rsi),%xmm2
    vinserti128 $1,96(%rsi),%ymm2,%ymm2
    vpshufb %ymm8,%ymm2,%ymm2
    vbroadcasti128 32(%r15),%ymm7
    vpaddd %ymm2,%ymm7,%ymm7
    vmovdqu %xmm7,32(%rsp)
    vextracti128 $1,%ymm7,288(%rsp)
    vmovdqu 48(%rsi),%xmm3
    vinserti128 $1,112(%rsi),%ymm3,%ymm3
    vpshufb %ymm8,%ymm3,%ymm3
    vbroadcasti128 48(%r15),%ymm7
    vpaddd %ymm3,%ymm7,%ymm7
    vmovdqu %xmm7,48(%rsp)
    vextracti128 $1,%ymm7,304(%rsp)
    movl 0(%rbp),%eax
    movl 4(%rbp),%ebx
    movl 8(%rbp),%ecx
    movl 12(%rbp),%edx
    movl 16(%rbp),%r8d
    movl 20(%rbp),%r9d
    movl 24(%rbp),%r10d
    movl 28(%rbp),%r11d
    xorl %edi,%edi
    S_PAIR 0,%ymm0,%ymm1,%ymm2,%ymm3,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 16,%ymm1,%ymm2,%ymm3,%ymm0,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_PAIR 32,%ymm2,%ymm3,%ymm0,%ymm1,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 48,%ymm3,%ymm0,%ymm1,%ymm2,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_PAIR 64,%ymm0,%ymm1,%ymm2,%ymm3,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 80,%ymm1,%ymm2,%ymm3,%ymm0,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_PAIR 96,%ymm2,%ymm3,%ymm0,%ymm1,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 112,%ymm3,%ymm0,%ymm1,%ymm2,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_PAIR 128,%ymm0,%ymm1,%ymm2,%ymm3,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 144,%ymm1,%ymm2,%ymm3,%ymm0,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_PAIR 160,%ymm2,%ymm3,%ymm0,%ymm1,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d
    S_PAIR 176,%ymm3,%ymm0,%ymm1,%ymm2,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx
    S_ROUND 192,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,1,1
    S_ROUND 196,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,1,1
    S_ROUND 200,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,1,1
    S_ROUND 204,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,1,1
    S_ROUND 208,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,1,1
    S_ROUND 212,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,1,1
    S_ROUND 216,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,1,1
    S_ROUND 220,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,1,1
    S_ROUND 224,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,1,1
    S_ROUND 228,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,1,1
    S_ROUND 232,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,1,1
    S_ROUND 236,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,1,1
    S_ROUND 240,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,1,1
    S_ROUND 244,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,1,1
    S_ROUND 248,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,1,1
    S_ROUND 252,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,1,1
    addl %eax,0(%rbp)
    addl %ebx,4(%rbp)
    addl %ecx,8(%rbp)
    addl %edx,12(%rbp)
    addl %r8d,16(%rbp)
    addl %r9d,20(%rbp)
    addl %r10d,24(%rbp)
    addl %r11d,28(%rbp)
    movl 0(%rbp),%eax
    movl 4(%rbp),%ebx
    movl 8(%rbp),%ecx
    movl 12(%rbp),%edx
    movl 16(%rbp),%r8d
    movl 20(%rbp),%r9d
    movl 24(%rbp),%r10d
    movl 28(%rbp),%r11d
    movl $64,%edi
.Lsha_avx2_second:
    S_ROUND 0,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,1,1
    S_ROUND 4,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,1,1
    S_ROUND 8,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,1,1
    S_ROUND 12,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,1,1
    S_ROUND 16,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,1,1
    S_ROUND 20,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,1,1
    S_ROUND 24,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,1,1
    S_ROUND 28,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,1,1
    addl $8,%edi
    cmpl $128,%edi
    jne .Lsha_avx2_second
    addl %eax,0(%rbp)
    addl %ebx,4(%rbp)
    addl %ecx,8(%rbp)
    addl %edx,12(%rbp)
    addl %r8d,16(%rbp)
    addl %r9d,20(%rbp)
    addl %r10d,24(%rbp)
    addl %r11d,28(%rbp)
    addq $128,768(%rsp)
    subq $2,776(%rsp)
    cmpq $2,776(%rsp)
    jae .Lsha_avx2_pair
    vpxor %ymm0,%ymm0,%ymm0
    xorl %edi,%edi
.Lsha_avx2_wipe:
    vmovdqu %ymm0,(%rsp,%rdi)
    addl $32,%edi
    cmpl $512,%edi
    jne .Lsha_avx2_wipe
    vpxor %ymm1,%ymm1,%ymm1
    vpxor %ymm2,%ymm2,%ymm2
    vpxor %ymm3,%ymm3,%ymm3
    vpxor %ymm4,%ymm4,%ymm4
    vpxor %ymm5,%ymm5,%ymm5
    vpxor %ymm6,%ymm6,%ymm6
    vpxor %ymm7,%ymm7,%ymm7
    vpxor %ymm8,%ymm8,%ymm8
    vzeroupper
    addq $512,%rsp
    cmpq $0,264(%rsp)
    jne .Lsha_block
    jmp .Lsha_done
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
