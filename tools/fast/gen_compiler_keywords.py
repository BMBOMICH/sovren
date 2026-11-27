#!/usr/bin/env python3
"""Emit bounded packed keyword binary searches (implementation data only)."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATEMENTS = "if as forever defer leave return stop scoped secret unsafe match print wipe repeat".split()
INTRINSICS = "cfunc clz lzcnt ctz tzcnt bounds_i64 bounds_byte bounds_poke bounds_poke_byte peek_byte poke_i64 poke_i32 poke_byte peek_i64 peek_i32 peek_ptr popcnt popcount bor bshl band bxor bshr bsar bnot bits_of_float bits_to_f64 keep arch_arm64 atomic_add atomic_load atomic_store atomic_swap atomic_cas atomic_fence dot_product_i64 dot_product_f64 dot_product trap wrap_add wrap_sub wrap_mul array_sum_i64 array_sum_f64 array_sum arena_alloc sw_sha256 sqrt sqrt_f64 syscall simd_strlen simd_copy simd_find simd_memmem simd_set simd_eq hw_cycles hw_have hw_sha_have hw_crc32 hw_sha256 hw_ecb_enc hw_ecb_dec hw_aesctr hw_chacha20 hw_avx2_have hw_fma_have hw_matmul_f64 hw_sin_fma hw_exp_fma hw_fma f64_add f64_sub f64_mul f64_div f64_sqrt f64_cmp f64_lt f64_eq f64_from_i64 f64_to_i64 f64_to_bits float_of_bits".split()


def kernel(name, words):
    rows = []
    for number, word in enumerate(words, 1):
        raw = word.encode().ljust(16, bytes(1))
        rows.append((len(word), int.from_bytes(raw[:8], "little"), int.from_bytes(raw[8:], "little"), number))
    assert len(rows) == len(set(row[:3] for row in rows))
    rows.sort()
    tag = ".L" + name
    text = f"""
.global k_compiler_{name}
.type k_compiler_{name},@function
k_compiler_{name}:
    xor eax,eax
    cmp rsi,{min(map(len, words))}
    jl {tag}_done
    cmp rsi,{max(map(len, words))}
    jg {tag}_done
    mov r9,[rip+0x7f060015] /* src */
    add r9,rdi
    xor r10d,r10d /* first 8 bytes */
    xor r11d,r11d /* next 8 bytes */
    cmp rsi,8
    jb {tag}_short
    mov r10,[r9]
    lea r8,[r9+8]
    lea rcx,[rsi-8]
    jmp {tag}_tail
{tag}_short:
    mov r8,r9
    mov rcx,rsi
{tag}_tail:
    xor edx,edx
    cmp rcx,8
    jb {tag}_four
    mov rdx,[r8]
    jmp {tag}_packed
{tag}_four:
    test cl,4
    jz {tag}_two
    mov edx,[r8]
    add r8,4
{tag}_two:
    xor edi,edi
    test cl,2
    jz {tag}_one
    movzx edi,word ptr [r8]
    add r8,2
{tag}_one:
    test cl,1
    jz {tag}_merge
    movzx eax,byte ptr [r8]
    test cl,2
    jz {tag}_byte_low
    shl eax,16
{tag}_byte_low:
    or edi,eax
{tag}_merge:
    test cl,4
    jz {tag}_merge_low
    shl rdi,32
{tag}_merge_low:
    or rdx,rdi
{tag}_packed:
    cmp rsi,8
    jb {tag}_small_packed
    mov r11,rdx
    jmp {tag}_search
{tag}_small_packed:
    mov r10,rdx
{tag}_search:
    lea r9,[rip+{tag}_table]
    xor edi,edi
    mov edx,{len(rows)}
{tag}_probe:
    cmp rdi,rdx
    jae {tag}_absent
    lea rax,[rdi+rdx]
    shr rax,1
    mov rcx,rax
    shl rcx,5
    add rcx,r9
    cmp rsi,[rcx]
    jb {tag}_left
    ja {tag}_right
    cmp r10,[rcx+8]
    jb {tag}_left
    ja {tag}_right
    cmp r11,[rcx+16]
    jb {tag}_left
    ja {tag}_right
    mov rax,[rcx+24]
{tag}_done:
    ret
{tag}_left:
    mov rdx,rax
    jmp {tag}_probe
{tag}_right:
    lea rdi,[rax+1]
    jmp {tag}_probe
{tag}_absent:
    xor eax,eax
    ret
.p2align 3
{tag}_table:
"""
    text += "".join("    .quad " + ",".join(map(str, row)) + "\n" for row in rows)
    return text + f".size k_compiler_{name},.-k_compiler_{name}\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    text = "/* Generated packed keyword tables; never source/result translations. */\n.intel_syntax noprefix\n.text\n"
    text += kernel("stmtid", STATEMENTS) + kernel("intrinsicid", INTRINSICS)
    p = ROOT / "kernels_compiler_keywords.S"
    if a.write:
        p.write_text(text)
    else:
        assert p.read_text() == text, "stale compiler keyword assembly"
    print(len(STATEMENTS), "statement and", len(INTRINSICS), "intrinsic packed IDs match")


if __name__ == "__main__":
    main()
