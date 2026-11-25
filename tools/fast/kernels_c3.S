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

# C3a-2: ChaCha20, two 64-byte blocks per iteration in 256-bit lanes.
# rdi = 16-word initial state (counter already in word 12), rsi = in,
# rdx = out, rcx = byte count (multiple of 128; the caller keeps the tail).
# Every rotation is shift/shift/or, so the blob needs no data constants and
# stays position independent.
    .macro C_ROTL reg, l, r
    vpslld $\l, \reg, %ymm4
    vpsrld $\r, \reg, %ymm5
    vpor %ymm5, %ymm4, \reg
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
    .macro C_DIAG
    vpshufd $0x39, %ymm1, %ymm1
    vpshufd $0x4e, %ymm2, %ymm2
    vpshufd $0x93, %ymm3, %ymm3
    .endm
    .macro C_UNDIAG
    vpshufd $0x93, %ymm1, %ymm1
    vpshufd $0x4e, %ymm2, %ymm2
    vpshufd $0x39, %ymm3, %ymm3
    .endm
    .globl k_chacha20
    .type k_chacha20,@function
k_chacha20:
    cmpq $128, %rcx
    jb 2f
    vmovdqu (%rdi), %xmm8
    vmovdqu 16(%rdi), %xmm9
    vmovdqu 32(%rdi), %xmm10
    vmovdqu 48(%rdi), %xmm11
    vinserti128 $1, %xmm8, %ymm8, %ymm8
    vinserti128 $1, %xmm9, %ymm9, %ymm9
    vinserti128 $1, %xmm10, %ymm10, %ymm10
    vinserti128 $1, %xmm11, %ymm11, %ymm11
    movl $1, %eax
    vpxor %xmm4, %xmm4, %xmm4
    vmovd %eax, %xmm5
    vinserti128 $1, %xmm5, %ymm4, %ymm4
    vpaddd %ymm4, %ymm11, %ymm11
    movl $2, %eax
    vmovd %eax, %xmm6
    vinserti128 $1, %xmm6, %ymm6, %ymm6
    vmovdqa %ymm6, %ymm7
1:
    vmovdqa %ymm8, %ymm0
    vmovdqa %ymm9, %ymm1
    vmovdqa %ymm10, %ymm2
    vmovdqa %ymm11, %ymm3
    movl $10, %eax
    .p2align 4
9:
    C_QR %ymm0, %ymm1, %ymm2, %ymm3
    C_DIAG
    C_QR %ymm0, %ymm1, %ymm2, %ymm3
    C_UNDIAG
    subl $1, %eax
    jne 9b
    vpaddd %ymm8, %ymm0, %ymm0
    vpaddd %ymm9, %ymm1, %ymm1
    vpaddd %ymm10, %ymm2, %ymm2
    vpaddd %ymm11, %ymm3, %ymm3
    vpxor (%rsi), %xmm0, %xmm4
    vmovdqu %xmm4, (%rdx)
    vpxor 16(%rsi), %xmm1, %xmm4
    vmovdqu %xmm4, 16(%rdx)
    vpxor 32(%rsi), %xmm2, %xmm4
    vmovdqu %xmm4, 32(%rdx)
    vpxor 48(%rsi), %xmm3, %xmm4
    vmovdqu %xmm4, 48(%rdx)
    vextracti128 $1, %ymm0, %xmm4
    vpxor 64(%rsi), %xmm4, %xmm4
    vmovdqu %xmm4, 64(%rdx)
    vextracti128 $1, %ymm1, %xmm4
    vpxor 80(%rsi), %xmm4, %xmm4
    vmovdqu %xmm4, 80(%rdx)
    vextracti128 $1, %ymm2, %xmm4
    vpxor 96(%rsi), %xmm4, %xmm4
    vmovdqu %xmm4, 96(%rdx)
    vextracti128 $1, %ymm3, %xmm4
    vpxor 112(%rsi), %xmm4, %xmm4
    vmovdqu %xmm4, 112(%rdx)
    vpaddd %ymm7, %ymm11, %ymm11
    addq $128, %rsi
    addq $128, %rdx
    subq $128, %rcx
    ja 1b
2:
    vzeroupper
    ret
    .size k_chacha20,.-k_chacha20

    .section .note.GNU-stack,"",@progbits

