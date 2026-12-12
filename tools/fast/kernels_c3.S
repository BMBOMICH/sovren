    .text
    /* Page-safe AVX2 strlen. The 128-byte loop starts on a 128-byte
       boundary, so all four loads stay in one readable 4 KiB page. */
    .globl k_strlen
    .type k_strlen,@function
k_strlen:
    movq %rdi, %r8
    vpxor %ymm7, %ymm7, %ymm7
    movl %edi, %ecx
    andl $4095, %ecx
    cmpl $4064, %ecx
    ja .Lstrlen_byte
.Lstrlen_first:
    vpcmpeqb (%rdi), %ymm7, %ymm0
    vpmovmskb %ymm0, %edx
    testl %edx, %edx
    jnz .Lstrlen_found
    /* The initial 32 bytes are nonzero. Rounding the next cursor down to
       32 bytes may revisit them, and cannot move before the input. */
    addq $32, %rdi
    andq $-32, %rdi
.Lstrlen_align:
    testq $127, %rdi
    jz .Lstrlen_bulk
    vpcmpeqb (%rdi), %ymm7, %ymm0
    vpmovmskb %ymm0, %edx
    testl %edx, %edx
    jnz .Lstrlen_found
    addq $32, %rdi
    jmp .Lstrlen_align
.Lstrlen_bulk:
    vmovdqa (%rdi), %ymm0
    vmovdqa 32(%rdi), %ymm1
    vmovdqa 64(%rdi), %ymm2
    vmovdqa 96(%rdi), %ymm3
    vpminub %ymm1, %ymm0, %ymm4
    vpminub %ymm3, %ymm2, %ymm5
    vpminub %ymm5, %ymm4, %ymm4
    vpcmpeqb %ymm7, %ymm4, %ymm4
    vpmovmskb %ymm4, %edx
    testl %edx, %edx
    jnz .Lstrlen_block_found
    addq $128, %rdi
    jmp .Lstrlen_bulk
.Lstrlen_block_found:
    vpcmpeqb %ymm7, %ymm0, %ymm0
    vpmovmskb %ymm0, %edx
    testl %edx, %edx
    jnz .Lstrlen_found
    addq $32, %rdi
    vpcmpeqb %ymm7, %ymm1, %ymm1
    vpmovmskb %ymm1, %edx
    testl %edx, %edx
    jnz .Lstrlen_found
    addq $32, %rdi
    vpcmpeqb %ymm7, %ymm2, %ymm2
    vpmovmskb %ymm2, %edx
    testl %edx, %edx
    jnz .Lstrlen_found
    addq $32, %rdi
    vpcmpeqb %ymm7, %ymm3, %ymm3
    vpmovmskb %ymm3, %edx
.Lstrlen_found:
    bsfl %edx, %edx
    subq %r8, %rdi
    leaq (%rdi,%rdx), %rax
    vzeroupper
    ret
.Lstrlen_byte:
    cmpb $0, (%rdi)
    je .Lstrlen_byte_found
    incq %rdi
    testq $4095, %rdi
    jnz .Lstrlen_byte
    jmp .Lstrlen_bulk
.Lstrlen_byte_found:
    movq %rdi, %rax
    subq %r8, %rax
    vzeroupper
    ret
    .size k_strlen,.-k_strlen

    .globl k_mset
    .type k_mset,@function
k_mset:
    movq %rdi, %rax
    testq %rdx, %rdx
    jle 9f
    movd %esi, %xmm0
    vpbroadcastb %xmm0, %ymm0
    cmpq $8388608, %rdx
    jb 10f
    # Keep large fills temporal while they fit the largest deterministic
    # cache. Older CPUs without a usable cache leaf retain the 8 MiB policy.
    # CPUID preserves no ABI arguments, so save its clobbered inputs/result.
    pushq %rbx
    pushq %rdx
    pushq %rax
    movl $4, %r9d
    movl $0x80000000, %eax
    xorl %ecx, %ecx
    cpuid
    cmpl $0x8000001d, %eax
    jb 30f
    movl $0x8000001d, %r9d
30:
    xorl %r10d, %r10d
    movl $8388608, %r8d
31:
    movl %r9d, %eax
    movl %r10d, %ecx
    cpuid
    movl %eax, %r11d
    andl $31, %r11d
    jz 33f
    movl %ebx, %eax
    andl $4095, %eax
    incl %eax
    movl %ebx, %edx
    shrl $12, %edx
    andl $1023, %edx
    incl %edx
    imulq %rdx, %rax
    shrl $22, %ebx
    incl %ebx
    imulq %rbx, %rax
    movl %ecx, %edx
    incq %rdx
    imulq %rdx, %rax
    cmpq %rax, %r8
    jae 32f
    movq %rax, %r8
32:
    incl %r10d
    cmpl $32, %r10d
    jb 31b
33:
    popq %rax
    popq %rdx
    popq %rbx
    cmpq %r8, %rdx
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
    cmpq $128, %r8
    jb 15f
    vmovdqu %ymm0, (%rdi)
    vmovdqu %ymm0, 32(%rdi)
    vmovdqu %ymm0, 64(%rdi)
    vmovdqu %ymm0, 96(%rdi)
    addq $128, %rdi
    subq $128, %r8
    jmp 12b
15:
    testq %r8, %r8
    jz 10b
16:
    vmovdqu %ymm0, (%rdi)
    addq $32, %rdi
    subq $32, %r8
    jnz 16b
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
    cmpq $128, %r8
    jb 24f
    vmovntdq %ymm0, (%rdi)
    vmovntdq %ymm0, 32(%rdi)
    vmovntdq %ymm0, 64(%rdi)
    vmovntdq %ymm0, 96(%rdi)
    addq $128, %rdi
    subq $128, %r8
    jmp 23b
24:
    testq %r8, %r8
    jz 25f
    vmovntdq %ymm0, (%rdi)
    addq $32, %rdi
    subq $32, %r8
    jnz 24b
25:
    sfence
    jmp 10b
9:
    vzeroupper
    ret
    .size k_mset,.-k_mset

    .globl k_mcopy
    .type k_mcopy,@function
k_mcopy:
    # All loads/stores stay in the requested interval, including the final
    # guarded page. The caller selects forward-safe ranges (memmove retains
    # its backwards overlap path). ERMS is an acceleration, not a requirement
    # for the architectural REP MOVSB instruction.
    movq %rdi, %rax
    testq %rdx, %rdx
    jle 9f
    cmpq $4194304, %rdx
    jb 5f
    # Stream large disjoint copies without allocating destination cache lines.
    # Forward overlap keeps the ordered temporal path.
    cmpq %rsi,%rdi
    jae .Lafter_src
    movq %rsi,%rcx
    subq %rdi,%rcx
    cmpq %rdx,%rcx
    jb 5f
    jmp .Ldisjoint
.Lafter_src:
    movq %rdi,%rcx
    subq %rsi,%rcx
    cmpq %rdx,%rcx
    jb 5f
.Ldisjoint:
    # Align stores to a cache line, then stream complete pages in 256-byte
    # groups. Source prefetch hints overlap read latency with the stores;
    # all actual loads and stores remain inside the requested interval.
    # Fence before the bounded REP MOVSB tail and before returning.
    movl %edi,%ecx
    negl %ecx
    andl $63,%ecx
    subq %rcx,%rdx
    rep movsb
    movq %rdx,%r8
    andq $-4096,%r8
.Lpageouter:
    movl $4096,%ecx
.Lpageinner:
    prefetcht0 512(%rsi)
    prefetcht0 576(%rsi)
    prefetcht0 640(%rsi)
    prefetcht0 704(%rsi)
    vmovdqu 0(%rsi),%ymm0
    vmovdqu 32(%rsi),%ymm1
    vmovdqu 64(%rsi),%ymm2
    vmovdqu 96(%rsi),%ymm3
    vmovntdq %ymm0,0(%rdi)
    vmovntdq %ymm1,32(%rdi)
    vmovntdq %ymm2,64(%rdi)
    vmovntdq %ymm3,96(%rdi)
    vmovdqu 128(%rsi),%ymm0
    vmovdqu 160(%rsi),%ymm1
    vmovdqu 192(%rsi),%ymm2
    vmovdqu 224(%rsi),%ymm3
    vmovntdq %ymm0,128(%rdi)
    vmovntdq %ymm1,160(%rdi)
    vmovntdq %ymm2,192(%rdi)
    vmovntdq %ymm3,224(%rdi)
    addq $256,%rsi
    addq $256,%rdi
    subl $256,%ecx
    jnz .Lpageinner
    subq $4096,%r8
    jnz .Lpageouter
    sfence
    andq $4095,%rdx
    movq %rdx,%rcx
    rep movsb
    vzeroupper
    ret
