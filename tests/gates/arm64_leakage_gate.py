#!/usr/bin/env python3
"""Fresh ARM64 fixed/random timing screens of emitted Sovren operations.

CNTVCT_EL0 reports timer ticks, not core cycles. QEMU results describe the
emulator only. Native ARM64 results are required for the hardware timing lane.
This bounded Welch/variance experiment is not a constant-time proof.
"""
import argparse
import base64
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import statistics
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/gates"))
from fixture_source import unsafe_tasks

OPERATIONS = {
    "aes": ("aes", "ae_expand(key, aux)\n    ae_enc_block(aux, msg, out)", 16),
    "chacha20": ("chacha20", "chacha_block(key, 1, msg, out)", 64),
    "poly1305": ("poly1305", "p1305(key, msg, 64, out)", 16),
    "sha256": ("sha256", "sha256_bytes(key, 64, out)", 32),
    "x25519": ("x25519", "x19(out, key, msg)", 32),
    "ed25519": ("ed25519", "pub: ed_pub_ctx(aux, key)\n    mem_copy(out, pub, 32)\n    _sov_free(pub)", 32),
    "control": ("mem", "if peek_byte(key, 0) > 0\n        i: 0\n        v: 1\n        as long as i < 4000\n            v: wrap_add(wrap_mul(v, 1664525), 1013904223)\n            i: i + 1\n        poke_i64(out, 0, v)", 0),
}


def expected(cipher):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.poly1305 import Poly1305
    if cipher == "aes":
        return Cipher(algorithms.AES(bytes(range(16))), modes.ECB()).encryptor().update(bytes(16))
    if cipher == "chacha20":
        return Cipher(algorithms.ChaCha20(bytes(range(32)), (1).to_bytes(16, "little")), None).encryptor().update(bytes(64))
    if cipher == "poly1305":
        return Poly1305.generate_tag(bytes(range(32)), bytes(64))
    if cipher == "sha256":
        return hashlib.sha256(bytes(range(64))).digest()
    if cipher in ("x25519", "ed25519"):
        cls = x25519.X25519PrivateKey if cipher == "x25519" else ed25519.Ed25519PrivateKey
        return cls.from_private_bytes(bytes(range(32))).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return b""


def source(cipher, count, native=False):
    module, operation, size = OPERATIONS[cipher]
    aux = "ed_init()" if cipher == "ed25519" else "_sov_heap_alloc(256)"
    point = "    poke_byte(msg, 0, 9)\n" if cipher == "x25519" else ""
    # CNTVCT needs instruction barriers as well as memory ordering. Emit a
    # six-instruction BTI/DSB/ISB/MRS/ISB/RET reader in a private W^X page.
    counter = "return cfunc(stamp)" if native else """sn: 228
    if arch_arm64() is 1
        sn: 113
    if syscall(sn, 1, stamp, 0, 0, 0, 0) is not 0
        return 0
    return peek_i64(stamp, 0) * 1000000000 + peek_i64(stamp, 8)"""
    timer_setup = "stamp: _sov_heap_alloc(16)"
    if native:
        words = (0xd503245f, 0xd5033f9f, 0xd5033fdf, 0xd53be040, 0xd5033fdf, 0xd65f03c0)
        timer_setup = "stamp: cn_map(4096)\n    if stamp is 0\n        return 2\n"
        timer_setup += "\n".join(f"    poke_i32(stamp, {i * 4}, {word})" for i, word in enumerate(words))
        timer_setup += "\n    if cn_seal(stamp, 4096) is 0\n        return 2"
    return unsafe_tasks(f"""use {module}
use sys
use mem
{('use crypto/native' if native else '')}
counter stamp:
    {counter}
probe key msg out aux:
    {operation}
    return 0
send data n:
    sn: 1
    if arch_arm64() is 1
        sn: 64
    return syscall(sn, 1, data, n, 0, 0, 0)
main:
    key: _sov_heap_alloc(64)
    msg: _sov_heap_alloc(64)
    out: _sov_heap_alloc(64)
    aux: {aux}
    {timer_setup}
    i: 0
    as long as i < 64
        poke_byte(key, i, i)
        i: i + 1
    mem_zero(msg, 64)
    mem_zero(out, 64)
{point}    i: 0
    as long as i < 8
        probe(key, msg, out, aux)
        i: i + 1
    send(out, {size})
    random: _sov_heap_alloc({count * 65})
    have: 0
    as long as have < {count * 65}
        take: sys_getrandom(random + have, {count * 65} - have)
        if take < 1
            return 2
        have: have + take
    times: _sov_heap_alloc({count * 9})
    i: 0
    as long as i < {count}
        cls: band(peek_byte(random, i * 65), 1)
        mem_copy(key, random + i * 65 + 1, 64)
        if cls is 0
            mem_zero(key, 64)
        atomic_fence()
        start: counter(stamp)
        probe(key, msg, out, aux)
        atomic_fence()
        endtime: counter(stamp)
        poke_i64(times, i * 9, endtime - start)
        poke_byte(times, i * 9 + 8, cls)
        i: i + 1
    send(times, {count * 9})
{('    cn_unmap(stamp, 4096)' if native else '')}
    return 0
""")


