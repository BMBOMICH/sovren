# C3b-2b-1: instruction source for inline runtime loop prefixes.
.intel_syntax noprefix
.section .text.lir_x_vec_save,"ax",@progbits
push rax
push rbx
push rcx
push rdx
push rsi
push rdi
push r8
push r9
push r10
push r11

.section .text.lir_x_vec_setup,"ax",@progbits
pop rdx
pop rsi
pop rdi
pop rax
pop r11
pop r10

.section .text.lir_x_vec_restore,"ax",@progbits
movq xmm0,r10
movq xmm1,rax
pop r11
pop r10
pop r9
pop r8
pop rdi
pop rsi
pop rdx
pop rcx
pop rbx
pop rax

.section .text.lir_x_vec_code1,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code1_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code1_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code1_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code1_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code1_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code1_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code1_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code1_available
.Llir_x_vec_code1_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code1_done
.Llir_x_vec_code1_available:

    vpxor ymm0,ymm0,ymm0
    vpxor ymm1,ymm1,ymm1
    vpxor ymm14,ymm14,ymm14
    vpxor ymm15,ymm15,ymm15
    lea r8,[r11-15]
.Llir_x_vec_code1_again:
    vpaddq ymm0,ymm0,[rdi+r10*8]
    vpaddq ymm1,ymm1,[rdi+r10*8+32]
    vpaddq ymm14,ymm14,[rdi+r10*8+64]
    vpaddq ymm15,ymm15,[rdi+r10*8+96]
    add r10,16
    cmp r10,r8
    jl .Llir_x_vec_code1_again
    vpaddq ymm0,ymm0,ymm1
    vpaddq ymm14,ymm14,ymm15
    vpaddq ymm0,ymm0,ymm14
    vextracti128 xmm1,ymm0,1
    vpaddq xmm0,xmm0,xmm1
    vpsrldq xmm1,xmm0,8
    vpaddq xmm0,xmm0,xmm1
    vmovq rcx,xmm0
    add rax,rcx

.Llir_x_vec_code1_done_avx:
    vzeroupper
.Llir_x_vec_code1_done:


.section .text.lir_x_vec_code2,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code2_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code2_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code2_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code2_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code2_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code2_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code2_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code2_available
.Llir_x_vec_code2_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code2_done
.Llir_x_vec_code2_available:

    # Nonnegative 31-bit elements admit exact vector accumulation. With at
    # most 2^30 remaining elements and 0 <= initial <= 2^61-1 every scalar
    # prefix is below 2^62. Test every 16-element block before committing it;
    # a wide/negative element restores that block and resumes checked scalar
    # addition at its first element. No integer prefix overflow is hidden.
    test rax,rax
    js .Llir_x_vec_code2_scalar
    mov rcx,0x1fffffffffffffff
    cmp rax,rcx
    ja .Llir_x_vec_code2_scalar
    mov rcx,r11
    sub rcx,r10
    cmp rcx,0x40000000
    ja .Llir_x_vec_code2_scalar
    vpxor ymm14,ymm14,ymm14
    lea r8,[r11-15]
.Llir_x_vec_code2_small:
    vmovdqu ymm0,[rdi+r10*8]
    vmovdqu ymm1,[rdi+r10*8+32]
    vpor ymm15,ymm0,ymm1
    vpaddq ymm0,ymm0,ymm1
    vpaddq ymm14,ymm14,ymm0
    vmovdqu ymm0,[rdi+r10*8+64]
    vmovdqu ymm1,[rdi+r10*8+96]
    vpor ymm15,ymm15,ymm0
    vpor ymm15,ymm15,ymm1
    vpaddq ymm0,ymm0,ymm1
    vpaddq ymm14,ymm14,ymm0
    vpsrlq ymm15,ymm15,31
    vptest ymm15,ymm15
    jnz .Llir_x_vec_code2_wide
    add r10,16
    cmp r10,r8
    jl .Llir_x_vec_code2_small
    jmp .Llir_x_vec_code2_fold
.Llir_x_vec_code2_wide:
    vpsubq ymm14,ymm14,[rdi+r10*8]
    vpsubq ymm14,ymm14,[rdi+r10*8+32]
    vpsubq ymm14,ymm14,[rdi+r10*8+64]
    vpsubq ymm14,ymm14,[rdi+r10*8+96]
.Llir_x_vec_code2_fold:
    vextracti128 xmm1,ymm14,1
    vpaddq xmm0,xmm14,xmm1
    vpsrldq xmm1,xmm0,8
    vpaddq xmm0,xmm0,xmm1
    vmovq rcx,xmm0
    add rax,rcx
.Llir_x_vec_code2_scalar:
    lea r8,[r11-3]
    cmp r10,r8
    jge .Llir_x_vec_code2_done_avx
.Llir_x_vec_code2_again:
    vmovdqu ymm0,[rdi+r10*8]
    vmovq rcx,xmm0
    add rax,rcx
    jo .Llir_x_vec_code2_overflow
    vpsrldq xmm1,xmm0,8
    vmovq rcx,xmm1
    add rax,rcx
    jo .Llir_x_vec_code2_overflow
    vextracti128 xmm0,ymm0,1
    vmovq rcx,xmm0
    add rax,rcx
    jo .Llir_x_vec_code2_overflow
    vpsrldq xmm1,xmm0,8
    vmovq rcx,xmm1
    add rax,rcx
    jo .Llir_x_vec_code2_overflow
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code2_again
    jmp .Llir_x_vec_code2_done_avx
.Llir_x_vec_code2_overflow:
    ud2

.Llir_x_vec_code2_done_avx:
    vzeroupper
.Llir_x_vec_code2_done:


.section .text.lir_x_vec_code3,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code3_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code3_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code3_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code3_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code3_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code3_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code3_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code3_available
.Llir_x_vec_code3_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code3_done
.Llir_x_vec_code3_available:

    vmovq xmm14,rax
    lea r8,[r11-3]
.Llir_x_vec_code3_again:
    vmovupd ymm0,[rdi+r10*8]

    vaddsd xmm14,xmm14,xmm0
    vpermilpd xmm1,xmm0,1
    vaddsd xmm14,xmm14,xmm1
    vextractf128 xmm0,ymm0,1
    vaddsd xmm14,xmm14,xmm0
    vpermilpd xmm1,xmm0,1
    vaddsd xmm14,xmm14,xmm1
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code3_again
    vmovq rax,xmm14

.Llir_x_vec_code3_done_avx:
    vzeroupper
.Llir_x_vec_code3_done:


.section .text.lir_x_vec_code4,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code4_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code4_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code4_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code4_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code4_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code4_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code4_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code4_available
.Llir_x_vec_code4_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code4_done
.Llir_x_vec_code4_available:

    vmovq xmm14,rax
    lea r8,[r11-3]
.Llir_x_vec_code4_again:
    vmovupd ymm0,[rdi+r10*8]
    vmulpd ymm0,ymm0,[rsi+r10*8]

    vaddsd xmm14,xmm14,xmm0
    vpermilpd xmm1,xmm0,1
    vaddsd xmm14,xmm14,xmm1
    vextractf128 xmm0,ymm0,1
    vaddsd xmm14,xmm14,xmm0
    vpermilpd xmm1,xmm0,1
    vaddsd xmm14,xmm14,xmm1
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code4_again
    vmovq rax,xmm14

.Llir_x_vec_code4_done_avx:
    vzeroupper
.Llir_x_vec_code4_done:


.section .text.lir_x_vec_code5,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code5_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code5_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code5_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code5_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code5_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code5_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code5_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code5_available
.Llir_x_vec_code5_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code5_done
.Llir_x_vec_code5_available:

    cmp rdx,rdi
    je .Llir_x_vec_code5_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code5_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code5_done_avx
.Llir_x_vec_code5_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code5_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code5_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code5_done_avx
.Llir_x_vec_code5_alias_rsi:

    lea r8,[r11-7]
.Llir_x_vec_code5_again:
    vmovdqu ymm0,[rdi+r10*4]
    vpaddd ymm0,ymm0,[rsi+r10*4]
    vmovdqu [rdx+r10*4],ymm0
    add r10,8
    cmp r10,r8
    jl .Llir_x_vec_code5_again

.Llir_x_vec_code5_done_avx:
    vzeroupper
.Llir_x_vec_code5_done:


.section .text.lir_x_vec_code6,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code6_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code6_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code6_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code6_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code6_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code6_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code6_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code6_available
.Llir_x_vec_code6_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code6_done
.Llir_x_vec_code6_available:

    cmp rdx,rdi
    je .Llir_x_vec_code6_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code6_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code6_done_avx
.Llir_x_vec_code6_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code6_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code6_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code6_done_avx
.Llir_x_vec_code6_alias_rsi:

    lea r8,[r11-7]
.Llir_x_vec_code6_again:
    vmovdqu ymm0,[rdi+r10*4]
    vpmulld ymm0,ymm0,[rsi+r10*4]
    vmovdqu [rdx+r10*4],ymm0
    add r10,8
    cmp r10,r8
    jl .Llir_x_vec_code6_again

.Llir_x_vec_code6_done_avx:
    vzeroupper
.Llir_x_vec_code6_done:


.section .text.lir_x_vec_code7,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code7_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code7_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code7_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code7_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code7_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code7_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code7_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code7_available
.Llir_x_vec_code7_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code7_done
.Llir_x_vec_code7_available:

    cmp rdx,rdi
    je .Llir_x_vec_code7_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code7_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code7_done_avx
.Llir_x_vec_code7_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code7_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code7_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code7_done_avx
.Llir_x_vec_code7_alias_rsi:

    lea r8,[r11-3]
.Llir_x_vec_code7_again:
    vmovdqu ymm0,[rdi+r10*8]
    vaddpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code7_again

.Llir_x_vec_code7_done_avx:
    vzeroupper
.Llir_x_vec_code7_done:


.section .text.lir_x_vec_code8,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code8_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code8_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code8_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code8_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code8_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code8_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code8_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code8_available
.Llir_x_vec_code8_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code8_done
.Llir_x_vec_code8_available:

    cmp rdx,rdi
    je .Llir_x_vec_code8_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code8_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code8_done_avx
.Llir_x_vec_code8_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code8_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code8_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code8_done_avx
.Llir_x_vec_code8_alias_rsi:

    lea r8,[r11-3]
.Llir_x_vec_code8_again:
    vmovdqu ymm0,[rdi+r10*8]
    vsubpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code8_again

.Llir_x_vec_code8_done_avx:
    vzeroupper
.Llir_x_vec_code8_done:


.section .text.lir_x_vec_code9,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code9_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code9_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code9_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code9_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code9_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code9_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code9_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code9_available
.Llir_x_vec_code9_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code9_done
.Llir_x_vec_code9_available:

    cmp rdx,rdi
    je .Llir_x_vec_code9_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code9_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code9_done_avx
.Llir_x_vec_code9_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code9_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code9_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code9_done_avx
.Llir_x_vec_code9_alias_rsi:

    lea r8,[r11-3]
.Llir_x_vec_code9_again:
    vmovdqu ymm0,[rdi+r10*8]
    vmulpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code9_again

.Llir_x_vec_code9_done_avx:
    vzeroupper
.Llir_x_vec_code9_done:


.section .text.lir_x_vec_code10,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code10_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code10_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code10_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code10_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code10_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code10_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code10_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code10_available
.Llir_x_vec_code10_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code10_done
.Llir_x_vec_code10_available:

    cmp rdx,rdi
    je .Llir_x_vec_code10_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code10_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code10_done_avx
.Llir_x_vec_code10_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_vec_code10_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_vec_code10_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code10_done_avx
.Llir_x_vec_code10_alias_rsi:

    lea r8,[r11-3]
.Llir_x_vec_code10_again:
    vmovdqu ymm0,[rdi+r10*8]
    vdivpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code10_again

.Llir_x_vec_code10_done_avx:
    vzeroupper
.Llir_x_vec_code10_done:


.section .text.lir_x_vec_code11,"ax",@progbits

    test r10,r10
    js .Llir_x_vec_code11_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_vec_code11_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Llir_x_vec_code11_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_vec_code11_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_vec_code11_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_vec_code11_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_vec_code11_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code11_available
