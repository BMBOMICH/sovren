# Checked horizontal i64 3-tap /3: eight pixels per AVX2 strip.
# Runtime guards retain the original scalar loop for aliases and values
# outside [0,2^29). Both scalar borders and the tail keep their source order.
.intel_syntax noprefix
.section .text.lir_x_stencil_code,"ax",@progbits
    test rdx,rdx
    jz .Lst_done
    test r10,r10
    jne .Lst_done
    cmp r11,10
    jl .Lst_done
    test rax,rax
    js .Lst_done
    imul rax,r11
    jo .Lst_done
    mov r8,rax
    add r8,r11
    jo .Lst_done
    mov r9,0x0fffffffffffffff
    cmp r8,r9
    ja .Lst_done
    shl rax,3
    add rdi,rax
    jc .Lst_done
    add rsi,rax
    jc .Lst_done
    lea r8,[r11*8]
    mov rdx,rdi
    add rdx,r8
    jc .Lst_done
    mov rcx,rsi
    add rcx,r8
    jc .Lst_done
    cmp rsi,rdx
    jae .Lst_disjoint
    cmp rcx,rdi
    ja .Lst_done
.Lst_disjoint:
    # Commit the left border only after proving its checked sum safe.
    mov rax,[rdi]
    mov rcx,[rdi+8]
    mov rdx,rax
    or rdx,rcx
    shr rdx,29
    jne .Lst_done
    add rax,rcx
    mov edx,0xaaaaaaab
    imul rax,rdx
    shr rax,33
    mov [rsi],rax
    inc r10
    sub rsp,112
    movdqu [rsp],xmm2
    movdqu [rsp+16],xmm3
    movdqu [rsp+32],xmm4
    movdqu [rsp+48],xmm5
    movdqu [rsp+64],xmm6
    movdqu [rsp+80],xmm7
    movdqu [rsp+96],xmm8
    vmovdqu ymm7,[rip+.Lst_permute]
    vpbroadcastd ymm8,[rip+.Lst_divisor]
    lea r8,[r11-8]
.Lst_again:
    cmp r10,r8
    jge .Lst_restore
    vmovdqu ymm0,[rdi+r10*8]
    vmovdqu ymm1,[rdi+r10*8+32]
    vmovdqu ymm2,[rdi+r10*8-8]
    vmovdqu ymm3,[rdi+r10*8+24]
    vmovdqu ymm4,[rdi+r10*8+8]
    vmovdqu ymm5,[rdi+r10*8+40]
    vpor ymm6,ymm0,ymm1
    vpor ymm6,ymm6,ymm2
    vpor ymm6,ymm6,ymm3
    vpor ymm6,ymm6,ymm4
    vpor ymm6,ymm6,ymm5
    vpsrlq ymm6,ymm6,29
    vptest ymm6,ymm6
    jnz .Lst_restore
    vpermd ymm0,ymm7,ymm0
    vpermd ymm1,ymm7,ymm1
    vinserti128 ymm0,ymm0,xmm1,1
    vpermd ymm2,ymm7,ymm2
    vpermd ymm3,ymm7,ymm3
    vinserti128 ymm2,ymm2,xmm3,1
    vpermd ymm4,ymm7,ymm4
    vpermd ymm5,ymm7,ymm5
    vinserti128 ymm4,ymm4,xmm5,1
    vpaddd ymm0,ymm0,ymm2
    vpaddd ymm0,ymm0,ymm4
    # Exact unsigned /3 in eight narrow, proven nonnegative i64 lanes.
    vpmuludq ymm1,ymm0,ymm8
    vpsrlq ymm0,ymm0,32
    vpmuludq ymm0,ymm0,ymm8
    vpsrlq ymm1,ymm1,33
    vpsrlq ymm0,ymm0,33
    vpsllq ymm0,ymm0,32
    vpor ymm0,ymm0,ymm1
    vpmovzxdq ymm1,xmm0
    vextracti128 xmm0,ymm0,1
    vpmovzxdq ymm0,xmm0
    vmovdqu [rsi+r10*8],ymm1
    vmovdqu [rsi+r10*8+32],ymm0
    add r10,8
    jmp .Lst_again
.Lst_restore:
    vzeroupper
    movdqu xmm2,[rsp]
    movdqu xmm3,[rsp+16]
    movdqu xmm4,[rsp+32]
    movdqu xmm5,[rsp+48]
    movdqu xmm6,[rsp+64]
    movdqu xmm7,[rsp+80]
    movdqu xmm8,[rsp+96]
    add rsp,112
    jmp .Lst_done
.balign 8
.Lst_permute: .long 0,2,4,6,0,2,4,6
.Lst_divisor: .long 0xaaaaaaab
.Lst_done:
.section .text.lir_x_stencil_cap,"ax",@progbits
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Lst_cap_no
    mov eax,1
    cpuid
    and ecx,0x1c000000
    cmp ecx,0x1c000000
    jne .Lst_cap_no
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Lst_cap_no
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    setnz al
    movzx eax,al
    jmp .Lst_cap_end
.Lst_cap_no:
    xor eax,eax
.Lst_cap_end:
.section .note.GNU-stack,"",@progbits
