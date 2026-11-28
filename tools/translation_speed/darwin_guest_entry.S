.text
.global enter_guest
.type enter_guest, %function
enter_guest:
    mov x9, x0
    mov sp, x1
    mov x0, x2
    mov x1, x3
    mov x29, xzr
    mov x30, xzr
    br x9
.size enter_guest, .-enter_guest
.section .note.GNU-stack,"",%progbits