.Llir_x_vec_code11_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_vec_code11_done
.Llir_x_vec_code11_available:

    cmp rdx,rdi
    je .Llir_x_vec_code11_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_vec_code11_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_vec_code11_done_avx
.Llir_x_vec_code11_alias_rdi:

    lea r8,[r11-3]
.Llir_x_vec_code11_again:
    vmovdqu ymm0,[rdi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_vec_code11_again

.Llir_x_vec_code11_done_avx:
    vzeroupper
.Llir_x_vec_code11_done:


.section .text.lir_x_slp_code5,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code5_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code5_done
    mov r8,r11
    sub r8,r10
    cmp r8,8
    jl .Llir_x_slp_code5_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code5_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code5_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code5_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code5_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code5_available
.Llir_x_slp_code5_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code5_done
.Llir_x_slp_code5_available:

    cmp rdx,rdi
    je .Llir_x_slp_code5_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code5_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code5_done_avx
.Llir_x_slp_code5_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code5_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code5_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code5_done_avx
.Llir_x_slp_code5_alias_rsi:

    lea r8,[r11-7]
.Llir_x_slp_code5_again:
    vmovdqu ymm0,[rdi+r10*4]
    vpaddd ymm0,ymm0,[rsi+r10*4]
    vmovdqu [rdx+r10*4],ymm0
    add r10,8
    cmp r10,r8
    jl .Llir_x_slp_code5_again

.Llir_x_slp_code5_done_avx:
    vzeroupper
.Llir_x_slp_code5_done:


.section .text.lir_x_slp_code6,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code6_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code6_done
    mov r8,r11
    sub r8,r10
    cmp r8,8
    jl .Llir_x_slp_code6_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code6_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code6_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code6_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code6_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code6_available
.Llir_x_slp_code6_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code6_done
.Llir_x_slp_code6_available:

    cmp rdx,rdi
    je .Llir_x_slp_code6_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code6_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code6_done_avx
.Llir_x_slp_code6_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code6_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,2
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code6_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code6_done_avx
.Llir_x_slp_code6_alias_rsi:

    lea r8,[r11-7]
.Llir_x_slp_code6_again:
    vmovdqu ymm0,[rdi+r10*4]
    vpmulld ymm0,ymm0,[rsi+r10*4]
    vmovdqu [rdx+r10*4],ymm0
    add r10,8
    cmp r10,r8
    jl .Llir_x_slp_code6_again

.Llir_x_slp_code6_done_avx:
    vzeroupper
.Llir_x_slp_code6_done:


.section .text.lir_x_slp_code7,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code7_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code7_done
    mov r8,r11
    sub r8,r10
    cmp r8,4
    jl .Llir_x_slp_code7_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code7_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code7_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code7_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code7_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code7_available
.Llir_x_slp_code7_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code7_done
.Llir_x_slp_code7_available:

    cmp rdx,rdi
    je .Llir_x_slp_code7_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code7_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code7_done_avx
.Llir_x_slp_code7_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code7_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code7_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code7_done_avx
.Llir_x_slp_code7_alias_rsi:

    lea r8,[r11-3]
.Llir_x_slp_code7_again:
    vmovdqu ymm0,[rdi+r10*8]
    vaddpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_slp_code7_again

.Llir_x_slp_code7_done_avx:
    vzeroupper
.Llir_x_slp_code7_done:


.section .text.lir_x_slp_code8,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code8_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code8_done
    mov r8,r11
    sub r8,r10
    cmp r8,4
    jl .Llir_x_slp_code8_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code8_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code8_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code8_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code8_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code8_available
.Llir_x_slp_code8_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code8_done
.Llir_x_slp_code8_available:

    cmp rdx,rdi
    je .Llir_x_slp_code8_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code8_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code8_done_avx
.Llir_x_slp_code8_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code8_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code8_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code8_done_avx
.Llir_x_slp_code8_alias_rsi:

    lea r8,[r11-3]
.Llir_x_slp_code8_again:
    vmovdqu ymm0,[rdi+r10*8]
    vsubpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_slp_code8_again

.Llir_x_slp_code8_done_avx:
    vzeroupper
.Llir_x_slp_code8_done:


.section .text.lir_x_slp_code9,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code9_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code9_done
    mov r8,r11
    sub r8,r10
    cmp r8,4
    jl .Llir_x_slp_code9_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code9_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code9_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code9_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code9_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code9_available
.Llir_x_slp_code9_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code9_done
.Llir_x_slp_code9_available:

    cmp rdx,rdi
    je .Llir_x_slp_code9_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code9_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code9_done_avx
.Llir_x_slp_code9_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code9_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code9_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code9_done_avx
.Llir_x_slp_code9_alias_rsi:

    lea r8,[r11-3]
.Llir_x_slp_code9_again:
    vmovdqu ymm0,[rdi+r10*8]
    vmulpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_slp_code9_again

.Llir_x_slp_code9_done_avx:
    vzeroupper
.Llir_x_slp_code9_done:


.section .text.lir_x_slp_code10,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code10_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code10_done
    mov r8,r11
    sub r8,r10
    cmp r8,4
    jl .Llir_x_slp_code10_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code10_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code10_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code10_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code10_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code10_available
.Llir_x_slp_code10_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code10_done
.Llir_x_slp_code10_available:

    cmp rdx,rdi
    je .Llir_x_slp_code10_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code10_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code10_done_avx
.Llir_x_slp_code10_alias_rdi:

    cmp rdx,rsi
    je .Llir_x_slp_code10_alias_rsi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rsi
    cmp r9,r8
    jb .Llir_x_slp_code10_done_avx
    mov r9,rsi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code10_done_avx
.Llir_x_slp_code10_alias_rsi:

    lea r8,[r11-3]
.Llir_x_slp_code10_again:
    vmovdqu ymm0,[rdi+r10*8]
    vdivpd ymm0,ymm0,[rsi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_slp_code10_again

.Llir_x_slp_code10_done_avx:
    vzeroupper
.Llir_x_slp_code10_done:


.section .text.lir_x_slp_code11,"ax",@progbits

    test r10,r10
    js .Llir_x_slp_code11_done
    mov r8,0x0fffffffffffffff
    cmp r11,r8
    ja .Llir_x_slp_code11_done
    mov r8,r11
    sub r8,r10
    cmp r8,4
    jl .Llir_x_slp_code11_done
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Llir_x_slp_code11_unavailable
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Llir_x_slp_code11_unavailable
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Llir_x_slp_code11_unavailable
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Llir_x_slp_code11_unavailable
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code11_available
.Llir_x_slp_code11_unavailable:
    pop rdx
    pop rcx
    pop rbx
    pop rax
    jmp .Llir_x_slp_code11_done
.Llir_x_slp_code11_available:

    cmp rdx,rdi
    je .Llir_x_slp_code11_alias_rdi
    mov r8,r11
    sub r8,r10
    shl r8,3
    mov r9,rdx
    sub r9,rdi
    cmp r9,r8
    jb .Llir_x_slp_code11_done_avx
    mov r9,rdi
    sub r9,rdx
    cmp r9,r8
    jb .Llir_x_slp_code11_done_avx
.Llir_x_slp_code11_alias_rdi:

    lea r8,[r11-3]
.Llir_x_slp_code11_again:
    vmovdqu ymm0,[rdi+r10*8]

    vmovdqu [rdx+r10*8],ymm0
    add r10,4
    cmp r10,r8
    jl .Llir_x_slp_code11_again

.Llir_x_slp_code11_done_avx:
    vzeroupper
.Llir_x_slp_code11_done:

.section .text.lir_x_vec_code12,"ax",@progbits
    test r10,r10
    js .Lbyte12_done
    cmp r11,r10
    jle .Lbyte12_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Lbyte12_done
    test rax,rax
    js .Lbyte12_safe
    mov rcx,0x7fffffffffffffff
    sub rcx,rax
    cmp rcx,r8
    jb .Lbyte12_done
.Lbyte12_safe:
    movd xmm14,esi
    punpcklbw xmm14,xmm14
    punpcklwd xmm14,xmm14
    pshufd xmm14,xmm14,0
    # An OS-enabled AVX2 prefix keeps four exact qword lanes. CPU tests
    # precede every AVX instruction; live XMM2..13 remain untouched.
    cmp r8,128
    jl .Lbyte12_sse
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Lbyte12_noavx
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Lbyte12_noavx
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Lbyte12_noavx
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Lbyte12_noavx
    pop rdx
    pop rcx
    pop rbx
    pop rax
    vpbroadcastb ymm14,xmm14
    vpxor ymm15,ymm15,ymm15
    vpxor ymm1,ymm1,ymm1
    mov r9,r10
    lea r8,[r11-127]
.Lbyte12_avx128:
    vpcmpeqb ymm0,ymm14,[rdi+r10+0]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+32]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+64]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+96]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    add r10,128
    cmp r10,r8
    jl .Lbyte12_avx128
    lea r8,[r11-31]
    cmp r10,r8
    jge .Lbyte12_avxfold
