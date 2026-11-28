.text
.global _start
.type _start,@function
_start:
 endbr64
 mov %rsp,%rdi
 and $-16,%rsp
 call unpack_start
 ud2
.section .note.GNU-stack,"",@progbits
