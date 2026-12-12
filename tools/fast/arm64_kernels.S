.arch armv8-a+crypto+crc
.text
.global sov_arm_copy
.global sov_arm_set
.global sov_arm_crc
.global sov_arm_crc_soft
.global sov_arm_sha
sov_arm_copy:
    bti c
    cmp x2,#0
    b.le 9f
    cmp x0,x1
    b.hi 4f
1:
    cmp x2,#32
    b.lo 2f
    ldp q0,q1,[x1],#32
    stp q0,q1,[x0],#32
    sub x2,x2,#32
    b 1b
2:
    cmp x2,#16
    b.lo 3f
    ldr q0,[x1],#16
    str q0,[x0],#16
    sub x2,x2,#16
3:
    cbz x2,9f
5:
    ldrb w3,[x1],#1
    strb w3,[x0],#1
    subs x2,x2,#1
    b.ne 5b
    b 9f
4:
    add x0,x0,x2
    add x1,x1,x2
6:
    cmp x2,#32
    b.lo 7f
    ldp q0,q1,[x1,#-32]!
    stp q0,q1,[x0,#-32]!
    sub x2,x2,#32
    b 6b
7:
    cmp x2,#16
    b.lo 8f
    ldr q0,[x1,#-16]!
    str q0,[x0,#-16]!
    sub x2,x2,#16
8:
    cbz x2,9f
10:
    ldrb w3,[x1,#-1]!
    strb w3,[x0,#-1]!
    subs x2,x2,#1
    b.ne 10b
9:
    mov x0,#0
    ret
sov_arm_set:
    bti c
    cmp x2,#0
    b.le 4f
    dup v0.16b,w1
1:
    cmp x2,#32
    b.lo 2f
    stp q0,q0,[x0],#32
    sub x2,x2,#32
    b 1b
2:
    cmp x2,#16
    b.lo 3f
    str q0,[x0],#16
    sub x2,x2,#16
3:
    cbz x2,4f
5:
    strb w1,[x0],#1
    subs x2,x2,#1
    b.ne 5b
4:
    mov x0,#0
    ret
sov_arm_crc:
    bti c
    cmp x2,#0
    b.le 4f
1:
    cmp x2,#8
    b.lo 2f
    ldr x3,[x1],#8
    crc32x w0,w0,x3
    sub x2,x2,#8
    b 1b
2:
    cbz x2,4f
3:
    ldrb w3,[x1],#1
    crc32b w0,w0,w3
    subs x2,x2,#1
    b.ne 3b
4:
    ret
sov_arm_crc_soft:
    bti c
    cmp x2,#0
    b.le 3f
    mov w5,#0x8320
    movk w5,#0xedb8,lsl #16
1:
    ldrb w3,[x1],#1
    eor w0,w0,w3
    mov w4,#8
2:
    and w3,w0,#1
    neg w3,w3
    and w3,w3,w5
    eor w0,w3,w0,lsr #1
    subs w4,w4,#1
    b.ne 2b
    subs x2,x2,#1
    b.ne 1b
3:
    ret
sov_arm_sha:
    bti c
    cmp x2,#0
    b.le 2f
    ldp q0,q1,[x0]
1:
    mov v16.16b,v0.16b
    mov v17.16b,v1.16b
    ld1 {v2.16b,v3.16b,v4.16b,v5.16b},[x1],#64
    rev32 v2.16b,v2.16b
    rev32 v3.16b,v3.16b
    rev32 v4.16b,v4.16b
    rev32 v5.16b,v5.16b
    ldr q6,[x3,#0]
    add v6.4s,v6.4s,v2.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v2.4s,v3.4s
    sha256su1 v2.4s,v4.4s,v5.4s
    ldr q6,[x3,#16]
    add v6.4s,v6.4s,v3.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v3.4s,v4.4s
    sha256su1 v3.4s,v5.4s,v2.4s
    ldr q6,[x3,#32]
    add v6.4s,v6.4s,v4.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v4.4s,v5.4s
    sha256su1 v4.4s,v2.4s,v3.4s
    ldr q6,[x3,#48]
    add v6.4s,v6.4s,v5.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v5.4s,v2.4s
    sha256su1 v5.4s,v3.4s,v4.4s
    ldr q6,[x3,#64]
    add v6.4s,v6.4s,v2.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v2.4s,v3.4s
    sha256su1 v2.4s,v4.4s,v5.4s
    ldr q6,[x3,#80]
    add v6.4s,v6.4s,v3.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v3.4s,v4.4s
    sha256su1 v3.4s,v5.4s,v2.4s
    ldr q6,[x3,#96]
    add v6.4s,v6.4s,v4.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v4.4s,v5.4s
    sha256su1 v4.4s,v2.4s,v3.4s
    ldr q6,[x3,#112]
    add v6.4s,v6.4s,v5.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v5.4s,v2.4s
    sha256su1 v5.4s,v3.4s,v4.4s
    ldr q6,[x3,#128]
    add v6.4s,v6.4s,v2.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v2.4s,v3.4s
    sha256su1 v2.4s,v4.4s,v5.4s
    ldr q6,[x3,#144]
    add v6.4s,v6.4s,v3.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v3.4s,v4.4s
    sha256su1 v3.4s,v5.4s,v2.4s
    ldr q6,[x3,#160]
    add v6.4s,v6.4s,v4.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v4.4s,v5.4s
    sha256su1 v4.4s,v2.4s,v3.4s
    ldr q6,[x3,#176]
    add v6.4s,v6.4s,v5.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    sha256su0 v5.4s,v2.4s
    sha256su1 v5.4s,v3.4s,v4.4s
    ldr q6,[x3,#192]
    add v6.4s,v6.4s,v2.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    ldr q6,[x3,#208]
    add v6.4s,v6.4s,v3.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    ldr q6,[x3,#224]
    add v6.4s,v6.4s,v4.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    ldr q6,[x3,#240]
    add v6.4s,v6.4s,v5.4s
    mov v7.16b,v0.16b
    sha256h q0,q1,v6.4s
    sha256h2 q1,q7,v6.4s
    add v0.4s,v0.4s,v16.4s
    add v1.4s,v1.4s,v17.4s
    subs x2,x2,#1
    b.ne 1b
    stp q0,q1,[x0]
2:
    ret
