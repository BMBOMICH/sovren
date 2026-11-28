#!/usr/bin/env python3
"""HMAC/PBKDF2 byte oracles, aliasing, cleanup and bounded iteration input."""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PRELUDE = """use auth
send p n:
    sn: 1
    if arch_arm64() is 1
        sn: 64
    syscall(sn, 1, p, n, 0, 0, 0)
    return 0
zeroed p n:
    i: 0
    as long as i < n
        if peek_byte(p, i) is not 0
            return 0
        i: i + 1
    return 1
main:
    key: _sov_heap_alloc(258)
    msg: _sov_heap_alloc(1025)
    out: _sov_heap_alloc(96)
    i: 0
    as long as i < 257
        poke_byte(key, i, (i * 17 + 3) % 256)
        i: i + 1
    i: 0
    as long as i < 1024
        poke_byte(msg, i, (i * 31 + 9) % 256)
        i: i + 1
"""


def fixture():
    lines, expected = [PRELUDE], bytearray()
    key = bytes((i * 17 + 3) % 256 for i in range(257))
    msg = bytes((i * 31 + 9) % 256 for i in range(1024))
    cases = [(k, m) for k in (0, 1, 20, 32, 63, 64, 65, 100, 131, 257)
             for m in (0, 65, 1024)]
    for k, m in cases:
        lines.append(f"    hmac_raw(key, {k}, msg, {m}, out)\n    send(out, 32)\n")
        expected += hmac.digest(key[:k], msg[:m], "sha256")
    # The output may alias either input; all input-dependent work must finish
    # before the output and private scratch are released.
    lines.append("    hmac_raw(key, 257, msg, 1024, msg)\n    send(msg, 32)\n")
    expected += hmac.digest(key, msg, "sha256")
    lines.append("    mem_copy(msg, key, 32)\n    hmac_raw(key, 257, msg, 32, key)\n    send(key, 32)\n")
    expected += hmac.digest(key, key[:32], "sha256")
    # Restore binary inputs, then derive multiple output blocks and partial
    # tails. The password crosses HMAC's hash-key boundary.
    lines.append("""    i: 0
    as long as i < 257
        poke_byte(key, i, (i * 17 + 3) % 256)
        i: i + 1
    i: 0
    as long as i < 1024
        poke_byte(msg, i, (i * 31 + 9) % 256)
        i: i + 1
""")
    pb = [(it, n) for it in (1, 2, 17) for n in (1, 31, 32, 33, 64, 65)]
    for it, n in pb:
        lines.append(f"    print_unused: pbkdf2_sha256(key, 131, msg, 65, {it}, {n}, out)\n    send(out, {n})\n")
        expected += hashlib.pbkdf2_hmac("sha256", key[:131], msg[:65], it, n)
    # Capture the exact next 128-byte block, which hmac_raw uses for its
    # 65-byte key scratch. Free wipes the whole capacity and its live magic.
    lines.append("""    copied: _sov_heap_alloc(65)
    _sov_free(copied)
    hmac_raw(key, 32, msg, 17, out)
    print zeroed(copied, 128)
    print peek_i64(copied, 0 - 8) is 3472358103605202771
    before: _sov_span_count()
    i: 0
    as long as i < 1000
        hmac_raw(key, 32, msg, 17, out)
        i: i + 1
    print _sov_span_count() is before
    poke_byte(out, 0, 77)
""")
    expected += b"1\n1\n1\n"
    invalid = [(-1, 0, 1, 32), (0, -1, 1, 32), (0, 0, 0, 32),
               (0, 0, -1, 32), (0, 0, 1, 0), (0, 0, 1, -1),
               (0, 0, 1, 137438953441), (0, 9223372036854775807, 1, 32)]
    for kn, mn, it, n in invalid:
        lines.append(f"    print pbkdf2_sha256(key, {kn}, msg, {mn}, {it}, {n}, out)\n")
        expected += b"0\n"
    lines.append("    print peek_byte(out, 0)\n")
    expected += b"77\n"
    lines.append("""    hmac_raw(key, 32, msg, 17, out)
    print hmac_verify(key, 32, msg, 17, out)
    poke_byte(out, 0, bxor(peek_byte(out, 0), 1))
    print hmac_verify(key, 32, msg, 17, out)
    print hmac_raw(key, 0 - 1, msg, 0, out)
    print hmac_raw(key, 0, msg, 0 - 1, out)
    print hmac_raw(key, 0, msg, 9223372036854775807, out)
    print hmac_raw(key, 0, msg, 0, 0)
    print hmac_verify(key, 0 - 1, msg, 0, out)
    print pbkdf2_sha256(key, 0, msg, 0, 1, 32, 0)
""")
    expected += b"1\n0\n0\n0\n0\n0\n0\n0\n"
    for word, want in [("", 0), ("0", 0), ("099999", 99999), ("100000", 100000),
                       ("10000000", 10000000), ("10000001", 0),
                       ("99999999999999999999999", 0), ("-1", 0), ("12x", 0),
                       ("18446744073709651616", 0)]:
        lines.append(f'    print auth_num("{word}")\n')
        expected += f"{want}\n".encode()
    lines.append("""    i: 0
    as long as i < 131
        poke_byte(key, i, 65 + i % 26)
        i: i + 1
    poke_byte(key, 131, 0)
    poke_byte(msg, 0, 104)
    poke_byte(msg, 1, 105)
    poke_byte(msg, 2, 0)
    hex: hmac_sha256(key, msg)
    send(hex, 64)
    return 0
""")
    expected += hmac.new(bytes(65 + i % 26 for i in range(131)), b"hi", "sha256").hexdigest().encode()
    return "".join(lines), bytes(expected), len(cases), len(pb)


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    source, expected, hcases, pcases = fixture()
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-hmac-kdf-") as td:
        td = Path(td)
        src = td / "kat.sov"
        src.write_text(source)
        for lane, prefix, rel in [
            ("x86-64", [], "compilers/linux/compiler"),
            ("arm64-qemu", ["qemu-aarch64"], "compilers/linux/arm64/compiler.arm64")
        ]:
            cc, out = ROOT / rel, td / lane
            p = run([*prefix, cc, src, "-o", out, "--unsafe"])
            assert p.returncode == 0, (lane, p.stderr)
            p = run([*prefix, out])
            if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
                at = next((i for i, (x,y) in enumerate(zip(p.stdout, expected)) if x != y),
                          min(len(p.stdout), len(expected)))
                raise AssertionError((lane, p.returncode, p.stderr, at,
                                      p.stdout[at:at+80].hex(), expected[at:at+80].hex()))
            rows.append(dict(lane=lane, passed=True,
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                             output_sha256=hashlib.sha256(expected).hexdigest()))
            print("ok", lane, hcases, "HMAC,", pcases, "PBKDF2, aliasing and cleanup", flush=True)
    if a.output:
        a.output.write_text(json.dumps(dict(passed=True, hmac_cases=hcases, pbkdf2_cases=pcases,
                                           lanes=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
