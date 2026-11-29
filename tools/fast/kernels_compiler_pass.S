/* Dense optimizer kernels. Region descriptors are always read at entry.
 * Implementations share the source pass contracts; no result is cached.
 * The 0x7f06xxxx displacements name explicit mutable compiler cells.
 */
.intel_syntax noprefix
.text

.global k_compiler_features
.type k_compiler_features,@function
k_compiler_features:
    mov r8,[rip+0x7f060002] /* ir_base */
    mov r9,[rip+0x7f060013] /* TW_F64 */
    mov r10,[rip+0x7f060014] /* F_CHK */
    xor eax,eax
    mov r11,-1
    imul rdi,rdi,24
    imul rsi,rsi,24
    add rdi,r8
    add rsi,r8
.Lft_row:
    cmp rdi,rsi
    jge .Lft_done
    mov r8,[rdi]
    movzx edx,r8b
    bts rax,rdx
    mov rcx,r8
    shr rcx,8
    movzx ecx,cl
    cmp rcx,r9
    je .Lft_float
    cmp edx,48
    jb .Lft_memory
    cmp edx,57
    ja .Lft_memory
.Lft_float:
    or rax,1
.Lft_memory:
    cmp edx,46
    je .Lft_checked
    cmp edx,47
    jne .Lft_label
.Lft_checked:
    shr r8,16
    and r8,r10
    cmp r8,r10
    jne .Lft_label
    bts rax,62
.Lft_label:
    cmp edx,1
    je .Lft_seen
    cmp edx,39
    je .Lft_edge
    cmp edx,40
    jne .Lft_next
.Lft_edge:
    mov rcx,[rdi+8]
    shr rcx,8
    and ecx,0xffffff
    cmp rcx,r11
    jg .Lft_next
    bts rax,61
    jmp .Lft_next
.Lft_seen:
    mov rcx,[rdi+8]
    shr rcx,8
    and ecx,0xffffff
    cmp rcx,r11
    cmovg r11,rcx
.Lft_next:
    add rdi,24
    jmp .Lft_row
.Lft_done:
    ret
.size k_compiler_features,.-k_compiler_features

.global k_compiler_deadstores
.type k_compiler_deadstores,@function
k_compiler_deadstores:
    push rbx
    push r12
    mov rax,[rip+0x7f060001] /* arena */
    mov r8,[rip+0x7f060002] /* ir_base */
    mov r9,[rip+0x7f06000b] /* IR_LHOT_AT */
    add r9,rax
    mov r10,[rip+0x7f060009] /* loc_n */
    mov r11,[rip+0x7f06000a] /* loc_t */
    mov eax,4096
    cmp r10,rax
    cmovg r10,rax
    xor eax,eax
.Lds_clear:
    cmp rax,r10
    jge .Lds_scan_start
    mov byte ptr [r9+rax],0
    inc rax
    jmp .Lds_clear
.Lds_scan_start:
    mov rdx,rdi
.Lds_scan:
    cmp rdx,rsi
    jge .Lds_compact_start
    imul rax,rdx,24
    movzx ecx,byte ptr [r8+rax]
    cmp ecx,34
    je .Lds_unchanged
    cmp ecx,27
    jne .Lds_scan_next
    mov rcx,[r8+rax+8]
    shr rcx,8
    and ecx,0xffffff
    dec rcx
    cmp rcx,r10
    jae .Lds_scan_next
    mov byte ptr [r9+rcx],1
.Lds_scan_next:
    inc rdx
    jmp .Lds_scan
.Lds_compact_start:
    mov rax,rdi /* output row */
    mov rdx,rdi
.Lds_compact:
    cmp rdx,rsi
    jge .Lds_finish
    mov rdi,rdx
    imul rdi,rdi,24
    mov rbx,[r8+rdi]
    mov r12,[r8+rdi+8]
    cmp bl,26
    jne .Lds_keep
    mov rcx,rbx
    shr rcx,48
    movzx edi,r12b
    shl edi,16
    or rcx,rdi
    dec rcx
    cmp rcx,r10
    jae .Lds_keep
    test byte ptr [r11+rcx],8
    jnz .Lds_keep
    cmp byte ptr [r9+rcx],0
    je .Lds_drop
