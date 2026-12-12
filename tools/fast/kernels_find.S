/* First-and-last-byte filter for a bounded substring search.
 * SysV: haystack/length, needle/length; offset or -1.
 * Both vector loads are wholly inside the haystack. The filter only proposes
 * candidates, and exact verification visits those in increasing order.
 */
.intel_syntax noprefix
.text
.macro text_find name, vector
.globl \name
.type \name,@function
\name:
    xor eax, eax
    test rcx, rcx
    jz .Lout\@
    cmp rsi, rcx
    jb .Lmiss\@
    sub rsi, rcx
    inc rsi                         /* number of candidate starts */
    lea r9, [rcx-1]
    mov r8, rdi
    push rbx
.if \vector
    cmp rsi, 32
    jb .Lscalar\@
    push rcx
    push rdx
    xor eax, eax
    cpuid
    cmp eax, 7
    jb .Lnoavx\@
    mov eax, 1
    cpuid
    and ecx, 0x18000000             /* OSXSAVE and AVX */
    cmp ecx, 0x18000000
    jne .Lnoavx\@
    xor ecx, ecx
    xgetbv
    and eax, 6
    cmp eax, 6
    jne .Lnoavx\@
    mov eax, 7
    xor ecx, ecx
    cpuid
    test ebx, 32
    jz .Lnoavx\@
    pop rdx
    pop rcx
    movzx eax, byte ptr [rdx]
    vmovd xmm0, eax
    vpbroadcastb ymm0, xmm0
    movzx eax, byte ptr [rdx+r9]
    vmovd xmm1, eax
    vpbroadcastb ymm1, xmm1
.Lstrip\@:
    vpcmpeqb ymm2, ymm0, ymmword ptr [rdi]
    vpcmpeqb ymm3, ymm1, ymmword ptr [rdi+r9]
    vpand ymm2, ymm2, ymm3
    vpmovmskb r10d, ymm2
.Lmask\@:
    test r10d, r10d
    jz .Lstrip_done\@
    bsf r11d, r10d
    lea eax, [r10d-1]
    and r10d, eax
    add r11, rdi
    mov eax, 1
.Lcheck\@:
    cmp rax, r9
    jae .Lmatch\@
    mov bl, byte ptr [rdx+rax]
    cmp byte ptr [r11+rax], bl
    jne .Lmask\@
    inc rax
    jmp .Lcheck\@
.Lmatch\@:
    vzeroupper
    mov rax, r11
    jmp .Llocated\@
.Lstrip_done\@:
    add rdi, 32
    sub rsi, 32
    cmp rsi, 32
    jae .Lstrip\@
    vzeroupper
    jmp .Lscalar\@
.Lnoavx\@:
    pop rdx
    pop rcx
.endif
.Lscalar\@:
    test rsi, rsi
    jz .Ldone\@
    mov al, byte ptr [rdx]
    cmp byte ptr [rdi], al
    jne .Lnext\@
    mov al, byte ptr [rdx+r9]
    cmp byte ptr [rdi+r9], al
    jne .Lnext\@
    mov eax, 1
.Lscalar_check\@:
    cmp rax, r9
    jae .Lscalar_match\@
    mov bl, byte ptr [rdx+rax]
    cmp byte ptr [rdi+rax], bl
    jne .Lnext\@
    inc rax
    jmp .Lscalar_check\@
.Lnext\@:
    inc rdi
    dec rsi
    jmp .Lscalar\@
.Lscalar_match\@:
    mov rax, rdi
.Llocated\@:
    sub rax, r8
    pop rbx
    ret
.Ldone\@:
    pop rbx
.Lmiss\@:
    mov rax, -1
.Lout\@:
    ret
.size \name, .-\name
.endm

text_find k_text_find, 1
text_find k_text_find_scalar, 0

/* Internal AVX2 leaf: the generated memory dispatch enters here only
 * after the CPU and OS support check. The same page-safe body is kept in
 * kernels_c3.S:k_find and the generators verify equality. */
.att_syntax prefix
.text
.globl k_byte_find
.type k_byte_find,@function
k_byte_find:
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
.size k_byte_find,.-k_byte_find
/* Base x86-64 leaf shared by --no-simd and feature fallback. */
.globl k_byte_find_scalar
.type k_byte_find_scalar,@function
k_byte_find_scalar:
    xorl %eax, %eax
    testq %rsi, %rsi
    jle .Lbmiss
.Lbnext:
    cmpb %dl, (%rdi,%rax)
    je .Lbreturn
    incq %rax
    cmpq %rsi, %rax
    jb .Lbnext
.Lbmiss:
    movq $-1, %rax
.Lbreturn:
    ret
.size k_byte_find_scalar,.-k_byte_find_scalar
.section .note.GNU-stack,"",@progbits
