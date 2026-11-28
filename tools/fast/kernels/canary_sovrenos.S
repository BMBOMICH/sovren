/* SovrenOS has no process auxv or getrandom service. Require CPU entropy;
 * absence or repeated RDRAND failure traps before any protected frame runs. */
.text
.global sov_seed
.global sov_canary_slot
sov_seed:
    endbr64
    push %rbx
    mov $1, %eax
    cpuid
    bt $30, %ecx
    jnc .Lfail
    mov $10, %ecx
.Lretry:
    rdrand %rax
    jc .Lok
    dec %ecx
    jnz .Lretry
.Lfail:
    ud2
.Lok:
    .byte 0x48,0x89,0x05
sov_canary_slot:
    .long 0
    pop %rbx
    ret
.section .note.GNU-stack,"",@progbits