.Lds_keep:
    cmp rax,rdx
    je .Lds_kept
    mov rdi,rax
    imul rdi,rdi,24
    mov [r8+rdi],rbx
    mov [r8+rdi+8],r12
    mov qword ptr [r8+rdi+16],0
.Lds_kept:
    inc rax
.Lds_drop:
    inc rdx
    jmp .Lds_compact
.Lds_finish:
    cmp rax,rsi
    je .Lds_done
    xor edx,edx
    mov [rip+0x7f060005],rdx /* lir_iv_ok */
    jmp .Lds_done
.Lds_unchanged:
    mov rax,rsi
.Lds_done:
    pop r12
    pop rbx
    ret
.size k_compiler_deadstores,.-k_compiler_deadstores

/* Immutable-copy flattening and argument-chain substitution in one walk. */
.global k_compiler_copies
.type k_compiler_copies,@function
k_compiler_copies:
    push rbx
    push rbp
    push r12
    push r13
    push r14
    push r15
    sub rsp,16
    mov r12,rdi /* row */
    mov r13,rsi /* end */
    mov rax,[rip+0x7f060001]
    mov r14,[rip+0x7f060002]
    mov rbp,[rip+0x7f060006] /* IPS_TMP */
    add rbp,rax
    mov rbx,[rip+0x7f060003] /* ir_vn */
    inc rbx
    mov rcx,[rip+0x7f060004] /* IR_VMAX */
    cmp rbx,rcx
    cmovg rbx,rcx
    mov rdx,[rip+0x7f060007] /* IR_ARG_AT */
    add rdx,rax
    mov [rsp],rdx
    mov rdx,[rip+0x7f060008] /* IR_ARG_PV */
    add rdx,rax
    mov [rsp+8],rdx
    xor r15d,r15d /* changed */
    xor ecx,ecx
.Lcp_clear:
    cmp rcx,rbx
    jg .Lcp_row
    mov dword ptr [rbp+rcx*4],0
    inc rcx
    jmp .Lcp_clear
.Lcp_row:
    cmp r12,r13
    jge .Lcp_done
    mov rdi,r12
    imul rdi,rdi,24
    add rdi,r14
    mov rax,[rdi]
    mov r8,[rdi+8] /* w1 */
    movzx r11d,al /* opcode */
    shr rax,48
    movzx ecx,r8b
    shl ecx,16
    or rcx,rax /* destination */
    mov r9,r8
    shr r9,8
    and r9d,0xffffff
    xor edx,edx /* read mask */
    cmp r11d,3
    jb .Lcp_mask_end
    cmp r11d,40
    jbe .Lcp_traits
    cmp r11d,48
    jb .Lcp_print
    cmp r11d,57
    jbe .Lcp_traits
.Lcp_print:
    cmp r11d,59
    je .Lcp_print_mask
    cmp r11d,60
    jne .Lcp_mask_end
.Lcp_print_mask:
    mov edx,1
    jmp .Lcp_mask_end
.Lcp_traits:
    mov edx,3
    mov rax,215022840053766
    bt rax,r11
    setc al
    movzx eax,al
    sub edx,eax
    mov rax,1729597211399946246
    bt rax,r11
    setc al
    movzx eax,al
    add eax,eax
    sub edx,eax
.Lcp_mask_end:
    test edx,1
    jz .Lcp_second
    test r9,r9
    jle .Lcp_second
    cmp r9,rbx
    jg .Lcp_second
    mov eax,[rbp+r9*4]
    test rax,rax
    jle .Lcp_second
    cmp rax,r9
    je .Lcp_second
    mov rsi,rax
    sub rsi,r9
    shl rsi,8
    add r8,rsi
    mov r9,rax
    inc r15
.Lcp_second:
    test edx,2
    jz .Lcp_write
    mov rsi,r8
    shr rsi,32
    and esi,0xffffff
    test rsi,rsi
    jle .Lcp_write
    cmp rsi,rbx
    jg .Lcp_write
    mov eax,[rbp+rsi*4]
    test rax,rax
    jle .Lcp_write
    cmp rax,rsi
    je .Lcp_write
    sub rax,rsi
    shl rax,32
    add r8,rax
    inc r15
