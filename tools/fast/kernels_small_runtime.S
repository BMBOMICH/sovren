#ifdef SOV_TLS_RUNTIME
#define RT_BASE gs:[8]
#define RT_OFF gs:[16]
#define RT_LAST gs:[40]
#else
#define RT_BASE [rip+rt_base]
#define RT_OFF [rip+rt_off]
#define RT_LAST [rip+rt_last]
#endif
.intel_syntax noprefix
.text
.global smallcat
smallcat:
    endbr64
    cmp rdi,4096
    jl .Lslow
    cmp rsi,4096
    jl .Lslow
    mov rcx,RT_BASE
    test rcx,rcx
    jz .Lslow
    cmp rdi,RT_LAST
    je .Lslow
    mov eax,edi
    and eax,4095
    cmp eax,4080
    ja .Lslow
    mov eax,esi
    and eax,4095
    cmp eax,4080
    ja .Lslow
    pxor xmm0,xmm0
    movdqu xmm1,[rdi]
    pcmpeqb xmm1,xmm0
    pmovmskb r8d,xmm1
    test r8d,r8d
    jz .Lslow
    bsf r8d,r8d
    movdqu xmm1,[rsi]
    pcmpeqb xmm1,xmm0
    pmovmskb r9d,xmm1
    test r9d,r9d
    jz .Lslow
    bsf r9d,r9d
    lea edx,[r8d+r9d+1]
    xor r10d,r10d
    cmp edx,16
    seta r10b
    mov rax,[rcx+r10*8]
    test rax,rax
    jz .Lslow
    mov rdx,[rax-16]
    mov [rcx+r10*8],rdx
    mov rdx,[rip+RT_MAGIC]
    mov [rax-8],rdx
    mov RT_LAST,rax
    mov r11,rax
    mov r10,rdi
    mov ecx,r8d
.macro copy tag
    # 8..15 or 4..7: both source and destination ranges stay within
    # the exact length. Load both ends before overlapping stores.
    cmp ecx,8
    jb .Lfour\tag
    mov rdx,[r10]
    mov r8,[r10+rcx-8]
    mov [r11],rdx
    mov [r11+rcx-8],r8
    add r11,rcx
    jmp .Ldone\tag
.Lfour\tag:
    cmp ecx,4
    jb .Ltwo\tag
    mov edx,[r10]
    mov r8d,[r10+rcx-4]
    mov [r11],edx
    mov [r11+rcx-4],r8d
    add r11,rcx
    jmp .Ldone\tag
.Ltwo\tag:
    test cl,2
    je .Lone\tag
    mov dx,[r10]
    mov [r11],dx
    add r10,2
    add r11,2
.Lone\tag:
    test cl,1
    je .Ldone\tag
    mov dl,[r10]
    mov [r11],dl
    inc r11
.Ldone\tag:
.endm
    copy A
    mov r10,rsi
    mov ecx,r9d
    copy B
    mov byte ptr [r11],0
    ret
.Lslow:

.section .text.smallfree,"ax",@progbits
.global smallfree
smallfree:
    endbr64
    test rdi,rdi
    jz .Lfzero
    test dil,15
    jnz .Lfslow
    mov rax,RT_BASE
    test rax,rax
    jz .Lfslow
    push rdi
    call _sov_block_owned
    pop rdi
    test rax,rax
    jz .Lfslow
    mov rax,RT_BASE
    mov r8,[rip+RT_MAGIC]
    cmp [rdi-8],r8
    jne .Lfslow
    mov rcx,[rdi-24]
    cmp rcx,1
    ja .Lfslow
    mov edx,16
    shl rdx,cl
    cmp [rdi-32],rdx
    jne .Lfslow
    pxor xmm0,xmm0
    movdqu [rdi],xmm0
    test ecx,ecx
    jz .Lfwiped
    movdqu [rdi+16],xmm0
.Lfwiped:
    mov r8,[rip+RT_MAGIC_DEAD]
    mov [rdi-8],r8
    mov rdx,[rax+rcx*8]
    mov [rdi-16],rdx
    mov [rax+rcx*8],rdi
    cmp RT_LAST,rdi
    jne .Lfzero
    mov qword ptr RT_LAST,0
