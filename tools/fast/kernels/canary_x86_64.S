.intel_syntax noprefix
.text
.global sov_canary_seed
.global sov_canary_slot
sov_canary_seed:
    endbr64
    # Called before any function prologue: [rsp+8] is kernel argc.
    mov rax, [rsp+8]
    lea rcx, [rsp+rax*8+24]
.Lenv:
    mov rax, [rcx]
    add rcx, 8
    test rax, rax
    jne .Lenv
.Laux:
    mov rax, [rcx]
    test rax, rax
    je .Lfail
    cmp rax, 25
    je .Lfound
    add rcx, 16
    jmp .Laux
.Lfound:
    mov rax, [rcx+8]
    test rax, rax
    je .Lfail
    mov rax, [rax]
    # mov [rip+disp32],rax; the normal PIE data relocation owns disp32.
    .byte 0x48, 0x89, 0x05
sov_canary_slot:
    .long 0
    call .Lseal
    ret
.Lfail:
    ud2
.global sov_canary_seal
sov_canary_seal:
.Lseal:
    ret