.Lcp_write:
    mov [rdi+8],r8
    cmp r11d,36
    jne .Lcp_packed
    test rcx,rcx
    jle .Lcp_packed
    cmp rcx,rbx
    jg .Lcp_packed
    mov [rbp+rcx*4],r9d
.Lcp_packed:
    cmp r11d,41
    je .Lcp_args
    cmp r11d,46
    je .Lcp_args
    cmp r11d,47
    jne .Lcp_next
.Lcp_args:
    shr r8,32
    and r8d,0xffffff
    dec r8
    mov ecx,r8d
    and ecx,15
    shr r8,4
    cmp ecx,15
    jne .Lcp_arg
    mov rdi,[rip+0x7f06001b] /* p3_argcounts, extended chain length */
    mov ecx,[rdi+r8*4]
.Lcp_arg:
    test ecx,ecx
    jz .Lcp_next
    mov rdi,[rsp]
    mov esi,[rdi+r8*4]
    inc rsi
    test rsi,rsi
    jle .Lcp_arg_next
    cmp rsi,rbx
    jg .Lcp_arg_next
    mov eax,[rbp+rsi*4]
    test rax,rax
    jle .Lcp_arg_next
    cmp rax,rsi
    je .Lcp_arg_next
    dec eax
    mov [rdi+r8*4],eax
    inc r15
.Lcp_arg_next:
    mov rdi,[rsp+8]
    mov r8d,[rdi+r8*4]
    dec r8
    dec ecx
    jmp .Lcp_arg
.Lcp_next:
    inc r12
    jmp .Lcp_row
.Lcp_done:
    test r15,r15
    jz .Lcp_return
    xor eax,eax
    mov [rip+0x7f060005],rax
.Lcp_return:
    mov rax,r15
    add rsp,16
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
    ret
.size k_compiler_copies,.-k_compiler_copies

/* Reverse effect-root marking, exact packed reads, then one compaction. */
.global k_compiler_dce
.type k_compiler_dce,@function
k_compiler_dce:
    cmp rsi,rdi
    jle .Ldx_empty
    push rbx
    push rbp
    push r12
    push r13
    push r14
    push r15
    sub rsp,32
    mov [rsp+16],rdi /* f */
    mov [rsp+24],rsi /* first removed */
    mov r12,rsi
    dec r12
    mov r13,rsi
    mov rax,[rip+0x7f060001]
    mov r14,[rip+0x7f060002]
    mov rbp,[rip+0x7f060012] /* IR_VUSE_AT */
    add rbp,rax
    mov rbx,[rip+0x7f060003]
    inc rbx
    mov rcx,[rip+0x7f060004]
    cmp rbx,rcx
    cmovg rbx,rcx
    mov rdx,[rip+0x7f060007]
    add rdx,rax
    mov [rsp],rdx
    mov rdx,[rip+0x7f060008]
    add rdx,rax
    mov [rsp+8],rdx
    xor ecx,ecx
.Ldx_clear:
    cmp rcx,rbx
    jg .Ldx_row
    mov qword ptr [rbp+rcx],0
    add rcx,8
    jmp .Ldx_clear
.Ldx_row:
    cmp r12,[rsp+16]
    jl .Ldx_compact_start
    mov rdi,r12
    imul rdi,rdi,24
    add rdi,r14
    mov rax,[rdi]
    mov r8,[rdi+8]
    movzx r11d,al
    shr rax,48
    movzx ecx,r8b
    shl ecx,16
    or rax,rcx
    test rax,rax
    jle .Ldx_reads
    cmp rax,rbx
    jg .Ldx_reads
    cmp byte ptr [rbp+rax],0
    jne .Ldx_reads
    cmp r11d,63
    ja .Ldx_reads
    mov rcx,283744917021327352
    bt rcx,r11
    jnc .Ldx_reads
    mov byte ptr [rdi],0
    mov [rsp+24],r12
    jmp .Ldx_next
