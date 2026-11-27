/* Private compiler leaf scanners. SysV register arguments; no stack or REP.
 * The emitter loads the referenced source/class/feature cells before entry.
 * All vector loads are bounded by the caller's source limit, including EOF.
 */
.intel_syntax noprefix
.text
.global k_compiler_lf
.type k_compiler_lf,@function
k_compiler_lf:
    /* rdi=source, rsi=lo, rdx=end offset, rax=AVX2/OS-state verdict */
    lea r8,[rdi+rsi]
    lea r9,[rdi+rdx]
    cmp eax,1
    jne .Llf_scalar
    mov eax,10
    vmovd xmm2,eax
    vpbroadcastb ymm2,xmm2
.Llf_64:
    mov rax,r9
    sub rax,r8
    cmp rax,64
    jb .Llf_32
    vpcmpeqb ymm0,ymm2,[r8]
    vpcmpeqb ymm1,ymm2,[r8+32]
    vpmovmskb eax,ymm0
    vpmovmskb ecx,ymm1
    shl rcx,32
    or rax,rcx
    jnz .Llf_hit
    add r8,64
    jmp .Llf_64
.Llf_32:
    cmp rax,32
    jb .Llf_tail
    vpcmpeqb ymm0,ymm2,[r8]
    vpmovmskb eax,ymm0
    test eax,eax
    jnz .Llf_hit
    add r8,32
.Llf_tail:
    vzeroupper
.Llf_scalar:
    cmp r8,r9
    jae .Llf_done
    cmp byte ptr [r8],10
    je .Llf_done
    inc r8
    jmp .Llf_scalar
.Llf_hit:
    bsf rax,rax
    add r8,rax
    vzeroupper
.Llf_done:
    mov rax,r8
    sub rax,rdi
    ret
.size k_compiler_lf,.-k_compiler_lf

.global k_compiler_word
.type k_compiler_word,@function
k_compiler_word:
    /* rdi=q, rsi=end, rdx=source, rcx=classes, r8=AVX2 verdict.
     * Short names keep the small scalar loop. Long names use 64-byte groups.
     */
    xor eax,eax
    add rdx,rdi
    sub rsi,rdi
    jle .Lword_done
.Lword_short:
    movzx r9d,byte ptr [rdx+rax]
    cmp byte ptr [rcx+r9],1
    jne .Lword_done
    inc rax
    cmp rax,rsi
    jae .Lword_done
    cmp rax,16
    jb .Lword_short
    cmp r8d,1
    jne .Lword_scalar
    mov r9,rsi
    sub r9,rax
    cmp r9,64
    jb .Lword_scalar
    vpbroadcastb ymm3,byte ptr [rip+.Lword_case]
    vpbroadcastb ymm4,byte ptr [rip+.Lword_a]
    vpbroadcastb ymm5,byte ptr [rip+.Lword_z]
    vpbroadcastb ymm6,byte ptr [rip+.Lword_0]
    vpbroadcastb ymm7,byte ptr [rip+.Lword_9]
    vpbroadcastb ymm8,byte ptr [rip+.Lword_under]
    vpxor ymm9,ymm9,ymm9
.Lword_64:
    vmovdqu ymm0,[rdx+rax]
    vpor ymm1,ymm0,ymm3
    vpsubb ymm1,ymm1,ymm4
    vpsubusb ymm1,ymm1,ymm5
    vpcmpeqb ymm1,ymm1,ymm9
    vpsubb ymm2,ymm0,ymm6
    vpsubusb ymm2,ymm2,ymm7
    vpcmpeqb ymm2,ymm2,ymm9
    vpcmpeqb ymm0,ymm0,ymm8
    vpor ymm0,ymm0,ymm1
    vpor ymm0,ymm0,ymm2
    vpmovmskb r9d,ymm0
    not r9d
    vmovdqu ymm0,[rdx+rax+32]
    vpor ymm1,ymm0,ymm3
    vpsubb ymm1,ymm1,ymm4
    vpsubusb ymm1,ymm1,ymm5
    vpcmpeqb ymm1,ymm1,ymm9
    vpsubb ymm2,ymm0,ymm6
    vpsubusb ymm2,ymm2,ymm7
    vpcmpeqb ymm2,ymm2,ymm9
    vpcmpeqb ymm0,ymm0,ymm8
    vpor ymm0,ymm0,ymm1
    vpor ymm0,ymm0,ymm2
    vpmovmskb r10d,ymm0
    not r10d
    shl r10,32
    or r9,r10
    jnz .Lword_hit
    add rax,64
    mov r9,rsi
    sub r9,rax
    cmp r9,64
    jae .Lword_64
    vzeroupper
