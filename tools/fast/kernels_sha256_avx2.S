# AVX2 eight-block SHA-256 schedule. SysV arguments match k_sha256_sw.
# Requires AVX/OSXSAVE/XCR0, AVX2 and BMI2; every other CPU and short input
# retains the original scalar entry. No input or key word is read
# beyond its complete block; state/input and state/K overlap retain scalar order.
# The fixed bounded stack scratch and the complete vector bank are wiped.
# The independent lanes hold schedule words for eight consecutive blocks.
# Compression still feeds each state forward in original message order.
.section .text.k_sha256_sw,"ax",@progbits
    .macro S8_ROUND off, a,b,c,d,e,f,g,h,bc,ab
    addl \off(%rdi),\h
    rorx $6,\e,%r12d
    rorx $11,\e,%r13d
    xorl %r13d,%r12d
    rorx $25,\e,%r13d
    xorl %r13d,%r12d
    movl \f,%r13d
    xorl \g,%r13d
    andl \e,%r13d
    xorl \g,%r13d
    addl %r13d,\h
    addl %r12d,\h
    addl \h,\d
    rorx $2,\a,%r12d
    rorx $13,\a,%r13d
    xorl %r13d,%r12d
    rorx $22,\a,%r13d
    xorl %r13d,%r12d
    # Maj(a,b,c) = b ^ ((a ^ b) & (b ^ c)). Carry a^b into
    # the next round as its b^c; alternating scratch registers avoid a move.
    movl \a,\ab
    xorl \b,\ab
    andl \ab,\bc
    xorl \b,\bc
    addl \bc,%r12d
    addl %r12d,\h
    .endm
.global k_sha256_avx2
k_sha256_avx2:
    endbr64
    cmp $8,%rdx
    jl .Lsha_scalar_entry
    # Preserve scalar behavior when state writes can alter later data or K.
    mov %rdx,%rax
    shr $58,%rax
    jne .Lsha_scalar_entry
    mov %rdi,%rax
    add $32,%rax
    jc .Lsha_scalar_entry
    cmp %rsi,%rax
    jbe .Lsha8_keys
    mov %rdx,%r8
    shl $6,%r8
    add %rsi,%r8
    jc .Lsha_scalar_entry
    cmp %rdi,%r8
    ja .Lsha_scalar_entry
.Lsha8_keys:
    cmp %rcx,%rax
    jbe .Lsha8_guarded
    mov %rcx,%r8
    add $256,%r8
    jc .Lsha_scalar_entry
    cmp %rdi,%r8
    ja .Lsha_scalar_entry
.Lsha8_guarded:
    push %rbx
    mov %rdx,%r10
    mov %rcx,%r9
    xor %eax,%eax
    cpuid
    cmp $7,%eax
    jb .Lsha8_decline
    mov $1,%eax
    cpuid
    and $0x18000000,%ecx
    cmp $0x18000000,%ecx
    jne .Lsha8_decline
    xor %ecx,%ecx
    xgetbv
    and $6,%eax
    cmp $6,%eax
    jne .Lsha8_decline
    mov $7,%eax
    xor %ecx,%ecx
    cpuid
    and $0x120,%ebx
    cmp $0x120,%ebx
    jne .Lsha8_decline
    mov %r10,%rdx
    mov %r9,%rcx
    pop %rbx
    push %rbx
    push %rbp
    push %r12
    push %r13
    push %r14
    push %r15
    sub $2104,%rsp
    mov %rdi,2048(%rsp)
    mov %rsi,2056(%rsp)
    mov %rdx,2064(%rsp)
    mov %rcx,2072(%rsp)