.Lfzero:
    xor eax,eax
    ret
.Lfslow:

.section .text.smalllen,"ax",@progbits
.global smalllen
smalllen:
    endbr64
    cmp rdi,4096
    jl .Llzero
    mov eax,edi
    and eax,4095
    cmp eax,4080
    ja .Llslow
    pxor xmm0,xmm0
    movdqu xmm1,[rdi]
    pcmpeqb xmm1,xmm0
    pmovmskb eax,xmm1
    test eax,eax
    jz .Llslow
    bsf eax,eax
    ret
.Llzero:
    xor eax,eax
    ret
.Llslow:

.section .text.smallalloc,"ax",@progbits
.global smallalloc
smallalloc:
    endbr64
    cmp rdi,256
    jg .Laslow
    mov rax,RT_BASE
    test rax,rax
    jz .Laslow
    xor ecx,ecx
    cmp rdi,16
    jle .Laclass
    lea edx,[rdi-1]
    bsr ecx,edx
    sub ecx,3
.Laclass:
    mov rdx,[rax+rcx*8]
    test rdx,rdx
    jz .Laslow
    mov r8,[rdx-16]
    mov [rax+rcx*8],r8
    mov r8,[rip+RT_MAGIC]
    mov [rdx-8],r8
    mov RT_LAST,rdx
    mov rax,rdx
    ret
.Laslow:

# Baseline SSE2: a complete, exact probe for keys with a NUL in 16 bytes.
# All three ABI inputs survive every slow exit. No metadata or key is written.
.macro dictprobe name slot
.section .text.\name,"ax",@progbits
.global \name
\name:
    endbr64
    mov r9d,edx
    and r9d,4095
    cmp r9d,4080
    ja .Lslow\name
    pxor xmm1,xmm1
    movdqu xmm0,[rdx]
    pcmpeqb xmm1,xmm0
    pmovmskb r9d,xmm1
    test r9d,r9d
    jz .Lslow\name
    bsf ecx,r9d
    mov r9d,2
    shl r9d,cl
    dec r9d
    movabs r8,1469598103934665603
    movabs rcx,1099511628211
    xor r11d,r11d
.Lhash\name:
    movzx r10d,byte ptr [rdx+r11]
    test r10d,r10d
    jz .Lhashed\name
    xor r8,r10
    imul r8,rcx
    inc r11
    jmp .Lhash\name
.Lhashed\name:
    btr r8,63
    mov rcx,[rdi+8]
    and r8,rcx
.Lprobe\name:
    mov rax,[rdi+r8*8+16]
    test rax,rax
    jz .Lempty\name
    sub rax,1
    jo .Ltrap\name
    cmp qword ptr [rsi+8],0
    jl .Ltrap\name
    cmp rax,[rsi+8]
    jae .Ltrap\name
    mov r10,[rsi+rax*8+16]
    cmp r10,rdx
    je .Lfound\name
    mov r11d,r10d
    and r11d,4095
    cmp r11d,4080
    ja .Lslow\name
    movdqu xmm2,[r10]
    pcmpeqb xmm2,xmm0
    pmovmskb r11d,xmm2
    not r11d
    test r11d,r9d
    jz .Lfound\name
    inc r8
    and r8,rcx
    jmp .Lprobe\name
.Lempty\name:
.if \slot
    mov rax,r8
.else
    mov rax,-1
.endif
    ret
.Lfound\name:
.if \slot
    mov rax,r8
.endif
    ret
.Ltrap\name:
    ud2
.Lslow\name:
.endm
dictprobe dictprobe,0
dictprobe dictslot,1