.Ldx_reads:
    mov r9,r8
    shr r9,8
    and r9d,0xffffff
    mov edx,3
    cmp r11d,63
    ja .Ldx_use0
    mov rax,215022840053766
    bt rax,r11
    setc al
    movzx eax,al
    sub edx,eax
    mov rax,1729597211399946246
    bt rax,r11
    setc al
    movzx eax,al
    add eax,eax
    sub edx,eax
.Ldx_use0:
    test edx,1
    jz .Ldx_use1
    test r9,r9
    jle .Ldx_use1
    cmp r9,rbx
    jg .Ldx_use1
    mov byte ptr [rbp+r9],1
.Ldx_use1:
    shr r8,32
    and r8d,0xffffff
    test edx,2
    jz .Ldx_packed
    test r8,r8
    jle .Ldx_packed
    cmp r8,rbx
    jg .Ldx_packed
    mov byte ptr [rbp+r8],1
.Ldx_packed:
    cmp r11d,41
    je .Ldx_args
    cmp r11d,46
    je .Ldx_args
    cmp r11d,47
    jne .Ldx_next
.Ldx_args:
    dec r8
    mov ecx,r8d
    and ecx,15
    shr r8,4
    cmp ecx,15
    jne .Ldx_arg
    mov rdi,[rip+0x7f06001b] /* p3_argcounts, extended chain length */
    mov ecx,[rdi+r8*4]
.Ldx_arg:
    test ecx,ecx
    jz .Ldx_next
    mov rdi,[rsp]
    mov eax,[rdi+r8*4]
    inc rax
    test rax,rax
    jle .Ldx_arg_next
    cmp rax,rbx
    jg .Ldx_arg_next
    mov byte ptr [rbp+rax],1
.Ldx_arg_next:
    mov rdi,[rsp+8]
    mov r8d,[rdi+r8*4]
    dec r8
    dec ecx
    jmp .Ldx_arg
.Ldx_next:
    dec r12
    jmp .Ldx_row
.Ldx_compact_start:
    mov rax,[rsp+24]
    cmp rax,r13
    je .Ldx_done
    xor edx,edx
    mov [rip+0x7f060005],rdx
    lea r12,[rax+1]
.Ldx_compact:
    cmp r12,r13
    jge .Ldx_done
    mov rdi,r12
    imul rdi,rdi,24
    cmp byte ptr [r14+rdi],0
    je .Ldx_compact_next
    movdqu xmm0,[r14+rdi]
    mov rdi,rax
    imul rdi,rdi,24
    movdqu [r14+rdi],xmm0
    mov qword ptr [r14+rdi+16],0
    inc rax
.Ldx_compact_next:
    inc r12
    jmp .Ldx_compact
.Ldx_done:
    add rsp,32
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
    ret
.Ldx_empty:
    mov rax,rsi
    ret
.size k_compiler_dce,.-k_compiler_dce

/* Reaching constants: one alias check and one bounded row/fact walk. */
.global k_compiler_cnst
.type k_compiler_cnst,@function
k_compiler_cnst:
    push rbx
    push rbp
    push r12
    push r13
    push r14
    push r15
    sub rsp,48
    mov rbp,[rip+0x7f06000e] /* lir_cnst_gen */
    inc rbp
    mov rax,[rip+0x7f060001]
    mov r12,[rip+0x7f060002]
    mov r13,rsi
    imul rdi,rdi,24
    imul r13,r13,24
    add r13,r12
    add r12,rdi
    mov r14,[rip+0x7f06000c] /* IR_KNOWN_AT */
    add r14,rax
    mov r15,[rip+0x7f06000d] /* IPS_FACT */
    add r15,rax
    mov rbx,[rip+0x7f060004]
    mov rcx,[rip+0x7f060003]
    inc rcx
    cmp rcx,rbx
    cmovg rcx,rbx
    mov [rsp+40],rcx /* lcn_known upper limit */
    mov qword ptr [rsp+24],1
    mov rdi,r12
.Lcn_alias:
    cmp rdi,r13
    jge .Lcn_row
    cmp byte ptr [rdi],34
    je .Lcn_has_alias
    add rdi,24
    jmp .Lcn_alias
.Lcn_has_alias:
    mov qword ptr [rsp+24],0
