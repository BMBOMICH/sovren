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

/* Exact global symbol lookup/intern. Every RIP displacement is patched to
 * the corresponding compiler data cell by the generated emitter. */
.global k_compiler_symprobe
.type k_compiler_symprobe,@function
k_compiler_symprobe:
    /* rdi=name, rsi=length, rdx=insert; SysV volatile registers only. */
    test rsi,rsi
    jle .Lsp_absent
    mov ecx,5381
    xor r9d,r9d
.Lsp_hash8:
    lea rax,[r9+8]
    cmp rax,rsi
    ja .Lsp_hashbyte
    xor rcx,[rdi+r9]
    imul rcx,rcx,33
    and ecx,262143
    add r9,8
    jmp .Lsp_hash8
.Lsp_hashbyte:
    cmp r9,rsi
    jae .Lsp_bucket
    movzx eax,byte ptr [rdi+r9]
    imul ecx,ecx,33
    add ecx,eax
    and ecx,262143
    inc r9
    jmp .Lsp_hashbyte
.Lsp_bucket:
    and ecx,16383
    shl rcx,4
    mov r8,QWORD PTR [rip+0x7f010001] /* syms */
    lea r10,[r8+rcx]
    xor r9d,r9d
.Lsp_probe:
    mov ecx,DWORD PTR [r10+8]
    test ecx,ecx
    jz .Lsp_empty
    cmp rcx,rsi
    jne .Lsp_next
    mov rax,[r10]
    cmp rax,rdi
    je .Lsp_hit
    xor r11d,r11d
.Lsp_eq8:
    lea rcx,[r11+8]
    cmp rcx,rsi
    ja .Lsp_eqbyte
    mov rcx,[rax+r11]
    cmp rcx,[rdi+r11]
    jne .Lsp_next
    add r11,8
    jmp .Lsp_eq8
.Lsp_eqbyte:
    cmp r11,rsi
    jae .Lsp_hit
    movzx ecx,byte ptr [rax+r11]
    cmp cl,[rdi+r11]
    jne .Lsp_next
    inc r11
    jmp .Lsp_eqbyte
.Lsp_next:
    inc r9
    cmp r9,16383
    ja .Lsp_absent
    add r10,16
    lea rax,[r8+262144]
    cmp r10,rax
    cmove r10,r8
    jmp .Lsp_probe
.Lsp_hit:
    mov eax,DWORD PTR [r10+12]
    ret
.Lsp_empty:
    test rdx,rdx
    jz .Lsp_absent
    mov rax,QWORD PTR [rip+0x7f010002] /* nsym */
    cmp rax,4095
    jge .Lsp_overflow
    inc rax
    mov QWORD PTR [rip+0x7f010002],rax
    mov QWORD PTR [r10],rdi
    mov DWORD PTR [r10+8],esi
    mov DWORD PTR [r10+12],eax
    xor edx,edx
    cmp rsi,5
    jl .Lsp_sov_done
    cmp DWORD PTR [rdi],0x766f735f
    jne .Lsp_sov_done
    cmp BYTE PTR [rdi+4],95
    sete dl
.Lsp_sov_done:
    mov rcx,QWORD PTR [rip+0x7f010003] /* id_sov */
    mov BYTE PTR [rcx+rax],dl
    ret
.Lsp_overflow:
    mov ecx,65
    mov QWORD PTR [rip+0x7f010004],rcx /* bad: displacement ends the instruction */
    mov rcx,QWORD PTR [rip+0x7f010005] /* epos */
    mov QWORD PTR [rip+0x7f010006],rcx /* bad_at */
.Lsp_absent:
    xor eax,eax
    ret
.size k_compiler_symprobe,.-k_compiler_symprobe

/* One dense interval-forward walk. All region descriptors are loaded from
 * their current cells, including after dynamic metadata growth. No REP. */
.global k_compiler_ivforward
.type k_compiler_ivforward,@function
k_compiler_ivforward:
    push rbx
    push rbp
    push r12
    push r13
    push r14
    push r15
    sub rsp,48
    mov r12,rdi /* row */
    mov r13,rsi /* end */
    mov r14,rdx /* top, inclusive */
    mov rax,[rip+0x7f020001] /* arena */
    mov r15,[rip+0x7f020002] /* ir_base */
    mov rbx,[rip+0x7f020003] /* IR_VDEF_AT */
    add rbx,rax
    mov rbp,[rip+0x7f020004] /* IR_VLU_AT */
    add rbp,rax
    mov r10,[rip+0x7f020005] /* IR_LROW_AT */
    add r10,rax
    mov r11,[rip+0x7f020006] /* ir_lab_base */
    mov rcx,[rip+0x7f020007] /* cfg_n */
    mov [rsp],rcx
    mov rdx,[rip+0x7f020008] /* IR_VMAX */
    mov [rsp+8],rdx
    mov rdx,[rip+0x7f020009] /* IR_ARG_AT */
    add rdx,rax
    mov [rsp+16],rdx
    mov rdx,[rip+0x7f02000a] /* IR_ARG_PV */
    add rdx,rax
    mov [rsp+24],rdx
    mov qword ptr [rsp+32],0 /* any backward edge */
    xor eax,eax
