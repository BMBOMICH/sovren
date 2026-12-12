/* Bounded reachability names. Exact rotates, packed buckets and live cells. */
.intel_syntax noprefix
.text
.global k_compiler_dceword
.type k_compiler_dceword,@function
k_compiler_dceword:
    mov r8,[rip+0x7f060015] /* src */
    mov r9,[rip+0x7f060017] /* cls */
    mov r10,rdi
    mov eax,5381
.Ldw_loop:
    cmp rdi,rsi
    jge .Ldw_done
    movzx edx,byte ptr [r8+rdi]
    cmp byte ptr [r9+rdx],1
    jne .Ldw_done
    rol rax,6
    xor rax,rdx
    inc rdi
    jmp .Ldw_loop
.Ldw_done:
    mov [rip+0x7f060016],rdi /* ep */
    sub rdi,r10
    shl rdi,17
    xor rax,rdi
    mov rdx,rax
    shr rdx,29
    xor rax,rdx
    and eax,16383
    ret
.size k_compiler_dceword,.-k_compiler_dceword

.global k_compiler_dceslot
.type k_compiler_dceslot,@function
k_compiler_dceslot:
    mov eax,5381
    xor ecx,ecx
.Ldceslot_loop:
    cmp rcx,rsi
    jge .Ldceslot_done
    movzx edx,byte ptr [rdi+rcx]
    rol rax,6
    xor rax,rdx
    inc rcx
    jmp .Ldceslot_loop
.Ldceslot_done:
    shl rsi,17
    xor rax,rsi
    mov rdx,rax
    shr rdx,29
    xor rax,rdx
    and eax,16383
    ret
.size k_compiler_dceslot,.-k_compiler_dceslot

.global k_compiler_dcefind
.type k_compiler_dcefind,@function
k_compiler_dcefind:
    mov r8,[rip+0x7f060001] /* arena */
    mov r9,[rip+0x7f060018] /* DCE_HASH */
    add r8,r9
    xor r10d,r10d
.Ldcefind_probe:
    lea rax,[rdi+r10]
    and eax,16383
    shl rax,5
    lea rcx,[r8+rax]
    mov rax,[rcx+8]
    test rax,rax
    jz .Ldcefind_empty
    cmp rax,rdx
    jne .Ldcefind_next
    mov rax,[rcx]
    cmp rax,rsi
    je .Ldcefind_hit
    xor r11d,r11d
.Ldcefind_eq8:
    lea rcx,[r11+8]
    cmp rcx,rdx
    ja .Ldcefind_tail
    mov rcx,[rax+r11]
    cmp rcx,[rsi+r11]
    jne .Ldcefind_next
    add r11,8
    jmp .Ldcefind_eq8
.Ldcefind_tail:
    cmp r11,rdx
    jae .Ldcefind_hit
    movzx ecx,byte ptr [rax+r11]
    cmp cl,[rsi+r11]
    jne .Ldcefind_next
    inc r11
    jmp .Ldcefind_tail
.Ldcefind_next:
    inc r10
    cmp r10,256
    jb .Ldcefind_probe
.Ldcefind_absent:
    mov rax,-1
    ret
.Ldcefind_empty:
    jmp .Ldcefind_absent
.Ldcefind_hit:
    lea rax,[rdi+r10]
    and eax,16383
    ret
.size k_compiler_dcefind,.-k_compiler_dcefind

.global k_compiler_dceput
.type k_compiler_dceput,@function
k_compiler_dceput:
    mov r8,[rip+0x7f060001] /* arena */
    mov r9,[rip+0x7f060018] /* DCE_HASH */
    add r8,r9
    mov r9,[rip+0x7f060001]
    add r9,[rip+0x7f060019] /* DCE_IDS */
    xor r10d,r10d
.Ldceput_probe:
    lea rax,[rdi+r10]
    and eax,16383
    shl rax,5
    lea rcx,[r8+rax]
    mov rax,[rcx+8]
    test rax,rax
    jz .Ldceput_empty
    cmp rax,rdx
    jne .Ldceput_next
    mov rax,[rcx]
    cmp rax,rsi
    je .Ldceput_hit
    xor r11d,r11d
.Ldceput_eq8:
    lea rcx,[r11+8]
    cmp rcx,rdx
    ja .Ldceput_tail
    mov rcx,[rax+r11]
    cmp rcx,[rsi+r11]
    jne .Ldceput_next
    add r11,8
    jmp .Ldceput_eq8
.Ldceput_tail:
    cmp r11,rdx
    jae .Ldceput_hit
    movzx ecx,byte ptr [rax+r11]
    cmp cl,[rsi+r11]
    jne .Ldceput_next
    inc r11
    jmp .Ldceput_tail
.Ldceput_next:
    inc r10
    cmp r10,256
    jb .Ldceput_probe
.Ldceput_absent:
    mov rax,-1
    ret
.Ldceput_empty:
    mov [rcx],rsi
    mov [rcx+8],rdx
    mov qword ptr [rcx+16],0
    mov qword ptr [rcx+24],0
    mov r11d,[r9]
    lea rax,[rdi+r10]
    and eax,16383
    mov [r9+r11*4+4],eax
    inc r11d
    mov [r9],r11d
    ret
.Ldceput_hit:
    lea rax,[rdi+r10]
    and eax,16383
    ret
.size k_compiler_dceput,.-k_compiler_dceput
