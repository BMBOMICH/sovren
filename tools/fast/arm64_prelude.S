// ARM64 startup and print routines embedded by tools/fast/port_arm64.py.
// Layout is fixed: _start 0x00..0x23, print_str 0x24..0x73,
// print_int 0x74..0xf3.  The `bl main` word at 0x14 is patched by the
// compiler after the entry task is known.
.text
.global _start
_start:
    ldr x0, [sp]
    add x1, sp, #8
    sub sp, sp, #32
    str x0, [sp]
    str x1, [sp, #16]
    .word 0x94000000
    add sp, sp, #32
    mov x8, #93
    svc #0

print_str:
    mov x9, x0
    mov x2, #0
1:
    ldrb w3, [x9, x2]
    cbz w3, 2f
    add x2, x2, #1
    b 1b
2:
    mov x0, #1
    mov x1, x9
    mov x8, #64
    svc #0
    sub sp, sp, #16
    mov w3, #10
    strb w3, [sp]
    mov x0, #1
    mov x1, sp
    mov x2, #1
    mov x8, #64
    svc #0
    add sp, sp, #16
    ret

print_int:
    sub sp, sp, #64
    mov x9, sp
    add x9, x9, #63
    mov w10, #10
    strb w10, [x9]
    mov x2, #1
    mov x3, x0
    mov x4, #0
    cmp x3, #0
    b.ge 1f
    neg x3, x3
    mov x4, #1
1:
    mov x5, #10
2:
    udiv x6, x3, x5
    msub x7, x6, x5, x3
    add w7, w7, #48
    sub x9, x9, #1
    strb w7, [x9]
    add x2, x2, #1
    mov x3, x6
    cbnz x3, 2b
    cbz x4, 3f
    mov w7, #45
    sub x9, x9, #1
    strb w7, [x9]
    add x2, x2, #1
3:
    mov x0, #1
    mov x1, x9
    mov x8, #64
    svc #0
    add sp, sp, #64
    ret