.Lbyte12_avx32:
    vpcmpeqb ymm0,ymm14,[rdi+r10]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    add r10,32
    cmp r10,r8
    jl .Lbyte12_avx32
.Lbyte12_avxfold:
    vextracti128 xmm0,ymm15,1
    vpaddq xmm15,xmm15,xmm0
    vpsrldq xmm0,xmm15,8
    vpaddq xmm15,xmm15,xmm0
    vmovq rcx,xmm15
    add rax,rcx
    vzeroupper
    jmp .Lbyte12_done
.Lbyte12_noavx:
    pop rdx
    pop rcx
    pop rbx
    pop rax
.Lbyte12_sse:
    # Only xmm0/xmm1/xmm14/xmm15 are scratch in vector prefixes.
    # Convert each compare mask to byte 0/1 using SSE2 subtraction, then
    # retain two exact qword sums until the vector prefix is complete.
    # Each lane counts at most half the nonnegative signed trip count.
    pxor xmm15,xmm15
    mov r9,r10
    lea r8,[r11-15]
.Lbyte12_again:
    movdqu xmm0,[rdi+r10]
    pcmpeqb xmm0,xmm14
    pxor xmm1,xmm1
    psubb xmm1,xmm0
    pxor xmm0,xmm0
    psadbw xmm1,xmm0
    paddq xmm15,xmm1
    add r10,16
    cmp r10,r8
    jl .Lbyte12_again
    movq rcx,xmm15
    psrldq xmm15,8
    movq rdx,xmm15
    add rcx,rdx
    add rax,rcx
