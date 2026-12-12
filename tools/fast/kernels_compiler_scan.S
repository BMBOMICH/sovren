/* Private compiler leaf scanners. SysV register arguments; no stack or REP.
 * The emitter loads the referenced source/class/feature cells before entry.
 * All vector loads are bounded by the caller's source limit, including EOF.
 */
.intel_syntax noprefix
.text
.global k_compiler_lf
.type k_compiler_lf,@function
k_compiler_lf:
    /* rdi=source, rsi=lo, rdx=end offset, rax=AVX2/OS-state verdict.
     * Ordinary source lines terminate in the first two SSE2 groups. Avoid
     * setting YMM state or inspecting the following line for those calls.
     */
    lea r8,[rdi+rsi]
    lea r9,[rdi+rdx]
    mov r10d,eax
    mov eax,10
    movd xmm2,eax
    punpcklbw xmm2,xmm2
    pshuflw xmm2,xmm2,0
    pshufd xmm2,xmm2,0
    mov rcx,r9
    sub rcx,r8
    cmp rcx,16
    jb .Llf_scalar
    movdqu xmm0,[r8]
    pcmpeqb xmm0,xmm2
    pmovmskb eax,xmm0
    test eax,eax
    jnz .Llf_sse_hit
    add r8,16
    sub rcx,16
    cmp rcx,16
    jb .Llf_scalar
    movdqu xmm0,[r8]
    pcmpeqb xmm0,xmm2
    pmovmskb eax,xmm0
    test eax,eax
    jnz .Llf_sse_hit
    add r8,16
    cmp r10d,1
    jne .Llf_sse_loop
    vpbroadcastb ymm2,xmm2
.Llf_64:
    mov rcx,r9
    sub rcx,r8
    cmp rcx,64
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
    cmp rcx,32
    jb .Llf_tail
    vpcmpeqb ymm0,ymm2,[r8]
    vpmovmskb eax,ymm0
    test eax,eax
    jnz .Llf_hit
    add r8,32
.Llf_tail:
    vzeroupper
.Llf_sse_loop:
    mov rcx,r9
    sub rcx,r8
    cmp rcx,16
    jb .Llf_scalar
    movdqu xmm0,[r8]
    pcmpeqb xmm0,xmm2
    pmovmskb eax,xmm0
    test eax,eax
    jnz .Llf_sse_hit
    add r8,16
    jmp .Llf_sse_loop
.Llf_scalar:
    cmp r8,r9
    jae .Llf_done
    cmp byte ptr [r8],10
    je .Llf_done
    inc r8
    jmp .Llf_scalar
.Llf_hit:
    vzeroupper
.Llf_sse_hit:
    bsf rax,rax
    add r8,rax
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
    vpbroadcastb ymm10,byte ptr [rip+.Lword_dot]
    vpcmpeqb ymm10,ymm0,ymm10
    vpcmpeqb ymm0,ymm0,ymm8
    vpor ymm0,ymm0,ymm10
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
    vpbroadcastb ymm10,byte ptr [rip+.Lword_dot]
    vpcmpeqb ymm10,ymm0,ymm10
    vpcmpeqb ymm0,ymm0,ymm8
    vpor ymm0,ymm0,ymm10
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
.Lword_dot: .byte 46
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
    mov eax,5381
    xor ecx,ecx
    cmp rsi,4
    jb .Lid_tail
    cmp rsi,8
    jae .Lid_8
    mov eax,[rdi]
    mov edx,[rdi+rsi-4]
    rol edx,13
    xor eax,edx
    xor eax,5381
    movabs r11,11400714819323198485
    imul rax,r11
    shr rax,32
    ret
.Lid_8:
    movabs r11,11400714819323198485
.Lid_word:
    lea rdx,[rcx+8]
    cmp rdx,rsi
    jg .Lid_tail
    xor rax,[rdi+rcx]
    imul rax,r11
    mov rcx,rdx
    jmp .Lid_word
