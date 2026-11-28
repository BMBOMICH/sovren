.intel_syntax noprefix
.text
.global aes_parallel
.type aes_parallel,@function
aes_parallel:
    # Context, input, output, block count. A scalar fallback follows this
    # prefix in the compiler image and retains overlapping-buffer behavior.
    endbr64
    cmp rcx,8
    jl aes_scalar
    movzx r8d,byte ptr [rdi]
    cmp r8d,10
    je .Lrounds
    cmp r8d,12
    je .Lrounds
    cmp r8d,14
    jne aes_scalar
.Lrounds:
    # Forward overlap cannot read future input ahead of the scalar stores.
    cmp rdx,rsi
    jbe .Lkeyguard
    mov r9,rdx
    sub r9,rsi
    shr r9,4
    cmp r9,rcx
    jb aes_scalar
.Lkeyguard:
    # Also decline a destination which can mutate the context between blocks.
    cmp rdx,rdi
    jb .Lbeforekey
    mov r9,rdx
    sub r9,rdi
    cmp r9,256
    jb aes_scalar
    jmp .Ldispatch
.Lbeforekey:
    mov r9,rdi
    sub r9,rdx
    shr r9,4
    cmp r9,rcx
    jb aes_scalar
.Ldispatch:
    cmp r8d,10
    jne .Lbatch
    test dil,15
    jnz .Lbatch
    jmp .Lsix_setup
.p2align 4
.Lbatch:
    movdqu xmm8,[rdi+16]
.irp reg,0,1,2,3,4,5,6,7
    movdqu xmm\reg,[rsi+16*\reg]
    pxor xmm\reg,xmm8
.endr
    lea r10,[rdi+32]
    lea r9d,[r8d-1]
.p2align 4
.Lround:
    movdqu xmm8,[r10]
.irp reg,0,1,2,3,4,5,6,7
    aesenc xmm\reg,xmm8
.endr
    add r10,16
    dec r9d
    jnz .Lround
    movdqu xmm8,[r10]
.irp reg,0,1,2,3,4,5,6,7
    aesenclast xmm\reg,xmm8
    movdqu [rdx+16*\reg],xmm\reg
.endr
    add rsi,128
    add rdx,128
    sub rcx,8
    cmp rcx,8
    jae .Lbatch
    test rcx,rcx
    jnz aes_scalar
    # The previous public hardware entry returns this schedule position.
    mov rax,r10
    ret
.Lsix_setup:
.irp reg,6,7,8,9,10,11,12,13,14,15
    movdqu xmm\reg,[rdi+16*(\reg-4)]
.endr
.p2align 4
.Lsix:
.irp reg,0,1,2,3,4,5
    movdqu xmm\reg,[rsi+16*\reg]
    pxor xmm\reg,[rdi+16]
.endr
.irp key,6,7,8,9,10,11,12,13,14
.irp reg,0,1,2,3,4,5
    aesenc xmm\reg,xmm\key
.endr
.endr
.irp reg,0,1,2,3,4,5
    aesenclast xmm\reg,xmm15
    movdqu [rdx+16*\reg],xmm\reg
.endr
    add rsi,96
    add rdx,96
    sub rcx,6
    cmp rcx,6
    jae .Lsix
    test rcx,rcx
    jnz aes_scalar
    lea rax,[rdi+176]
    ret
aes_scalar:
.size aes_parallel,.-aes_parallel
.section .note.GNU-stack,"",@progbits
