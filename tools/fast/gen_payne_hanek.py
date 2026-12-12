#!/usr/bin/env python3
"""Generate/check the full-range 1632-bit 2/pi reducer, no runtime cache."""
from decimal import Decimal,localcontext
from pathlib import Path
import argparse,struct
ROOT=Path(__file__).resolve().parents[2]
BEGIN='# BEGIN generated full-range reduction\n';END='# END generated full-range reduction\n'
def constant(precision):
 with localcontext() as c:
  c.prec=precision;m=1;l=13591409;x=1;k=6;s=Decimal(l)
  for i in range(1,precision//14+3):
   m=m*(k*k*k-16*k)//(i*i*i);l+=545140134;x*=-262537412640768000;s+=Decimal(m*l)/x;k+=12
  pi=426880*Decimal(10005).sqrt()/s
  return int((Decimal(2)/pi)*(1<<1632))
def bits(x):return struct.unpack('<Q',struct.pack('<d',x))[0]
def generated():
 c=constant(600);assert c==constant(700)
 table=f'{c:0408x}';assert table.startswith('a2f9836e4e441529fc2757d1')
 ph=bits(1.5707963267948966)&~((1<<27)-1);pl=bits(1.5707963267948966-struct.unpack('<d',struct.pack('<Q',ph))[0])
 return BEGIN+f'''# A 53-bit significand times base-2^24 limbs uses at most 50 bits per
# column. 1632 retained reciprocal bits leave >600 guard bits even at DBL_MAX.
# Only quotient mod four and a normalized 106-bit fraction are reconstructed.
# Scratch belongs to this call; there is no mutable shared table or disk cache.
private f64_ph_digit i:
    unsafe:
        if i < 0 or i >= 68
            return 0
        digits: "{table}"
        at: (67 - i) * 6
        out: 0
        j: 0
        as long as j < 6
            d: peek_byte(digits, at + j) - 48
            if d > 9
                d: d - 39
            out: out * 16 + d
            j: j + 1
        return out
private f64_ph_bit product bit:
    unsafe:
        if bit < 0 or bit >= 1704
            return 0
        return band(bshr(peek_i64(product, (bit / 24) * 8), bit % 24), 1)
private f64_ph_reduce x:
    unsafe:
        ax: band(x, 9223372036854775807)
        exponent: bshr(ax, 52) - 1075
        mantissa: bor(band(ax, 4503599627370495), 4503599627370496)
        m0: band(mantissa, 16777215)
        m1: band(bshr(mantissa, 24), 16777215)
        m2: bshr(mantissa, 48)
        # A private one-page mapping is owned and unmapped by this reducer.
        # Do not make fast callers participate in the scoped bump arena.
        product: syscall(9, 0, 4096, 3, 34, 0 - 1, 0)
        if product < 0
            syscall(60, 71, 0, 0, 0, 0, 0)
        syscall(28, product, 4096, 15, 0, 0, 0)
        carry: 0
        i: 0
        as long as i < 71
            column: f64_ph_digit(i) * m0 + f64_ph_digit(i - 1) * m1 + f64_ph_digit(i - 2) * m2 + carry
            poke_i64(product, i * 8, band(column, 16777215))
            carry: bshr(column, 24)
            i: i + 1
        shift: 1632 - exponent
        q: f64_ph_bit(product, shift) + f64_ph_bit(product, shift + 1) * 2
        negative: f64_ph_bit(product, shift - 1)
        if negative is 1
            q: band(q + 1, 3)
            carry: 1
            i: 0
            as long as i < 71
                column: 16777215 - peek_i64(product, i * 8) + carry
                poke_i64(product, i * 8, band(column, 16777215))
                carry: bshr(column, 24)
                i: i + 1
        top: shift - 1
        as long as f64_ph_bit(product, top) is 0 and top >= 0
            top: top - 1
        high: 0
        low: 0
        i: 0
        as long as i < 53
            high: high * 2 + f64_ph_bit(product, top - i)
            low: low * 2 + f64_ph_bit(product, top - 53 - i)
            i: i + 1
        highf: f64_ldexp(f64_from_i64(high), top - shift - 52)
        lowf: f64_ldexp(f64_from_i64(low), top - shift - 105)
        p: f64_mul(highf, 4609753056924675352)
        cap: f64_math_cap
        if cap < 0
            cap: hw_fma_have()
            f64_math_cap: cap
        error: 0
        if cap is 1
            error: hw_fma(highf, 4609753056924675352, f64_neg(p))
        if not
            # Dekker's split retains the product residual without FMA.
            split: f64_mul(highf, {bits(134217729.)})
            ah: f64_sub(split, f64_sub(split, highf))
            al: f64_sub(highf, ah)
            error: f64_sub(f64_mul(ah, {ph}), p)
            error: f64_add(error, f64_mul(ah, {pl}))
            error: f64_add(error, f64_mul(al, {ph}))
            error: f64_add(error, f64_mul(al, {pl}))
        tail: f64_add(f64_mul(lowf, 4609753056924675352), f64_mul(highf, 4364452196894661639))
        result: f64_add(p, f64_add(error, tail))
        if x < 0
            q: 0 - q
            negative: 1 - negative
        syscall(11, product, 4096, 0, 0, 0, 0)
        f64_rq: q
        if negative is 1
            return f64_neg(result)
        return result
'''+END

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true');args=ap.parse_args()
 p=ROOT/'library/core/f64.sov';s=p.read_text();g=generated()
 if BEGIN in s:
  a=s.index(BEGIN);b=s.index(END,a)+len(END)
 else:a=b=s.index('f64_red x:')
 if args.write:p.write_text(s[:a]+g+s[b:])
 else:assert s[a:b]==g,'stale full-range reduction source'
 print('1632 reciprocal bits agree at 600/700 decimal digits; source verified')
if __name__=='__main__':main()