.Lid_tail:
    cmp rcx,rsi
    jge .Lid_done
    movzx edx,byte ptr [rdi+rcx]
    imul rax,rax,33
    add rax,rdx
    inc rcx
    jmp .Lid_tail
.Lid_done:
    mov rdx,rax
    shr rdx,33
    xor rax,rdx
    movabs r11,14029467366897019727
    imul rax,r11
    mov rdx,rax
    shr rdx,29
    xor eax,edx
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
    sub rsp,64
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
    mov rdx,[rip+0x7f02000b] /* p3_argcounts */
    mov [rsp+40],rdx
    mov qword ptr [rsp+32],0 /* any backward edge */
    xor eax,eax
.Liv_clear_values:
    cmp rax,r14
    jg .Liv_clear_labels_start
    mov dword ptr [rbx+rax*4],0
    mov dword ptr [rbp+rax*4],0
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
    lea ecx,[r12+1]
    mov [rbx+rdi*4],ecx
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
    lea ecx,[r12+1]
    mov [rbp+rsi*4],ecx
.Liv_read1:
    test edx,2
    jz .Liv_packed
    test r9,r9
    jle .Liv_packed
    cmp r9,r14
    jg .Liv_packed
    lea ecx,[r12+1]
    mov [rbp+r9*4],ecx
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
    cmp ecx,15
    jne .Liv_arg
    mov rdi,[rsp+40]
    mov ecx,[rdi+r9*4]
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
    lea edi,[r12+1]
    cmp [rbp+rdx*4],edi
    jae .Liv_arg_next
    mov [rbp+rdx*4],edi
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
    add rsp,64
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
    ret
.size k_compiler_ivforward,.-k_compiler_ivforward

/* Local lookup shares the original generation-tagged 32-byte bucket layout.
 * Bounded equality never reads beyond either name; all counters are loaded
 * from current cells so local-table growth needs no special dispatch. */
.global k_compiler_locfind
.type k_compiler_locfind,@function
k_compiler_locfind:
    mov rax,[rip+0x7f030001] /* loc_n */
    test rax,rax
    je .Llocal_absent
    mov rcx,[rip+0x7f030002] /* lmsk */
    mov rdx,[rip+0x7f030003] /* loc_gen */
    mov r8,[rip+0x7f030004] /* lhash */
    xor eax,eax
    xor r9d,r9d
.Llocal_hash:
    cmp r9,rsi
    jge .Llocal_start
    imul rax,rax,131
    movzx r10d,byte ptr [rdi+r9]
    add rax,r10
    and rax,rcx
    inc r9
    jmp .Llocal_hash
.Llocal_start:
    xor r9d,r9d
.Llocal_probe:
    mov r10,rax
    shl r10,5
    add r10,r8
    cmp [r10],rdx
    jne .Llocal_absent
    cmp [r10+16],rsi
    jne .Llocal_next
    mov r11,[r10+8]
    cmp r11,rdi
    je .Llocal_hit
    /* Preserve the bucket number while rax compares exact chunks. */
    movq xmm0,rax
    xor eax,eax
.Llocal_eq8:
    add rax,8
    cmp rax,rsi
    ja .Llocal_tail_start
    mov r10,[r11+rax-8]
    cmp r10,[rdi+rax-8]
    jne .Llocal_miss
    jmp .Llocal_eq8
.Llocal_tail_start:
    sub rax,8
.Llocal_tail:
    cmp rax,rsi
    jae .Llocal_equal
    movzx r10d,byte ptr [r11+rax]
    cmp r10b,[rdi+rax]
    jne .Llocal_miss
    inc rax
    jmp .Llocal_tail
.Llocal_equal:
    movq rax,xmm0
    mov r10,rax
    shl r10,5
    add r10,r8
.Llocal_hit:
    mov rax,[r10+24]
    ret
.Llocal_miss:
    movq rax,xmm0
.Llocal_next:
    inc r9
    /* Probe every bucket exactly once, matching k <= lmsk in the source.
     * A fixed ceiling can miss a present name in a valid collision chain. */
    cmp r9,rcx
    ja .Llocal_absent
    inc rax
    and rax,rcx
    jmp .Llocal_probe
.Llocal_absent:
    mov rax,-1
    ret
.size k_compiler_locfind,.-k_compiler_locfind

/* Fast row construction. The only uncommon operation is metadata growth:
 * tail-jump to the retained source body with all seven original arguments
 * intact before changing state. This leaf never allocates a native frame. */
.global k_compiler_irrow
.type k_compiler_irrow,@function
k_compiler_irrow:
    mov rax,[rip+0x7f040001] /* task_id */
    test rax,rax
    jz .Lrow_zero
    mov r10,[rip+0x7f040002] /* ir_n */
    cmp r10,[rip+0x7f040003] /* IR_MAX */
    jge .Lrow_fallback
    cmp rcx,-2
    jne .Lrow_pack
    mov rax,[rip+0x7f040004] /* ir_vn */
    inc rax
    cmp rax,16777214
    jge .Lrow_value_over
    lea r11,[rax+1]
    cmp r11,[rip+0x7f040005] /* IR_VMAX */
    jg .Lrow_fallback
    mov [rip+0x7f040004],rax
    mov [rip+0x7f040006],rax /* ir_cur */
    mov rcx,rax
    mov rax,[rip+0x7f040007] /* arena */
    mov r11,[rip+0x7f040008] /* IR_KNOWN_AT */
    add r11,rax
    mov qword ptr [r11+rcx*8+8],-1
.Lrow_pack:
    and edi,255
    and esi,255
    shl rsi,8
    or rdi,rsi
    and edx,255
    shl rdx,16
    or rdi,rdx
    mov rax,[rsp+8] /* seventh SysV argument: block */
    and eax,0xffffff
    shl rax,24
    or rdi,rax
    inc rcx
    movzx eax,cx
    shl rax,48
    or rdi,rax
    mov rax,rcx
    shr rax,16
    and eax,255
    inc r8
    and r8d,0xffffff
    shl r8,8
    or rax,r8
    inc r9
    and r9d,0xffffff
    shl r9,32
    or rax,r9
    mov r11,[rip+0x7f040009] /* ir_base */
    mov rdx,r10
    shl rdx,4
    add r11,rdx
    mov [r11],rdi
    mov [r11+8],rax
    inc r10
    mov [rip+0x7f040002],r10
    lea rax,[rcx-1]
    ret
.Lrow_value_over:
    mov [rip+0x7f040004],rax /* source increments before rejecting */
.Lrow_over:
    mov r11,1
    mov [rip+0x7f04000a],r11 /* ir_over */
.Lrow_zero:
    xor eax,eax
    ret
.Lrow_fallback:
    .byte 0xe9
    .long 0x7f04ffff /* retained source implementation */
.size k_compiler_irrow,.-k_compiler_irrow

/* Prefix mapping for relaxed branches. The monotone lane is a lower-bound
 * search; nonmonotone tables retain the exact bounded deletion sum. */
.global k_compiler_fmap
.type k_compiler_fmap,@function
k_compiler_fmap:
    mov rsi,[rip+0x7f050001] /* fx_n */
    mov rax,[rip+0x7f050002] /* fx_mono */
    test rax,rax
    jz .Lmap_linear
    mov r8,[rip+0x7f050003] /* fx_e */
    mov r9,[rip+0x7f050004] /* fx_p */
    xor edx,edx
    dec rsi
    mov r10,-1
.Lmap_binary:
    cmp rdx,rsi
    jg .Lmap_found
    lea rcx,[rdx+rsi]
    shr rcx,1
    cmp [r8+rcx*8],rdi
    jg .Lmap_left
    mov r10,rcx
    lea rdx,[rcx+1]
    jmp .Lmap_binary
.Lmap_left:
    lea rsi,[rcx-1]
    jmp .Lmap_binary
.Lmap_found:
    mov rax,rdi
    test r10,r10
    js .Lmap_return
    sub rax,[r9+r10*8]
.Lmap_return:
    ret
