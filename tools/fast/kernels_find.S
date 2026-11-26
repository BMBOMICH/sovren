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

/* 64-byte tier for compiler source scanning. The caller checks AVX2/OS
 * state once per compiler process. RSI is the number of readable bytes. */
.text
.globl k_byte_find
.type k_byte_find,@function
k_byte_find:
    xor r8d, r8d
    test rsi, rsi
    jle .Lbyte_miss
    cmp rsi, 32
    jb .Lbyte_tail
    vmovd xmm0, edx
    vpbroadcastb ymm0, xmm0
.Lbyte64:
    cmp rsi, 64
    jb .Lbyte32
    vpcmpeqb ymm1, ymm0, ymmword ptr [rdi+r8]
    vpcmpeqb ymm2, ymm0, ymmword ptr [rdi+r8+32]
    vpmovmskb eax, ymm1
    vpmovmskb r9d, ymm2
    shl r9, 32
    or rax, r9
    jnz .Lbyte_vector_hit
    add r8, 64
    sub rsi, 64
    jmp .Lbyte64
.Lbyte32:
    cmp rsi, 32
    jb .Lbyte_vector_tail
    vpcmpeqb ymm1, ymm0, ymmword ptr [rdi+r8]
    vpmovmskb eax, ymm1
    test eax, eax
    jnz .Lbyte_vector_hit
    add r8, 32
    sub rsi, 32
.Lbyte_vector_tail:
    vzeroupper
.Lbyte_tail:
    test rsi, rsi
    jz .Lbyte_miss
    cmp byte ptr [rdi+r8], dl
    je .Lbyte_hit
    inc r8
    dec rsi
    jmp .Lbyte_tail
.Lbyte_vector_hit:
    bsf rax, rax
    add rax, r8
    vzeroupper
    ret
.Lbyte_hit:
    mov rax, r8
    ret
.Lbyte_miss:
    mov rax, -1
    ret
.size k_byte_find, .-k_byte_find
.section .note.GNU-stack,"",@progbits
