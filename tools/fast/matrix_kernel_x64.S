.intel_syntax noprefix
.text
.global sov_matrix_scalar_start, sov_matrix_scalar_end
sov_matrix_scalar_start:
    push rbx
    push r12
    push r13
    push r14
    push r15
    mov rbx,rdi
    mov rdi,rsi
    mov r15,rcx
    lea r14,[rcx*8]
    mov r12,rcx
.Lrow:
    mov rsi,rdi
    mov r13,r15
.Lcol:
    mov r8,rbx
    mov r9,rsi
    mov r10,r15
    xor r11d,r11d
.Ldot:
    mov rax,[r8]
    imul rax,[r9]
    jno .Lproduct_ok
    ud2
.Lproduct_ok:
    add r11,rax
    jno .Lsum_ok
    ud2
.Lsum_ok:
    add r8,8
    add r9,r14
    dec r10
    jnz .Ldot
    mov [rdx],r11
    add rdx,8
    add rsi,8
    dec r13
    jnz .Lcol
    add rbx,r14
    dec r12
    jnz .Lrow
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    xor eax,eax
sov_matrix_scalar_end:
