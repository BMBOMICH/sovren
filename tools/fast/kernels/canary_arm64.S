.text
.p2align 2
.global sov_canary_seed
.global sov_canary_slot
sov_canary_seed:
    .inst 0xd503245f                 // bti c
    // x0 is the original kernel stack, before _start reserves arguments.
    ldr x1, [x0]
    add x1, x0, x1, lsl #3
    add x1, x1, #16
.Lenv:
    ldr x2, [x1], #8
    cbnz x2, .Lenv
.Laux:
    ldr x2, [x1]
    cbz x2, .Lfail
    cmp x2, #25
    b.eq .Lfound
    add x1, x1, #16
    b .Laux
.Lfound:
    ldr x2, [x1, #8]
    cbz x2, .Lfail
    ldr x2, [x2]
sov_canary_slot:
    // ADRP x9,#0 ; ADD x9,x9,#0. Normal PIE data relocations patch both.
    .inst 0x90000009
    .inst 0x91000129
    str x2, [x9]
    ret
.Lfail:
    brk #0