.section .text.smallnum,"ax",@progbits
.global smallnum
smallnum:
    endbr64
    # A positive short decimal needs class zero only. Avoid a call/frame on
    # a freelist hit; empty/refill cases retain the original allocator below.
    test rdi,rdi
    jle .Lnframe
    cmp rdi,100000
    jae .Lnframe
    mov rax,RT_BASE
    test rax,rax
    jz .Lnframe
    mov r8,[rax]
    test r8,r8
    jz .Lnframe
    mov r10,[r8-16]
    mov [rax],r10
    mov r10,[rip+RT_MAGIC]
    mov [r8-8],r10
    mov RT_LAST,r8
    mov r11d,1
    cmp edi,10
    jb .Lnleaflength
    inc r11d
    cmp edi,100
    jb .Lnleaflength
    inc r11d
    cmp edi,1000
    jb .Lnleaflength
    inc r11d
    cmp edi,10000
    jb .Lnleaflength
    inc r11d
.Lnleaflength:
    lea rsi,[r8+r11]
    mov byte ptr [rsi],0
    lea r10,[rip+.Lnpairs]
    mov eax,edi
    cmp eax,100
    jb .Lnleaftail
.Lnleafpair:
    mov edx,eax
    imul rdx,rdx,0x51eb851f
    shr rdx,37
    imul ecx,edx,100
    sub eax,ecx
    movzx ecx,word ptr [r10+rax*2]
    mov [rsi-2],cx
    sub rsi,2
    mov eax,edx
    cmp eax,100
    jae .Lnleafpair
.Lnleaftail:
    cmp eax,10
    jb .Lnleafone
    movzx ecx,word ptr [r10+rax*2]
    mov [rsi-2],cx
    mov rax,r8
    ret
.Lnleafone:
    add eax,48
    mov [rsi-1],al
    mov rax,r8
    ret
.Lnframe:
    test rdi,rdi
    jle .Lnslow
    push rbx
    push r12
    sub rsp,40
    cmp rdi,100000
    jae .Lnwide
    mov rbx,rdi
    mov r12d,1
    cmp edi,10
    jb .Lnsmall_alloc
    inc r12d
    cmp edi,100
    jb .Lnsmall_alloc
    inc r12d
    cmp edi,1000
    jb .Lnsmall_alloc
    inc r12d
    cmp edi,10000
    jb .Lnsmall_alloc
    inc r12d
.Lnsmall_alloc:
    lea edi,[r12+1]
    call _sov_class_alloc
    mov rdi,rax
    lea rsi,[rax+r12]
    mov byte ptr [rsi],0
    lea r10,[rip+.Lnpairs]
    mov eax,ebx
    cmp eax,100
    jb .Lnsmall_tail
.Lnpair:
    mov edx,eax
    imul rdx,rdx,0x51eb851f
    shr rdx,37
    imul ecx,edx,100
    sub eax,ecx
    movzx ecx,word ptr [r10+rax*2]
    mov [rsi-2],cx
    sub rsi,2
    mov eax,edx
    cmp eax,100
    jae .Lnpair
.Lnsmall_tail:
    cmp eax,10
    jb .Lnsmall_one
    movzx ecx,word ptr [r10+rax*2]
    mov [rsi-2],cx
    jmp .Lnsmall_ret
.Lnsmall_one:
    add eax,48
    mov [rsi-1],al
.Lnsmall_ret:
    mov rax,rdi
    add rsp,40
    pop r12
    pop rbx
    ret
.Lnpairs:
    .ascii "00010203040506070809101112131415161718192021222324252627282930313233343536373839404142434445464748495051525354555657585960616263646566676869707172737475767778798081828384858687888990919293949596979899"
.Lnwide:
    mov rax,rdi
    movabs rcx,0xcccccccccccccccd
    lea r9,[rsp+32]
.Ldigit:
    mov r8,rax
    mul rcx
    shr rdx,3
    lea rax,[rdx+rdx*4]
    add rax,rax
    sub r8,rax
    add r8d,48
    dec r9
    mov [r9],r8b
    mov rax,rdx
    test rax,rax
    jnz .Ldigit
    lea r12,[rsp+32]
    sub r12,r9
    mov rbx,r9
    lea rdi,[r12+1]
    call _sov_class_alloc
    mov r9,rbx
    mov r10,r12
    mov r12,rax
    mov r11,rax
    test r10b,16
    jz .Ln8
    movdqu xmm0,[r9]
    movdqu [r11],xmm0
    add r9,16
    add r11,16
