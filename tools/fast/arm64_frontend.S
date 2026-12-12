/* T5: Sovren stack ABI, 16-byte argument slots, frameless BTI leaves.
 * Only x0..x17 and v0..v7 are clobbered. Every wide read is length guarded.
 * Source authorization in gen_arm64_frontend.py retains scalar fallback.
 */
.text
.macro global_ptr reg, symbol
 adrp \reg, \symbol
 add \reg, \reg, :lo12:\symbol
 ldr \reg, [\reg]
.endm
/* Exact source hash, without frames/calls/stack temporaries. */
.macro hash
 mov x3, #5381
 mov x4, #0
 movz x12, #31765, lsl #0
 movk x12, #32586, lsl #16
 movk x12, #31161, lsl #32
 movk x12, #40503, lsl #48
 cmp x1, #8
 b.lt 2f
1:
 ldr x6, [x0, x4]
 eor x3, x3, x6
 mul x3, x3, x12
 add x4, x4, #8
 sub x6, x1, x4
 cmp x6, #8
 b.ge 1b
2:
 cmp x4, x1
 b.ge 4f
3:
 ldrb w6, [x0, x4]
 add x3, x3, x3, lsl #5
 add x3, x3, x6
 add x4, x4, #1
 cmp x4, x1
 b.lt 3b
4:
 eor x3, x3, x3, lsr #33
 movz x12, #60239, lsl #0
 movk x12, #10196, lsl #16
 movk x12, #44605, lsl #32
 movk x12, #49842, lsl #48
 mul x3, x3, x12
 eor x3, x3, x3, lsr #29
.endm

.global af_id_hash
af_id_hash:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 hash
 global_ptr x6, TAB_MASK
 and x0, x3, x6
 ret

