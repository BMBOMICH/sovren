.intel_syntax noprefix
.text
.global p3_symbol_leaf
p3_symbol_leaf:
    mov rax, QWORD PTR [rip+p3_modules]
    test rax, rax
    jne p3_slow
    test rsi, rsi
    jle miss_early
    cmp rsi, 4
    jb short_prefix
    mov eax, DWORD PTR [rdi]
    imul eax, eax, -1640531535
    cmp rsi, 4
    jbe prefix_word_done
    movzx edx, BYTE PTR [rdi+4]
    imul edx, edx, -2048144777
    add eax, edx
prefix_word_done:
    shr eax, 18
    jmp prefix_done
short_prefix:
    movzx eax, BYTE PTR [rdi]
    cmp rsi, 1
    jbe prefix_done
    imul eax, eax, 131
    movzx edx, BYTE PTR [rdi+1]
    add eax, edx
    cmp rsi, 2
    jbe prefix_done
    imul eax, eax, 131
    movzx edx, BYTE PTR [rdi+2]
    add eax, edx
prefix_done:
    and eax, DWORD PTR [rip+p3_mask]
    shl eax, 4
    mov r10, QWORD PTR [rip+p3_table]
    add r10, rax
    mov r8, QWORD PTR [r10]
    test r8, r8
    je miss_early
    push rbx
    xor ebx, ebx
    mov r9d, DWORD PTR [r10+8]
    cmp rsi, 4
    jb byte_init
    cmp rsi, 8
    jae word_init
    mov eax, DWORD PTR [rdi]
    mov edx, DWORD PTR [rdi+rsi-4]
    rol edx, 13
    xor eax, edx
    xor eax, 5381
    movabs r11, 11400714819323198485
    imul rax, r11
    shr rax, 32
    jmp hash_done
word_init:
    mov eax, 5381
    xor ecx, ecx
    movabs r11, 11400714819323198485
word_loop:
    xor rax, QWORD PTR [rdi+rcx]
    imul rax, r11
    add rcx, 8
    lea rdx, [rcx+8]
    cmp rdx, rsi
    jbe word_loop
    jmp byte_test
byte_init:
    mov eax, 5381
    xor ecx, ecx
byte_test:
    cmp rcx, rsi
    jae avalanche
byte_loop:
    imul rax, rax, 33
    movzx edx, BYTE PTR [rdi+rcx]
    add rax, rdx
    inc rcx
    cmp rcx, rsi
    jb byte_loop
avalanche:
    mov rdx, rax
    shr rdx, 33
    xor rax, rdx
    movabs r11, 14029467366897019727
    imul rax, r11
    mov rdx, rax
    shr rdx, 29
    xor eax, edx
hash_done:
    mov r10d, eax
    and eax, r9d
probe:
    mov ecx, eax
    shl rcx, 4
    add rcx, r8
    mov r11, QWORD PTR [rcx]
    cmp r11, rdi
    je same_pointer
    test r11, r11
    je miss
    mov edx, DWORD PTR [rcx+8]
    xor edx, r10d
    test edx, -256
    jne next
    cmp rsi, 254
    ja long_length
    cmp BYTE PTR [rcx+8], sil
    jne next
    jmp compare_init
same_pointer:
    cmp rsi, 254
    ja long_length
    cmp BYTE PTR [rcx+8], sil
    jne next
    mov eax, DWORD PTR [rcx+12]
    pop rbx
    ret
long_length:
    mov edx, DWORD PTR [rcx+12]
    shl rdx, 4
    add rdx, QWORD PTR [rip+p3_names]
    cmp DWORD PTR [rdx+8], esi
    jne next
    cmp r11, rdi
    je hit
compare_init:
    cmp rsi, 8
    jb compare_short
    xor edx, edx
compare_words:
    mov rcx, QWORD PTR [rdi+rdx]
    cmp rcx, QWORD PTR [r11+rdx]
    jne next
    add rdx, 8
    lea rcx, [rdx+8]
    cmp rcx, rsi
    jb compare_words
    mov rcx, QWORD PTR [rdi+rsi-8]
    cmp rcx, QWORD PTR [r11+rsi-8]
    jne next
    jmp hit
compare_short:
    cmp rsi, 4
    jb compare_bytes_init
    mov ecx, DWORD PTR [rdi]
    cmp ecx, DWORD PTR [r11]
    jne next
    mov ecx, DWORD PTR [rdi+rsi-4]
    cmp ecx, DWORD PTR [r11+rsi-4]
    jne next
    jmp hit
compare_bytes_init:
    xor edx, edx
compare:
    movzx ecx, BYTE PTR [rdi+rdx]
    cmp cl, BYTE PTR [r11+rdx]
    jne next
    inc rdx
    cmp rdx, rsi
    jb compare
hit:
    shl rax, 4
    mov eax, DWORD PTR [r8+rax+12]
    pop rbx
    ret
next:
    inc ebx
    add eax, ebx
    and eax, r9d
    jmp probe
miss:
    pop rbx
miss_early:
    xor eax, eax
    ret
