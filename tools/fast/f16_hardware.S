# Inline kernels. RAX is an IEEE binary64 carrier (pack) or u16 bits (widen).
# Preserve integer scratch registers; CPUID + XGETBV guard all AVX/F16C bytes.
.section .text.pack,"ax"
.global f16_pack
f16_pack:
    push %rbx
    push %rcx
    push %rdx
    push %r8
    push %r9
    push %r10
    mov %rax,%r8
    mov $1,%eax
    cpuid
    and $0x38000000,%ecx
    cmp $0x38000000,%ecx
    jne .Lsoftware
    xor %ecx,%ecx
    xgetbv
    and $6,%eax
    cmp $6,%eax
    jne .Lsoftware
    movq %r8,%xmm0
    cvtsd2ss %xmm0,%xmm0
    cvtss2sd %xmm0,%xmm1
    movd %xmm0,%ecx
    test $1,%ecx
    jnz .Lhardware
    movq %xmm1,%rax
    mov %r8,%rdx
    shl $1,%rax
    shl $1,%rdx
    cmp %rdx,%rax
    je .Lhardware
    ja .Labove
    or $1,%ecx
    jmp .Lhardware
.Labove:
    sub $1,%ecx
.Lhardware:
    movd %ecx,%xmm0
    vcvtps2ph $0,%xmm0,%xmm0
    vmovd %xmm0,%eax
    and $65535,%eax
    vzeroupper
    jmp .Lpack_done
.Lsoftware:
    mov %r8,%r9
    shr $48,%r9
    and $32768,%r9d
    mov %r8,%rax
    movabs $0x000fffffffffffff,%rdx
    and %rdx,%rax
    shr $52,%r8
    and $2047,%r8d
    cmp $2047,%r8d
    je .Lspecial
    sub $1023,%r8d
    cmp $15,%r8d
    jg .Linfinity
    cmp $-25,%r8d
    jl .Lzero
    bts $52,%rax
    mov $42,%ecx
    xor %r10d,%r10d
    cmp $-14,%r8d
    jl .Lsubnormal
    lea 14(%r8),%r10d
    shl $10,%r10d
    jmp .Lround
.Lsubnormal:
    mov $28,%ecx
    sub %r8d,%ecx
.Lround:
    mov %rax,%r8
    shr %cl,%r8
    and $1,%r8d
    dec %ecx
    mov $1,%edx
    shl %cl,%rdx
    dec %rdx
    add %r8,%rdx
    add %rdx,%rax
    inc %ecx
    shr %cl,%rax
    add %r10,%rax
    or %r9,%rax
    jmp .Lpack_done
.Lspecial:
    test %rax,%rax
    jz .Linfinity
    mov $0x7e00,%eax
    or %r9,%rax
    jmp .Lpack_done
.Linfinity:
    mov $0x7c00,%eax
    or %r9,%rax
    jmp .Lpack_done
.Lzero:
    mov %r9,%rax
.Lpack_done:
    pop %r10
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    pop %rbx
    ret
.section .text.widen,"ax"
.global f16_widen
f16_widen:
    push %rcx
    push %rdx
    push %r8
    push %r9
    mov %rax,%r9
    and $32768,%r9d
    shl $48,%r9
    mov %eax,%edx
    and $1023,%eax
    shr $10,%edx
    and $31,%edx
    test %edx,%edx
    jz .Lwiden_sub
    cmp $31,%edx
    je .Lwiden_special
    add $1008,%edx
    shl $52,%rdx
    shl $42,%rax
    or %rdx,%rax
    jmp .Lwiden_done
.Lwiden_special:
    shl $42,%rax
    movabs $0x7ff0000000000000,%rdx
    or %rdx,%rax
    jmp .Lwiden_done
.Lwiden_sub:
    test %eax,%eax
    jz .Lwiden_done
    bsr %rax,%rcx
    lea 999(%rcx),%edx
    shl $52,%rdx
    mov $1,%r8d
    shl %cl,%r8
    sub %r8,%rax
    neg %ecx
    add $52,%ecx
    shl %cl,%rax
    or %rdx,%rax
.Lwiden_done:
    or %r9,%rax
    pop %r9
    pop %r8
    pop %rdx
    pop %rcx
    ret
.section .note.GNU-stack,"",@progbits
