# SSE2 lowering source for the existing two-pointer simd_eq intrinsic.
# Loads never cross a native page; the byte tail respects the first NUL.
.text
.global wasm_sse_eq
wasm_sse_eq:
.Lvector:
 mov %rdi,%rax
 and $4095,%eax
 cmp $4080,%eax
 ja .Lbyte
 mov %rsi,%rax
 and $4095,%eax
 cmp $4080,%eax
 ja .Lbyte
 movdqu (%rdi),%xmm0
 movdqu (%rsi),%xmm1
 pcmpeqb %xmm0,%xmm1
 pmovmskb %xmm1,%ecx
 cmp $65535,%ecx
 jne .Lscalar
 pxor %xmm2,%xmm2
 pcmpeqb %xmm0,%xmm2
 pmovmskb %xmm2,%edx
 test %edx,%edx
 jnz .Lequal
 add $16,%rdi
 add $16,%rsi
 jmp .Lvector
.Lscalar:
 movzbl (%rdi),%eax
 cmp (%rsi),%al
 jne .Ldifferent
 test %al,%al
 jz .Lequal
 inc %rdi
 inc %rsi
 jmp .Lscalar
.Lbyte:
 movzbl (%rdi),%eax
 cmp (%rsi),%al
 jne .Ldifferent
 test %al,%al
 jz .Lequal
 inc %rdi
 inc %rsi
 jmp .Lvector
.Lequal:
 mov $1,%eax
 ret
.Ldifferent:
 xor %eax,%eax
 ret
.section .note.GNU-stack,"",@progbits