.Lsha8_batch:
    mov 2056(%rsp),%rsi
    # Transpose eight complete 32-byte block halves into eight word lanes.
    # All reads stay within the eight validated blocks; no gather microcode.
    vmovdqu .Lsha8_swap(%rip),%ymm15
    vmovdqu 0(%rsi),%ymm0
    vpshufb %ymm15,%ymm0,%ymm0
    vmovdqu 64(%rsi),%ymm1
    vpshufb %ymm15,%ymm1,%ymm1
    vmovdqu 128(%rsi),%ymm2
    vpshufb %ymm15,%ymm2,%ymm2
    vmovdqu 192(%rsi),%ymm3
    vpshufb %ymm15,%ymm3,%ymm3
    vmovdqu 256(%rsi),%ymm4
    vpshufb %ymm15,%ymm4,%ymm4
    vmovdqu 320(%rsi),%ymm5
    vpshufb %ymm15,%ymm5,%ymm5
    vmovdqu 384(%rsi),%ymm6
    vpshufb %ymm15,%ymm6,%ymm6
    vmovdqu 448(%rsi),%ymm7
    vpshufb %ymm15,%ymm7,%ymm7
    vpunpckldq %ymm1,%ymm0,%ymm8
    vpunpckhdq %ymm1,%ymm0,%ymm9
    vpunpckldq %ymm3,%ymm2,%ymm10
    vpunpckhdq %ymm3,%ymm2,%ymm11
    vpunpckldq %ymm5,%ymm4,%ymm12
    vpunpckhdq %ymm5,%ymm4,%ymm13
    vpunpckldq %ymm7,%ymm6,%ymm14
    vpunpckhdq %ymm7,%ymm6,%ymm15
    vpunpcklqdq %ymm10,%ymm8,%ymm0
    vpunpckhqdq %ymm10,%ymm8,%ymm1
    vpunpcklqdq %ymm11,%ymm9,%ymm2
    vpunpckhqdq %ymm11,%ymm9,%ymm3
    vpunpcklqdq %ymm14,%ymm12,%ymm4
    vpunpckhqdq %ymm14,%ymm12,%ymm5
    vpunpcklqdq %ymm15,%ymm13,%ymm6
    vpunpckhqdq %ymm15,%ymm13,%ymm7
    vperm2i128 $32,%ymm4,%ymm0,%ymm8
    vmovdqu %ymm8,0(%rsp)
    vperm2i128 $49,%ymm4,%ymm0,%ymm8
    vmovdqu %ymm8,128(%rsp)
    vperm2i128 $32,%ymm5,%ymm1,%ymm8
    vmovdqu %ymm8,32(%rsp)
    vperm2i128 $49,%ymm5,%ymm1,%ymm8
    vmovdqu %ymm8,160(%rsp)
    vperm2i128 $32,%ymm6,%ymm2,%ymm8
    vmovdqu %ymm8,64(%rsp)
    vperm2i128 $49,%ymm6,%ymm2,%ymm8
    vmovdqu %ymm8,192(%rsp)
    vperm2i128 $32,%ymm7,%ymm3,%ymm8
    vmovdqu %ymm8,96(%rsp)
    vperm2i128 $49,%ymm7,%ymm3,%ymm8
    vmovdqu %ymm8,224(%rsp)
    vmovdqu .Lsha8_swap(%rip),%ymm15
    vmovdqu 32(%rsi),%ymm0
    vpshufb %ymm15,%ymm0,%ymm0
    vmovdqu 96(%rsi),%ymm1
    vpshufb %ymm15,%ymm1,%ymm1
    vmovdqu 160(%rsi),%ymm2
    vpshufb %ymm15,%ymm2,%ymm2
    vmovdqu 224(%rsi),%ymm3
    vpshufb %ymm15,%ymm3,%ymm3
    vmovdqu 288(%rsi),%ymm4
    vpshufb %ymm15,%ymm4,%ymm4
    vmovdqu 352(%rsi),%ymm5
    vpshufb %ymm15,%ymm5,%ymm5
    vmovdqu 416(%rsi),%ymm6
    vpshufb %ymm15,%ymm6,%ymm6
    vmovdqu 480(%rsi),%ymm7
    vpshufb %ymm15,%ymm7,%ymm7
    vpunpckldq %ymm1,%ymm0,%ymm8
    vpunpckhdq %ymm1,%ymm0,%ymm9
    vpunpckldq %ymm3,%ymm2,%ymm10
    vpunpckhdq %ymm3,%ymm2,%ymm11
    vpunpckldq %ymm5,%ymm4,%ymm12
    vpunpckhdq %ymm5,%ymm4,%ymm13
    vpunpckldq %ymm7,%ymm6,%ymm14
    vpunpckhdq %ymm7,%ymm6,%ymm15
    vpunpcklqdq %ymm10,%ymm8,%ymm0
    vpunpckhqdq %ymm10,%ymm8,%ymm1
    vpunpcklqdq %ymm11,%ymm9,%ymm2
    vpunpckhqdq %ymm11,%ymm9,%ymm3
    vpunpcklqdq %ymm14,%ymm12,%ymm4
    vpunpckhqdq %ymm14,%ymm12,%ymm5
    vpunpcklqdq %ymm15,%ymm13,%ymm6
    vpunpckhqdq %ymm15,%ymm13,%ymm7
    vperm2i128 $32,%ymm4,%ymm0,%ymm8
    vmovdqu %ymm8,256(%rsp)
    vperm2i128 $49,%ymm4,%ymm0,%ymm8
    vmovdqu %ymm8,384(%rsp)
    vperm2i128 $32,%ymm5,%ymm1,%ymm8
    vmovdqu %ymm8,288(%rsp)
    vperm2i128 $49,%ymm5,%ymm1,%ymm8
    vmovdqu %ymm8,416(%rsp)
    vperm2i128 $32,%ymm6,%ymm2,%ymm8
    vmovdqu %ymm8,320(%rsp)
    vperm2i128 $49,%ymm6,%ymm2,%ymm8
    vmovdqu %ymm8,448(%rsp)
    vperm2i128 $32,%ymm7,%ymm3,%ymm8
    vmovdqu %ymm8,352(%rsp)
    vperm2i128 $49,%ymm7,%ymm3,%ymm8
    vmovdqu %ymm8,480(%rsp)
    # W[t-16] retires immediately after W[t] consumes it. Store its
    # biased value in the same slot. No live raw dependency is overwritten.
    mov 2072(%rsp),%r15
    mov $512,%edx
    mov %rsp,%rsi
