.text
/* AAPCS -> Sovren stack argument adapter, used only by the gate. */
.macro adapter name, target
.global \name
.type \name,%function
\name:
 bti c
 stp x29,x30,[sp,#-16]!
 sub sp,sp,#48
 str x0,[sp]
 str x1,[sp,#16]
 str x2,[sp,#32]
 bl \target
 add sp,sp,#48
 ldp x29,x30,[sp],#16
 ret
.endm
adapter call_hash, af_id_hash
adapter call_eq, af_str_eq
adapter call_lf, af_source_lf
adapter call_word, af_word_len
adapter call_kw, af_kw_is
adapter call_sym, af_sym_probe
/* Validates that unusual indices and changed table masks select fallback. */
.global af_fallback_source_lf
af_fallback_source_lf:
 mov x0,#-1
 ret
.global af_fallback_word_len
af_fallback_word_len:
 mov x0,#-1
 ret
.global af_fallback_kw_is
af_fallback_kw_is:
 mov x0,#-1
 ret
.global af_fallback_sym_probe
af_fallback_sym_probe:
 mov x0,#-1
 ret
.section .note.GNU-stack,"",@progbits