5:
    cmpq $256, %rdx
    jb 1f
6:
    vmovdqu (%rsi), %ymm0
    vmovdqu 32(%rsi), %ymm1
    vmovdqu 64(%rsi), %ymm2
    vmovdqu 96(%rsi), %ymm3
    vmovdqu %ymm0, (%rdi)
    vmovdqu %ymm1, 32(%rdi)
    vmovdqu %ymm2, 64(%rdi)
    vmovdqu %ymm3, 96(%rdi)
    addq $128, %rsi
    addq $128, %rdi
    subq $128, %rdx
    cmpq $128, %rdx
    jae 6b
1:
    cmpq $32, %rdx
    jb 3f
2:
    vmovdqu (%rsi), %ymm0
    vmovdqu %ymm0, (%rdi)
    addq $32, %rsi
    addq $32, %rdi
    subq $32, %rdx
    cmpq $32, %rdx
    jae 2b
3:
    vzeroupper
    movq %rdx, %rcx
    rep movsb
9:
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

# C3a-2: reflected IEEE CRC-32 (0xEDB88320) over 16-byte blocks with
# PCLMULQDQ.  The fold constants were solved from the reflected CRC state
# identity (state(F(S)) == state after 16 zero bytes) and verified against
# zlib over every length 0..300 x 40 alignments plus 4 KiB/100 KB/1 MiB.
# Leaf kernel: rax/rcx/rdx/rsi/rdi/r8-r11 + xmm0-5 only, no data references,
# no relocations (214 bytes; checked by gen_kernels_c3.py).
    .globl k_crc32
    .type k_crc32,@function
k_crc32:
    movq %rsi, %r10
    movq %rdx, %r11
    cmpq $16, %rdx
    jb 5f
    movabsq $0x65673b4600000000, %rax
    movq %rax, %xmm2
    movabsq $0x9ba54c6f00000000, %rax
    movq %rax, %xmm3
    punpcklqdq %xmm3, %xmm2
    movd %edi, %xmm1
    movdqu (%rsi), %xmm0
    pxor %xmm1, %xmm0
    movq %rdx, %r8
    andq $-16, %r8
    leaq -16(%r8), %r9
    movl $16, %ecx
1:
    cmpq %r9, %rcx
    ja 2f
    vpclmulqdq $0x00, %xmm2, %xmm0, %xmm4
    vpclmulqdq $0x11, %xmm2, %xmm0, %xmm5
    vpxor %xmm5, %xmm4, %xmm4
    vpxor (%rsi,%rcx), %xmm4, %xmm0
    addq $16, %rcx
    jmp 1b
2:
    subq $24, %rsp
    movdqu %xmm0, (%rsp)
    xorl %edi, %edi
    movq %rsp, %rsi
    movl $16, %edx
    call 4f
    leaq (%r10,%r8), %rsi
    movq %r11, %rdx
    subq %r8, %rdx
    call 4f
    addq $24, %rsp
    vzeroupper
    movl %edi, %eax
    ret
5:
    call 4f
    vzeroupper
    movl %edi, %eax
    ret
# local: edi = state, rsi = p, rdx = n -> edi = state
4:
    testq %rdx, %rdx
    jz 9f
6:
    movzbl (%rsi), %eax
    xorl %eax, %edi
    movl $8, %ecx
7:
    movl %edi, %eax
    shrl $1, %edi
    andl $1, %eax
    negl %eax
    andl $0xEDB88320, %eax
    xorl %eax, %edi
    decl %ecx
    jnz 7b
    incq %rsi
    decq %rdx
    jnz 6b
9:
    ret
    .size k_crc32,.-k_crc32

# C3a-2: buffered stdout for the print group.  k_pw_append(rsi = bytes,
# rdx = length) appends to a private 8 KiB buffer and flushes it with one
# write(2) when a record does not fit; k_pw_flush drains it.  The buffer
# pointer is a PC-relative cell (the fill level lives at cell+8192 inside the
# same anonymous map), so a runtime-free image would need a writable page and
# keeps the direct write path instead.  No callee-saved register is touched:
# the group is entered from arbitrary code.  The three 0x7f0000xx values are
# displacement placeholders; the emitter rewrites them as data references.
    .globl k_pw_append
    .type k_pw_append,@function
k_pw_append:
    testq %rdx, %rdx
    jz 9f
    cmpq $8192, %rdx
    ja 6f
    pushq %rsi
    pushq %rdx
    movq 0x7f000002(%rip), %r9
    testq %r9, %r9
    jnz 2f
    pushq %rsi
    pushq %rdx
    xorl %edi, %edi
    movl $12288, %esi
    movl $3, %edx
    movl $34, %r10d
    movq $-1, %r8
    xorl %r9d, %r9d
    movl $9, %eax
    syscall
    popq %rdx
    popq %rsi
    testq %rax, %rax
    js 8f
    movq %rax, 0x7f000003(%rip)
    movq %rax, %r9
2:
    movq 8192(%r9), %r8
    movl $8192, %ecx
    subq %r8, %rcx
    cmpq %rdx, %rcx
    jae 3f
    call pw_flush_local
    xorl %r8d, %r8d
    movq 0x7f000002(%rip), %r9
3:
    popq %rdx
    popq %rsi
    movq %r9, %rdi
    addq %r8, %rdi
    movq %r8, %rcx
    addq %rdx, %rcx
    movq %rcx, 8192(%r9)
    movq %rdx, %rcx
    testq %rcx, %rcx
    jz 9f
4:
    movzbl (%rsi), %eax
    movb %al, (%rdi)
    incq %rsi
    incq %rdi
    decq %rcx
    jnz 4b
9:
    ret
6:
    call pw_flush_local
    movl $1, %edi
    movl $1, %eax
    syscall
    ret
8:
    popq %rdx
    popq %rsi
    movl $1, %edi
    movl $1, %eax
    syscall
    ret
    .size k_pw_append,.-k_pw_append

# Flush the pending bytes.  Entered from the append path (record does not
# fit), from the exit stub and from halt; rsi and rdx are preserved because
# the append path still needs them.
pw_flush_local:
    pushq %rsi
    pushq %rdx
    movq 0x7f000001(%rip), %r9
    testq %r9, %r9
    jz 2f
    movq 8192(%r9), %rdx
    testq %rdx, %rdx
    jz 2f
    movq %r9, %rsi
    movl $1, %edi
    movl $1, %eax
    syscall
    movq $0, 8192(%r9)
2:
    popq %rdx
    popq %rsi
    ret
    .size pw_flush_local,.-pw_flush_local
# C3a-2: the decimal printer body, up to and including the "fd" register load.
# The write itself is emitted by the compiler (direct syscall or the buffer
# pump) so both paths keep a 12-byte slot.  Division by ten is the reciprocal
# (mulq) rather than a 64-bit div, which is ~3x the cost per digit.
    .globl k_pi
    .type k_pi,@function
k_pi:
    pushq %rbp
    movq %rsp, %rbp
    subq $48, %rsp
    leaq -1(%rbp), %r9
    movq $0, -40(%rbp)
    testq %rax, %rax
    jns 1f
    negq %rax
    movq $1, -40(%rbp)
1:
    movabsq $0xcccccccccccccccd, %rcx
    jmp 3f
2:
    movq %rdx, %rax
3:
    movq %rax, %r11
    mulq %rcx
    shrq $3, %rdx
    leaq (%rdx,%rdx,4), %rax
    addq %rax, %rax
    subq %rax, %r11
    addb $48, %r11b
    decq %r9
    movb %r11b, (%r9)
    testq %rdx, %rdx
    jne 2b
    cmpq $0, -40(%rbp)
    je 4f
    decq %r9
    movb $45, (%r9)
