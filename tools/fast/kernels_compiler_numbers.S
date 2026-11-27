/* Bounded decimal readers. No value/result cache; exact modulo-2^64 digits. */
.intel_syntax noprefix
.text
.global k_compiler_numat
.type k_compiler_numat,@function
k_compiler_numat:
    mov r8,[rip+0x7f060015] /* src */
    xor eax,eax
.Lnat_loop:
    cmp rdi,rsi
    jge .Lnat_done
    movzx ecx,byte ptr [r8+rdi]
    sub ecx,48
    cmp ecx,9
    ja .Lnat_done
    lea rax,[rax+rax*4]
    lea rax,[rcx+rax*2]
    inc rdi
    jmp .Lnat_loop
.Lnat_done:
    ret
.size k_compiler_numat,.-k_compiler_numat

.global k_compiler_numlen
.type k_compiler_numlen,@function
k_compiler_numlen:
    mov r8,[rip+0x7f060015] /* src */
    mov r9,rdi
.Lnlen_loop:
    cmp rdi,rsi
    jge .Lnlen_done
    movzx ecx,byte ptr [r8+rdi]
    sub ecx,48
    cmp ecx,9
    ja .Lnlen_done
    inc rdi
    jmp .Lnlen_loop
.Lnlen_done:
    mov rax,rdi
    sub rax,r9
    ret
.size k_compiler_numlen,.-k_compiler_numlen

.global k_compiler_numscan
.type k_compiler_numscan,@function
k_compiler_numscan:
    mov r8,[rip+0x7f060015] /* src */
    xor eax,eax
.Lnscan_loop:
    cmp rdi,rsi
    jge .Lnscan_done
    movzx ecx,byte ptr [r8+rdi]
    sub ecx,48
    cmp ecx,9
    ja .Lnscan_done
    lea rax,[rax+rax*4]
    lea rax,[rcx+rax*2]
    inc rdi
    jmp .Lnscan_loop
.Lnscan_done:
    mov [rip+0x7f060016],rdi /* ep */
    ret
.size k_compiler_numscan,.-k_compiler_numscan

.global k_compiler_fnumlen
.type k_compiler_fnumlen,@function
k_compiler_fnumlen:
    cmp rdi, rsi
    jge .Lfnum_non_numeric
    mov rax, QWORD PTR [rip+0x7f060015]
    movzx eax, BYTE PTR [rax+rdi]
    sub eax, 48
    cmp eax, 9
    jbe .Lfnum_numeric
.Lfnum_non_numeric:
    xor eax, eax
    ret
.Lfnum_numeric:
    mov r8,[rip+0x7f060015] /* src */
    mov r9,rdi
    xor r10d,r10d
.Lfn_integer:
    cmp rdi,rsi
    jge .Lfn_done
    movzx edx,byte ptr [r8+rdi]
    sub edx,48
    cmp edx,9
    ja .Lfn_dot
    inc rdi
    jmp .Lfn_integer
.Lfn_dot:
    cmp byte ptr [r8+rdi],46
    jne .Lfn_exponent
    mov r10d,1
    inc rdi
.Lfn_fraction:
    cmp rdi,rsi
    jge .Lfn_done
    movzx edx,byte ptr [r8+rdi]
    sub edx,48
    cmp edx,9
    ja .Lfn_exponent
    inc rdi
    jmp .Lfn_fraction
.Lfn_exponent:
    movzx edx,byte ptr [r8+rdi]
    or edx,32
    cmp edx,101
    jne .Lfn_done
    mov r10d,1
    lea r11,[rdi+1]
    cmp r11,rsi
    jge .Lfn_done
    movzx edx,byte ptr [r8+r11]
    cmp edx,43
    je .Lfn_sign
    cmp edx,45
    jne .Lfn_exp_start
.Lfn_sign:
    inc r11
.Lfn_exp_start:
    mov rcx,r11
.Lfn_exp_loop:
    cmp r11,rsi
    jge .Lfn_exp_done
    movzx edx,byte ptr [r8+r11]
    sub edx,48
    cmp edx,9
    ja .Lfn_exp_done
    inc r11
    jmp .Lfn_exp_loop
.Lfn_exp_done:
    cmp r11,rcx
    cmovne rdi,r11
.Lfn_done:
    xor eax,eax
    test r10d,r10d
    jz .Lfn_return
    mov rax,rdi
    sub rax,r9
.Lfn_return:
    ret
.size k_compiler_fnumlen,.-k_compiler_fnumlen
