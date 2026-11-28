.text
.globl k_exp_fma
.type k_exp_fma,@function
# Input/output xmm0, binary64; caller proves |x| <= 700 and FMA+AVX state.
# All constants are local RX data, so the copied kernel has no relocations.
k_exp_fma:
    endbr64
    vmovapd %xmm0,%xmm1
    vmulsd .Linvln2_32(%rip),%xmm0,%xmm2
    vaddsd .Lshift(%rip),%xmm2,%xmm2
    vsubsd .Lshift(%rip),%xmm2,%xmm3
    vmovq %xmm2,%rax
    movabsq $4843621399236968448,%rcx
    subq %rcx,%rax
    vfnmadd231sd .Lln2_32_hi(%rip),%xmm3,%xmm1
    vfnmadd231sd .Lln2_32_lo(%rip),%xmm3,%xmm1
    vmulsd %xmm1,%xmm1,%xmm2
    vmulsd %xmm2,%xmm2,%xmm3
    vmovsd .Lone_sixth(%rip),%xmm4
    vfmadd213sd .Lhalf(%rip),%xmm1,%xmm4
    vmovsd .Lone_120(%rip),%xmm5
    vfmadd213sd .Lone_24(%rip),%xmm1,%xmm5
    vfmadd231sd .Lone_720(%rip),%xmm2,%xmm5
    vaddsd .Lone(%rip),%xmm1,%xmm0
    vfmadd231sd %xmm2,%xmm4,%xmm0
    vfmadd231sd %xmm3,%xmm5,%xmm0
    movq %rax,%rcx
    andl $31,%eax
    leaq .Lexp2(%rip),%rdx
    vmulsd (%rdx,%rax,8),%xmm0,%xmm0
    sarq $5,%rcx
    shlq $52,%rcx
    vmovq %xmm0,%rax
    addq %rcx,%rax
    vmovq %rax,%xmm0
    ret
.balign 8
.Linvln2_32: .quad 4631694138158056190
.Lshift: .quad 4843621399236968448
.Lln2_32_hi: .quad 4581900536174870528
.Lln2_32_lo: .quad 4438924082284149878
.Lone_sixth: .quad 4595172819793696085
.Lhalf: .quad 4602678819172646912
.Lone_120: .quad 4575957461383581969
.Lone_24: .quad 4586165620538955093
.Lone_720: .quad 4564047942368979991
.Lone: .quad 4607182418800017408
.Lexp2:
.quad 4607182418800017408,4607281034790536564,4607381810190059791,4607484792283487057
.quad 4607590029391122811,4607697570891348394,4607807467243790904,4607919770012999393
.quad 4608034531892639509,4608151806730217931,4608271649552348194,4608394116590569773
.quad 4608519265307732519,4608647154424958850,4608777843949196329,4608911395201373573
.quad 4609047870845172685,4609187334916431732,4609329852853191047,4609475491526397459
.quad 4609624319271280859,4609776405919417829,4609931822831497360,4610090642930804061
.quad 4610252940737434541,4610418792403263047,4610588275747672732,4610761470294069353
.quad 4610938457307194503,4611119319831255903,4611304142728892634,4611493012720993600
.size k_exp_fma,.-k_exp_fma

.globl k_sin_fma
.type k_sin_fma,@function
# SysV integer ABI: rdi=input bits, rsi=observable quadrant cell; rax=result.
# Caller gates FMA/AVX OS state and |x| <= 3pi/4's exact dispatch edge.
k_sin_fma:
    endbr64
    movq %rdi,%rax
    movabsq $9223372036854775807,%rcx
    andq %rdi,%rcx
    jz .Lsin_return
    vmovq %rdi,%xmm0
    movabsq $4605249457297304854,%rdx
    cmpq %rdx,%rcx
    jbe .Lsin_qzero
    xorl %r8d,%r8d
    testq %rdi,%rdi
    js .Lsin_qnegative
    vsubsd .Lpio2h1(%rip),%xmm0,%xmm0
    vsubsd .Lpio2h2(%rip),%xmm0,%xmm0
    vsubsd .Lpio2h3(%rip),%xmm0,%xmm0
    movq $1,(%rsi)
    jmp .Lsin_cosine
.Lsin_qnegative:
    vaddsd .Lpio2h1(%rip),%xmm0,%xmm0
    vaddsd .Lpio2h2(%rip),%xmm0,%xmm0
    vaddsd .Lpio2h3(%rip),%xmm0,%xmm0
    movq $-1,(%rsi)
    movabsq $0x8000000000000000,%r8
.Lsin_cosine:
    vmulsd %xmm0,%xmm0,%xmm1
    vmulsd %xmm1,%xmm1,%xmm2
    vmulsd %xmm2,%xmm2,%xmm3
    vmovsd .Lcos0(%rip),%xmm4
    vfmadd231sd .Lcos1(%rip),%xmm1,%xmm4
    vmovsd .Lcos2(%rip),%xmm5
    vfmadd231sd .Lcos3(%rip),%xmm1,%xmm5
    vmovsd .Lcos4(%rip),%xmm6
    vfmadd231sd .Lcos5(%rip),%xmm1,%xmm6
    vmovq %xmm0,%rax
    movabsq $9223372036854775807,%rcx
    andq %rax,%rcx
    movabsq $4593671619917905920,%rax
    cmpq %rax,%rcx
    ja .Lsin_cosbroad
    vfmadd231sd %xmm2,%xmm5,%xmm4
    vfmadd231sd %xmm3,%xmm6,%xmm4
    jmp .Lsin_cosdone
.Lsin_cosbroad:
    vmovsd .Lcos6(%rip),%xmm7
    vfmadd231sd .Lcos7(%rip),%xmm1,%xmm7
    vmovsd .Lcos8(%rip),%xmm8
    vfmadd231sd .Lcos9(%rip),%xmm1,%xmm8
    vfmadd231sd %xmm2,%xmm5,%xmm4
    vfmadd231sd %xmm2,%xmm7,%xmm6
    vfmadd231sd %xmm3,%xmm6,%xmm4
    vmulsd %xmm3,%xmm3,%xmm3
    vfmadd231sd %xmm3,%xmm8,%xmm4
.Lsin_cosdone:
    vmovq %xmm4,%rax
    xorq %r8,%rax
.Lsin_return:
    ret
.Lsin_qzero:
    movq $0,(%rsi)
    vmulsd %xmm0,%xmm0,%xmm1
    vmulsd %xmm1,%xmm1,%xmm2
    vmulsd %xmm2,%xmm2,%xmm3
    vmovsd .Lsin0(%rip),%xmm4
    vfmadd231sd .Lsin1(%rip),%xmm1,%xmm4
    vmovsd .Lsin2(%rip),%xmm5
    vfmadd231sd .Lsin3(%rip),%xmm1,%xmm5
    vmovsd .Lsin4(%rip),%xmm6
    vfmadd231sd .Lsin5(%rip),%xmm1,%xmm6
    movabsq $4593671619917905920,%rax
    cmpq %rax,%rcx
    ja .Lsin_sinbroad
    vfmadd231sd %xmm2,%xmm5,%xmm4
    vfmadd231sd %xmm3,%xmm6,%xmm4
    jmp .Lsin_sindone
.Lsin_sinbroad:
    vmovsd .Lsin6(%rip),%xmm7
    vfmadd231sd .Lsin7(%rip),%xmm1,%xmm7
    vmovsd .Lsin8(%rip),%xmm8
    vfmadd231sd .Lsin9(%rip),%xmm1,%xmm8
    vfmadd231sd %xmm2,%xmm5,%xmm4
    vfmadd231sd %xmm2,%xmm7,%xmm6
    vfmadd231sd %xmm3,%xmm6,%xmm4
    vmulsd %xmm3,%xmm3,%xmm3
    vfmadd231sd %xmm3,%xmm8,%xmm4
.Lsin_sindone:
    vmulsd %xmm4,%xmm0,%xmm0
    vmovq %xmm0,%rax
    ret
.balign 8
.Lpio2h1: .quad 4609753056584663040
.Lpio2h2: .quad 4500296887714185216
.Lpio2h3: .quad 4393339057712419184
.Lsin0: .quad 4607182418800017408
.Lsin1: .quad -4628199217061079723
.Lsin2: .quad 4575957461383581969
.Lsin3: .quad -4671919876300759014
.Lsin4: .quad 4523617214285662004
.Lsin5: .quad -4730215272828025628
.Lsin6: .quad 4460272573143870729
.Lsin7: .quad -4797767418267846625
.Lsin8: .quad 4389130328383466826
.Lsin9: .quad -4872062899121471145
.Lcos0: .quad 4607182418800017408
.Lcos1: .quad -4620693217682128896
.Lcos2: .quad 4586165620538955093
.Lcos3: .quad -4659324094485795817
.Lcos4: .quad 4537941361671905306
.Lcos5: .quad -4714566979057836196
.Lcos6: .quad 4477122120089393304
.Lcos7: .quad -4780226356266894179
.Lcos8: .quad 4407590220077447199
.Lcos9: .quad -4853048094864343657
.size k_sin_fma,.-k_sin_fma
.section .note.GNU-stack,"",@progbits
