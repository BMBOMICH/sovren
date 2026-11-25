# Portable SHA-256 compression, FIPS 180-4. SysV arguments:
# rdi = 8-word state, rsi = input blocks, rdx = block count, rcx = 64-word K.
# CPUID selects BMI2 RORX or baseline x86-64 integer rotations. Eight rounds
# rotate
# register names instead of copying the eight state words every round.
    .section .text.k_sha256_sw,"ax",@progbits
    .macro S_ROUND off, a, b, c, d, e, f, g, h, bmi=0
    # W + K + old h runs alongside the dependent Sigma1 rotations.
    addl \off(%rsp,%rdi,4), \h
    addl \off(%r15,%rdi,4), \h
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
.Lsha_block:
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
    .size k_sha256_sw,.-k_sha256_sw
    .section .note.GNU-stack,"",@progbits
