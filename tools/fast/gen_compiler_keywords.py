#!/usr/bin/env python3
"""Emit bounded packed keyword perfect hashes (implementation data only)."""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATEMENTS = "if as forever defer leave return stop scoped secret unsafe match print wipe repeat".split()
INTRINSICS = "cfunc clz lzcnt ctz tzcnt bounds_i64 bounds_byte bounds_poke bounds_poke_byte peek_byte poke_i64 poke_i32 poke_byte peek_i64 peek_i32 peek_ptr popcnt popcount bor bshl band bxor bshr bsar bnot bits_of_float bits_to_f64 keep arch_arm64 atomic_add atomic_load atomic_store atomic_swap atomic_cas atomic_fence dot_product_i64 dot_product_f64 dot_product trap wrap_add wrap_sub wrap_mul array_sum_i64 array_sum_f64 array_sum arena_alloc sw_sha256 sqrt sqrt_f64 syscall simd_strlen simd_copy simd_find simd_memmem simd_set simd_eq hw_cycles hw_have hw_sha_have hw_crc32 hw_sha256 hw_ecb_enc hw_ecb_dec hw_aesctr hw_chacha20 hw_avx2_have hw_fma_have hw_matmul_f64 hw_sin_fma hw_exp_fma hw_fma f64_add f64_sub f64_mul f64_div f64_sqrt f64_cmp f64_lt f64_eq f64_from_i64 f64_to_i64 f64_to_bits float_of_bits".split()


def layout(words):
    rows = []
    for number, word in enumerate(words, 1):
        raw = word.encode().ljust(16, bytes(1))
        rows.append((len(word), int.from_bytes(raw[:8], "little"), int.from_bytes(raw[8:], "little"), number))
    assert len(rows) == len(set(row[:3] for row in rows))
    assert len(rows) < 256, "byte-sized keyword identities"
    bits = max(1, (len(rows) * 4 - 1).bit_length())
    mask = (1 << 64) - 1
    keys = [lo ^ (((hi << 17) | (hi >> 47)) & mask) ^ (n << 48)
            for n, lo, hi, _ in rows]
    assert len(keys) == len(set(keys)), "packed keyword fold collision"
    for salt in range(1, 100000):
        multiplier = ((salt * 0x9e3779b97f4a7c15) & mask) | 1
        buckets = [((key * multiplier) & mask) >> (64 - bits) for key in keys]
        if len(buckets) == len(set(buckets)):
            break
    else:
        raise AssertionError("no bounded keyword perfect hash")
    index = [0] * (1 << bits)
    for bucket, row in zip(buckets, rows):
        index[bucket] = row[3]
    return rows, index, multiplier, bits


def kernel(name, words):
    rows, index, multiplier, bits = layout(words)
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
    mov rax,r11
    rol rax,17
    xor rax,r10
    mov rcx,rsi
    shl rcx,48
    xor rax,rcx
    movabs rcx,0x{multiplier:016x}
    imul rax,rcx
    shr rax,{64 - bits}
    lea r9,[rip+{tag}_index]
    movzx eax,byte ptr [r9+rax]
    test eax,eax
    jz {tag}_done
    lea rcx,[rax+rax*2]
    shl rcx,3
    lea r9,[rip+{tag}_table]
    add rcx,r9
    cmp rsi,[rcx]
    jne {tag}_absent
    cmp r10,[rcx+8]
    jne {tag}_absent
    cmp r11,[rcx+16]
    jne {tag}_absent
{tag}_done:
    ret
{tag}_absent:
    xor eax,eax
    ret
{tag}_index:
"""
    text += "".join("    .byte " + ",".join(map(str, index[i:i+32])) + "\n"
                    for i in range(0, len(index), 32))
    text += f".p2align 3\n{tag}_table:\n    .quad 0,0,0\n"
    text += "".join("    .quad " + ",".join(map(str, row[:3])) + "\n" for row in rows)
    return text + f".size k_compiler_{name},.-k_compiler_{name}\n"



def c_kernel(name, words):
    """The same exact packed identities in guarded native C callers."""
    assert words == INTRINSICS, "intrinsic-only initial-letter rejection mask"
    rows, index, multiplier, bits = layout(words)
    output = [
        "I k_compiler_auto_" + name + "(I q,I n){",
        f"  if(n<{min(map(len,words))}||n>{max(map(len,words))})return 0;",
        "  I p=src+q;B c=r8(p,0);",
        "  if(c<97||c>122||!((5016751UL>>(c-97))&1))return 0;",
        "  U lo=0,hi=0,tail=0;I count=n,at=0;",
        "  if(n>=8){lo=r64(p,0);p+=8;count-=8;}",
        "  if(count>=8)tail=r64(p,0);",
        "  else{",
        "    if(count>=4){tail=r32(p,0);at=4;}",
        "    if(count-at>=2){tail|=(U)*(const AH*)(p+at)<<(at*8);at+=2;}",
        "    if(count>at)tail|=(U)r8(p,at)<<(at*8);",
        "  }",
        "  if(n>=8)hi=tail;else lo=tail;",
        "  static const B index[] __attribute__((aligned(8)))={",
        *["    "+",".join(map(str,index[i:i+32]))+"," for i in range(0,len(index),32)],
        "  };",
        "  static const U table[][3] __attribute__((aligned(8)))={",
        "    {0,0,0},",
        *["    {"+",".join(str(v)+"UL" for v in row[:3])+"}," for row in rows],
        "  };",
        "  I index_at,table_at;",
        '  __asm__("lea %c1(%%rip),%0" : "=r"(index_at) : "i"(index));',
        '  __asm__("lea %c1(%%rip),%0" : "=r"(table_at) : "i"(table));',
        "  U key=lo^((hi<<17)|(hi>>47))^((U)n<<48);",
        f"  I id=r8(index_at,(key*{multiplier}UL)>>{64-bits});",
        "  if(!id)return 0;",
        "  I row=table_at+id*24;",
        "  return r64(row,0)==(U)n&&r64(row,8)==lo&&r64(row,16)==hi?id:0;",
        "}",
    ]
    return "\n".join(output)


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