.Ln8:
    test r10b,8
    jz .Ln4
    mov rax,[r9]
    mov [r11],rax
    add r9,8
    add r11,8
.Ln4:
    test r10b,4
    jz .Ln2
    mov eax,[r9]
    mov [r11],eax
    add r9,4
    add r11,4
.Ln2:
    test r10b,2
    jz .Ln1
    mov ax,[r9]
    mov [r11],ax
    add r9,2
    add r11,2
.Ln1:
    test r10b,1
    jz .Lnend
    mov al,[r9]
    mov [r11],al
    inc r11
.Lnend:
    mov byte ptr [r11],0
    mov rax,r12
    add rsp,40
    pop r12
    pop rbx
    ret
.Lnslow:

.section .text.dictset,"ax",@progbits
.global dictset
dictset:
    endbr64
    cmp qword ptr [rdi+8],3
    jl .Lddecline
    push r12
    push r13
    push r14
    mov r12,[rdi+32]
    test r12,r12
    jz .Ldno
    mov r13,[rdi+16]
    mov r14,[rdi+24]
    mov rcx,[r12]
    cmp rcx,64
    jl .Ldno
    cmp rcx,1073741824
    jg .Ldno
    dec rcx
    cmp rcx,[r12+8]
    jne .Ldno
    lea rax,[rcx+1]
    test rax,rcx
    jnz .Ldno
    mov r9d,esi
    and r9d,4095
    cmp r9d,4080
    ja .Ldno
    pxor xmm1,xmm1
    movdqu xmm0,[rsi]
    pcmpeqb xmm1,xmm0
    pmovmskb r9d,xmm1
    test r9d,r9d
    jz .Ldno
    bsf ecx,r9d
    mov r9d,2
    shl r9d,cl
    dec r9d
    movabs r8,1469598103934665603
    movabs rcx,1099511628211
    xor r11d,r11d
.Ldhash:
    movzx r10d,byte ptr [rsi+r11]
    test r10d,r10d
    jz .Ldhashed
    xor r8,r10
    imul r8,rcx
    inc r11
    jmp .Ldhash
.Ldhashed:
    mov rcx,[r12+8]
    and r8,rcx
.Ldprobe:
    mov rax,[r12+r8*8+16]
    test rax,rax
    jz .Ldempty
    sub rax,1
    jo .Ldno
    cmp qword ptr [r13+8],0
    jl .Ldno
    cmp rax,[r13+8]
    jae .Ldno
    mov r10,[r13+rax*8+16]
    cmp r10,rsi
    je .Ldfound
    mov r11d,r10d
    and r11d,4095
    cmp r11d,4080
    ja .Ldno
    movdqu xmm2,[r10]
    pcmpeqb xmm2,xmm0
    pmovmskb r11d,xmm2
    not r11d
    test r11d,r9d
    jz .Ldfound
    inc r8
    and r8,rcx
    jmp .Ldprobe
.Ldfound:
    cmp qword ptr [r14+8],0
    jl .Ldno
    cmp rax,[r14+8]
    jae .Ldno
    mov [r14+rax*8+16],rdx
    jmp .Ldyes
.Ldempty:
    mov rax,[r13+8]
    cmp rax,[r14+8]
    jne .Ldno
    test rax,rax
    js .Ldno
    cmp rax,[r13]
    jge .Ldno
    cmp rax,[r14]
    jge .Ldno
    cmp rax,1073741823
    jg .Ldno
    lea r10,[rax+1]
    lea r11,[rcx+1]
    shl r10,1
    cmp r10,r11
    jg .Ldno
    mov [r13+rax*8+16],rsi
    mov [r14+rax*8+16],rdx
    inc rax
    mov [r13+8],rax
    mov [r14+8],rax
    mov [r12+r8*8+16],rax
.Ldyes:
    mov rax,rdi
    pop r14
    pop r13
    pop r12
    ret
.Ldno:
    pop r14
    pop r13
    pop r12
