#!/usr/bin/env python3
"""Execute repaired public APIs; body materialization alone cannot qualify these."""
import argparse
import ctypes
import ctypes.util
import json
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile
from common import ROOT, constrain, pins, report, run, sha
sys.path.insert(0, str(ROOT / "tools"))
from legacy_suite import read_suite

CASES = [
    ("retained-mmio-owned-memory-widths", '''use nonportable/mmio
main:
    unsafe:
        p: _sov_heap_alloc(24)
        _sov_mem_set(p,17,24)
        mmio_w8(p + 1,255)
        print mmio_r8(p)
        print mmio_r8(p + 1)
        print mmio_r8(p + 2)
        mmio_w64(p + 8,1234567890)
        print mmio_r64(p + 8)
        print mmio_r8(p + 7)
        print mmio_r8(p + 16)
''', "17\n255\n17\n1234567890\n17\n17\n"),
    ("retained-testrun-counters-and-lazy-source-list", '''use nonportable/testrun
main:
    unsafe:
        lines: tr_flat_get("tests/hello.sov")
        print _sov_list_len(lines) > 0
        print tr_flat_get("tests/hello.sov") is lines
        print _sov_list_len(tr_flat_names)
        print _sov_list_len(tr_flat_bodies)
        tr_ok("first")
        tr_quiet: 1
        tr_bad("failure","got","want")
        print tr_pass
        print tr_fail
        print tr_report()
''', "1\n1\n1\n1\nok first\n1\n1\n\n1 passed, 1 failed\nsome checks failed\n1\n"),
    ("retained-suite-import-and-harness", '''use nonportable/suite
main:
    unsafe:
        tr_ok("suite import")
        return tr_report()
''', "ok suite import\n\n1 passed, 0 failed\nall checks passed\n"),
    ("parameter-substitution", '''use psub
main:
    unsafe:
        args: _sov_list_new()
        args: _sov_list_add(args, "one")
        args: _sov_list_add(args, "two")
        print as text sg_psub("x %1 %2 %9", args)
''', "x one two %9\n"),
    ("line-descriptors-grow", '''use sp
main:
    unsafe:
        print sp_lines("one\\n  two\\n #x\\n\\nlast")
        print peek_i64(sp_ar, 32 + 16)
        print peek_i64(sp_ar, 64 + 16)
        print peek_i64(sp_ar, 96 + 24)
        input: _sov_heap_alloc(12001)
        i: 0
        as long as i < 6000
            poke_byte(input, i * 2, 120)
            poke_byte(input, i * 2 + 1, 10)
            i: i + 1
        poke_byte(input, 12000, 0)
        print sp_lines(input)
        print sp_cap >= 6000
        print peek_i64(sp_ar, 5999 * 32)
        print peek_i64(sp_ar, 5999 * 32 + 8)
''', "5\n2\n4294967297\n-1\n6000\n1\n11998\n1\n"),
    ("interner-rehash-preserves-ids", '''use sp
use num
main:
    unsafe:
        i: 0
        errors: 0
        as long as i < 3000
            name: str_cat("symbol_", num_text(i))
            if sp_intern(name, 0, str_len(name)) is not i
                errors: errors + 1
            i: i + 1
        i: 0
        as long as i < 3000
            name: str_cat("symbol_", num_text(i))
            if sp_intern(name, 0, str_len(name)) is not i
                errors: errors + 1
            i: i + 1
        print errors
        print sp_ent_n
        print sp_ht_cap >= 6000
''', "0\n3000\n1\n"),
    ("statistics-sorted-median", '''use stats
main:
    unsafe:
        v: vec_new(4)
        v: vec_push(v, 5)
        v: vec_push(v, 1)
        v: vec_push(v, 3)
        v: vec_push(v, 2)
        print st_sum(v)
        print st_min(v)
        print st_max(v)
        print st_median(v)
        print vec_get(v, 0)
''', "11\n1\n5\n2500000\n5\n"),
    ("explicit-environment-access", '''use env
main:
    unsafe:
        print env_get("SOVREN_QUALIFICATION_VALUE")
        print env_has("SOVREN_QUALIFICATION_VALUE")
        print env_has("SOVREN_QUALIFICATION_MISSING")
        print str_len(_sov_env_at(-1))
''', "explicit-value\n1\n0\n0\n"),
    ("regex-public-context", '''use regex
main:
    unsafe:
        rx: rx_compile("a(b|c)+d")
        print rx is not 0
        print rx_contains(rx, "xabcd", 5)
        print rx_contains(rx, "axd", 3)
        print rx_compile("a{2}") is 0
''', "1\n1\n0\n1\n"),
]

def bits(value):
    return int.from_bytes(struct.pack("<d", value), "little", signed=True)

def fma_case():
    libm = ctypes.CDLL(ctypes.util.find_library("m"))
    fma = libm.fma
    fma.argtypes = (ctypes.c_double, ctypes.c_double, ctypes.c_double)
    fma.restype = ctypes.c_double
    values = [(1.5, 2.0, .25), (1+2**-52, 1-2**-52, -1),
              (2**-1022, .5, 2**-1074), (-0.0, 2.0, -0.0),
              (2**1023, 2.0, -2**1023), (2**-1000, 2**-74, 0.0)]
    rng = random.Random(941)
    for _ in range(192):
        triple = tuple(rng.uniform(-2, 2) * 2.0**rng.randrange(-500, 500) for _ in range(3))
        values.append(triple)
    source = "use f64\nmain:\n    unsafe:\n"
    expected = []
    for a, b, c in values:
        args = ",".join(str(bits(v)) for v in (a, b, c))
        source += f"        print f64_fma({args})\n"
        expected.append(str(bits(fma(a, b, c))))
    return ("fused-binary64-vs-libm", source, "\n".join(expected)+"\n")

def bitcast_case():
    # Volatile process argc keeps each raw payload dynamic through both casts.
    values = [sign | (exponent << 52) | fraction
              for sign in (0, 1 << 63) for exponent in range(2048)
              for fraction in (0, 1, (1 << 51), (1 << 52) - 1)]
    rng = random.Random(210)
    values += [rng.getrandbits(64) for _ in range(256)]
    # Batch arithmetic generates all exponent/sign classes at runtime. Reading
    # and writing the bits must preserve signaling NaNs and signed zeros too.
    source = "roundtrip value:\n    return bits_of_float(float_of_bits(value))\nmain argc argv:\n    unsafe:\n"
    source += "        sign: 0\n        as long as sign < 2\n            exponent: 0\n            as long as exponent < 2048\n"
    source += "                base: bor(bshl(sign,63),bshl(exponent,52))\n"
    for fraction in (0, 1, 1 << 51, (1 << 52) - 1):
        source += f"                print roundtrip(bor(base,{fraction}))\n"
    source += "                exponent: exponent + 1\n            sign: sign + 1\n"
    for value in values[16384:]:
        signed = value if value < 1 << 63 else value - (1 << 64)
        source += f"        print roundtrip(bxor({signed},argc - 1))\n"
    expected = "\n".join(str(v if v < 1 << 63 else v - (1 << 64)) for v in values) + "\n"
    return ("P2.10-exact-bitcast-all-exponents", source, expected)


def floating_composition_cases():
    axpy = """main:
    unsafe:
        count: 257
        x: _sov_alloc(count * 8)
        y: _sov_alloc(count * 8)
        i: 0
        as long as i < count
            poke_i64(x,i * 8,bits_of_float((i - 128) * 0.25))
            poke_i64(y,i * 8,bits_of_float((i % 17 - 8) * 0.5))
            i: i + 1
        i: 0
        as long as i < count
            a: float_of_bits(peek_i64(x,i * 8))
            b: float_of_bits(peek_i64(y,i * 8))
            poke_i64(y,i * 8,bits_of_float(1.5 * a + b))
            i: i + 1
        i: 0
        as long as i < count
            print peek_i64(y,i * 8)
            i: i + 1
"""
    def signed_bits(value):
        value = bits(value)
        return value if value < 1 << 63 else value - (1 << 64)
    expected = "".join(str(signed_bits(1.5 * ((i - 128) * .25) + ((i % 17 - 8) * .5))) + "\n" for i in range(257))
    matrix = """use matmul
main:
    unsafe:
        a: _sov_alloc(32)
        b: _sov_alloc(32)
        c: _sov_alloc(32)
        i: 0
        as long as i < 4
            value: bits_of_float((i + 1) * 1.0)
            poke_i64(a,i * 8,value)
            poke_i64(b,i * 8,value)
            i: i + 1
        print matmul_f64(a,b,c,2)
        i: 0
        as long as i < 4
            print f64_to_i64(peek_i64(c,i * 8))
            i: i + 1
"""
    return [("P2.10-native-AXPY-257-exact-elements", axpy, expected),
            ("P2.10-matmul-f64-composition", matrix, "0\n7\n10\n15\n22\n")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane", choices=("x86", "arm64"), required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--arm64-kernel", type=Path, default=os.environ.get("SOVREN_ARM64_KERNEL"))
    args = p.parse_args(); constrain(); before = pins()
    runner = [] if args.lane == "x86" else ["qemu-aarch64"]
    cc = ROOT/("compilers/linux/compiler" if args.lane == "x86" else "compilers/linux/arm64/compiler.arm64")
    parts = sorted((ROOT / "library/nonportable/suite").glob("part*.sov"))
    suite = ROOT / "library/nonportable/suite.sov"
    rows = [dict(name="retained-suite-files-within-64-KiB", passed=bool(parts) and
                 all(path.stat().st_size <= 65536 for path in [suite, *parts]),
                 source_bytes={path.relative_to(ROOT).as_posix(): path.stat().st_size for path in [suite, *parts]},
                 scope="source-file ceiling and selected harness execution; complete historical suite behavior is separate")]
    population = json.loads((ROOT / "tools/verification/fixtures/legacy-suite-population.json").read_bytes())
    pattern = r'(?:tr_expect|tr_thread_expect)\("([^"\n]+)", ("(?:[^"\\]|\\.)*"), ("(?:[^"\\]|\\.)*")\)'
    controls = [[name, json.loads(source), json.loads(expected)]
                for name, source, expected in re.findall(pattern, read_suite(ROOT))]
    digest = sha(json.dumps(controls, ensure_ascii=True, separators=(",", ":")).encode())
    rows.append(dict(name="retained-suite-literal-population-preserved", passed=bool(controls) and
                     len(controls) == population["literal_controls"] and digest == population["literal_controls_sha256"],
                     literal_controls=len(controls), literal_controls_sha256=digest,
                     baseline_commit=population["source_commit"], scope=population["scope"]))
    fixtures = [*CASES, fma_case(), bitcast_case(), *floating_composition_cases()]
    from case_batch import native_arm64
    is_native_arm64=args.lane == "arm64" and native_arm64()
    if args.lane == "arm64" and not is_native_arm64:
        if not args.arm64_kernel or not args.arm64_kernel.is_file():
            p.error("the ARM64 API lane requires a full-system Linux guest kernel")
        from arm64_cases import run_cases
        from case_batch import text_process
        evidence = args.output.parent/(args.output.stem+"-artifacts")
        # Supply the same explicit environment as the native subprocess. The
        # launcher runs as uid 65534 and execs the unmodified compiled image.
        with tempfile.TemporaryDirectory(prefix="sov-api-env-", dir="/tmp") as td:
            env_source = Path(td)/"environment.c"
            env_image = Path(td)/"environment"
            env_source.write_text("""#include <unistd.h>
#include <stdlib.h>
int main(int argc,char **argv){
    if(argc<2 || setenv("SOVREN_QUALIFICATION_VALUE","explicit-value",1) ||
       unsetenv("SOVREN_QUALIFICATION_MISSING")) return 126;
    execv(argv[1],argv+1);
    return 127;
}
""")
            command = ["aarch64-linux-gnu-gcc","-Os","-static","-s",str(env_source),"-o",str(env_image)]
            subprocess.run(command,check=True,capture_output=True,timeout=30)
            cases = [dict(name=name, source=text, execute_prefix=["/job/environment"])
                     for name,text,_ in fixtures]
            observed = run_cases(compiler=cc,cases=cases,kernel=args.arm64_kernel,
                                 evidence=evidence,extra_inputs={"environment":env_image},child_timeout=15)
            (evidence/"environment.c").write_bytes(env_source.read_bytes())
            (evidence/"environment-build.json").write_text(json.dumps(dict(
                argv=command,source_sha256=sha(env_source.read_bytes()),
                image_sha256=sha(env_image.read_bytes())),indent=2)+"\n")
        for (name,text,expected), record in zip(fixtures,observed):
            build,execute = text_process(record["build"]),text_process(record["execute"])
            good = bool(execute and (execute["rc"],execute["stdout"],execute["stderr"]) == (0,expected,""))
            rows.append(dict(name=name,passed=good,source_sha256=sha(text.encode()),
                             build=build,execute=execute,expected_stdout=expected))
    else:
        with tempfile.TemporaryDirectory(prefix="sov-library-regressions-", dir="/tmp") as td:
            source = Path(td)/"probe.sov"; binary = Path(td)/"probe"
            for name, text, expected in fixtures:
                source.write_text(text); binary.unlink(missing_ok=True)
                build = run([cc, source, "-o", binary])
                execute = run([binary], env=dict(os.environ, SOVREN_QUALIFICATION_VALUE="explicit-value")) if build["rc"] == 0 and binary.is_file() else None
                good = bool(execute and (execute["rc"], execute["stdout"], execute["stderr"]) == (0, expected, ""))
                rows.append(dict(name=name, passed=good, source_sha256=sha(text.encode()),
                                 build=build, execute=execute, expected_stdout=expected))
    return report("public-library-regressions", rows, args.output, before, lane=args.lane,
                  execution_scope=("native ARM64 Linux" if is_native_arm64 else "full-system ARM64 Linux guest; uid 65534; QEMU TCG" if args.lane=="arm64" else "native x86-64 Linux"),
                  scope="explicit API fixtures, 198 independent libm fma comparisons; native versus guest execution is recorded above")


if __name__ == "__main__":
    raise SystemExit(main())