.global af_str_eq
af_str_eq:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 ldr x2, [sp, #32]
 cmp x2, #0
 b.le .Lequal
 cmp x2, #16
 b.lt .Lcmp8
.Lcmp16:
 ldr q0, [x0], #16
 ldr q1, [x1], #16
 cmeq v0.16b, v0.16b, v1.16b
 uminv b0, v0.16b
 umov w3, v0.b[0]
 cmp w3, #255
 b.ne .Ldifferent
 sub x2, x2, #16
 cmp x2, #16
 b.ge .Lcmp16
.Lcmp8:
 cmp x2, #8
 b.lt .Lcmpbytes
 ldr x3, [x0], #8
 ldr x4, [x1], #8
 cmp x3, x4
 b.ne .Ldifferent
 sub x2, x2, #8
.Lcmpbytes:
 cbz x2, .Lequal
.Lcmpbyte:
 ldrb w3, [x0], #1
 ldrb w4, [x1], #1
 cmp w3, w4
 b.ne .Ldifferent
 subs x2, x2, #1
 b.ne .Lcmpbyte
.Lequal:
 mov x0, #1
 ret
.Ldifferent:
 mov x0, #0
 ret

.global af_source_lf
af_source_lf:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 ldr x2, [sp, #32]
 tbnz x1, #63, .Lfallback_source_lf
 cmp x1, x2
 b.ge .Llfend
 movi v1.16b, #10
.Llfwide:
 sub x3, x2, x1
 cmp x3, #16
 b.lt .Llftail
 add x3, x0, x1
 ldr q0, [x3]
 cmeq v0.16b, v0.16b, v1.16b
 umaxv b0, v0.16b
 umov w3, v0.b[0]
 cbnz w3, .Llftail
 add x1, x1, #16
 b .Llfwide
.Llftail:
 cmp x1, x2
 b.ge .Llfend
 ldrb w3, [x0, x1]
 cmp w3, #10
 b.eq .Llfhit
 add x1, x1, #1
 b .Llftail
.Llfhit:
 mov x0, x1
 ret
.Llfend:
 mov x0, x2
 ret

.Lfallback_source_lf:
 b af_fallback_source_lf

.global af_word_len
af_word_len:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 tbnz x0, #63, .Lfallback_word_len
 global_ptr x2, src
 global_ptr x3, cls
 mov x4, #0
.Lword:
 adds x5, x0, x4
 b.vs .Lfallback_word_len
 cmp x5, x1
 b.ge .Lwordend
 ldrb w5, [x2, x5]
 ldrb w5, [x3, x5]
 cmp w5, #1
 b.ne .Lwordend
 add x4, x4, #1
 b .Lword
.Lwordend:
 mov x0, x4
 ret
.Lfallback_word_len:
 b af_fallback_word_len

.global af_kw_is
af_kw_is:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 ldr x2, [sp, #32]
 tbnz x0, #63, .Lfallback_kw_is
 tbnz x2, #63, .Lfallback_kw_is
 adds x3, x0, x2
 b.vs .Lfallback_kw_is
 global_ptr x4, src
 add x0, x4, x0
 mov x5, #0
.Lkeyword:
 cmp x5, x2
 b.ge .Lkeywordend
 ldrb w6, [x0, x5]
 ldrb w7, [x1, x5]
 cmp w6, w7
 b.ne .Lkeywordno
 add x5, x5, #1
 b .Lkeyword
.Lkeywordend:
 ldrb w6, [x0, x2]
 global_ptr x4, cls
 ldrb w6, [x4, x6]
 cmp w6, #1
 cset x0, ne
 ret
.Lkeywordno:
 mov x0, #0
 ret
.Lfallback_kw_is:
 b af_fallback_kw_is

.global af_sym_probe
af_sym_probe:
 bti c
 ldr x0, [sp]
 ldr x1, [sp, #16]
 ldr x2, [sp, #32]
 cmp x1, #0
 b.le .Lsymnone
 lsr x4, x1, #32
 cbnz x4, .Lfallback_sym_probe
 global_ptr x4, TAB_MASK
 cmp x4, #4095
 b.ne .Lfallback_sym_probe
 hash
 and x3, x3, #4095
 global_ptr x5, syms
 mov x4, #0
.Lprobe:
 add x6, x3, x4
 and x6, x6, #4095
 add x6, x5, x6, lsl #4
 ldp w7, w8, [x6, #8]
 cbz w7, .Lintern
 cmp x7, x1
 b.ne .Lnextprobe
 ldr x7, [x6]
 mov x9, #0
.Lnamewords:
 sub x10, x1, x9
 cmp x10, #8
 b.lt .Lnametail
 ldr x10, [x0, x9]
 ldr x11, [x7, x9]
 cmp x10, x11
 b.ne .Lnextprobe
 add x9, x9, #8
 b .Lnamewords
.Lnametail:
 cmp x9, x1
 b.ge .Lsymfound
 ldrb w10, [x0, x9]
 ldrb w11, [x7, x9]
 cmp w10, w11
 b.ne .Lnextprobe
 add x9, x9, #1
 b .Lnametail
.Lsymfound:
 mov x0, x8
 ret
.Lnextprobe:
 add x4, x4, #1
 cmp x4, #4096
 b.lt .Lprobe
.Lsymnone:
 mov x0, #0
 ret
.Lintern:
 cbz x2, .Lsymnone
 adrp x9, nsym
 add x9, x9, :lo12:nsym
 ldr x8, [x9]
 cmp x8, #4095
 b.ge .Lsymfull
 add x8, x8, #1
 str x8, [x9]
 str x0, [x6]
 stp w1, w8, [x6, #8]
 mov x10, #0
 cmp x1, #5
 b.lt .Lprefixdone
 ldr w11, [x0]
 movz w12, #0x735f
 movk w12, #0x766f, lsl #16
 cmp w11, w12
 b.ne .Lprefixdone
 ldrb w11, [x0, #4]
 cmp w11, #95
 cset x10, eq
.Lprefixdone:
 global_ptr x9, id_sov
 strb w10, [x9, x8]
 mov x0, x8
 ret
.Lsymfull:
 adrp x9, bad
 add x9, x9, :lo12:bad
 mov x10, #65
 str x10, [x9]
 global_ptr x10, epos
 adrp x9, bad_at
 add x9, x9, :lo12:bad_at
 str x10, [x9]
 b .Lsymnone
.Lfallback_sym_probe:
 b af_fallback_sym_probe

.global af_end
af_end:
.section .note.GNU-stack,"",@progbits
