# Parser/prelude ABI: append receives (rsi=bytes, rdx=count).
# Both flush and the direct-write path retry EINTR and partial writes.
# Hard failure exits 76; runtime images route through _sov_exit for wiping.
.intel_syntax noprefix
.text
.global sov_print_append, sov_print_flush, sov_print_failure_call
sov_print_append:
    test rdx, rdx
    jz .Lreturn
    cmp rdx, 8192
    ja .Ldirect
    push rsi
    push rdx
    .byte 0x4c,0x8b,0x0d
.Lcell0: .long 0x7f000001
    test r9, r9
    jnz .Lready
    xor edi, edi
    mov esi, 12288
    mov edx, 3
    mov r10d, 34
    mov r8, -1
    xor r9d, r9d
    mov eax, 9
    syscall
    test rax, rax
    js .Lnomap
    .byte 0x48,0x89,0x05
.Lcell1: .long 0x7f000002
    mov r9, rax
.Lready:
    mov r8, [r9+8192]
    mov ecx, 8192
    sub rcx, r8
    cmp rcx, [rsp]
    jae .Lcopy
    call .Lflush
    xor r8d, r8d
    .byte 0x4c,0x8b,0x0d
.Lcell2: .long 0x7f000003
.Lcopy:
    pop rdx
    pop rsi
    lea rdi, [r9+r8]
    lea rcx, [r8+rdx]
    mov [r9+8192], rcx
    mov rcx, rdx
    rep movsb
.Lreturn:
    ret
.Lnomap:
    pop rdx
    pop rsi
.Ldirect:
    call .Lflush
    jmp .Lwrite_all
sov_print_flush:
.Lflush:
    push rsi
    push rdx
    .byte 0x4c,0x8b,0x0d
.Lcell3: .long 0x7f000004
    test r9, r9
    jz .Lflushed
    mov rdx, [r9+8192]
    test rdx, rdx
    jz .Lflushed
    mov rsi, r9
    call .Lwrite_all
    mov qword ptr [r9+8192], 0
.Lflushed:
    pop rdx
    pop rsi
    ret
.Lwrite_all:
    test rdx, rdx
    jz .Lwritten
.Lretry:
    mov edi, 1
    mov eax, 1
    syscall
    cmp rax, -4
    je .Lretry
    test rax, rax
    jle .Lfailure
    add rsi, rax
    sub rdx, rax
    jnz .Lretry
.Lwritten:
    ret
.Lfailure:
    mov edi, 76
sov_print_failure_call:
    .byte 0x0f,0x1f,0x44,0x00,0x00
    mov eax, 231
    syscall
    ud2