4:
    movb $10, -1(%rbp)
    movq %rbp, %rdx
    subq %r9, %rdx
    movq %r9, %rsi
    movl $1, %edi
    .size k_pi,.-k_pi

# C3b-2b: four independent ChaCha20 blocks per bulk iteration. Two
# 128-bit blocks share each YMM register; two register groups interleave
# dependent additions/rotations. Byte-shuffle rotations save two instructions
# each for the 8- and 16-bit cases. All masks remain inside this copied blob.
# rdi = initial state, rsi = input, rdx = output, rcx = multiple of 128 bytes.
# The library owns shorter tails. Exact in-place operation is supported.
    .macro C_ROTL reg, l, r
    .if \l == 16
    vpshufb %ymm13, \reg, \reg
    .elseif \l == 8
    vpshufb %ymm14, \reg, \reg
    .else
    vpslld $\l, \reg, %ymm15
    vpsrld $\r, \reg, \reg
    vpor %ymm15, \reg, \reg
    .endif
    .endm
    .macro C_QR a, b, c, d
    vpaddd \b, \a, \a
    vpxor \a, \d, \d
    C_ROTL \d, 16, 16
    vpaddd \d, \c, \c
    vpxor \c, \b, \b
    C_ROTL \b, 12, 20
    vpaddd \b, \a, \a
    vpxor \a, \d, \d
    C_ROTL \d, 8, 24
    vpaddd \d, \c, \c
    vpxor \c, \b, \b
    C_ROTL \b, 7, 25
    .endm
    .macro C_QR2
    vpaddd %ymm1, %ymm0, %ymm0
    vpaddd %ymm5, %ymm4, %ymm4
    vpxor %ymm0, %ymm3, %ymm3
    vpxor %ymm4, %ymm7, %ymm7
    C_ROTL %ymm3, 16, 16
    C_ROTL %ymm7, 16, 16
    vpaddd %ymm3, %ymm2, %ymm2
    vpaddd %ymm7, %ymm6, %ymm6
    vpxor %ymm2, %ymm1, %ymm1
    vpxor %ymm6, %ymm5, %ymm5
    C_ROTL %ymm1, 12, 20
    C_ROTL %ymm5, 12, 20
    vpaddd %ymm1, %ymm0, %ymm0
    vpaddd %ymm5, %ymm4, %ymm4
    vpxor %ymm0, %ymm3, %ymm3
    vpxor %ymm4, %ymm7, %ymm7
    C_ROTL %ymm3, 8, 24
    C_ROTL %ymm7, 8, 24
    vpaddd %ymm3, %ymm2, %ymm2
    vpaddd %ymm7, %ymm6, %ymm6
    vpxor %ymm2, %ymm1, %ymm1
    vpxor %ymm6, %ymm5, %ymm5
    C_ROTL %ymm1, 7, 25
    C_ROTL %ymm5, 7, 25
    .endm
    .macro C_DIAG b, c, d
    vpshufd $0x39, \b, \b
    vpshufd $0x4e, \c, \c
    vpshufd $0x93, \d, \d
    .endm
    .macro C_UNDIAG b, c, d
    vpshufd $0x93, \b, \b
    vpshufd $0x4e, \c, \c
    vpshufd $0x39, \d, \d
    .endm
    .macro C_STORE a, b, c, d, off
    vpxor \off(%rsi), %xmm\a, %xmm15
    vmovdqu %xmm15, \off(%rdx)
    vpxor (\off+16)(%rsi), %xmm\b, %xmm15
    vmovdqu %xmm15, (\off+16)(%rdx)
    vpxor (\off+32)(%rsi), %xmm\c, %xmm15
    vmovdqu %xmm15, (\off+32)(%rdx)
    vpxor (\off+48)(%rsi), %xmm\d, %xmm15
    vmovdqu %xmm15, (\off+48)(%rdx)
    vextracti128 $1, %ymm\a, %xmm15
    vpxor (\off+64)(%rsi), %xmm15, %xmm15
    vmovdqu %xmm15, (\off+64)(%rdx)
    vextracti128 $1, %ymm\b, %xmm15
    vpxor (\off+80)(%rsi), %xmm15, %xmm15
    vmovdqu %xmm15, (\off+80)(%rdx)
    vextracti128 $1, %ymm\c, %xmm15
    vpxor (\off+96)(%rsi), %xmm15, %xmm15
    vmovdqu %xmm15, (\off+96)(%rdx)
    vextracti128 $1, %ymm\d, %xmm15
    vpxor (\off+112)(%rsi), %xmm15, %xmm15
    vmovdqu %xmm15, (\off+112)(%rdx)
    .endm
    # Internal alignment must not depend on the size of preceding kernels.
    .p2align 5
    .globl k_chacha20
    .type k_chacha20,@function
k_chacha20:
    endbr64
    # Eight independent blocks in word lanes; original order on overlap.
    cmpq $512,%rcx
    jb .Lcha_base
    mov %rcx,%r8
    add %rsi,%r8
    jc .Lcha_base
    cmp %rsi,%rdx
    je .Lcha8_state_guard
    cmp %r8,%rdx
    jae .Lcha8_state_guard
    mov %rcx,%r8
    add %rdx,%r8
    jc .Lcha_base
    cmp %rsi,%r8
    ja .Lcha_base
.Lcha8_state_guard:
    mov %rcx,%r8
    add %rdx,%r8
    jc .Lcha_base
    cmp %r8,%rdi
    jae .Lcha8_start
    lea 64(%rdi),%r9
    cmp %r9,%rdx
    jb .Lcha_base
.Lcha8_start:
    # EVEX rotates require AVX512F/VL and OS-managed opmask/ZMM state.
    # Preserve the complete input ABI across CPUID/XGETBV.
    mov %rcx,%r10
    mov %rdx,%r11
    push %rbx
    mov $7,%eax
    xor %ecx,%ecx
    cpuid
    and $0x80010000,%ebx
    xor %r8d,%r8d
    cmp $0x80010000,%ebx
    jne .Lcha8_cap_done
    xor %ecx,%ecx
    xgetbv
    and $0xe6,%eax
    cmp $0xe6,%eax
    sete %r8b
.Lcha8_cap_done:
    pop %rbx
    mov %r11,%rdx
    mov %r10,%rcx
    test %r8d,%r8d
    je .Lcha8_narrow
    cmp $1024,%rcx
    jae .Lcha16_start
.Lcha8_narrow:
    push %rbp
    mov %rsp,%rbp
    and $-32,%rsp
    sub $640,%rsp
    vmovdqu (%rdi),%ymm0
    vmovdqu 32(%rdi),%ymm1
    vmovdqa %ymm0,576(%rsp)
    vmovdqa %ymm1,608(%rsp)
.Lcha8_bulk:
    vpbroadcastd 576(%rsp),%ymm0
    vmovdqa %ymm0,0(%rsp)
    vpbroadcastd 580(%rsp),%ymm1
    vmovdqa %ymm1,32(%rsp)
    vpbroadcastd 584(%rsp),%ymm2
    vmovdqa %ymm2,64(%rsp)
    vpbroadcastd 588(%rsp),%ymm3
    vmovdqa %ymm3,96(%rsp)
    vpbroadcastd 592(%rsp),%ymm4
    vmovdqa %ymm4,128(%rsp)
    vpbroadcastd 596(%rsp),%ymm5
    vmovdqa %ymm5,160(%rsp)
    vpbroadcastd 600(%rsp),%ymm6
    vmovdqa %ymm6,192(%rsp)
    vpbroadcastd 604(%rsp),%ymm7
    vmovdqa %ymm7,224(%rsp)
    vpbroadcastd 608(%rsp),%ymm8
    vmovdqa %ymm8,256(%rsp)
    vpbroadcastd 612(%rsp),%ymm9
    vmovdqa %ymm9,288(%rsp)
    vpbroadcastd 616(%rsp),%ymm10
    vmovdqa %ymm10,320(%rsp)
    vpbroadcastd 620(%rsp),%ymm11
    vmovdqa %ymm11,352(%rsp)
    vpbroadcastd 624(%rsp),%ymm12
    vpaddd .Lcha8_inc(%rip),%ymm12,%ymm12
    vmovdqa %ymm12,384(%rsp)
    vpbroadcastd 628(%rsp),%ymm13
    vmovdqa %ymm13,416(%rsp)
    vpbroadcastd 632(%rsp),%ymm14
    vmovdqa %ymm14,448(%rsp)
    vpbroadcastd 636(%rsp),%ymm15
    vmovdqa %ymm15,480(%rsp)
    # All sixteen state words remain live in YMM registers. Borrow word
    # zero only during the b rotations, when no quarter round consumes a.
    mov $10,%eax
    test %r8d,%r8d
    jne .Lcha8_round_evex
