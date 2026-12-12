; Architectural CET controls and real #CP vectors are owned by the emulator.
; Eight runs cover valid and invalid IBT/SHSTK flows with enforcement on/off.
%ifndef ENFORCE
%define ENFORCE 1
%endif
bits 16
org 0xf0000
start:
    cli
    xor ax,ax
    mov ds,ax
    mov es,ax
    mov ss,ax
    mov sp,0x9000
    lgdt [cs:gdtr-$$]
    mov eax,cr0
    or eax,1
    mov cr0,eax
    jmp dword 8:pm
align 8
gdt:
    dq 0
    dq 0x00cf9b000000ffff
    dq 0x00cf93000000ffff
    dq 0x00af9b000000ffff
gdtr:
    dw 31
    dd gdt
bits 32
pm:
    mov ax,16
    mov ds,ax
    mov es,ax
    mov ss,ax
    mov esp,0x90000
    mov edi,0x1000
    xor eax,eax
    mov ecx,0x6000/4
    rep stosd
    mov dword [0x1000],0x2003
    mov dword [0x2000],0x3003
    mov dword [0x3000],0x4003
    mov edi,0x4000
    mov eax,3
    mov ecx,512
.pages:
    stosd
    add edi,4
    add eax,4096
    loop .pages
    mov dword [0x4000+7*8],0x7041
    mov dword [0x7ff8],0x8001
    mov eax,0x1000
    mov cr3,eax
    mov eax,cr4
    or eax,0x20
    mov cr4,eax
    mov ecx,0xc0000080
    rdmsr
    or eax,0x100
    wrmsr
    mov eax,cr0
    or eax,0x80010000
    mov cr0,eax
    jmp 24:long_mode
bits 64
long_mode:
    mov rsp,0x90000
    mov edi,0x5000
    mov ecx,32
.idt:
    mov rax,unexpected
    call set_gate
    add edi,16
    loop .idt
    mov edi,0x5000+21*16
    mov rax,control_protection
    call set_gate
    lidt [idtr]
    mov eax,7
    xor ecx,ecx
    cpuid
    test edx,1<<20
    jz fail
    test ecx,1<<7
    jz fail
    mov esi,ready
    call print
    mov ecx,0x6a2
    xor edx,edx
%if CASE < 2
    mov eax,4
%else
    mov eax,1
%endif
    wrmsr
    mov rax,cr4
    or rax,1<<23
%if ENFORCE
    mov cr4,rax
%endif
%if CASE >= 2 && ENFORCE
    mov eax,0x7ff8
    rstorssp [rax]
%endif
%if CASE = 0
    mov rax,pad
    call rax
    mov esi,positive
    jmp result
%elif CASE = 1
    mov rax,no_pad
    call rax
    jmp unexpected_return
%elif CASE = 2
    call pad
    mov esi,positive
    jmp result
%else
    call corrupt
    jmp fail
%endif
pad:
    endbr64
no_pad:
    ret
corrupt:
    endbr64
    mov qword [rsp],unexpected_return
    ret
unexpected_return:
    mov esi,returned
    jmp result
set_gate:
    mov word [rdi],ax
    mov word [rdi+2],24
    mov dword [rdi+4],0x8e00
    shr rax,16
    mov word [rdi+6],ax
    shr rax,16
    mov dword [rdi+8],eax
    mov dword [rdi+12],0
    ret
control_protection:
    endbr64
    mov eax,[rsp]
%if CASE = 3
    cmp eax,1
%else
    cmp eax,3
%endif
    jne fail
    mov esi,negative
    jmp result
unexpected:
    endbr64
fail:
    mov esi,failure
result:
    ; Disable CET before making monitor calls after a deliberate fault.
    mov rax,cr4
    btr rax,23
    mov cr4,rax
    call print
    mov dx,0x8900
    mov esi,shutdown
.quit:
    lodsb
    test al,al
    jz .halt
    out dx,al
    jmp .quit
.halt:
    hlt
    jmp .halt
print:
    lodsb
    test al,al
    jz .done
    out 0xe9,al
    jmp print
.done:
    ret
idtr:
    dw 32*16-1
    dq 0x5000
ready: db "cet_cpuid=1",10,0
positive: db "valid_return=1",10,0
%if CASE = 3
negative: db "control_protection_fault=1",10,"fault_vector=21",10,"fault_error=1",10,0
%else
negative: db "control_protection_fault=1",10,"fault_vector=21",10,"fault_error=3",10,0
%endif
returned: db "violation_returned=1",10,0
failure: db "probe_failed=1",10,0
shutdown: db "Shutdown",0
times 0xfff0-($-$$) db 0
bits 16
    jmp 0xf000:0
times 65536-($-$$) db 0