.Lbyte12_done:

.section .text.lir_x_vec_code13,"ax",@progbits
    test r10,r10
    js .Lbyte13_done
    cmp r11,r10
    jle .Lbyte13_done
    mov r8,r11
    sub r8,r10
    cmp r8,16
    jl .Lbyte13_done
    test rax,rax
    js .Lbyte13_safe
    mov rcx,0x7fffffffffffffff
    sub rcx,rax
    cmp rcx,r8
    jb .Lbyte13_done
.Lbyte13_safe:
    movd xmm14,esi
    punpcklbw xmm14,xmm14
    punpcklwd xmm14,xmm14
    pshufd xmm14,xmm14,0
    # An OS-enabled AVX2 prefix keeps four exact qword lanes. CPU tests
    # precede every AVX instruction; live XMM2..13 remain untouched.
    cmp r8,128
    jl .Lbyte13_sse
    push rax
    push rbx
    push rcx
    push rdx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Lbyte13_noavx
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Lbyte13_noavx
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Lbyte13_noavx
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Lbyte13_noavx
    pop rdx
    pop rcx
    pop rbx
    pop rax
    vpbroadcastb ymm14,xmm14
    vpxor ymm15,ymm15,ymm15
    vpxor ymm1,ymm1,ymm1
    mov r9,r10
    lea r8,[r11-127]
.Lbyte13_avx128:
    vpcmpeqb ymm0,ymm14,[rdi+r10+0]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+32]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+64]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    vpcmpeqb ymm0,ymm14,[rdi+r10+96]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    add r10,128
    cmp r10,r8
    jl .Lbyte13_avx128
    lea r8,[r11-31]
    cmp r10,r8
    jge .Lbyte13_avxfold