.Lcn_row:
    cmp r12,r13
    jge .Lcn_done
    mov rax,[r12]
    mov [rsp+8],rax
    movzx r10d,al
    mov rdx,[r12+8]
    mov [rsp+16],rdx
    shr rax,48
    movzx ecx,dl
    shl ecx,16
    or rax,rcx
    mov [rsp],rax /* dest */
    mov r9,rdx
    shr r9,8
    and r9d,0xffffff
    mov r8,-1 /* current row fact */
    cmp r10d,1
    je .Lcn_boundary
    cmp r10d,39
    je .Lcn_boundary
    cmp r10d,40
    je .Lcn_boundary
    cmp r10d,41
    je .Lcn_boundary
    cmp r10d,42
    je .Lcn_boundary
    cmp r10d,43
    jne .Lcn_move
.Lcn_boundary:
    inc rbp
.Lcn_move:
    cmp r10d,36
    jne .Lcn_local
    test r9,r9
    jle .Lcn_local
    cmp r9,[rsp+40]
    jg .Lcn_local
    mov r8,[r14+r9*8]
.Lcn_local:
    cmp qword ptr [rsp+24],1
    jne .Lcn_known
    cmp r10d,26
    je .Lcn_store
    cmp r10d,27
    jne .Lcn_known
    test r9,r9
    jle .Lcn_known
    cmp r9,4096
    jg .Lcn_known
    mov rcx,r9
    shl rcx,4
    cmp [r15+rcx],rbp
    jne .Lcn_known
    mov r8,[r15+rcx+8]
    jmp .Lcn_known
.Lcn_store:
    mov rax,[rsp]
    test rax,rax
    jle .Lcn_known
    cmp rax,4096
    jg .Lcn_known
    shl rax,4
    mov [r15+rax],rbp
    mov rcx,-1
    test r9,r9
    jle .Lcn_store_fact
    cmp r9,[rsp+40]
    jg .Lcn_store_fact
    mov rcx,[r14+r9*8]
.Lcn_store_fact:
    mov [r15+rax+8],rcx
.Lcn_known:
    test r8,r8
    js .Lcn_literal
    cmp r10d,36
    je .Lcn_rewrite_copy
    cmp r10d,27
    jne .Lcn_literal
.Lcn_rewrite_copy:
    xor eax,eax
    mov [rip+0x7f060005],rax
    mov rax,[rsp+8]
    sub rax,r10
    add rax,31
    mov [r12],rax
    lea rax,[r8+1]
    shl rax,8
    movzx ecx,byte ptr [rsp+16]
    or rax,rcx
    mov [r12+8],rax
.Lcn_literal:
    cmp r10d,31
    jne .Lcn_binary
    cmp byte ptr [rsp+10],0
    jne .Lcn_binary
    lea r8,[r9-1]
.Lcn_binary:
    cmp r10d,3
    jb .Lcn_write_fact
    cmp r10d,24
    ja .Lcn_write_fact
    test r9,r9
    jle .Lcn_write_fact
    cmp r9,rbx
    jg .Lcn_write_fact
    mov rdi,[r14+r9*8]
    test rdi,rdi
    js .Lcn_write_fact
    mov rax,[rsp+16]
    shr rax,32
    and eax,0xffffff
    test rax,rax
    jle .Lcn_write_fact
    cmp rax,rbx
    jg .Lcn_write_fact
    mov rsi,[r14+rax*8]
    test rsi,rsi
    js .Lcn_write_fact
    call .Lcn_fold
    cmp rax,16777214
    jae .Lcn_write_fact
    mov r8,rax
    xor ecx,ecx
    mov [rip+0x7f060005],rcx
    mov rdx,[rsp+8]
    and rdx,-16711681 /* clear flags, preserve all other row bits */
    sub rdx,r10
    add rdx,31
    mov [r12],rdx
    inc rax
    shl rax,8
    movzx ecx,byte ptr [rsp+16]
    or rax,rcx
    mov [r12+8],rax
.Lcn_write_fact:
    mov rdx,[rsp]
    test rdx,rdx
    jle .Lcn_next
    cmp rdx,rbx
    jg .Lcn_next
    cmp r10d,63
    ja .Lcn_next
    mov rax,288057151161630712
    bt rax,r10
    jnc .Lcn_next
    mov [r14+rdx*8],r8