.Lmap_linear:
    push rbx
    mov r8,[rip+0x7f050005] /* fx_k */
    mov r9,[rip+0x7f050006] /* fx_s */
    mov r10,[rip+0x7f050007] /* fx_z */
    mov r11,[rip+0x7f050008] /* fx_u */
    xor edx,edx
    mov rax,rdi
.Lmap_linear_row:
    cmp rdx,rsi
    jge .Lmap_linear_done
    mov rcx,[r9+rdx*8]
    mov rbx,[r8+rdx*8]
    cmp rbx,1
    je .Lmap_minus1
    cmp rbx,3
    je .Lmap_minus1
    cmp rbx,2
    je .Lmap_minus2
    cmp rbx,7
    jne .Lmap_end
.Lmap_minus2:
    dec rcx
.Lmap_minus1:
    dec rcx
.Lmap_end:
    add rcx,[r10+rdx*8]
    cmp rcx,rdi
    jg .Lmap_linear_next
    sub rax,[r10+rdx*8]
    add rax,[r11+rdx*8]
.Lmap_linear_next:
    inc rdx
    jmp .Lmap_linear_row
.Lmap_linear_done:
    pop rbx
    ret
.size k_compiler_fmap,.-k_compiler_fmap

/* quote_span(p,a,end,stopline): quote/backslash/newline search. No speculative
 * loads cross end, and the source_avx cell is the checked CPUID/XGETBV result.
 * Only caller-saved registers are touched; escaped delimiters are rescanned.
 */
.global k_compiler_quotespan
.type k_compiler_quotespan,@function
k_compiler_quotespan:
    mov r8,[rip+0x7f06001a]
    movzx r9d,byte ptr [rdi+rsi]
    lea rax,[rsi+1]
    cmp r8,1
    jne .Lqs_scalar
    vmovd xmm1,r9d
    vpbroadcastb ymm1,xmm1
    mov r10d,92
    vmovd xmm2,r10d
    vpbroadcastb ymm2,xmm2
    vmovdqa ymm3,ymm1
    cmp rcx,1
    jne .Lqs_vector
    mov r10d,10
    vmovd xmm3,r10d
    vpbroadcastb ymm3,xmm3
.Lqs_vector:
    cmp rax,rdx
    jge .Lqs_done
    mov r11,rdx
    sub r11,rax
    cmp r11,32
    jb .Lqs_scalar
    vmovdqu ymm0,[rdi+rax]
    vpcmpeqb ymm4,ymm0,ymm1
    vpcmpeqb ymm5,ymm0,ymm2
    vpor ymm4,ymm4,ymm5
    vpcmpeqb ymm5,ymm0,ymm3
    vpor ymm4,ymm4,ymm5
    vpmovmskb r10d,ymm4
    test r10d,r10d
    jnz .Lqs_hit
    add rax,32
    jmp .Lqs_vector
.Lqs_hit:
    bsf r10d,r10d
    add rax,r10
.Lqs_scalar:
    cmp rax,rdx
    jge .Lqs_done
    movzx r10d,byte ptr [rdi+rax]
    cmp rcx,1
    jne .Lqs_escape
    cmp r10d,10
    je .Lqs_done
.Lqs_escape:
    cmp r10d,92
    jne .Lqs_quote
    cmp rcx,1
    jne .Lqs_escape_two
    lea r11,[rax+1]
    cmp r11,rdx
    jge .Lqs_escape_one
    cmp byte ptr [rdi+r11],10
    je .Lqs_escape_one
.Lqs_escape_two:
    add rax,2
    jmp .Lqs_next
.Lqs_quote:
    cmp r10d,r9d
    je .Lqs_done
.Lqs_advance:
    inc rax
.Lqs_next:
    cmp r8,1
    je .Lqs_vector
    jmp .Lqs_scalar
.Lqs_escape_one:
    inc rax
.Lqs_done:
    cmp r8,1
    jne .Lqs_return
    vzeroupper
.Lqs_return:
    ret
.size k_compiler_quotespan,.-k_compiler_quotespan