.Lsha8_schedule:
    vmovdqu -64(%rsi,%rdx),%ymm0
    vpsrld $17,%ymm0,%ymm1
    vpslld $15,%ymm0,%ymm2
    vpor %ymm2,%ymm1,%ymm1
    vpsrld $19,%ymm0,%ymm2
    vpslld $13,%ymm0,%ymm3
    vpor %ymm3,%ymm2,%ymm2
    vpsrld $10,%ymm0,%ymm0
    vpxor %ymm2,%ymm1,%ymm1
    vpxor %ymm0,%ymm1,%ymm1
    vmovdqu -480(%rsi,%rdx),%ymm0
    vpsrld $7,%ymm0,%ymm2
    vpslld $25,%ymm0,%ymm3
    vpor %ymm3,%ymm2,%ymm2
    vpsrld $18,%ymm0,%ymm3
    vpslld $14,%ymm0,%ymm4
    vpor %ymm4,%ymm3,%ymm3
    vpsrld $3,%ymm0,%ymm0
    vpxor %ymm3,%ymm2,%ymm2
    vpxor %ymm0,%ymm2,%ymm2
    vpaddd %ymm2,%ymm1,%ymm1
    vpaddd -224(%rsi,%rdx),%ymm1,%ymm1
    vmovdqu -512(%rsi,%rdx),%ymm5
    vpaddd %ymm5,%ymm1,%ymm1
    vmovdqu %ymm1,0(%rsi,%rdx)
    vpbroadcastd 0(%r15),%ymm6
    vpaddd %ymm5,%ymm6,%ymm6
    vmovdqu %ymm6,-512(%rsi,%rdx)
    vmovdqu -32(%rsi,%rdx),%ymm0
    vpsrld $17,%ymm0,%ymm1
    vpslld $15,%ymm0,%ymm2
    vpor %ymm2,%ymm1,%ymm1
    vpsrld $19,%ymm0,%ymm2
    vpslld $13,%ymm0,%ymm3
    vpor %ymm3,%ymm2,%ymm2
    vpsrld $10,%ymm0,%ymm0
    vpxor %ymm2,%ymm1,%ymm1
    vpxor %ymm0,%ymm1,%ymm1
    vmovdqu -448(%rsi,%rdx),%ymm0
    vpsrld $7,%ymm0,%ymm2
    vpslld $25,%ymm0,%ymm3
    vpor %ymm3,%ymm2,%ymm2
    vpsrld $18,%ymm0,%ymm3
    vpslld $14,%ymm0,%ymm4
    vpor %ymm4,%ymm3,%ymm3
    vpsrld $3,%ymm0,%ymm0
    vpxor %ymm3,%ymm2,%ymm2
    vpxor %ymm0,%ymm2,%ymm2
    vpaddd %ymm2,%ymm1,%ymm1
    vpaddd -192(%rsi,%rdx),%ymm1,%ymm1
    vmovdqu -480(%rsi,%rdx),%ymm5
    vpaddd %ymm5,%ymm1,%ymm1
    vmovdqu %ymm1,32(%rsi,%rdx)
    vpbroadcastd 4(%r15),%ymm6
    vpaddd %ymm5,%ymm6,%ymm6
    vmovdqu %ymm6,-480(%rsi,%rdx)
    add $8,%r15
    add $64,%edx
    cmp $2048,%edx
    jne .Lsha8_schedule
    # Only the last sixteen columns still hold raw schedule words.
    mov $1536,%edx
.Lsha8_tail_keys:
    vpbroadcastd (%r15),%ymm0
    vpaddd (%rsp,%rdx),%ymm0,%ymm0
    vmovdqu %ymm0,(%rsp,%rdx)
    vpbroadcastd 4(%r15),%ymm1
    vpaddd 32(%rsp,%rdx),%ymm1,%ymm1
    vmovdqu %ymm1,32(%rsp,%rdx)
    add $8,%r15
    add $64,%edx
    cmp $2048,%edx
    jne .Lsha8_tail_keys
    vzeroupper
    mov 2048(%rsp),%rbp
    mov %rsp,%rdi
.Lsha8_compress:
    mov 0(%rbp),%eax
    mov 4(%rbp),%ebx
    mov 8(%rbp),%ecx
    mov 12(%rbp),%edx
    mov 16(%rbp),%r8d
    mov 20(%rbp),%r9d
    mov 24(%rbp),%r10d
    mov 28(%rbp),%r11d
    mov %ebx,%r14d
    xor %ecx,%r14d
    lea 2048(%rdi),%rsi
.Lsha8_round_group:
    S8_ROUND 0,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%r14d,%r15d
    S8_ROUND 32,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r15d,%r14d
    S8_ROUND 64,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r9d,%r14d,%r15d
    S8_ROUND 96,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r8d,%r15d,%r14d
    S8_ROUND 128,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%edx,%r14d,%r15d
    S8_ROUND 160,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%ecx,%r15d,%r14d
    S8_ROUND 192,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%ebx,%r14d,%r15d
    S8_ROUND 224,%ebx,%ecx,%edx,%r8d,%r9d,%r10d,%r11d,%eax,%r15d,%r14d
    add $256,%rdi
    cmp %rsi,%rdi
    jne .Lsha8_round_group

    add %eax,0(%rbp)
    add %ebx,4(%rbp)
    add %ecx,8(%rbp)
    add %edx,12(%rbp)
    add %r8d,16(%rbp)
    add %r9d,20(%rbp)
    add %r10d,24(%rbp)
    add %r11d,28(%rbp)
    sub $2044,%rdi
    lea 32(%rsp),%rsi
    cmp %rsi,%rdi
    jne .Lsha8_compress
    addq $512,2056(%rsp)
    subq $8,2064(%rsp)
    cmpq $8,2064(%rsp)
    jge .Lsha8_batch
    mov 2048(%rsp),%rdi
    mov 2056(%rsp),%rsi
    mov 2064(%rsp),%rdx
    mov 2072(%rsp),%rcx
    vpxor %ymm0,%ymm0,%ymm0
    xor %eax,%eax
.Lsha8_wipe:
    vmovdqu %ymm0,(%rsp,%rax)
    add $32,%eax
    cmp $2080,%eax
    jne .Lsha8_wipe
    movq $0,2080(%rsp)
    movq $0,2088(%rsp)
    movq $0,2096(%rsp)
    vzeroall
    add $2104,%rsp
    pop %r15
    pop %r14
    pop %r13
    pop %r12
    pop %rbp
    pop %rbx
    jmp .Lsha_scalar_entry
.Lsha8_decline:
    mov %r10,%rdx
    mov %r9,%rcx
    pop %rbx
    jmp .Lsha_scalar_entry
.Lsha8_swap:
    .byte 3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12
    .byte 3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12
.Lsha_scalar_entry:
