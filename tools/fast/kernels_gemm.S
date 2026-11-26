# 32x64x64 cache panels, 4x8 register tiles, ascending-k accumulation.
# Return 1 after computing C=A*B, 0 without stores when guards reject.
# A/B may alias. C must be disjoint. All rejected cases retain scalar code.
.intel_syntax noprefix
.text
.macro GEMM name,fused
.globl \name
.type \name,@function
\name:
    endbr64
    push rbx
    push r12
    push r13
    push r14
    push r15
    push rdi
    push rsi
    push rdx
    push rcx
    sub rsp,80
    cmp rcx,8
    jl .L\name\()_no
    cmp rcx,4096
    jg .L\name\()_no
    test rcx,7
    jnz .L\name\()_no
    mov r12,rsi
    mov r13,rdx
    mov r14,rcx
    lea r15,[rcx*8]
    mov r8,rcx
    imul r8,r15
    mov r9,rdi
    add r9,r8
    jc .L\name\()_no
    mov r10,rdx
    add r10,r8
    jc .L\name\()_no
    cmp rdx,r9
    jae .L\name\()_a_disjoint
    cmp r10,rdi
    ja .L\name\()_no
.L\name\()_a_disjoint:
    mov r9,rsi
    add r9,r8
    jc .L\name\()_no
    cmp rdx,r9
    jae .L\name\()_b_disjoint
    cmp r10,rsi
    ja .L\name\()_no
.L\name\()_b_disjoint:
    xor eax,eax
    cpuid
    cmp eax,7
    jb .L\name\()_no
    mov eax,1
    cpuid
.if \fused
    and ecx,0x1c001000
    cmp ecx,0x1c001000
.else
    and ecx,0x1c000000
    cmp ecx,0x1c000000
.endif
    jne .L\name\()_no
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .L\name\()_no
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .L\name\()_no
    mov rbx,[rsp+104]
.if !\fused
    # |A|,|B| <= 2^20-1 and n<=4096 prove every product and every
    # signed prefix sum safe: 4096*(2^20-1)^2 < 2^52 < INT64_MAX.
    vpbroadcastq ymm0,[rip+.L\name\()_positive]
    vpbroadcastq ymm1,[rip+.L\name\()_negative]
    xor eax,eax
.L\name\()_prove:
    vmovdqu ymm2,[rbx+rax]
    vpcmpgtq ymm3,ymm2,ymm0
    vpcmpgtq ymm4,ymm1,ymm2
    vpor ymm3,ymm3,ymm4
    vptest ymm3,ymm3
    jnz .L\name\()_avx_no
    vmovdqu ymm2,[r12+rax]
    vpcmpgtq ymm3,ymm2,ymm0
    vpcmpgtq ymm4,ymm1,ymm2
    vpor ymm3,ymm3,ymm4
    vptest ymm3,ymm3
    jnz .L\name\()_avx_no
    add rax,32
    cmp rax,r8
    jb .L\name\()_prove
.endif
    mov qword ptr [rsp],0
.L\name\()_ii:
    mov rax,[rsp]
    add rax,32
    cmp rax,r14
    cmovg rax,r14
    mov [rsp+40],rax
    mov qword ptr [rsp+8],0
.L\name\()_jj:
    mov rax,[rsp+8]
    add rax,64
    cmp rax,r14
    cmovg rax,r14
    mov [rsp+48],rax
    mov qword ptr [rsp+16],0
.L\name\()_kk:
    mov rax,[rsp+16]
    add rax,64
    cmp rax,r14
    cmovg rax,r14
    mov [rsp+56],rax
    mov rax,[rsp]
    mov [rsp+24],rax
.L\name\()_i:
    mov rax,[rsp+8]
    mov [rsp+32],rax
.L\name\()_j:
    mov rax,[rsp+24]
    imul rax,r14
    mov rcx,rax
    add rax,[rsp+16]
    lea rdi,[rbx+rax*8]
    mov rax,[rsp+16]
    imul rax,r14
    add rax,[rsp+32]
    lea rsi,[r12+rax*8]
    add rcx,[rsp+32]
    lea rdx,[r13+rcx*8]
    lea r8,[r15+r15*2]
    cmp qword ptr [rsp+16],0
    jne .L\name\()_reload
    vpxor ymm0,ymm0,ymm0
    vpxor ymm1,ymm1,ymm1
    vpxor ymm2,ymm2,ymm2
    vpxor ymm3,ymm3,ymm3
    vpxor ymm4,ymm4,ymm4
    vpxor ymm5,ymm5,ymm5
    vpxor ymm6,ymm6,ymm6
    vpxor ymm7,ymm7,ymm7
    jmp .L\name\()_accumulate
.L\name\()_reload:
    vmovdqu ymm0,[rdx]
    vmovdqu ymm1,[rdx+32]
    vmovdqu ymm2,[rdx+r15]
    vmovdqu ymm3,[rdx+r15+32]
    vmovdqu ymm4,[rdx+r15*2]
    vmovdqu ymm5,[rdx+r15*2+32]
    vmovdqu ymm6,[rdx+r8]
    vmovdqu ymm7,[rdx+r8+32]
.L\name\()_accumulate:
    mov r9,[rsp+56]
    sub r9,[rsp+16]
.L\name\()_k:
    vmovdqu ymm8,[rsi]
    vmovdqu ymm9,[rsi+32]
.if \fused
    vbroadcastsd ymm10,[rdi]
    vfmadd231pd ymm0,ymm10,ymm8
    vfmadd231pd ymm1,ymm10,ymm9
    vbroadcastsd ymm10,[rdi+r15]
    vfmadd231pd ymm2,ymm10,ymm8
    vfmadd231pd ymm3,ymm10,ymm9
    vbroadcastsd ymm10,[rdi+r15*2]
    vfmadd231pd ymm4,ymm10,ymm8
    vfmadd231pd ymm5,ymm10,ymm9
    vbroadcastsd ymm10,[rdi+r8]
    vfmadd231pd ymm6,ymm10,ymm8
    vfmadd231pd ymm7,ymm10,ymm9
.else
    vpbroadcastq ymm10,[rdi]
    vpmuldq ymm11,ymm10,ymm8
    vpaddq ymm0,ymm0,ymm11
    vpmuldq ymm11,ymm10,ymm9
    vpaddq ymm1,ymm1,ymm11
    vpbroadcastq ymm10,[rdi+r15]
    vpmuldq ymm11,ymm10,ymm8
    vpaddq ymm2,ymm2,ymm11
    vpmuldq ymm11,ymm10,ymm9
    vpaddq ymm3,ymm3,ymm11
    vpbroadcastq ymm10,[rdi+r15*2]
    vpmuldq ymm11,ymm10,ymm8
    vpaddq ymm4,ymm4,ymm11
    vpmuldq ymm11,ymm10,ymm9
    vpaddq ymm5,ymm5,ymm11
    vpbroadcastq ymm10,[rdi+r8]
    vpmuldq ymm11,ymm10,ymm8
    vpaddq ymm6,ymm6,ymm11
    vpmuldq ymm11,ymm10,ymm9
    vpaddq ymm7,ymm7,ymm11
.endif
    add rdi,8
    add rsi,r15
    dec r9
    jne .L\name\()_k
    vmovdqu [rdx],ymm0
    vmovdqu [rdx+32],ymm1
    vmovdqu [rdx+r15],ymm2
    vmovdqu [rdx+r15+32],ymm3
    vmovdqu [rdx+r15*2],ymm4
    vmovdqu [rdx+r15*2+32],ymm5
    vmovdqu [rdx+r8],ymm6
    vmovdqu [rdx+r8+32],ymm7
    add qword ptr [rsp+32],8
    mov rax,[rsp+32]
    cmp rax,[rsp+48]
    jl .L\name\()_j
    add qword ptr [rsp+24],4
    mov rax,[rsp+24]
    cmp rax,[rsp+40]
    jl .L\name\()_i
    mov rax,[rsp+56]
    mov [rsp+16],rax
    cmp rax,r14
    jl .L\name\()_kk
    mov rax,[rsp+48]
    mov [rsp+8],rax
    cmp rax,r14
    jl .L\name\()_jj
    mov rax,[rsp+40]
    mov [rsp],rax
    cmp rax,r14
    jl .L\name\()_ii
    vzeroupper
    mov eax,1
    jmp .L\name\()_return
.if !\fused
.L\name\()_avx_no:
    vzeroupper
.endif
.L\name\()_no:
    xor eax,eax
.L\name\()_return:
    add rsp,80
    pop rcx
    pop rdx
    pop rsi
    pop rdi
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    ret
.balign 8
.if !\fused
.L\name\()_positive: .quad 1048575
.L\name\()_negative: .quad -1048575
.endif
.size \name,.-\name
.endm
GEMM k_gemm_i64,0
GEMM k_gemm_f64,1
.section .note.GNU-stack,"",@progbits