.Liv_clear_values:
    cmp rax,r14
    jg .Liv_clear_labels_start
    mov qword ptr [rbx+rax*8],-1
    mov qword ptr [rbp+rax*8],-1
    inc rax
    jmp .Liv_clear_values
.Liv_clear_labels_start:
    xor eax,eax
.Liv_clear_labels:
    cmp rax,rcx
    jg .Liv_row
    mov qword ptr [r10+rax*8],0
    inc rax
    jmp .Liv_clear_labels
.Liv_row:
    cmp r12,r13
    jge .Liv_done
    mov rax,r12
    shl rax,4
    mov rdi,[r15+rax]
    mov r8,[r15+rax+8]
    movzx eax,dil /* op */
    mov rsi,r8
    shr rsi,8
    and esi,0xffffff /* u0 */
    cmp eax,1
    je .Liv_label
    cmp eax,39
    je .Liv_edge
    cmp eax,40
    je .Liv_edge
    jmp .Liv_def
.Liv_label:
    mov rcx,rsi
    sub rcx,r11
    cmp rcx,1
    jl .Liv_def
    cmp rcx,[rsp]
    jg .Liv_def
    mov [r10+rcx*8],r12
    jmp .Liv_def
.Liv_edge:
    mov rcx,rsi
    sub rcx,r11
    cmp rcx,1
    jl .Liv_def
    cmp rcx,[rsp]
    jg .Liv_def
    mov rcx,[r10+rcx*8]
    test rcx,rcx
    jle .Liv_def
    cmp rcx,r12
    jge .Liv_def
    mov qword ptr [rsp+32],1
.Liv_def:
    shr rdi,48
    movzx ecx,r8b
    shl rcx,16
    or rdi,rcx /* stored destination */
    test rdi,rdi
    jle .Liv_reads
    cmp rdi,r14
    jg .Liv_reads
    cmp eax,63
    ja .Liv_reads
    mov rcx,288057151161630712 /* exact definition traits */
    bt rcx,rax
    jnc .Liv_reads
    cmp eax,30
    je .Liv_reads
    mov [rbx+rdi*8],r12
.Liv_reads:
    mov r9,r8
    shr r9,32
    and r9d,0xffffff /* u1 */
    mov edx,3
    cmp eax,63
    ja .Liv_read0
    mov rcx,215022840053766
    bt rcx,rax
    setc cl
    movzx ecx,cl
    sub edx,ecx
    mov rcx,1729597211399946246
    bt rcx,rax
    setc cl
    movzx ecx,cl
    add ecx,ecx
    sub edx,ecx
.Liv_read0:
    test edx,1
    jz .Liv_read1
    test rsi,rsi
    jle .Liv_read1
    cmp rsi,r14
    jg .Liv_read1
    mov [rbp+rsi*8],r12
.Liv_read1:
    test edx,2
    jz .Liv_packed
    test r9,r9
    jle .Liv_packed
    cmp r9,r14
    jg .Liv_packed
    mov [rbp+r9*8],r12
.Liv_packed:
    cmp eax,41
    je .Liv_args
    cmp eax,46
    je .Liv_args
    cmp eax,47
    jne .Liv_next
.Liv_args:
    dec r9
    mov ecx,r9d
    and ecx,15
    shr r9,4
.Liv_arg:
    test ecx,ecx
    jz .Liv_next
    mov rdi,[rsp+16]
    mov edx,[rdi+r9*4]
    inc rdx
    cmp rdx,0
    jle .Liv_arg_next
    cmp rdx,[rsp+8]
    jg .Liv_arg_next
    cmp [rbp+rdx*8],r12
    jge .Liv_arg_next
    mov [rbp+rdx*8],r12
.Liv_arg_next:
    mov rdi,[rsp+24]
    mov r9d,[rdi+r9*4]
    dec r9
    dec ecx
    jmp .Liv_arg
.Liv_next:
    inc r12
    jmp .Liv_row
.Liv_done:
    mov rax,[rsp+32]
    add rsp,48
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
    ret
.size k_compiler_ivforward,.-k_compiler_ivforward