.Lbyte13_avx32:
    vpcmpeqb ymm0,ymm14,[rdi+r10]
    vpsubb ymm0,ymm1,ymm0
    vpsadbw ymm0,ymm0,ymm1
    vpaddq ymm15,ymm15,ymm0
    add r10,32
    cmp r10,r8
    jl .Lbyte13_avx32
.Lbyte13_avxfold:
    vextracti128 xmm0,ymm15,1
    vpaddq xmm15,xmm15,xmm0
    vpsrldq xmm0,xmm15,8
    vpaddq xmm15,xmm15,xmm0
    vmovq rcx,xmm15
    mov rdx,r10
    sub rdx,r9
    sub rdx,rcx
    add rax,rdx
    vzeroupper
    jmp .Lbyte13_done
.Lbyte13_noavx:
    pop rdx
    pop rcx
    pop rbx
    pop rax
.Lbyte13_sse:
    # Only xmm0/xmm1/xmm14/xmm15 are scratch in vector prefixes.
    # Convert each compare mask to byte 0/1 using SSE2 subtraction, then
    # retain two exact qword sums until the vector prefix is complete.
    # Each lane counts at most half the nonnegative signed trip count.
    pxor xmm15,xmm15
    mov r9,r10
    lea r8,[r11-15]
.Lbyte13_again:
    movdqu xmm0,[rdi+r10]
    pcmpeqb xmm0,xmm14
    pxor xmm1,xmm1
    psubb xmm1,xmm0
    pxor xmm0,xmm0
    psadbw xmm1,xmm0
    paddq xmm15,xmm1
    add r10,16
    cmp r10,r8
    jl .Lbyte13_again
    movq rcx,xmm15
    psrldq xmm15,8
    movq rdx,xmm15
    add rcx,rdx
    mov rdx,r10
    sub rdx,r9
    sub rdx,rcx
    add rax,rdx
.Lbyte13_done:

# For a fixed byte, XOR then odd multiplication is an automorphism of the
# 8-level binary residue tree. Its order divides 256. After 256 steps the
# low byte returns, and the full recurrence is h -> M*h+C modulo 2^64.
# Compute C from the real incoming state, then compose that transition.
.section .text.lir_x_vec_code14,"ax",@progbits
    test r10,r10
    js .Lfnv_done
    mov r8,r11
    sub r8,r10
    cmp r8,256
    jl .Lfnv_done
    cmp r11,r10
    jle .Lfnv_done
    movzx edx,byte ptr [rdi+r10]
    movd xmm14,edx
    punpcklbw xmm14,xmm14
    punpcklwd xmm14,xmm14
    pshufd xmm14,xmm14,0
    mov rsi,r10
    lea r8,[r11-15]
.Lfnv_scan:
    movdqu xmm0,[rdi+rsi]
    pcmpeqb xmm0,xmm14
    pmovmskb ecx,xmm0
    cmp ecx,65535
    jne .Lfnv_done
    add rsi,16
    cmp rsi,r8
    jl .Lfnv_scan
.Lfnv_scan_tail:
    cmp rsi,r11
    jge .Lfnv_uniform
    cmp [rdi+rsi],dl
    jne .Lfnv_done
    inc rsi
    jmp .Lfnv_scan_tail
.Lfnv_uniform:
    mov r9,rax
    movabs rbx,1099511628211
    mov ecx,256
.Lfnv_first:
    xor rax,rdx
    imul rax,rbx
    dec ecx
    jnz .Lfnv_first
    movabs rbx,13743314361298519041
    mov rcx,r9
    imul rcx,rbx
    sub rax,rcx
    mov rcx,rax
    mov r8,r11
    sub r8,r10
    shr r8,8
    mov rsi,r8
    shl rsi,8
    add r10,rsi
.Lfnv_compose:
    test r8b,1
    jz .Lfnv_square
    imul r9,rbx
    add r9,rcx
.Lfnv_square:
    mov rdx,rcx
    imul rcx,rbx
    add rcx,rdx
    imul rbx,rbx
    shr r8,1
    jnz .Lfnv_compose
    mov rax,r9
.Lfnv_done:
