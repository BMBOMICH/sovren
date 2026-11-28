# Native narrow floating point (L9)

The Linux x86-64 native frontend provides distinct `f16`, `f32` and `f64`
scalar types. `f16` arrays/fields occupy two bytes; `f32` occupies four.
Constructors, typed parameters, returns, comparisons and byte-accurate loads
and stores retain the existing single compiler mode. Values use exact widened
binary64 carriers between operations.

`f32` arithmetic lowers to SSE `addss`, `subss`, `mulss` and `divss`, avoiding
binary64 arithmetic followed by a rounded store. `f16` arithmetic uses exact
half operands in the single-precision hardware lane and rounds the result to
half. Half packing selects F16C `vcvtps2ph` only after checking CPUID AVX,
OSXSAVE and F16C plus XGETBV XMM/YMM enablement. Earlier CPUs use an integer
round-to-nearest-even conversion. The intermediate float32 conversion uses
round-to-odd correction, preserving half rounding at double-rounding boundaries.
Zero signs, subnormals, overflow, infinities and NaNs are retained; NaN payload
identity is not promised. Half unpacking is exact and requires no optional ISA.

The assembly is maintained in `f16_hardware.S`; its generated inline bytes are
checked by `gen_f16_hardware.py --check`. There is no host compiler or assembler
in the Sovren compilation path. The gate checks all 65,536 half encodings,
801 generated native results, machine opcodes, two-byte arrays, typed calls,
and the same native image under QEMU with F16C disabled. Rebuilt compiler
generations are byte-identical. The f16 C ABI is explicitly rejected until
qualified separately; ARM64 native narrow types remain outside this x86 slice.
