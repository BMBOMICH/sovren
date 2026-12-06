.text
.global mp_fast_bridge
mp_fast_bridge:
    cmp $1, %eax
    je write_call
    cmp $60, %eax
    je exit_call
    cmp $231, %eax
    je exit_call
    cmp $318, %eax
    je entropy_call
unsupported:
    mov $-38, %rax
    ret
write_call:
    mov $0x2000004, %eax
    jmp kernel_call
exit_call:
    mov $0x2000001, %eax
kernel_call:
    syscall
    jnc done
    neg %rax
done:
    ret
entropy_call:
    cmp $256, %rsi
    ja unsupported
    test $-4, %edx
    jnz unsupported
    push %rsi
    mov $0x20001f4, %eax
    syscall
    jc entropy_error
    pop %rax
    ret
entropy_error:
    pop %rsi
    neg %rax
    ret