def welch(groups):
    variance = [statistics.variance(g) for g in groups]
    means = [statistics.mean(g) for g in groups]
    denominator = math.sqrt(sum(v / len(g) for v, g in zip(variance, groups)))
    t = (means[0] - means[1]) / denominator if denominator else (
        0.0 if means[0] == means[1] else math.inf)
    return dict(samples_per_class=list(map(len, groups)), mean_ticks=means,
                variance_ticks=variance, welch_t=t if math.isfinite(t) else str(t))


def screen(groups):
    raw = welch(groups)
    # Keep the raw result and check a centered second moment for variance leakage.
    center = statistics.mean(groups[0] + groups[1])
    second = welch([[(x - center) ** 2 for x in g] for g in groups])
    return dict(raw=raw, second_order=second,
                passed=all(isinstance(v["welch_t"], (int, float)) and abs(v["welch_t"]) < 4.5
                           for v in (raw, second)))


def invoke(command, limit=15):
    started = time.monotonic()
    p = subprocess.run(["timeout", "-k", "2s", str(limit) + "s", *map(str, command)],
                       cwd=ROOT, capture_output=True, timeout=limit + 3,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return p, time.monotonic() - started


def library_hash():
    return hashlib.sha256("\n".join(p.relative_to(ROOT).as_posix() + ":" +
        hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "library").rglob("*.sov"))).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cipher", choices=OPERATIONS, required=True)
    parser.add_argument("--batches", type=int, default=4)
    parser.add_argument("--samples", type=int, default=512)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    native = platform.system() == "Linux" and platform.machine() in ("aarch64", "arm64")
    if a.native and not native:
        parser.error("--native requires actual Linux ARM64 hardware")
    if not 1 <= a.batches <= 64 or not 32 <= a.samples <= 20000:
        parser.error("use 1..64 batches and 32..20000 samples per batch")
    cpu = a.cpu if a.cpu is not None else min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    runner = [] if native else ["qemu-aarch64"]
    before = library_hash()
    text = source(a.cipher, a.samples, native)
    groups = [[], []]
    rows = []
    with tempfile.TemporaryDirectory(prefix="sovren-arm64-leakage-", dir="/tmp") as scratch:
        d = Path(scratch)
        src, binary = d / "probe.sov", d / "probe"
        for batch in range(a.batches):
            src.write_text(text)
            binary.unlink(missing_ok=True)
            command = [*runner, ROOT / "compilers/linux/arm64/compiler.arm64", src, "-o", binary]
            built, build_seconds = invoke(command)
            if built.returncode:
                raise AssertionError((command, built.returncode, built.stderr.decode(errors="replace")))
            executed, seconds = invoke([*runner, binary])
            prefix = expected(a.cipher)
            assert executed.returncode == 0 and not executed.stderr, (executed.returncode, executed.stderr)
            assert executed.stdout.startswith(prefix) and len(executed.stdout) == len(prefix) + a.samples * 9, (
                a.cipher, executed.stdout[:64].hex(), prefix.hex(), len(executed.stdout))
            data = executed.stdout[len(prefix):]
            samples = []
            for i in range(a.samples):
                ticks, cls = struct.unpack_from("<qB", data, i * 9)
                assert ticks > 0 and cls in (0, 1), (ticks, cls)
                groups[cls].append(ticks)
                samples.append([cls, ticks])
            rows.append(dict(batch=batch + 1, build_seconds=build_seconds, seconds=seconds,
                             executable_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                             sample_count=len(samples), sample_format="<qB: signed duration, class (0=fixed, 1=random)",
                             samples_base64=base64.b64encode(data).decode(),
                             samples_sha256=hashlib.sha256(data).hexdigest()))
            print(f"{a.cipher} batch {batch + 1}/{a.batches}: {len(samples)} samples", flush=True)
    result = screen(groups)
    enough = min(map(len, groups)) >= a.samples * a.batches // 3
    detected = not result["passed"]
    drift = before != library_hash()
    passed = enough and not drift and (detected if a.cipher == "control" else result["passed"])
    doc = dict(schema=1, cipher=a.cipher, measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
               native_arm64=native, runner=runner, host=platform.platform(), cpu_pin=cpu,
               timer=("CNTVCT_EL0 timer ticks with DSB SY and ISB barriers in a private W^X reader" if native else "CLOCK_MONOTONIC nanoseconds under QEMU") + "; atomic memory fences around each operation",
               threshold_abs_t=4.5, minimum_per_class=a.samples * a.batches // 3,
               source_sha256=hashlib.sha256(text.encode()).hexdigest(),
               compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/arm64/compiler.arm64").read_bytes()).hexdigest(),
               library_tree_sha256=before, input_drift=drift, process_timeout_seconds=15,
               oracle="cryptography known-answer output before each batch" if prefix else "deliberate secret-dependent loop control",
               operation={"ed25519": "public-key derivation from seed", "aes": "AES-128 key expansion and block encryption"}.get(a.cipher, a.cipher),
               batches=rows, statistics=result, passed=passed,
               qualification="native hardware timing screen" if native else "QEMU emulation timing screen only",
               limitation="Bounded timing/variance screening is not a constant-time proof; QEMU cannot qualify physical ARM64 leakage.")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(doc, indent=2) + "\n")
    print(json.dumps({k: v for k, v in doc.items() if k not in ("batches",)}, sort_keys=True), flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Preserve failed probes for CI review as well as successful samples.
        if "--output" in sys.argv:
            target = Path(sys.argv[sys.argv.index("--output") + 1])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(dict(passed=False, error=repr(exc),
                argv=sys.argv[1:], host=platform.platform()), indent=2) + "\n")
        raise
