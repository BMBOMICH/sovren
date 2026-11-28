# Explicit IEEE fused multiply-add; System V raw-bit arguments and result.
.intel_syntax noprefix
.section .text.emit_fma_kernel,"ax",@progbits
endbr64
movq xmm0,rdi
movq xmm1,rsi
movq xmm2,rdx
vfmadd213sd xmm0,xmm1,xmm2
movq rax,xmm0
ret

.section .text.emit_fma_cap_kernel,"ax",@progbits
endbr64
push rbx
xor eax,eax
cpuid
cmp eax,1
jb .Lno_fma
mov eax,1
cpuid
and ecx,0x1c001000
cmp ecx,0x1c001000
jne .Lno_fma
xor ecx,ecx
xgetbv
and eax,6
cmp eax,6
sete al
movzx eax,al
pop rbx
ret
.Lno_fma:
xor eax,eax
pop rbx
ret