.Lcn_next:
    add r12,24
    jmp .Lcn_row
.Lcn_done:
    mov [rip+0x7f06000e],rbp
    xor eax,eax
    add rsp,48
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
    ret
/* The only inputs admitted by the fact lattice are nonnegative 24-bit
 * constants, exactly as in the source fold. Shift semantics are modulo 64;
 * out-of-range shift counts and zero divisors retain their runtime rows. */
.Lcn_fold:
    mov rax,-1
    cmp r10d,11
    jae .Lcn_arithmetic
    cmp rdi,rsi
    cmp r10d,3
    je .Lcn_ne
    cmp r10d,4
    je .Lcn_eq
    cmp r10d,5
    je .Lcn_ne
    cmp r10d,6
    je .Lcn_eq
    cmp r10d,7
    je .Lcn_le
    cmp r10d,8
    je .Lcn_ge
    cmp r10d,9
    je .Lcn_lt
    cmp r10d,10
    je .Lcn_gt
    ret
.Lcn_ne:
    cmp rdi,rsi
    setne al
    movzx eax,al
    ret
.Lcn_eq:
    cmp rdi,rsi
    sete al
    movzx eax,al
    ret
.Lcn_le:
    cmp rdi,rsi
    setle al
    movzx eax,al
    ret
.Lcn_ge:
    cmp rdi,rsi
    setge al
    movzx eax,al
    ret
.Lcn_lt:
    cmp rdi,rsi
    setl al
    movzx eax,al
    ret
.Lcn_gt:
    cmp rdi,rsi
    setg al
    movzx eax,al
    ret
.Lcn_arithmetic:
    cmp r10d,11
    je .Lcn_or
    cmp r10d,12
    je .Lcn_xor
    cmp r10d,13
    je .Lcn_and
    cmp r10d,14
    je .Lcn_shl
    cmp r10d,15
    je .Lcn_sar
    cmp r10d,21
    je .Lcn_shr
    cmp r10d,16
    je .Lcn_add
    cmp r10d,22
    je .Lcn_add
    cmp r10d,17
    je .Lcn_sub
    cmp r10d,23
    je .Lcn_sub
    cmp r10d,18
    je .Lcn_mul
    cmp r10d,24
    je .Lcn_mul
    test rsi,rsi
    jle .Lcn_fold_no
    mov rax,rdi
    xor edx,edx
    div rsi
    cmp r10d,20
    cmove rax,rdx
    ret
.Lcn_or:
    mov rax,rdi
    or rax,rsi
    ret
.Lcn_xor:
    mov rax,rdi
    xor rax,rsi
    ret
.Lcn_and:
    mov rax,rdi
    and rax,rsi
    ret
.Lcn_shl:
    cmp rsi,63
    ja .Lcn_fold_no
    mov rcx,rsi
    mov rax,rdi
    shl rax,cl
    ret
.Lcn_sar:
    cmp rsi,63
    ja .Lcn_fold_no
    mov rcx,rsi
    mov rax,rdi
    sar rax,cl
    ret
.Lcn_shr:
    cmp rsi,63
    ja .Lcn_fold_no
    mov rcx,rsi
    mov rax,rdi
    shr rax,cl
    ret
.Lcn_add:
    lea rax,[rdi+rsi]
    ret
.Lcn_sub:
    mov rax,rdi
    sub rax,rsi
    ret
.Lcn_mul:
    mov rax,rdi
    imul rax,rsi
    ret
.Lcn_fold_no:
    mov rax,-1
    ret
.size k_compiler_cnst,.-k_compiler_cnst

/* Basic-block CSE. Four probes, exact key checks and generation semantics. */
.global k_compiler_cse
.type k_compiler_cse,@function
k_compiler_cse:
    xor eax,eax
    cmp rsi,rdi
    jle .Lcv_empty
    push rbx
    push rbp
    push r12
    push r13
    push r14
    push r15
    sub rsp,32
    mov r12,rdi
    mov r13,rsi
    mov r14,[rip+0x7f060002]
    mov r15,[rip+0x7f06000f] /* IR_CSE_AT */
    add r15,[rip+0x7f060001]
    mov rbp,[rip+0x7f060010] /* lir_cse_gen */
    inc rbp /* a fresh numbering generation for this invocation */
    mov [rsp+16],rbp /* global-load generation survives local stores */
    mov rbx,[rip+0x7f060004]
    mov rax,[rip+0x7f060011] /* ir_n */
    mov [rsp],rax