.Lddecline:
    xor eax,eax
    ret

.section .text.dictdispatch,"ax",@progbits
.global dictdispatch
dictdispatch:
    endbr64
    cmp qword ptr [rdi+8],3
    jl .Ldispatchdecline
    push r12
    push r13
    push r14
    mov r12,[rdi+32]
    test r12,r12
    jz .Ldispatchno
    mov r13,[rdi+16]
    mov r14,[rdi+24]
    mov rcx,[r12]
    cmp rcx,64
    jl .Ldispatchno
    cmp rcx,1073741824
    jg .Ldispatchno
    dec rcx
    cmp rcx,[r12+8]
    jne .Ldispatchno
    lea rax,[rcx+1]
    test rax,rcx
    jnz .Ldispatchno
    mov r9d,esi
    and r9d,4095
    cmp r9d,4080
    ja .Ldispatchno
    pxor xmm1,xmm1
    movdqu xmm0,[rsi]
    pcmpeqb xmm1,xmm0
    pmovmskb r9d,xmm1
    test r9d,r9d
    jz .Ldispatchno
    bsf ecx,r9d
    mov r9d,2
    shl r9d,cl
    dec r9d
    movabs r8,1469598103934665603
    movabs rcx,1099511628211
    xor r11d,r11d
.Ldispatchhash:
    movzx r10d,byte ptr [rsi+r11]
    test r10d,r10d
    jz .Ldispatchhashed
    xor r8,r10
    imul r8,rcx
    inc r11
    jmp .Ldispatchhash
.Ldispatchhashed:
    mov rcx,[r12+8]
    and r8,rcx
.Ldispatchprobe:
    mov rax,[r12+r8*8+16]
    test rax,rax
    jz .Ldispatchempty
    sub rax,1
    jo .Ldispatchno
    cmp qword ptr [r13+8],0
    jl .Ldispatchno
    cmp rax,[r13+8]
    jae .Ldispatchno
    mov r10,[r13+rax*8+16]
    cmp r10,rsi
    je .Ldispatchfound
    mov r11d,r10d
    and r11d,4095
    cmp r11d,4080
    ja .Ldispatchno
    movdqu xmm2,[r10]
    pcmpeqb xmm2,xmm0
    pmovmskb r11d,xmm2
    not r11d
    test r11d,r9d
    jz .Ldispatchfound
    inc r8
    and r8,rcx
    jmp .Ldispatchprobe
.Ldispatchfound:
    cmp qword ptr [r14+8],0
    jl .Ldispatchno
    cmp rax,[r14+8]
    jae .Ldispatchno
    mov [r14+rax*8+16],rdx
    jmp .Ldispatchyes
.Ldispatchempty:
    mov rax,[r13+8]
    cmp rax,[r14+8]
    jne .Ldispatchno
    test rax,rax
    js .Ldispatchno
    cmp rax,[r13]
    jge .Ldispatchno
    cmp rax,[r14]
    jge .Ldispatchno
    cmp rax,1073741823
    jg .Ldispatchno
    lea r10,[rax+1]
    lea r11,[rcx+1]
    shl r10,1
    cmp r10,r11
    jg .Ldispatchno
    mov [r13+rax*8+16],rsi
    mov [r14+rax*8+16],rdx
    inc rax
    mov [r13+8],rax
    mov [r14+8],rax
    mov [r12+r8*8+16],rax
.Ldispatchyes:
    mov rax,rdi
    pop r14
    pop r13
    pop r12
    ret
.Ldispatchno:
    pop r14
    pop r13
    pop r12
.Ldispatchdecline:

.section .text.dictget,"ax",@progbits
.global dictget
dictget:
    endbr64
    cmp qword ptr [rdi+8],3
    jl .Lgslow
    cmp qword ptr [rdi+32],0
    je .Lgslow
    push rdi
    push rsi
    sub rsp,8
    mov rdx,rsi
    mov rsi,[rdi+16]
    mov rdi,[rdi+32]
    call _sov_dict_probe
    add rsp,8
    pop rsi
    pop rdi
    test rax,rax
    js .Lgmissing
    mov rcx,[rdi+24]
    cmp qword ptr [rcx+8],0
    jl .Lgslow
    cmp rax,[rcx+8]
    jae .Lgslow
    mov rax,[rcx+rax*8+16]
    ret