.Lword_scalar:
    cmp rax,rsi
    jae .Lword_done
    movzx r9d,byte ptr [rdx+rax]
    cmp byte ptr [rcx+r9],1
    jne .Lword_done
    inc rax
    jmp .Lword_scalar
.Lword_hit:
    bsf r9,r9
    add rax,r9
    vzeroupper
.Lword_done:
    ret
.Lword_case: .byte 32
.Lword_a: .byte 97
.Lword_z: .byte 25
.Lword_0: .byte 48
.Lword_9: .byte 9
.Lword_under: .byte 95
.size k_compiler_word,.-k_compiler_word

.global k_compiler_kw
.type k_compiler_kw,@function
k_compiler_kw:
    /* rdi=q, rsi=literal, rdx=n, rcx=source, r8=classes, r9=source length */
    test rdi,rdi
    js .Lkw_false
    lea r10,[rdi+rdx]
    cmp r10,r9
    jg .Lkw_false
    add rcx,rdi
    xor eax,eax
.Lkw_8:
    mov r10,rdx
    sub r10,rax
    cmp r10,8
    jb .Lkw_4
    mov r11,[rcx+rax]
    cmp r11,[rsi+rax]
    jne .Lkw_false
    add rax,8
    jmp .Lkw_8
.Lkw_4:
    cmp r10,4
    jb .Lkw_tail
    mov r11d,[rcx+rax]
    cmp r11d,[rsi+rax]
    jne .Lkw_false
    add rax,4
.Lkw_tail:
    cmp rax,rdx
    jae .Lkw_boundary
    movzx r10d,byte ptr [rcx+rax]
    cmp r10b,[rsi+rax]
    jne .Lkw_false
    inc rax
    jmp .Lkw_tail
.Lkw_boundary:
    movzx eax,byte ptr [rcx+rdx]
    cmp byte ptr [r8+rax],1
    setne al
    movzx eax,al
    ret
.Lkw_false:
    xor eax,eax
    ret
.size k_compiler_kw,.-k_compiler_kw

.global k_compiler_idhash
.type k_compiler_idhash,@function
k_compiler_idhash:
    /* rdi=bytes, rsi=n. Keep the source's exact packed/chunk hash. */
    mov eax,5381
    xor ecx,ecx
.Lid_8:
    lea rdx,[rcx+8]
    cmp rdx,rsi
    jg .Lid_tail
    xor rax,[rdi+rcx]
    imul rax,rax,33
    and eax,262143
    mov rcx,rdx
    jmp .Lid_8
.Lid_tail:
    cmp rcx,rsi
    jge .Lid_done
    movzx edx,byte ptr [rdi+rcx]
    imul eax,eax,33
    add eax,edx
    and eax,262143
    inc rcx
    jmp .Lid_tail
.Lid_done:
    and eax,16383
    ret
.size k_compiler_idhash,.-k_compiler_idhash

.global k_compiler_lochash
.type k_compiler_lochash,@function
k_compiler_lochash:
    /* rdi=bytes, rsi=n, rdx=local bucket mask. */
    xor eax,eax
    xor ecx,ecx
.Lloc_loop:
    cmp rcx,rsi
    jge .Lloc_done
    imul rax,rax,131
    movzx r8d,byte ptr [rdi+rcx]
    add rax,r8
    and rax,rdx
    inc rcx
    jmp .Lloc_loop
.Lloc_done:
    ret
.size k_compiler_lochash,.-k_compiler_lochash