.Lcv_row:
    cmp r12,r13
    jge .Lcv_done
    mov rdi,r12
    imul rdi,rdi,24
    add rdi,r14
    mov r8,[rdi]
    mov r9,[rdi+8]
    movzx r11d,r8b
    cmp r11d,63
    ja .Lcv_next
    mov rax,1729540055451566086
    bt rax,r11
    jc .Lcv_boundary
    mov rax,166199288
    bt rax,r11
    jnc .Lcv_next
    mov rcx,r8
    shr rcx,48
    movzx eax,r9b
    shl eax,16
    or rcx,rax
    test rcx,rcx
    jle .Lcv_next
    cmp rcx,rbx
    jg .Lcv_next
    mov rsi,r9
    shr rsi,8
    and esi,0xffffff
    test rsi,rsi
    jz .Lcv_next
    movzx eax,r8b
    mov edx,r8d
    shr edx,8
    movzx edx,dl
    imul edx,edx,7
    add eax,edx
    mov edx,r8d
    shr edx,16
    movzx edx,dl
    imul edx,edx,13
    add eax,edx
    lea edx,[rsi+rsi*2]
    add eax,edx
    mov rdx,r9
    shr rdx,32
    and edx,0xffffff
    lea edx,[rdx+rdx*4]
    add eax,edx
    and eax,4095
    mov r10,-1 /* first vacant slot */
    xor esi,esi /* probe */
.Lcv_probe:
    mov edx,eax
    add edx,esi
    and edx,4095
    mov rcx,[r15+rdx*8]
    mov [rsp+8],ecx /* candidate row */
    shr rcx,32
    cmp r11d,29
    jne .Lcv_local_generation
    cmp rcx,[rsp+16]
    jmp .Lcv_generation_ready
.Lcv_local_generation:
    cmp rcx,rbp
.Lcv_generation_ready:
    jne .Lcv_vacant
    mov ecx,[rsp+8]
    cmp rcx,[rsp]
    jae .Lcv_probe_next
    imul rcx,rcx,24
    add rcx,r14
    mov rdx,[rcx]
    xor rdx,r8
    test edx,0xffffff
    jnz .Lcv_probe_next
    mov rdx,[rcx+8]
    xor rdx,r9
    shl rdx,8
    shr rdx,16 /* compare only 48 operand bits */
    test rdx,rdx
    jz .Lcv_hit
    jmp .Lcv_probe_next
.Lcv_vacant:
    test r10,r10
    cmovs r10,rdx
.Lcv_probe_next:
    inc esi
    cmp esi,4
    jb .Lcv_probe
    test r10,r10
    js .Lcv_next
    mov rdx,rbp
    cmp r11d,29
    cmove rdx,[rsp+16]
    shl rdx,32
    mov eax,r12d
    or rax,rdx
    mov [r15+r10*8],rax
    jmp .Lcv_next
.Lcv_hit:
    xor eax,eax
    mov [rip+0x7f060005],rax
    mov rax,[rcx]
    shr rax,48
    movzx edx,byte ptr [rcx+8]
    shl edx,16
    or rax,rdx
    shl rax,8
    movzx edx,r9b
    or rax,rdx
    mov [rdi+8],rax
    mov rax,-16711936 /* clear opcode and flag byte */
    and r8,rax
    or r8,36
    mov [rdi],r8
    jmp .Lcv_next
.Lcv_boundary:
    inc rbp
    cmp r11d,26
    je .Lcv_next
    cmp r11d,30
    je .Lcv_next
    mov [rsp+16],rbp
.Lcv_next:
    inc r12
    jmp .Lcv_row
.Lcv_done:
    mov [rip+0x7f060010],rbp
    xor eax,eax
    add rsp,32
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbp
    pop rbx
.Lcv_empty:
    ret
.size k_compiler_cse,.-k_compiler_cse