.Lgmissing:
    xor eax,eax
    ret
.Lgslow:

# Allocation-free publication fast rejection. Real heap values keep the exact
# mark walk in the source fallback. Signed comparisons mirror source semantics.
.section .text.smallkeep,"ax",@progbits
.global smallkeep
smallkeep:
    endbr64
    cmp qword ptr [rip+rt_over_count],0
    jne .Lkeepslow
    cmp rdi,RT_BASE
    jl .Lkeepzero
    mov rax,RT_BASE
    add rax,RT_OFF
    jo .Lkeepslow
    cmp rdi,rax
    jge .Lkeepzero
    jmp .Lkeepslow
.Lkeepzero:
    xor eax,eax
    ret
.Lkeepslow:

# Rebuild a dictionary's index in one native leaf. This has the same
# linear-probe/duplicate overwrite order as dictx_slot for every key byte.
# The complete source implementation remains available on all declines.
.section .text.dictreindex,"ax",@progbits
.global dictreindex
dictreindex:
    endbr64
    mov rcx,[rdi]
    cmp rcx,64
    jl .Lri_no
    cmp rcx,1073741824
    jg .Lri_no
    lea rax,[rcx-1]
    cmp rax,[rdi+8]
    jne .Lri_no
    test rax,rcx
    jnz .Lri_no
    mov rdx,[rsi+8]
    test rdx,rdx
    js .Lri_no
    cmp rdx,rcx
    jae .Lri_no
    cmp rdx,[rsi]
    jg .Lri_no
    push rbx
    push r12
    push r13
    push r14
    movabs r12,1099511628211
    xor r13d,r13d
    mov r14,rdx
.Lri_next:
    cmp r13,r14
    jae .Lri_yes
    mov rbx,[rsi+r13*8+16]
    mov r10,rbx
    movabs r8,1469598103934665603
.Lri_hash:
    movzx r9d,byte ptr [r10]
    test r9d,r9d
    jz .Lri_hashed
    xor r8,r9
    imul r8,r12
    inc r10
    jmp .Lri_hash
.Lri_hashed:
    and r8,[rdi+8]
.Lri_probe:
    mov rax,[rdi+r8*8+16]
    test rax,rax
    jz .Lri_empty
    # The source's bounds_i64 rejects corrupt positions, before key access.
    dec rax
    cmp rax,r14
    jae .Lri_trap
    mov r10,[rsi+rax*8+16]
    cmp r10,rbx
    je .Lri_empty
    xor r11d,r11d
.Lri_equal:
    movzx eax,byte ptr [rbx+r11]
    cmp al,[r10+r11]
    jne .Lri_collision
    test al,al
    jz .Lri_empty
    inc r11
    jmp .Lri_equal
.Lri_collision:
    inc r8
    and r8,[rdi+8]
    jmp .Lri_probe
.Lri_empty:
    inc r13
    mov [rdi+r8*8+16],r13
    jmp .Lri_next
.Lri_yes:
    pop r14
    pop r13
    pop r12
    pop rbx
    mov eax,1
    ret
.Lri_trap:
    ud2
.Lri_no:
    xor eax,eax
    ret

# Spare-capacity eight-byte append. The source fallback owns every decline.
.intel_syntax noprefix
.section .text.bufappend,"ax",@progbits
.global bufappend
bufappend:
    endbr64
    test rdx,rdx
    jz .Lbaret
    cmp rdx,8
    jne .Lbaslow
    mov rcx,[rdi+8]
    mov r8,rcx
    add r8,8
    jo .Lbaslow
    cmp r8,[rdi]
    jg .Lbaslow
    mov r9,rcx
    add r9,16
    jo .Lbaslow
    mov r10,[rsi]
    mov [rdi+r9],r10
    mov [rdi+8],r8
.Lbaret:
    mov rax,rdi
    ret
.Lbaslow:

# Reviewed, exact-source num_text_into: allocation-free decimal conversion.
# Other signs/widths/capacities tail to its portable full-i64 body.
.section .text.numinto,"ax",@progbits
.global numinto
numinto:
    endbr64
    cmp rdx,100000
    jae .Lnidecline
    mov r9d,1
    cmp edx,10
    jb .Lnilength
    inc r9d
    cmp edx,100
    jb .Lnilength
    inc r9d
    cmp edx,1000
    jb .Lnilength
    inc r9d
    cmp edx,10000
    jb .Lnilength
    inc r9d
.Lnilength:
    cmp rsi,r9
    jle .Lnidecline
    lea r8,[rdi+r9]
    mov byte ptr [r8],0
    lea r10,[rip+.Lnipairs]
    mov eax,edx
    cmp eax,100
    jb .Lnitail
.Lnipair:
    mov edx,eax
    imul rdx,rdx,0x51eb851f
    shr rdx,37
    imul ecx,edx,100
    sub eax,ecx
    movzx ecx,word ptr [r10+rax*2]
    mov [r8-2],cx
    sub r8,2
    mov eax,edx
    cmp eax,100
    jae .Lnipair
.Lnitail:
    cmp eax,10
    jb .Lnione
    movzx ecx,word ptr [r10+rax*2]
    mov [r8-2],cx
    mov rax,r9
    ret
.Lnione:
    add eax,48
    mov [r8-1],al
    mov rax,r9
    ret
.Lnipairs:
    .ascii "00010203040506070809101112131415161718192021222324252627282930313233343536373839404142434445464748495051525354555657585960616263646566676869707172737475767778798081828384858687888990919293949596979899"
.Lnidecline:

# Exact-source bounded byte count. Guarded AVX2 and baseline SSE2 reductions;
# short tails retain the source popcount contract. Every load is length-bounded.
.section .text.countbytes,"ax",@progbits
.global countbytes
countbytes:
    endbr64
    xor eax,eax
    test rsi,rsi
    jle .Lcbret
    cmp rdx,255
    ja .Lcbret
    movd xmm0,edx
    punpcklbw xmm0,xmm0
    punpcklwd xmm0,xmm0
    pshufd xmm0,xmm0,0
.Lcbwide:
    cmp rsi,64
    jb .Lcbvec
    cmp rsi,256
    jae .Lcbchoose
    movdqu xmm1,[rdi+0]
    pcmpeqb xmm1,xmm0
    pmovmskb ecx,xmm1
    popcnt ecx,ecx
    add rax,rcx
    movdqu xmm1,[rdi+16]
    pcmpeqb xmm1,xmm0
    pmovmskb ecx,xmm1
    popcnt ecx,ecx
    add rax,rcx
    movdqu xmm1,[rdi+32]
    pcmpeqb xmm1,xmm0
    pmovmskb ecx,xmm1
    popcnt ecx,ecx
    add rax,rcx
    movdqu xmm1,[rdi+48]
    pcmpeqb xmm1,xmm0
    pmovmskb ecx,xmm1
    popcnt ecx,ecx
    add rax,rcx
    add rdi,64
    sub rsi,64
    jmp .Lcbwide
.Lcbvec:
    cmp rsi,16
    jb .Lcbtail
    movdqu xmm1,[rdi]
    pcmpeqb xmm1,xmm0
    pmovmskb ecx,xmm1
    popcnt ecx,ecx
    add rax,rcx
    add rdi,16
    sub rsi,16
    jmp .Lcbvec
.Lcbtail:
    test rsi,rsi
    jz .Lcbret
.Lcbbyte:
    xor ecx,ecx
    cmp [rdi],dl
    sete cl
    add rax,rcx
    inc rdi
    dec rsi
    jnz .Lcbbyte
.Lcbret:
    ret