.Lcha8_round:
    vpaddd %ymm4,%ymm0,%ymm0
    vpaddd %ymm5,%ymm1,%ymm1
    vpaddd %ymm6,%ymm2,%ymm2
    vpaddd %ymm7,%ymm3,%ymm3
    vpxor %ymm0,%ymm12,%ymm12
    vpxor %ymm1,%ymm13,%ymm13
    vpxor %ymm2,%ymm14,%ymm14
    vpxor %ymm3,%ymm15,%ymm15
    vpshufb .Lcha8_rot16(%rip),%ymm12,%ymm12
    vpshufb .Lcha8_rot16(%rip),%ymm13,%ymm13
    vpshufb .Lcha8_rot16(%rip),%ymm14,%ymm14
    vpshufb .Lcha8_rot16(%rip),%ymm15,%ymm15
    vpaddd %ymm12,%ymm8,%ymm8
    vpaddd %ymm13,%ymm9,%ymm9
    vpaddd %ymm14,%ymm10,%ymm10
    vpaddd %ymm15,%ymm11,%ymm11
    vpxor %ymm8,%ymm4,%ymm4
    vpxor %ymm9,%ymm5,%ymm5
    vpxor %ymm10,%ymm6,%ymm6
    vpxor %ymm11,%ymm7,%ymm7
    vmovdqa %ymm0,544(%rsp)
    vpslld $12,%ymm4,%ymm0
    vpsrld $20,%ymm4,%ymm4
    vpor %ymm0,%ymm4,%ymm4
    vpslld $12,%ymm5,%ymm0
    vpsrld $20,%ymm5,%ymm5
    vpor %ymm0,%ymm5,%ymm5
    vpslld $12,%ymm6,%ymm0
    vpsrld $20,%ymm6,%ymm6
    vpor %ymm0,%ymm6,%ymm6
    vpslld $12,%ymm7,%ymm0
    vpsrld $20,%ymm7,%ymm7
    vpor %ymm0,%ymm7,%ymm7
    vmovdqa 544(%rsp),%ymm0
    vpaddd %ymm4,%ymm0,%ymm0
    vpaddd %ymm5,%ymm1,%ymm1
    vpaddd %ymm6,%ymm2,%ymm2
    vpaddd %ymm7,%ymm3,%ymm3
    vpxor %ymm0,%ymm12,%ymm12
    vpxor %ymm1,%ymm13,%ymm13
    vpxor %ymm2,%ymm14,%ymm14
    vpxor %ymm3,%ymm15,%ymm15
    vpshufb .Lcha8_rot8(%rip),%ymm12,%ymm12
    vpshufb .Lcha8_rot8(%rip),%ymm13,%ymm13
    vpshufb .Lcha8_rot8(%rip),%ymm14,%ymm14
    vpshufb .Lcha8_rot8(%rip),%ymm15,%ymm15
    vpaddd %ymm12,%ymm8,%ymm8
    vpaddd %ymm13,%ymm9,%ymm9
    vpaddd %ymm14,%ymm10,%ymm10
    vpaddd %ymm15,%ymm11,%ymm11
    vpxor %ymm8,%ymm4,%ymm4
    vpxor %ymm9,%ymm5,%ymm5
    vpxor %ymm10,%ymm6,%ymm6
    vpxor %ymm11,%ymm7,%ymm7
    vmovdqa %ymm0,544(%rsp)
    vpslld $7,%ymm4,%ymm0
    vpsrld $25,%ymm4,%ymm4
    vpor %ymm0,%ymm4,%ymm4
    vpslld $7,%ymm5,%ymm0
    vpsrld $25,%ymm5,%ymm5
    vpor %ymm0,%ymm5,%ymm5
    vpslld $7,%ymm6,%ymm0
    vpsrld $25,%ymm6,%ymm6
    vpor %ymm0,%ymm6,%ymm6
    vpslld $7,%ymm7,%ymm0
    vpsrld $25,%ymm7,%ymm7
    vpor %ymm0,%ymm7,%ymm7
    vmovdqa 544(%rsp),%ymm0
    vpaddd %ymm5,%ymm0,%ymm0
    vpaddd %ymm6,%ymm1,%ymm1
    vpaddd %ymm7,%ymm2,%ymm2
    vpaddd %ymm4,%ymm3,%ymm3
    vpxor %ymm0,%ymm15,%ymm15
    vpxor %ymm1,%ymm12,%ymm12
    vpxor %ymm2,%ymm13,%ymm13
    vpxor %ymm3,%ymm14,%ymm14
    vpshufb .Lcha8_rot16(%rip),%ymm15,%ymm15
    vpshufb .Lcha8_rot16(%rip),%ymm12,%ymm12
    vpshufb .Lcha8_rot16(%rip),%ymm13,%ymm13
    vpshufb .Lcha8_rot16(%rip),%ymm14,%ymm14
    vpaddd %ymm15,%ymm10,%ymm10
    vpaddd %ymm12,%ymm11,%ymm11
    vpaddd %ymm13,%ymm8,%ymm8
    vpaddd %ymm14,%ymm9,%ymm9
    vpxor %ymm10,%ymm5,%ymm5
    vpxor %ymm11,%ymm6,%ymm6
    vpxor %ymm8,%ymm7,%ymm7
    vpxor %ymm9,%ymm4,%ymm4
    vmovdqa %ymm0,544(%rsp)
    vpslld $12,%ymm5,%ymm0
    vpsrld $20,%ymm5,%ymm5
    vpor %ymm0,%ymm5,%ymm5
    vpslld $12,%ymm6,%ymm0
    vpsrld $20,%ymm6,%ymm6
    vpor %ymm0,%ymm6,%ymm6
    vpslld $12,%ymm7,%ymm0
    vpsrld $20,%ymm7,%ymm7
    vpor %ymm0,%ymm7,%ymm7
    vpslld $12,%ymm4,%ymm0
    vpsrld $20,%ymm4,%ymm4
    vpor %ymm0,%ymm4,%ymm4
    vmovdqa 544(%rsp),%ymm0
    vpaddd %ymm5,%ymm0,%ymm0
    vpaddd %ymm6,%ymm1,%ymm1
    vpaddd %ymm7,%ymm2,%ymm2
    vpaddd %ymm4,%ymm3,%ymm3
    vpxor %ymm0,%ymm15,%ymm15
    vpxor %ymm1,%ymm12,%ymm12
    vpxor %ymm2,%ymm13,%ymm13
    vpxor %ymm3,%ymm14,%ymm14
    vpshufb .Lcha8_rot8(%rip),%ymm15,%ymm15
    vpshufb .Lcha8_rot8(%rip),%ymm12,%ymm12
    vpshufb .Lcha8_rot8(%rip),%ymm13,%ymm13
    vpshufb .Lcha8_rot8(%rip),%ymm14,%ymm14
    vpaddd %ymm15,%ymm10,%ymm10
    vpaddd %ymm12,%ymm11,%ymm11
    vpaddd %ymm13,%ymm8,%ymm8
    vpaddd %ymm14,%ymm9,%ymm9
    vpxor %ymm10,%ymm5,%ymm5
    vpxor %ymm11,%ymm6,%ymm6
    vpxor %ymm8,%ymm7,%ymm7
    vpxor %ymm9,%ymm4,%ymm4
    vmovdqa %ymm0,544(%rsp)
    vpslld $7,%ymm5,%ymm0
    vpsrld $25,%ymm5,%ymm5
    vpor %ymm0,%ymm5,%ymm5
    vpslld $7,%ymm6,%ymm0
    vpsrld $25,%ymm6,%ymm6
    vpor %ymm0,%ymm6,%ymm6
    vpslld $7,%ymm7,%ymm0
    vpsrld $25,%ymm7,%ymm7
    vpor %ymm0,%ymm7,%ymm7
    vpslld $7,%ymm4,%ymm0
    vpsrld $25,%ymm4,%ymm4
    vpor %ymm0,%ymm4,%ymm4
    vmovdqa 544(%rsp),%ymm0
    sub $1,%eax
    jne .Lcha8_round
    jmp .Lcha8_feed
.Lcha8_round_evex:
    vpaddd %ymm4,%ymm0,%ymm0
    vpaddd %ymm5,%ymm1,%ymm1
    vpaddd %ymm6,%ymm2,%ymm2
    vpaddd %ymm7,%ymm3,%ymm3
    vpxor %ymm0,%ymm12,%ymm12
    vpxor %ymm1,%ymm13,%ymm13
    vpxor %ymm2,%ymm14,%ymm14
    vpxor %ymm3,%ymm15,%ymm15
    vprold $16,%ymm12,%ymm12
    vprold $16,%ymm13,%ymm13
    vprold $16,%ymm14,%ymm14
    vprold $16,%ymm15,%ymm15
    vpaddd %ymm12,%ymm8,%ymm8
    vpaddd %ymm13,%ymm9,%ymm9
    vpaddd %ymm14,%ymm10,%ymm10
    vpaddd %ymm15,%ymm11,%ymm11
    vpxor %ymm8,%ymm4,%ymm4
    vpxor %ymm9,%ymm5,%ymm5
    vpxor %ymm10,%ymm6,%ymm6
    vpxor %ymm11,%ymm7,%ymm7
    vprold $12,%ymm4,%ymm4
    vprold $12,%ymm5,%ymm5
    vprold $12,%ymm6,%ymm6
    vprold $12,%ymm7,%ymm7
    vpaddd %ymm4,%ymm0,%ymm0
    vpaddd %ymm5,%ymm1,%ymm1
    vpaddd %ymm6,%ymm2,%ymm2
    vpaddd %ymm7,%ymm3,%ymm3
    vpxor %ymm0,%ymm12,%ymm12
    vpxor %ymm1,%ymm13,%ymm13
    vpxor %ymm2,%ymm14,%ymm14
    vpxor %ymm3,%ymm15,%ymm15
    vprold $8,%ymm12,%ymm12
    vprold $8,%ymm13,%ymm13
    vprold $8,%ymm14,%ymm14
    vprold $8,%ymm15,%ymm15
    vpaddd %ymm12,%ymm8,%ymm8
    vpaddd %ymm13,%ymm9,%ymm9
    vpaddd %ymm14,%ymm10,%ymm10
    vpaddd %ymm15,%ymm11,%ymm11
    vpxor %ymm8,%ymm4,%ymm4
    vpxor %ymm9,%ymm5,%ymm5
    vpxor %ymm10,%ymm6,%ymm6
    vpxor %ymm11,%ymm7,%ymm7
    vprold $7,%ymm4,%ymm4
    vprold $7,%ymm5,%ymm5
    vprold $7,%ymm6,%ymm6
    vprold $7,%ymm7,%ymm7
    vpaddd %ymm5,%ymm0,%ymm0
    vpaddd %ymm6,%ymm1,%ymm1
    vpaddd %ymm7,%ymm2,%ymm2
    vpaddd %ymm4,%ymm3,%ymm3
    vpxor %ymm0,%ymm15,%ymm15
    vpxor %ymm1,%ymm12,%ymm12
    vpxor %ymm2,%ymm13,%ymm13
    vpxor %ymm3,%ymm14,%ymm14
    vprold $16,%ymm15,%ymm15
    vprold $16,%ymm12,%ymm12
    vprold $16,%ymm13,%ymm13
    vprold $16,%ymm14,%ymm14
    vpaddd %ymm15,%ymm10,%ymm10
    vpaddd %ymm12,%ymm11,%ymm11
    vpaddd %ymm13,%ymm8,%ymm8
    vpaddd %ymm14,%ymm9,%ymm9
    vpxor %ymm10,%ymm5,%ymm5
    vpxor %ymm11,%ymm6,%ymm6
    vpxor %ymm8,%ymm7,%ymm7
    vpxor %ymm9,%ymm4,%ymm4
    vprold $12,%ymm5,%ymm5
    vprold $12,%ymm6,%ymm6
    vprold $12,%ymm7,%ymm7
    vprold $12,%ymm4,%ymm4
    vpaddd %ymm5,%ymm0,%ymm0
    vpaddd %ymm6,%ymm1,%ymm1
    vpaddd %ymm7,%ymm2,%ymm2
    vpaddd %ymm4,%ymm3,%ymm3
    vpxor %ymm0,%ymm15,%ymm15
    vpxor %ymm1,%ymm12,%ymm12
    vpxor %ymm2,%ymm13,%ymm13
    vpxor %ymm3,%ymm14,%ymm14
    vprold $8,%ymm15,%ymm15
    vprold $8,%ymm12,%ymm12
    vprold $8,%ymm13,%ymm13
    vprold $8,%ymm14,%ymm14
    vpaddd %ymm15,%ymm10,%ymm10
    vpaddd %ymm12,%ymm11,%ymm11
    vpaddd %ymm13,%ymm8,%ymm8
    vpaddd %ymm14,%ymm9,%ymm9
    vpxor %ymm10,%ymm5,%ymm5
    vpxor %ymm11,%ymm6,%ymm6
    vpxor %ymm8,%ymm7,%ymm7
    vpxor %ymm9,%ymm4,%ymm4
    vprold $7,%ymm5,%ymm5
    vprold $7,%ymm6,%ymm6
    vprold $7,%ymm7,%ymm7
    vprold $7,%ymm4,%ymm4
    sub $1,%eax
    jne .Lcha8_round_evex
.Lcha8_feed:
    vpaddd 0(%rsp),%ymm0,%ymm0
    vpaddd 32(%rsp),%ymm1,%ymm1
    vpaddd 64(%rsp),%ymm2,%ymm2
    vpaddd 96(%rsp),%ymm3,%ymm3
    vpaddd 128(%rsp),%ymm4,%ymm4
    vpaddd 160(%rsp),%ymm5,%ymm5
    vpaddd 192(%rsp),%ymm6,%ymm6
    vpaddd 224(%rsp),%ymm7,%ymm7
    vpaddd 256(%rsp),%ymm8,%ymm8
    vmovdqa %ymm8,256(%rsp)
    vpaddd 288(%rsp),%ymm9,%ymm9
    vmovdqa %ymm9,288(%rsp)
    vpaddd 320(%rsp),%ymm10,%ymm10
    vmovdqa %ymm10,320(%rsp)
    vpaddd 352(%rsp),%ymm11,%ymm11
    vmovdqa %ymm11,352(%rsp)
    vpaddd 384(%rsp),%ymm12,%ymm12
    vmovdqa %ymm12,384(%rsp)
    vpaddd 416(%rsp),%ymm13,%ymm13
    vmovdqa %ymm13,416(%rsp)
    vpaddd 448(%rsp),%ymm14,%ymm14
    vmovdqa %ymm14,448(%rsp)
    vpaddd 480(%rsp),%ymm15,%ymm15
    vmovdqa %ymm15,480(%rsp)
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
    vpxor 0(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,0(%rdx)
    vperm2i128 $49,%ymm4,%ymm0,%ymm8
    vpxor 256(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,256(%rdx)
    vperm2i128 $32,%ymm5,%ymm1,%ymm8
    vpxor 64(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,64(%rdx)
    vperm2i128 $49,%ymm5,%ymm1,%ymm8
    vpxor 320(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,320(%rdx)
    vperm2i128 $32,%ymm6,%ymm2,%ymm8
    vpxor 128(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,128(%rdx)
    vperm2i128 $49,%ymm6,%ymm2,%ymm8
    vpxor 384(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,384(%rdx)
    vperm2i128 $32,%ymm7,%ymm3,%ymm8
    vpxor 192(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,192(%rdx)
    vperm2i128 $49,%ymm7,%ymm3,%ymm8
    vpxor 448(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,448(%rdx)
    vmovdqa 256(%rsp),%ymm0
    vmovdqa 288(%rsp),%ymm1
    vmovdqa 320(%rsp),%ymm2
    vmovdqa 352(%rsp),%ymm3
    vmovdqa 384(%rsp),%ymm4
    vmovdqa 416(%rsp),%ymm5
    vmovdqa 448(%rsp),%ymm6
    vmovdqa 480(%rsp),%ymm7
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
    vpxor 32(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,32(%rdx)
    vperm2i128 $49,%ymm4,%ymm0,%ymm8
    vpxor 288(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,288(%rdx)
    vperm2i128 $32,%ymm5,%ymm1,%ymm8
    vpxor 96(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,96(%rdx)
    vperm2i128 $49,%ymm5,%ymm1,%ymm8
    vpxor 352(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,352(%rdx)
    vperm2i128 $32,%ymm6,%ymm2,%ymm8
    vpxor 160(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,160(%rdx)
    vperm2i128 $49,%ymm6,%ymm2,%ymm8
    vpxor 416(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,416(%rdx)
    vperm2i128 $32,%ymm7,%ymm3,%ymm8
    vpxor 224(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,224(%rdx)
    vperm2i128 $49,%ymm7,%ymm3,%ymm8
    vpxor 480(%rsi),%ymm8,%ymm8
    vmovdqu %ymm8,480(%rdx)
    addl $8,624(%rsp)
    add $512,%rsi
    add $512,%rdx
    sub $512,%rcx
    cmp $512,%rcx
    jae .Lcha8_bulk
    cmp $128,%rcx
    jb .Lcha8_wipe
    lea 576(%rsp),%rdi
    call .Lcha_base
.Lcha8_wipe:
    vpxor %ymm0,%ymm0,%ymm0
    vmovdqa %ymm0,0(%rsp)
    vmovdqa %ymm0,32(%rsp)
    vmovdqa %ymm0,64(%rsp)
    vmovdqa %ymm0,96(%rsp)
    vmovdqa %ymm0,128(%rsp)
    vmovdqa %ymm0,160(%rsp)
    vmovdqa %ymm0,192(%rsp)
    vmovdqa %ymm0,224(%rsp)
    vmovdqa %ymm0,256(%rsp)
    vmovdqa %ymm0,288(%rsp)
    vmovdqa %ymm0,320(%rsp)
    vmovdqa %ymm0,352(%rsp)
    vmovdqa %ymm0,384(%rsp)
    vmovdqa %ymm0,416(%rsp)
    vmovdqa %ymm0,448(%rsp)
    vmovdqa %ymm0,480(%rsp)
    vmovdqa %ymm0,512(%rsp)
    vmovdqa %ymm0,544(%rsp)
    vmovdqa %ymm0,576(%rsp)
    vmovdqa %ymm0,608(%rsp)
    vzeroall
    mov %rbp,%rsp
    pop %rbp
    ret
    .balign 32
.Lcha8_inc:
    .long 0,1,2,3,4,5,6,7
.Lcha8_rot16:
    .byte 2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13,2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13
.Lcha8_rot8:
    .byte 3,0,1,2,7,4,5,6,11,8,9,10,15,12,13,14,3,0,1,2,7,4,5,6,11,8,9,10,15,12,13,14
# Sixteen independent blocks in AVX-512 word lanes. The common entry
# already proved disjoint/exact in-place data and disjoint state/output.
# Keep original words in the upper register bank until feed-forward.
.Lcha16_start:
    push %rbp
    mov %rsp,%rbp
    and $-64,%rsp
    sub $64,%rsp
    vmovdqu64 (%rdi),%zmm0
    vmovdqa64 %zmm0,(%rsp)
.Lcha16_bulk:
    vpbroadcastd 0(%rsp),%zmm16
    vmovdqa64 %zmm16,%zmm0
    vpbroadcastd 4(%rsp),%zmm17
    vmovdqa64 %zmm17,%zmm1
    vpbroadcastd 8(%rsp),%zmm18
    vmovdqa64 %zmm18,%zmm2
    vpbroadcastd 12(%rsp),%zmm19
    vmovdqa64 %zmm19,%zmm3
    vpbroadcastd 16(%rsp),%zmm20
    vmovdqa64 %zmm20,%zmm4
    vpbroadcastd 20(%rsp),%zmm21
    vmovdqa64 %zmm21,%zmm5
    vpbroadcastd 24(%rsp),%zmm22
    vmovdqa64 %zmm22,%zmm6
    vpbroadcastd 28(%rsp),%zmm23
    vmovdqa64 %zmm23,%zmm7
    vpbroadcastd 32(%rsp),%zmm24
    vmovdqa64 %zmm24,%zmm8
    vpbroadcastd 36(%rsp),%zmm25
    vmovdqa64 %zmm25,%zmm9
    vpbroadcastd 40(%rsp),%zmm26
    vmovdqa64 %zmm26,%zmm10
    vpbroadcastd 44(%rsp),%zmm27
    vmovdqa64 %zmm27,%zmm11
    vpbroadcastd 48(%rsp),%zmm28
    vpaddd .Lcha16_inc(%rip),%zmm28,%zmm28
    vmovdqa64 %zmm28,%zmm12
    vpbroadcastd 52(%rsp),%zmm29
    vmovdqa64 %zmm29,%zmm13
    vpbroadcastd 56(%rsp),%zmm30
    vmovdqa64 %zmm30,%zmm14
    vpbroadcastd 60(%rsp),%zmm31
    vmovdqa64 %zmm31,%zmm15
    mov $10,%eax
.Lcha16_round:
    vpaddd %zmm4,%zmm0,%zmm0
    vpaddd %zmm5,%zmm1,%zmm1
    vpaddd %zmm6,%zmm2,%zmm2
    vpaddd %zmm7,%zmm3,%zmm3
    vpxord %zmm0,%zmm12,%zmm12
    vpxord %zmm1,%zmm13,%zmm13
    vpxord %zmm2,%zmm14,%zmm14
    vpxord %zmm3,%zmm15,%zmm15
    vprold $16,%zmm12,%zmm12
    vprold $16,%zmm13,%zmm13
    vprold $16,%zmm14,%zmm14
    vprold $16,%zmm15,%zmm15
    vpaddd %zmm12,%zmm8,%zmm8
    vpaddd %zmm13,%zmm9,%zmm9
    vpaddd %zmm14,%zmm10,%zmm10
    vpaddd %zmm15,%zmm11,%zmm11
    vpxord %zmm8,%zmm4,%zmm4
    vpxord %zmm9,%zmm5,%zmm5
    vpxord %zmm10,%zmm6,%zmm6
    vpxord %zmm11,%zmm7,%zmm7
    vprold $12,%zmm4,%zmm4
    vprold $12,%zmm5,%zmm5
    vprold $12,%zmm6,%zmm6
    vprold $12,%zmm7,%zmm7
    vpaddd %zmm4,%zmm0,%zmm0
    vpaddd %zmm5,%zmm1,%zmm1
    vpaddd %zmm6,%zmm2,%zmm2
    vpaddd %zmm7,%zmm3,%zmm3
    vpxord %zmm0,%zmm12,%zmm12
    vpxord %zmm1,%zmm13,%zmm13
    vpxord %zmm2,%zmm14,%zmm14
    vpxord %zmm3,%zmm15,%zmm15
    vprold $8,%zmm12,%zmm12
    vprold $8,%zmm13,%zmm13
    vprold $8,%zmm14,%zmm14
    vprold $8,%zmm15,%zmm15
    vpaddd %zmm12,%zmm8,%zmm8
    vpaddd %zmm13,%zmm9,%zmm9
    vpaddd %zmm14,%zmm10,%zmm10
    vpaddd %zmm15,%zmm11,%zmm11
    vpxord %zmm8,%zmm4,%zmm4
    vpxord %zmm9,%zmm5,%zmm5
    vpxord %zmm10,%zmm6,%zmm6
    vpxord %zmm11,%zmm7,%zmm7
    vprold $7,%zmm4,%zmm4
    vprold $7,%zmm5,%zmm5
    vprold $7,%zmm6,%zmm6
    vprold $7,%zmm7,%zmm7
    vpaddd %zmm5,%zmm0,%zmm0
    vpaddd %zmm6,%zmm1,%zmm1
    vpaddd %zmm7,%zmm2,%zmm2
    vpaddd %zmm4,%zmm3,%zmm3
    vpxord %zmm0,%zmm15,%zmm15
    vpxord %zmm1,%zmm12,%zmm12
    vpxord %zmm2,%zmm13,%zmm13
    vpxord %zmm3,%zmm14,%zmm14
    vprold $16,%zmm15,%zmm15
    vprold $16,%zmm12,%zmm12
    vprold $16,%zmm13,%zmm13
    vprold $16,%zmm14,%zmm14
    vpaddd %zmm15,%zmm10,%zmm10
    vpaddd %zmm12,%zmm11,%zmm11
    vpaddd %zmm13,%zmm8,%zmm8
    vpaddd %zmm14,%zmm9,%zmm9
    vpxord %zmm10,%zmm5,%zmm5
    vpxord %zmm11,%zmm6,%zmm6
    vpxord %zmm8,%zmm7,%zmm7
    vpxord %zmm9,%zmm4,%zmm4
    vprold $12,%zmm5,%zmm5
    vprold $12,%zmm6,%zmm6
    vprold $12,%zmm7,%zmm7
    vprold $12,%zmm4,%zmm4
    vpaddd %zmm5,%zmm0,%zmm0
    vpaddd %zmm6,%zmm1,%zmm1
    vpaddd %zmm7,%zmm2,%zmm2
    vpaddd %zmm4,%zmm3,%zmm3
    vpxord %zmm0,%zmm15,%zmm15
    vpxord %zmm1,%zmm12,%zmm12
    vpxord %zmm2,%zmm13,%zmm13
    vpxord %zmm3,%zmm14,%zmm14
    vprold $8,%zmm15,%zmm15
    vprold $8,%zmm12,%zmm12
    vprold $8,%zmm13,%zmm13
    vprold $8,%zmm14,%zmm14
    vpaddd %zmm15,%zmm10,%zmm10
    vpaddd %zmm12,%zmm11,%zmm11
    vpaddd %zmm13,%zmm8,%zmm8
    vpaddd %zmm14,%zmm9,%zmm9
    vpxord %zmm10,%zmm5,%zmm5
    vpxord %zmm11,%zmm6,%zmm6
    vpxord %zmm8,%zmm7,%zmm7
    vpxord %zmm9,%zmm4,%zmm4
    vprold $7,%zmm5,%zmm5
    vprold $7,%zmm6,%zmm6
    vprold $7,%zmm7,%zmm7
    vprold $7,%zmm4,%zmm4
    dec %eax
    jne .Lcha16_round
    vpaddd %zmm16,%zmm0,%zmm0
    vpaddd %zmm17,%zmm1,%zmm1
    vpaddd %zmm18,%zmm2,%zmm2
    vpaddd %zmm19,%zmm3,%zmm3
    vpaddd %zmm20,%zmm4,%zmm4
    vpaddd %zmm21,%zmm5,%zmm5
    vpaddd %zmm22,%zmm6,%zmm6
    vpaddd %zmm23,%zmm7,%zmm7
    vpaddd %zmm24,%zmm8,%zmm8
    vpaddd %zmm25,%zmm9,%zmm9
    vpaddd %zmm26,%zmm10,%zmm10
    vpaddd %zmm27,%zmm11,%zmm11
    vpaddd %zmm28,%zmm12,%zmm12
    vpaddd %zmm29,%zmm13,%zmm13
    vpaddd %zmm30,%zmm14,%zmm14
    vpaddd %zmm31,%zmm15,%zmm15
    # Transpose four word groups independently within each 128-bit lane.
    vpunpckldq %zmm1,%zmm0,%zmm16
    vpunpckhdq %zmm1,%zmm0,%zmm17
    vpunpckldq %zmm3,%zmm2,%zmm18
    vpunpckhdq %zmm3,%zmm2,%zmm19
    vpunpcklqdq %zmm18,%zmm16,%zmm0
    vpunpckhqdq %zmm18,%zmm16,%zmm1
    vpunpcklqdq %zmm19,%zmm17,%zmm2
    vpunpckhqdq %zmm19,%zmm17,%zmm3
    vpunpckldq %zmm5,%zmm4,%zmm16
    vpunpckhdq %zmm5,%zmm4,%zmm17
    vpunpckldq %zmm7,%zmm6,%zmm18
    vpunpckhdq %zmm7,%zmm6,%zmm19
    vpunpcklqdq %zmm18,%zmm16,%zmm4
    vpunpckhqdq %zmm18,%zmm16,%zmm5
    vpunpcklqdq %zmm19,%zmm17,%zmm6
    vpunpckhqdq %zmm19,%zmm17,%zmm7
    vpunpckldq %zmm9,%zmm8,%zmm16
    vpunpckhdq %zmm9,%zmm8,%zmm17
    vpunpckldq %zmm11,%zmm10,%zmm18
    vpunpckhdq %zmm11,%zmm10,%zmm19
    vpunpcklqdq %zmm18,%zmm16,%zmm8
    vpunpckhqdq %zmm18,%zmm16,%zmm9
    vpunpcklqdq %zmm19,%zmm17,%zmm10
    vpunpckhqdq %zmm19,%zmm17,%zmm11
    vpunpckldq %zmm13,%zmm12,%zmm16
    vpunpckhdq %zmm13,%zmm12,%zmm17
    vpunpckldq %zmm15,%zmm14,%zmm18
    vpunpckhdq %zmm15,%zmm14,%zmm19
    vpunpcklqdq %zmm18,%zmm16,%zmm12
    vpunpckhqdq %zmm18,%zmm16,%zmm13
    vpunpcklqdq %zmm19,%zmm17,%zmm14
    vpunpckhqdq %zmm19,%zmm17,%zmm15
    # Combine four 16-byte quarters for each complete block; every
    # source load precedes its matching in-place destination store.
    vshufi32x4 $136,%zmm4,%zmm0,%zmm16
    vshufi32x4 $136,%zmm12,%zmm8,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 0(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,0(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 512(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,512(%rdx)
    vshufi32x4 $221,%zmm4,%zmm0,%zmm16
    vshufi32x4 $221,%zmm12,%zmm8,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 256(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,256(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 768(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,768(%rdx)
    vshufi32x4 $136,%zmm5,%zmm1,%zmm16
    vshufi32x4 $136,%zmm13,%zmm9,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 64(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,64(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 576(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,576(%rdx)
    vshufi32x4 $221,%zmm5,%zmm1,%zmm16
    vshufi32x4 $221,%zmm13,%zmm9,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 320(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,320(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 832(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,832(%rdx)
    vshufi32x4 $136,%zmm6,%zmm2,%zmm16
    vshufi32x4 $136,%zmm14,%zmm10,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 128(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,128(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 640(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,640(%rdx)
    vshufi32x4 $221,%zmm6,%zmm2,%zmm16
    vshufi32x4 $221,%zmm14,%zmm10,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 384(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,384(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 896(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,896(%rdx)
    vshufi32x4 $136,%zmm7,%zmm3,%zmm16
    vshufi32x4 $136,%zmm15,%zmm11,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 192(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,192(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 704(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,704(%rdx)
    vshufi32x4 $221,%zmm7,%zmm3,%zmm16
    vshufi32x4 $221,%zmm15,%zmm11,%zmm17
    vshufi32x4 $136,%zmm17,%zmm16,%zmm18
    vpxord 448(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,448(%rdx)
    vshufi32x4 $221,%zmm17,%zmm16,%zmm18
    vpxord 960(%rsi),%zmm18,%zmm18
    vmovdqu64 %zmm18,960(%rdx)
    addl $16,48(%rsp)
    add $1024,%rsi
    add $1024,%rdx
    sub $1024,%rcx
    cmp $1024,%rcx
    jae .Lcha16_bulk
    cmp $128,%rcx
    jb .Lcha16_wipe
    mov %rsp,%rdi
    call .Lcha_base
.Lcha16_wipe:
    vpxord %zmm0,%zmm0,%zmm0
    vmovdqa64 %zmm0,(%rsp)
    vpxord %zmm1,%zmm1,%zmm1
    vpxord %zmm2,%zmm2,%zmm2
    vpxord %zmm3,%zmm3,%zmm3
    vpxord %zmm4,%zmm4,%zmm4
    vpxord %zmm5,%zmm5,%zmm5
    vpxord %zmm6,%zmm6,%zmm6
    vpxord %zmm7,%zmm7,%zmm7
    vpxord %zmm8,%zmm8,%zmm8
    vpxord %zmm9,%zmm9,%zmm9
    vpxord %zmm10,%zmm10,%zmm10
    vpxord %zmm11,%zmm11,%zmm11
    vpxord %zmm12,%zmm12,%zmm12
    vpxord %zmm13,%zmm13,%zmm13
    vpxord %zmm14,%zmm14,%zmm14
    vpxord %zmm15,%zmm15,%zmm15
    vpxord %zmm16,%zmm16,%zmm16
    vpxord %zmm17,%zmm17,%zmm17
    vpxord %zmm18,%zmm18,%zmm18
    vpxord %zmm19,%zmm19,%zmm19
    vpxord %zmm20,%zmm20,%zmm20
    vpxord %zmm21,%zmm21,%zmm21
    vpxord %zmm22,%zmm22,%zmm22
    vpxord %zmm23,%zmm23,%zmm23
    vpxord %zmm24,%zmm24,%zmm24
    vpxord %zmm25,%zmm25,%zmm25
    vpxord %zmm26,%zmm26,%zmm26
    vpxord %zmm27,%zmm27,%zmm27
    vpxord %zmm28,%zmm28,%zmm28
    vpxord %zmm29,%zmm29,%zmm29
    vpxord %zmm30,%zmm30,%zmm30
    vpxord %zmm31,%zmm31,%zmm31
    vzeroupper
    mov %rbp,%rsp
    pop %rbp
    ret
    .balign 64
.Lcha16_inc:
    .long 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
.Lcha_base:
    cmpq $128, %rcx
    jb .Lcha_done
    vbroadcasti128 (%rdi), %ymm8
    vbroadcasti128 16(%rdi), %ymm9
    vbroadcasti128 32(%rdi), %ymm10
    vbroadcasti128 48(%rdi), %ymm11
    vpaddd .Lcha_inc1(%rip), %ymm11, %ymm11
    vbroadcasti128 .Lcha_rot16(%rip), %ymm13
    vbroadcasti128 .Lcha_rot8(%rip), %ymm14
.Lcha_bulk:
    cmpq $256, %rcx
    jb .Lcha_tail
    vmovdqa %ymm8, %ymm0
    vmovdqa %ymm9, %ymm1
    vmovdqa %ymm10, %ymm2
    vmovdqa %ymm11, %ymm3
    vmovdqa %ymm8, %ymm4
    vmovdqa %ymm9, %ymm5
    vmovdqa %ymm10, %ymm6
    vpaddd .Lcha_inc2(%rip), %ymm11, %ymm12
    vmovdqa %ymm12, %ymm7
    movl $10, %eax
    .p2align 4
.Lcha_round4:
    C_QR2
    C_DIAG %ymm1, %ymm2, %ymm3
    C_DIAG %ymm5, %ymm6, %ymm7
    C_QR2
    C_UNDIAG %ymm1, %ymm2, %ymm3
    C_UNDIAG %ymm5, %ymm6, %ymm7
    subl $1, %eax
    jne .Lcha_round4
    vpaddd %ymm8, %ymm0, %ymm0
    vpaddd %ymm9, %ymm1, %ymm1
    vpaddd %ymm10, %ymm2, %ymm2
    vpaddd %ymm11, %ymm3, %ymm3
    vpaddd %ymm8, %ymm4, %ymm4
    vpaddd %ymm9, %ymm5, %ymm5
    vpaddd %ymm10, %ymm6, %ymm6
    vpaddd %ymm12, %ymm7, %ymm7
    C_STORE 0, 1, 2, 3, 0
    C_STORE 4, 5, 6, 7, 128
    vpaddd .Lcha_inc4(%rip), %ymm11, %ymm11
    addq $256, %rsi
    addq $256, %rdx
    subq $256, %rcx
    jmp .Lcha_bulk
.Lcha_tail:
    cmpq $128, %rcx
    jb .Lcha_done
    vmovdqa %ymm8, %ymm0
    vmovdqa %ymm9, %ymm1
    vmovdqa %ymm10, %ymm2
    vmovdqa %ymm11, %ymm3
    movl $10, %eax
.Lcha_round2:
    C_QR %ymm0, %ymm1, %ymm2, %ymm3
    C_DIAG %ymm1, %ymm2, %ymm3
    C_QR %ymm0, %ymm1, %ymm2, %ymm3
    C_UNDIAG %ymm1, %ymm2, %ymm3
    subl $1, %eax
    jne .Lcha_round2
    vpaddd %ymm8, %ymm0, %ymm0
    vpaddd %ymm9, %ymm1, %ymm1
    vpaddd %ymm10, %ymm2, %ymm2
    vpaddd %ymm11, %ymm3, %ymm3
    C_STORE 0, 1, 2, 3, 0
.Lcha_done:
    vzeroupper
    ret
    .balign 16
.Lcha_rot16:
    .byte 2,3,0,1,6,7,4,5,10,11,8,9,14,15,12,13
.Lcha_rot8:
    .byte 3,0,1,2,7,4,5,6,11,8,9,10,15,12,13,14
.Lcha_inc1:
    .long 0,0,0,0,1,0,0,0
.Lcha_inc2:
    .long 2,0,0,0,2,0,0,0
.Lcha_inc4:
    .long 4,0,0,0,4,0,0,0
    .size k_chacha20,.-k_chacha20

# Shared AVX2 availability with OS-managed XMM/YMM state validation.
    .globl k_avx2cap
    .type k_avx2cap,@function
k_avx2cap:
    endbr64
    pushq %rbx
    xorl %eax, %eax
    cpuid
    cmpl $7, %eax
    jb .Lavx_no
    movl $1, %eax
    cpuid
    andl $0x1c000000, %ecx
    cmpl $0x1c000000, %ecx
    jne .Lavx_no
    xorl %ecx, %ecx
    xgetbv
    andl $6, %eax
    cmpl $6, %eax
    jne .Lavx_no
    movl $7, %eax
    xorl %ecx, %ecx
    cpuid
    testl $32, %ebx
    setne %al
    movzbl %al, %eax
    popq %rbx
    ret
.Lavx_no:
    xorl %eax, %eax
    popq %rbx
    ret
    .size k_avx2cap,.-k_avx2cap

# Base x86-64 leaves. No instructions depend on OS-managed vector state.
# Copy has the vector leaf's forward-safe overlap contract.
    .globl k_bcopy
    .type k_bcopy,@function
k_bcopy:
    movq %rdi, %rax
    testq %rdx, %rdx
    jle .Lbcopy_done
    movq %rdx, %rcx
    rep movsb
.Lbcopy_done:
    ret
    .size k_bcopy,.-k_bcopy

    .globl k_bset
    .type k_bset,@function
k_bset:
    movq %rdi, %r8
    testq %rdx, %rdx
    jle .Lbset_done
    movl %esi, %eax
    movq %rdx, %rcx
    rep stosb
.Lbset_done:
    movq %r8, %rax
    ret
    .size k_bset,.-k_bset

    .globl k_beq
    .type k_beq,@function
k_beq:
    xorl %eax, %eax
.Lbeq_next:
    movb (%rdi), %dl
    cmpb (%rsi), %dl
    jne .Lbeq_done
    incq %rdi
    incq %rsi
    testb %dl, %dl
    jnz .Lbeq_next
    incl %eax
.Lbeq_done:
    ret
    .size k_beq,.-k_beq

    .section .note.GNU-stack,"",@progbits

