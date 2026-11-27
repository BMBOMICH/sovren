/* Generated packed keyword tables; never source/result translations. */
.intel_syntax noprefix
.text

.global k_compiler_stmtid
.type k_compiler_stmtid,@function
k_compiler_stmtid:
    xor eax,eax
    cmp rsi,2
    jl .Lstmtid_done
    cmp rsi,7
    jg .Lstmtid_done
    mov r9,[rip+0x7f060015] /* src */
    add r9,rdi
    xor r10d,r10d /* first 8 bytes */
    xor r11d,r11d /* next 8 bytes */
    cmp rsi,8
    jb .Lstmtid_short
    mov r10,[r9]
    lea r8,[r9+8]
    lea rcx,[rsi-8]
    jmp .Lstmtid_tail
.Lstmtid_short:
    mov r8,r9
    mov rcx,rsi
.Lstmtid_tail:
    xor edx,edx
    cmp rcx,8
    jb .Lstmtid_four
    mov rdx,[r8]
    jmp .Lstmtid_packed
.Lstmtid_four:
    test cl,4
    jz .Lstmtid_two
    mov edx,[r8]
    add r8,4
.Lstmtid_two:
    xor edi,edi
    test cl,2
    jz .Lstmtid_one
    movzx edi,word ptr [r8]
    add r8,2
.Lstmtid_one:
    test cl,1
    jz .Lstmtid_merge
    movzx eax,byte ptr [r8]
    test cl,2
    jz .Lstmtid_byte_low
    shl eax,16
.Lstmtid_byte_low:
    or edi,eax
.Lstmtid_merge:
    test cl,4
    jz .Lstmtid_merge_low
    shl rdi,32
.Lstmtid_merge_low:
    or rdx,rdi
.Lstmtid_packed:
    cmp rsi,8
    jb .Lstmtid_small_packed
    mov r11,rdx
    jmp .Lstmtid_search
.Lstmtid_small_packed:
    mov r10,rdx
.Lstmtid_search:
    lea r9,[rip+.Lstmtid_table]
    xor edi,edi
    mov edx,14
.Lstmtid_probe:
    cmp rdi,rdx
    jae .Lstmtid_absent
    lea rax,[rdi+rdx]
    shr rax,1
    mov rcx,rax
    shl rcx,5
    add rcx,r9
    cmp rsi,[rcx]
    jb .Lstmtid_left
    ja .Lstmtid_right
    cmp r10,[rcx+8]
    jb .Lstmtid_left
    ja .Lstmtid_right
    cmp r11,[rcx+16]
    jb .Lstmtid_left
    ja .Lstmtid_right
    mov rax,[rcx+24]
.Lstmtid_done:
    ret
.Lstmtid_left:
    mov rdx,rax
    jmp .Lstmtid_probe
.Lstmtid_right:
    lea rdi,[rax+1]
    jmp .Lstmtid_probe
.Lstmtid_absent:
    xor eax,eax
    ret
.p2align 3
.Lstmtid_table:
    .quad 2,26217,0,1
    .quad 2,29537,0,2
    .quad 4,1701865847,0,13
    .quad 4,1886352499,0,7
    .quad 5,435777791340,0,5
    .quad 5,448345170285,0,11
    .quad 5,491327481188,0,4
    .quad 5,500068610672,0,12
    .quad 6,110386840822643,0,8
    .quad 6,111490396024437,0,10
    .quad 6,121437875889522,0,6
    .quad 6,127961662514546,0,14
    .quad 6,127979059635571,0,9
    .quad 7,32199706527559526,0,3
.size k_compiler_stmtid,.-k_compiler_stmtid

.global k_compiler_intrinsicid
.type k_compiler_intrinsicid,@function
k_compiler_intrinsicid:
    xor eax,eax
    cmp rsi,3
    jl .Lintrinsicid_done
    cmp rsi,16
    jg .Lintrinsicid_done
    mov r9,[rip+0x7f060015] /* src */
    add r9,rdi
    xor r10d,r10d /* first 8 bytes */
    xor r11d,r11d /* next 8 bytes */
    cmp rsi,8
    jb .Lintrinsicid_short
    mov r10,[r9]
    lea r8,[r9+8]
    lea rcx,[rsi-8]
    jmp .Lintrinsicid_tail
.Lintrinsicid_short:
    mov r8,r9
    mov rcx,rsi
.Lintrinsicid_tail:
    xor edx,edx
    cmp rcx,8
    jb .Lintrinsicid_four
    mov rdx,[r8]
    jmp .Lintrinsicid_packed
.Lintrinsicid_four:
    test cl,4
    jz .Lintrinsicid_two
    mov edx,[r8]
    add r8,4
.Lintrinsicid_two:
    xor edi,edi
    test cl,2
    jz .Lintrinsicid_one
    movzx edi,word ptr [r8]
    add r8,2
.Lintrinsicid_one:
    test cl,1
    jz .Lintrinsicid_merge
    movzx eax,byte ptr [r8]
    test cl,2
    jz .Lintrinsicid_byte_low
    shl eax,16
.Lintrinsicid_byte_low:
    or edi,eax
.Lintrinsicid_merge:
    test cl,4
    jz .Lintrinsicid_merge_low
    shl rdi,32
.Lintrinsicid_merge_low:
    or rdx,rdi
.Lintrinsicid_packed:
    cmp rsi,8
    jb .Lintrinsicid_small_packed
    mov r11,rdx
    jmp .Lintrinsicid_search
.Lintrinsicid_small_packed:
    mov r10,rdx
.Lintrinsicid_search:
    lea r9,[rip+.Lintrinsicid_table]
    xor edi,edi
    mov edx,83
.Lintrinsicid_probe:
    cmp rdi,rdx
    jae .Lintrinsicid_absent
    lea rax,[rdi+rdx]
    shr rax,1
    mov rcx,rax
    shl rcx,5
    add rcx,r9
    cmp rsi,[rcx]
    jb .Lintrinsicid_left
    ja .Lintrinsicid_right
    cmp r10,[rcx+8]
    jb .Lintrinsicid_left
    ja .Lintrinsicid_right
    cmp r11,[rcx+16]
    jb .Lintrinsicid_left
    ja .Lintrinsicid_right
    mov rax,[rcx+24]
.Lintrinsicid_done:
    ret
.Lintrinsicid_left:
    mov rdx,rax
    jmp .Lintrinsicid_probe
.Lintrinsicid_right:
    lea rdi,[rax+1]
    jmp .Lintrinsicid_probe
.Lintrinsicid_absent:
    xor eax,eax
    ret
.p2align 3
.Lintrinsicid_table:
    .quad 3,7499618,0,19
    .quad 3,8023139,0,2
    .quad 3,8025187,0,4
    .quad 4,1684955490,0,21
    .quad 4,1818784610,0,20
    .quad 4,1885434484,0,39
    .quad 4,1885693291,0,28
    .quad 4,1918989154,0,24
    .quad 4,1919447906,0,23
    .quad 4,1919907938,0,22
    .quad 4,1953459810,0,25
    .quad 4,1953657203,0,48
    .quad 5,427054949987,0,1
    .quad 5,500068219500,0,3
    .quad 5,500068219508,0,5
    .quad 6,107122496862056,0,71
    .quad 6,124680202892902,0,79
    .quad 6,128008802547302,0,78
    .quad 6,128017463537520,0,17
    .quad 7,27713686096590438,0,73
    .quad 7,28257867042928230,0,72
    .quad 7,28559133382768488,0,58
    .quad 7,30518463020890483,0,50
    .quad 7,30528410093893222,0,74
    .quad 7,31645470958040678,0,77
    .quad 7,31918132749494643,0,56
    .quad 7,33329927066760806,0,75
    .quad 8,3617344268653262696,0,60
    .quad 8,3617350784152989552,0,12
    .quad 8,3617350784253257072,0,15
    .quad 8,3762307098876211571,0,49
    .quad 8,3762310397158977392,0,11
    .quad 8,3762310397259244912,0,14
    .quad 8,7094703641736606327,0,41
    .quad 8,7234013963999081079,0,40
    .quad 8,7815272985046119031,0,42
    .quad 8,8247340372748232048,0,16
    .quad 8,8387236734591396211,0,55
    .quad 8,8389772277107945328,0,18
    .quad 8,8390893796077090406,0,76
    .quad 9,3833233334085842792,54,61
    .quad 9,3833233334085842803,54,47
    .quad 9,7308325668324865896,115,57
    .quad 9,7956002776619510131,100,53
    .quad 9,8101803516020746611,121,52
    .quad 9,8386673810356533096,114,64
    .quad 9,8392847542444584816,101,13
    .quad 9,8392847542544852336,101,10
    .quad 9,8463213099689865825,109,45
    .quad 10,7016436048925258849,25700,30
    .quad 10,7160551237001114721,29537,34
    .quad 10,7232607705622345576,25445,63
    .quad 10,7304665299660273512,25454,62
    .quad 10,7376736113842419560,24941,69
    .quad 10,7376738377055303528,24941,70
    .quad 10,7592910042374092390,13366,81
    .quad 10,7592914371957059426,13366,6
    .quad 10,7886472959880295009,13366,29
    .quad 11,6876843109325760866,3421798,27
    .quad 11,7088506884108596838,7566441,82
    .quad 11,7088511213691563874,6648953,7
    .quad 11,7237128953171046244,7627637,38
    .quad 11,7520837003972147048,6649441,59
    .quad 11,7520837025228879720,6649441,67
    .quad 11,7521962903610554216,3158625,65
    .quad 11,7809069583342466145,6578543,31
    .quad 11,7809628100905759329,6516588,46
    .quad 11,7882826979256134003,7169389,54
    .quad 11,8097317530222554978,6646639,8
    .quad 11,8247343671166200179,7234924,51
    .quad 11,8313472741607961697,7364983,33
    .quad 12,6859677632273807208,1702257000,66
    .quad 12,7376724019114898529,1701015141,35
    .quad 12,7885647256558515814,875981151,80
    .quad 12,8313472741607961697,1701998452,32
    .quad 13,6874304336977226082,499850898534,26
    .quad 13,7381223267739069542,495874302559,83
    .quad 13,8461547236694652776,224250978156,68
    .quad 13,8463213099689865825,224250978157,44
    .quad 13,8463213099689865825,224251174765,43
    .quad 15,7237128953171046244,14696512104981365,37
    .quad 15,7237128953171046244,14696524989883253,36
    .quad 16,8097317530222554978,7310601558543395695,9
.size k_compiler_intrinsicid,.-k_compiler_intrinsicid
