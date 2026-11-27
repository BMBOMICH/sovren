# Exact keep-if-heap mark publication for a frameless SysV entry path.
# Only rax/r10/r11 are scratch; rcx/rdx survive the rare mark walk in XMM0/1.
# Parameter snapshots occupy XMM8..13, so all original argument values survive.
.intel_syntax noprefix
.section .text.entry_keep,"ax",@progbits
    cmp rax,[rip+rt_base]
    jl .Lkeep_done
    mov r10,[rip+rt_base]
    add r10,[rip+rt_off]
    jno 1f
    ud2
1:  cmp rax,r10
    jge .Lkeep_done
    movq xmm0,rcx
    movq xmm1,rdx
    movq xmm2,rax
    sub rax,[rip+rt_base]
    jno 2f
    ud2
2:  mov rcx,[rip+rt_mtop]
    sub rcx,1
    jno 3f
    ud2
3:  test rcx,rcx
    js .Lkeep_restore
.Lkeep_mark:
    mov rdx,rcx
    imul rdx,8
    jno 4f
    ud2
4:  mov r10,[rip+rt_marks]
    mov r10,[r10+rdx]
    test r10,r10
    js .Lkeep_next
    cmp r10,rax
    jg .Lkeep_next
    mov r11,[rip+rt_off]
    cmp r11,r10
    jle .Lkeep_restore
    mov r10,[rip+rt_marks]
    mov [r10+rdx],r11
    jmp .Lkeep_restore
.Lkeep_next:
    sub rcx,1
    jno 5f
    ud2
5:  test rcx,rcx
    jns .Lkeep_mark
.Lkeep_restore:
    movq rax,xmm2
    movq rdx,xmm1
    movq rcx,xmm0
.Lkeep_done:
