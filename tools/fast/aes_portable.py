#!/usr/bin/env python3
"""FIPS-197 known answers for portable and dispatched AES, all key sizes."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = 'use crypto/aes\nsend p n:\n    unsafe:\n        sn: 1\n        if arch_arm64() is 1\n            sn: 64\n        syscall(sn, 1, p, n, 0, 0, 0)\n        return 0\nmain:\n    unsafe:\n        key: _sov_alloc(32)\n        pt: _sov_alloc(16)\n        ct: _sov_alloc(16)\n        back: _sov_alloc(16)\n        rk: _sov_alloc(240)\n        i: 0\n        as long as i < 32\n            poke_byte(key, i, i)\n            i: i + 1\n        i: 0\n        as long as i < 16\n            poke_byte(pt, i, i * 17)\n            i: i + 1\n        k: 16\n        as long as k <= 32\n            nr: ae_expand_k(key, k, rk)\n            ae_enc_block_n(rk, nr, pt, ct)\n            send(ct, 16)\n            ae_dec_block_n(rk, nr, ct, back)\n            send(back, 16)\n            ae_ecb_enc(rk, nr, pt, ct, 1)\n            send(ct, 16)\n            ae_ecb_dec(rk, nr, ct, back, 1)\n            send(back, 16)\n            k: k + 8\n        mem_zero(ct, 16)\n        poke_byte(ct, 14, 255)\n        poke_byte(ct, 15, 255)\n        ae_ctr_inc(ct)\n        send(ct, 16)\n        return ae_expand_k(key, 0, rk) + ae_ecb_enc(rk, 15, pt, ct, 1)\n'
PT = bytes.fromhex("00112233445566778899aabbccddeeff")
CTS = [bytes.fromhex(s) for s in ("69c4e0d86a7b0430d8cdb78070b4c55a",
                                "dda97ca4864cdfe06eaf70a0ec0d7191",
                                "8ea2b7ca516745bfeafc49904b496089")]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm64", action="store_true")
    a = ap.parse_args()
    runner = ["qemu-aarch64"] if a.arm64 else []
    cc = ROOT / ("compilers/linux/arm64/compiler.arm64" if a.arm64 else "compilers/linux/compiler")

    def run(*args):
        return subprocess.run(["timeout", "-k", "2s", "15s", *runner, *map(str, args)],
                              cwd=ROOT, capture_output=True, timeout=18)

    with tempfile.TemporaryDirectory(prefix="sov-aes-kat-") as td:
        s, out = Path(td) / "aes.sov", Path(td) / "kat"
        s.write_text(SOURCE)
        p = run(cc, s, "-o", out)
        assert p.returncode == 0, p.stderr
        p = run(out)
    expected = b"".join((ct + PT) * 2 for ct in CTS) + bytes(13) + bytes([1, 0, 0])
    assert (p.returncode, p.stdout, p.stderr) == (0, expected, b""), (p.returncode, p.stdout.hex(), p.stderr)
    print("AES-128/192/256 portable and dispatched encrypt/decrypt, CTR carry and invalid lengths passed")


if __name__ == "__main__":
    main()