.Lcbchoose:
    # Large spans use 256-bit counters only after architectural and OS checks.
    cmp rsi,524288
    jb .Lcbsse_batch
    push rbx
    mov r10d,edx
    xor eax,eax
    cpuid
    cmp eax,7
    jb .Lcbscalar_cpu
    mov eax,1
    cpuid
    and ecx,0x18000000
    cmp ecx,0x18000000
    jne .Lcbscalar_cpu
    xor ecx,ecx
    xgetbv
    and eax,6
    cmp eax,6
    jne .Lcbscalar_cpu
    mov eax,7
    xor ecx,ecx
    cpuid
    test ebx,32
    jz .Lcbscalar_cpu
    pop rbx
    mov edx,r10d
    xor eax,eax
    vpbroadcastb ymm0,xmm0
.Lcbavx_batch:
    cmp rsi,128
    jb .Lcbavx_done
    mov r8,rsi
    shr r8,7
    mov r9d,255
    cmp r8,r9
    cmova r8,r9
    vpxor ymm2,ymm2,ymm2
    vpxor ymm3,ymm3,ymm3
    vpxor ymm4,ymm4,ymm4
    vpxor ymm5,ymm5,ymm5
.Lcbavx_loop:
    vpcmpeqb ymm1,ymm0,[rdi]
    vpsubb ymm2,ymm2,ymm1
    vpcmpeqb ymm1,ymm0,[rdi+32]
    vpsubb ymm3,ymm3,ymm1
    vpcmpeqb ymm1,ymm0,[rdi+64]
    vpsubb ymm4,ymm4,ymm1
    vpcmpeqb ymm1,ymm0,[rdi+96]
    vpsubb ymm5,ymm5,ymm1
    add rdi,128
    sub rsi,128
    dec r8
    jnz .Lcbavx_loop
    vpxor ymm1,ymm1,ymm1
    vpsadbw ymm2,ymm2,ymm1
    vpsadbw ymm3,ymm3,ymm1
    vpsadbw ymm4,ymm4,ymm1
    vpsadbw ymm5,ymm5,ymm1
    vpaddq ymm2,ymm2,ymm3
    vpaddq ymm4,ymm4,ymm5
    vpaddq ymm2,ymm2,ymm4
    vextracti128 xmm3,ymm2,1
    vpaddq xmm2,xmm2,xmm3
    vmovq rcx,xmm2
    add rax,rcx
    vpsrldq xmm2,xmm2,8
    vmovq rcx,xmm2
    add rax,rcx
    jmp .Lcbavx_batch
.Lcbavx_done:
    vzeroupper
    jmp .Lcbwide
.Lcbscalar_cpu:
    pop rbx
    mov edx,r10d
    xor eax,eax
.Lcbsse_batch:
    # Bound each byte-lane accumulator to 255 increments before reducing.
    # Four independent SSE2 lanes avoid a serial mask/popcount per 16 bytes.
    cmp rsi,256
    jb .Lcbwide
    mov r8,rsi
    shr r8,6
    mov r9d,255
    cmp r8,r9
    cmova r8,r9
    pxor xmm2,xmm2
    pxor xmm3,xmm3
    pxor xmm4,xmm4
    pxor xmm5,xmm5
.Lcbreduce_loop:
    movdqu xmm1,[rdi+0]
    pcmpeqb xmm1,xmm0
    psubb xmm2,xmm1
    movdqu xmm1,[rdi+16]
    pcmpeqb xmm1,xmm0
    psubb xmm3,xmm1
    movdqu xmm1,[rdi+32]
    pcmpeqb xmm1,xmm0
    psubb xmm4,xmm1
    movdqu xmm1,[rdi+48]
    pcmpeqb xmm1,xmm0
    psubb xmm5,xmm1
    add rdi,64
    sub rsi,64
    dec r8
    jnz .Lcbreduce_loop
    pxor xmm1,xmm1
    psadbw xmm2,xmm1
    psadbw xmm3,xmm1
    psadbw xmm4,xmm1
    psadbw xmm5,xmm1
    paddq xmm2,xmm3
    paddq xmm4,xmm5
    paddq xmm2,xmm4
    movq rcx,xmm2
    add rax,rcx
    psrldq xmm2,8
    movq rcx,xmm2
    add rax,rcx
    jmp .Lcbsse_batch
