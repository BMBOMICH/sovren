# Native register scans used by the self-hosted compiler. No runtime assembler.
# local_update follows p3_local_update: one local, decimal integers and operators.
# divisor_magic is floor(2^(64+floor(log2(d)))/d) for 2 <= d < 2^32;
# the complete Sovren implementation handles other divisors.
.intel_syntax noprefix
.text
.global local_update
local_update:
    push rbx
    push r12
    push r13
    push r14
    push r15
    mov rax, QWORD PTR [rip+p3_src]
    lea r12, [rax+rdi]
    lea r13, [rax+rsi]
    mov r15, QWORD PTR [rip+p3_cls]
    mov rbx, r12
header_word:
    cmp rbx, r13
    jae header_end
    movzx eax, BYTE PTR [rbx]
    cmp BYTE PTR [r15+rax], 1
    jne header_end
    inc rbx
    jmp header_word
header_end:
    mov r14, rbx
    sub r14, r12
    je false
header_space:
    cmp rbx, r13
    jae false
    movzx eax, BYTE PTR [rbx]
    cmp BYTE PTR [r15+rax], 3
    jne header_colon
    inc rbx
    jmp header_space
header_colon:
    cmp al, 58
    jne false
    mov rdi, r12
    mov rsi, r14
    call p3_loc_find
    test rax, rax
    js false
    mov rdi, QWORD PTR [rip+p3_ops]
next:
    inc rbx
body:
    cmp rbx, r13
    jae true
    movzx eax, BYTE PTR [rbx]
    cmp al, 35
    je true
    cmp BYTE PTR [rdi+rax], 1
    je next
    cmp BYTE PTR [r15+rax], 1
    jne false
    xor ecx, ecx
compare:
    cmp rcx, r14
    jae name_end
    lea rdx, [rbx+rcx]
    cmp rdx, r13
    jae false
    movzx eax, BYTE PTR [r12+rcx]
    cmp al, BYTE PTR [rdx]
    jne false
    inc rcx
    jmp compare
name_end:
    add rbx, r14
    cmp rbx, r13
    jae true
    movzx eax, BYTE PTR [rbx]
    cmp BYTE PTR [r15+rax], 1
    je false
name_space:
    cmp BYTE PTR [r15+rax], 3
    jne name_call
    inc rbx
    cmp rbx, r13
    jae true
    movzx eax, BYTE PTR [rbx]
    jmp name_space
name_call:
    cmp al, 40
    je false
    jmp body
false:
    xor eax, eax
    jmp done
true:
    mov eax, 1
done:
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    ret
.global divisor_magic
divisor_magic:
    cmp rdi, 1
    jle p3_dmg_slow
    mov rax, rdi
    shr rax, 32
    jne p3_dmg_slow
    bsr rcx, rdi
    mov edx, 1
    shl rdx, cl
    xor eax, eax
    cmp rdx, rdi
    je divisor_done
    div rdi
divisor_done:
    ret
