#!/usr/bin/env python3
"""Wave 2 master gate: lock the promoted artifacts and gate everything the tree
can actually prove, on fresh processes, with no persisted build or result cache.

Every check reports exactly one of:

  PASS        verified just now, in this process tree
  FAIL        verified broken (the defect id is named)
  UNVERIFIED  cannot be proven from this checkout; the reason is printed and the
              row is never counted as a pass

The default run places temporary build images and dumps under native Linux
/tmp and removes them on return. --artifacts retains outputs in the requested
new native Linux evidence directory. --freeze explicitly updates the lock.

  python3 tools/fast/master_gate.py            # full
  python3 tools/fast/master_gate.py --quick    # skip the fleet-wide cross gate
  python3 tools/fast/master_gate.py --freeze   # re-lock tools/fast/targets/baseline_lock.json
  python3 tools/fast/master_gate.py --json /var/tmp/gate.json
"""
from __future__ import annotations
import argparse, datetime, json, math, os, platform, re, shutil, signal, stat, statistics, struct, subprocess, sys, tempfile, time
import statistics
from pathlib import Path
from source_dependencies import relative_includes, stage_relative_includes

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "tools/fast/targets/baseline_lock.json"
SOV = "sov"
EXIT_TMP = Path("/tmp")
PASS, FAIL, UNV = "PASS", "FAIL", "UNVERIFIED"
rows: list[tuple[str, str, str, str]] = []
COMMANDS = []
DETAILS = {}
ACTIVE_CHECK = ""
# ARM64 validation on an x64 host must use the provisioned full-system Linux
# guest. New gate invocations route through run_guest(); old user-mode
# receipts remain historical evidence.
GUEST_KERNEL = Path(os.environ.get("SOVREN_ARM64_KERNEL", "/root/sovren-arm64-test-kernel"))
GUEST_COUNTER = 0
GUEST_EVIDENCE = None
# Defects the ledger already owns.  A gate run is not a regression because of
# them; it must still never report them as passing.
KNOWN = {
    "hardening-elf": "N02",
    "cwd-independence": "N26",
}


def row(name: str, status: str, detail: str, known: str = "") -> None:
    rows.append((name, status, detail, known))
    tag = f"[{known}]" if known and status == FAIL else ""
    print(f"{name:24s} {status:11s} {detail}{('  ' + tag) if tag else ''}", flush=True)


def _emu_prefix(exe) -> list:
    """Prepend qemu-user when a foreign-arch ELF cannot run natively.

    On hosts with binfmt_misc registered (the standard WSL/desktop setup)
    qemu-user-static runs AArch64 binaries transparently and this returns [].
    On hosts without binfmt (rootless containers, CI sandboxes) the same
    binaries are run explicitly through qemu-aarch64, so the gate is portable
    instead of crashing with "Exec format error".
    """
    try:
        hdr = Path(str(exe)).read_bytes()[:20]
    except Exception:
        return []
    if len(hdr) < 20 or hdr[:4] != b"\x7fELF" or hdr[5] != 1:
        return []
    if struct.unpack_from("<H", hdr, 18)[0] != 0xB7:  # EM_AARCH64
        return []
    if Path("/proc/sys/fs/binfmt_misc/qemu-aarch64").exists():
        return []
    q = shutil.which("qemu-aarch64")
    return [q] if q else []


def _guest_path(path: Path, used: dict[str, Path]) -> str:
    """Return a stable /job path while retaining repository topology."""
    path = Path(path).resolve()
    try:
        name = path.relative_to(ROOT).as_posix()
    except ValueError:
        name = path.name
    if not name or name == ".":
        name = path.name
    if name in used and used[name] != path:
        stem, dot, suffix = name.rpartition(".")
        n, candidate = 2, name
        while candidate in used and used[candidate] != path:
            candidate = f"{stem}-{n}{dot}{suffix}" if dot else f"{name}-{n}"
            n += 1
        name = candidate
    used[name] = path
    return "/job/" + name


def _run_arm64_guest(args, timeout=300, cwd=ROOT, extra_inputs=None, system_inputs=None):
    """Execute a former qemu-aarch64 command in the real ARM64 guest."""
    global GUEST_COUNTER
    if not GUEST_KERNEL.is_file():
        return 125, "", f"full-system ARM64 kernel unavailable: {GUEST_KERNEL}"
    import sys
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from arm64_guest import run_guest
    raw = [str(x) for x in (args[1:] if Path(str(args[0])).name == "qemu-aarch64" else args)]
    filtered, i = [], 0
    while i < len(raw):
        if raw[i] == "-strace":
            i += 1
            continue
        if raw[i] == "-L" and i + 1 < len(raw):
            i += 2
            continue
        filtered.append(raw[i])
        i += 1
    if not filtered:
        return 125, "", "empty ARM64 guest command"
    used, inputs, replacements = {}, {}, {}
    for token in filtered:
        candidate = Path(token)
        if not candidate.is_absolute():
            candidate = (Path(cwd) / candidate).resolve()
        if candidate.is_file():
            guest = _guest_path(candidate, used)
            inputs[guest[5:]] = candidate
            replacements[token] = guest
    for folder in (ROOT / "library", ROOT / "tools/fast"):
        if folder.is_dir():
            for candidate in folder.rglob("*.sov"):
                guest = _guest_path(candidate, used)
                inputs.setdefault(guest[5:], candidate)
    for name, path in (extra_inputs or {}).items():
        if name in inputs:
            raise ValueError('explicit ARM64 input collision: '+name)
        inputs[name] = Path(path)
    command = [replacements.get(token, token) for token in filtered]
    output, target = None, None
    for n, token in enumerate(filtered[:-1]):
        if token == "-o":
            output = Path(filtered[n + 1])
            target = (Path(cwd) / output).resolve() if not output.is_absolute() else output
            command[n + 1] = "/job/__gate_output"
            break
    if not command[0].startswith("/job/"):
        return 125, "", "ARM64 guest executable is not a regular input"
    GUEST_COUNTER += 1
    evidence = (GUEST_EVIDENCE or Path("/tmp")) / f"master-gate-arm64-{GUEST_COUNTER}-{os.getpid()}"
    try:
        statuses, artifacts = run_guest(kernel=GUEST_KERNEL, inputs=inputs,
                                        commands=[command],
                                        exports=["__gate_output"] if output else [],
                                        evidence=evidence, system_inputs=system_inputs,
                                        command_timeout=min(120, max(1, int(timeout))))
        status = statuses[0]
        stdout = status.get("stdout", b"")
        stderr = status.get("stderr", b"")
        if output and artifacts and artifacts[0] is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(artifacts[0])
            target.chmod(0o700)
        return status.get("rc", 125), stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace")
    except Exception as exc:
        return 125, "", f"ARM64 guest execution failed: {type(exc).__name__}: {exc}"


def run(args, timeout=300, cwd=ROOT, env=None, guest_inputs=None, guest_system_inputs=None):
    flat = [str(x) for x in args]
    arm64_process = bool(flat and Path(flat[0]).name == "qemu-aarch64")
    if flat and not arm64_process:
        try:
            header = Path(flat[0]).read_bytes()[:20]
            arm64_process = (len(header) >= 20 and header[:4] == b"\x7fELF"
                             and header[5] == 1 and struct.unpack_from("<H", header, 18)[0] == 183
                             and platform.machine().lower() not in ("aarch64", "arm64"))
        except (OSError, IsADirectoryError):
            pass
    if arm64_process and GUEST_KERNEL.is_file():
        rc, out, err = _run_arm64_guest(flat, timeout=timeout, cwd=cwd,
                                       extra_inputs=guest_inputs, system_inputs=guest_system_inputs)
        COMMANDS.append(dict(check=ACTIVE_CHECK, argv=flat, returncode=rc,
                             stdout=out, stderr=err,
                             execution_scope="full-system ARM64 Linux guest"))
        return rc, out, err
    p = subprocess.run([*_emu_prefix(flat[0]), *flat], cwd=str(cwd), capture_output=True,
                       timeout=timeout, env=env)
    out, err = p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    COMMANDS.append(dict(check=ACTIVE_CHECK, argv=[*_emu_prefix(flat[0]), *flat],
                         returncode=p.returncode, stdout=out, stderr=err))
    return p.returncode, out, err


def sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


LOCKED = [
    "compilers/linux/compiler",
    # P0.13: tools/fast/native_core.sov is the single compiler source; the
    # compilers/*/compiler.sov facades were stale copies and are gone.
    "tools/fast/native_core.sov",
    "tools/fast/rt.sov",
    "tools/fast/borrow_check.sov",
    "tools/fast/float_narrow.sov",
    "tools/fast/native_core_arm64.sov",
    "tools/fast/rt_arm64.sov",
    "compilers/linux/arm64/compiler.hosted",
    "compilers/linux/arm64/compiler.arm64",
    "compilers/windows/compiler",
    "compilers/windows/compiler.exe",
    "compilers/windows/compiler.sov",
    "compilers/webassembly/wasm32-part1/compiler",
]


# Lock the complete executable images and their maintained sources.
from driver_packs import CORE_SOURCES, index as driver_index
LOCKED = list(dict.fromkeys([*LOCKED,*CORE_SOURCES.values(),"compilers/drivers/index.json",
                            *[r["executable"] for r in driver_index()["images"]],
                            "tools/fast/gen_compiler_algorithms.py", "tools/fast/gen_compiler_native.py",
                            "tools/fast/kernels_compiler_algorithms.inc", "tools/fast/kernels_compiler_native.c",
                            "library/crypto/native_kernel.c", "library/crypto/native.sov",
                            "library/crypto/gcm.sov", "library/net/tls.sov"]))


# ---------------------------------------------------------------- checks
def c_lock() -> tuple[str, str]:
    snap = {}
    missing = []
    for rel in LOCKED:
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            continue
        snap[rel] = {"bytes": p.stat().st_size, "sha256": sha(p)}
    if missing:
        return FAIL, "missing: " + ", ".join(missing)
    if ARGS.freeze:
        previous = json.loads(LOCK.read_text()) if LOCK.is_file() else {}
        if previous and any(previous.get(k) != snap[k] for k in snap):
            # Archive exact prior identities and measurements before adopting
            # a new compiler source. No historical timing evidence is erased.
            old = {k: v for k, v in previous.items() if k != "history"}
            snap["history"] = previous.get("history", []) + [old]
        elif previous.get("history"):
            snap["history"] = previous["history"]
        for key, value in previous.items():
            # Retired artifact identities remain in history, not the active
            # lock. Keep original timing inputs and thresholds verbatim.
            if key in ("timing_input", "timing_samples_ms") or key.endswith(("_ms_min", "_ms_median", "_insn")):
                snap[key] = value
        LOCK.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n")
        return PASS, f"re-locked {len(LOCKED)} artifacts; retained previous identities/timings"
    if not LOCK.is_file():
        return UNV, f"no {LOCK.relative_to(ROOT)}; run --freeze to adopt this tree"
    want = json.loads(LOCK.read_text())
    # Only the artifact entries are lock content; the timing keys live in the
    # same file so that the translation guard has a floor to compare against,
    # and they must never read as artifact drift.
    drift = [k for k in sorted(snap) if want.get(k) != snap.get(k)]
    extra = [k for k in sorted(want) if k not in snap and k not in ("history", "timing_input", "timing_samples_ms") and not k.endswith("_ms_min")
             and not k.endswith("_ms_median") and not k.endswith("_insn")]
    if drift or extra:
        return FAIL, "drift vs lock: " + ", ".join(drift + extra)
    return PASS, f"{len(snap)} artifacts match lock"


def c_fixed_point(tmp: Path) -> tuple[str, str]:
    from standalone_gate import qualify
    proof = qualify(tmp / "standalone-compilers.json")
    DETAILS["fixed_point"] = proof["fixed_point"]
    DETAILS["standalone_compilers"] = proof
    return PASS, "complete standalone compilers shipped==gen1==gen2==gen3 on x64/full-system ARM64; 39 retained target executables; no backend sidecars or startup pack hashes"


def c_hw_cycles(tmp: Path) -> tuple[str, str]:
    """P1.3b: both native back ends expose a nondecreasing hardware counter."""
    src = tmp / "hw-cycles.sov"
    src.write_text(
        "main:\n"
        "    bad: 0\n"
        "    prev: hw_cycles()\n"
        "    first: prev\n"
        "    last: prev\n"
        "    min: 9223372036854775807\n"
        "    max: 0\n"
        "    i: 0\n"
        "    as long as i < 100000\n"
        "        cur: hw_cycles()\n"
        "        d: cur - prev\n"
        "        if cur < prev\n"
        "            bad: bad + 1\n"
        "        if d < min\n"
        "            min: d\n"
        "        if d > max\n"
        "            max: d\n"
        "        prev: cur\n"
        "        last: cur\n"
        "        i: i + 1\n"
        "    print first\n"
        "    print last\n"
        "    print bad\n"
        "    print min\n"
        "    print max\n"
        "    return bad\n"
    )
    targets = [
        ("x86-64", ROOT / "compilers/linux/compiler", tmp / "hw-x86"),
        ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64", tmp / "hw-arm"),
    ]
    notes = []
    for label, cc, img in targets:
        if label == "arm64" and not shutil.which("qemu-aarch64"):
            return FAIL, "ARM64 hw_cycles requires qemu-aarch64"
        rc, _, err = run([cc, src, "-o", img, "--unsafe"], timeout=300)
        if rc != 0 or not img.is_file():
            return FAIL, f"{label} compile rc={rc} {err.strip()[:80]}"
        img.chmod(img.stat().st_mode | 0o100)
        rc, out, err = run([img], timeout=120)
        try:
            first, last, bad, mind, maxd = [int(x) for x in out.split()]
        except (ValueError, TypeError):
            return FAIL, f"{label} malformed output {(out + err).strip()[:100]!r}"
        if rc != 0 or bad != 0 or last < first or mind < 0 or maxd <= 0:
            return FAIL, (f"{label} first={first} last={last} negative={bad} "
                          f"delta=[{mind},{maxd}] rc={rc}")
        notes.append(f"{label} first={first} last={last} negative=0 delta=[{mind},{maxd}]")
    return PASS, "; ".join(notes)


def _welch(groups: list[list[int]]) -> tuple[float, float, float]:
    a, b = groups
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    den = math.sqrt(va / len(a) + vb / len(b))
    return ma, mb, 0.0 if den == 0 else (ma - mb) / den


def run_sample_batch(image: Path, count: int, timeout=180):
    """Fresh sequential processes; ARM64 shares a boot, never process memory."""
    try:
        hdr = image.read_bytes()[:20]
        foreign_arm = (hdr[:4] == b"\x7fELF" and len(hdr) >= 20 and
                       struct.unpack_from("<H", hdr, 18)[0] == 183 and
                       platform.machine().lower() not in ("arm64", "aarch64"))
    except OSError:
        foreign_arm = False
    if not foreign_arm:
        return [run([image], timeout=timeout) for _ in range(count)]
    if not GUEST_KERNEL.is_file():
        return [(125, "", "full-system ARM64 kernel unavailable")] * count
    # These dudect fixtures are static executables with no file inputs.
    # Keep every sample a new uid-65534 child with its own startup policy.
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from arm64_guest import run_guest
    global GUEST_COUNTER
    GUEST_COUNTER += 1
    evidence = (GUEST_EVIDENCE or Path("/tmp")) / f"master-gate-arm64-batch-{GUEST_COUNTER}-{os.getpid()}"
    statuses, _ = run_guest(kernel=GUEST_KERNEL, inputs={"sample": image},
        commands=[["/job/sample"] for _ in range(count)], exports=[],
        evidence=evidence, command_timeout=min(120, timeout),
        timeout=max(120, count * 10))
    result = []
    for status in statuses:
        out = status.get("stdout", b"").decode("utf-8", "replace")
        err = status.get("stderr", b"").decode("utf-8", "replace")
        rc = status.get("rc", 125)
        COMMANDS.append(dict(check=ACTIVE_CHECK, argv=[str(image)],
            returncode=rc, stdout=out, stderr=err,
            execution_scope="fresh ARM64 Linux guest process; sequential shared-boot batch",
            evidence=str(evidence)))
        result.append((rc, out, err))
    assert len(result) == count, (len(result), count)
    return result


def c_p13_dudect(tmp: Path) -> tuple[str, str]:
    """Fixed-vs-random Welch gate using cycle samples measured in Sovren."""
    psrc = tmp / "dudect-p256.sov"
    psrc.write_text(
        "use p256\n"
        "main:\n"
        "    p2c: p2_init()\n"
        "    k: _sov_heap_alloc(64)\n"
        "    out: _sov_heap_alloc(192)\n"
        "    p2_zero(k, 8)\n"
        "    seed: hw_cycles()\n"
        "    cls: band(bshr(seed, 8), 1)\n"
        "    if cls is 0\n"
        "        poke_i64(k, 0, 305419896)\n"
        "        poke_i64(k, 8, 2596069104)\n"
        "    if not\n"
        "        i: 0\n"
        "        as long as i < 8\n"
        "            seed: wrap_add(wrap_mul(seed, 1664525), 1013904223)\n"
        "            poke_i64(k, i * 8, band(seed, 4294967295))\n"
        "            i: i + 1\n"
        "    c1: hw_cycles()\n"
        "    p2_pt_mul(p2c, out, p2c + 320, k)\n"
        "    c2: hw_cycles()\n"
        "    print cls\n"
        "    print c1\n"
        "    print c2\n"
        "    return 0\n"
    )
    asrc = tmp / "dudect-aes.sov"
    asrc.write_text(
        "use aes\n"
        "main:\n"
        "    st: _sov_heap_alloc(16)\n"
        "    i: 0\n"
        "    as long as i < 16\n"
        "        poke_byte(st, i, i)\n"
        "        i: i + 1\n"
        "    ae_sub(st)\n"
        "    seed: 610839776\n"
        "    n: 0\n"
        "    as long as n < 200\n"
        "        cls: n % 2\n"
        "        i: 0\n"
        "        as long as i < 16\n"
        "            if cls is 0\n"
        "                poke_byte(st, i, 90)\n"
        "            if not\n"
        "                seed: wrap_add(wrap_mul(seed, 1664525), 1013904223)\n"
        "                poke_byte(st, i, band(bshr(seed, 16), 255))\n"
        "            i: i + 1\n"
        "        c1: hw_cycles()\n"
        "        ae_sub(st)\n"
        "        c2: hw_cycles()\n"
        "        print cls\n"
        "        print c1\n"
        "        print c2\n"
        "        n: n + 1\n"
        "    return 0\n"
    )
    targets = [
        ("x86-64", ROOT / "compilers/linux/compiler", 10),
        ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64", 6),
    ]
    notes = []
    for label, cc, pairs in targets:
        if label == "arm64" and not shutil.which("qemu-aarch64"):
            return FAIL, "ARM64 dudect requires qemu-aarch64"
        pimg, aimg = tmp / f"dudect-p256-{label}", tmp / f"dudect-aes-{label}"
        for src, img in ((psrc, pimg), (asrc, aimg)):
            rc, _, err = run([cc, src, "-o", img, "--unsafe"], timeout=900)
            if rc != 0 or not img.is_file():
                return FAIL, f"{label} dudect compile rc={rc} {err.strip()[:80]}"
            img.chmod(img.stat().st_mode | 0o100)
        pg = [[], []]
        tries = 0
        dropped = 0
        pending = []
        while (len(pg[0]) < pairs or len(pg[1]) < pairs) and tries < pairs * 6 + 20:
            tries += 1
            if not pending:
                batch = min(12, pairs * 6 + 20 - tries + 1) if label == "arm64" else 1
                pending = run_sample_batch(pimg, batch, timeout=180)
            rc, out, err = pending.pop(0)
            try:
                cls, c1, c2 = [int(x) for x in out.split()]
            except ValueError:
                return FAIL, f"{label} P-256 sample malformed {(out + err).strip()[:80]!r}"
            cyc = c2 - c1
            if rc != 0 or cls not in (0, 1):
                return FAIL, f"{label} P-256 sample rc={rc} class={cls} cycles={cyc}"
            if cyc <= 0:
                dropped += 1
                continue
            if len(pg[cls]) < pairs:
                pg[cls].append(cyc)
        if len(pg[0]) != pairs or len(pg[1]) != pairs:
            return FAIL, f"{label} P-256 classes unbalanced after {tries} samples"
        pm0, pm1, pt = _welch(pg)
        ag = [[], []]
        chunks = 0
        tries = 0
        pending = []
        while chunks < 10 and tries < 15:
            tries += 1
            if not pending:
                pending = run_sample_batch(aimg, min(10 - chunks, 15 - tries + 1) if label == "arm64" else 1, timeout=120)
            rc, out, err = pending.pop(0)
            if rc != 0:
                return FAIL, f"{label} AES dudect rc={rc} {err.strip()[:80]}"
            try:
                vals = [int(x) for x in out.split()]
            except ValueError:
                return FAIL, f"{label} AES dudect malformed output"
            if len(vals) != 600:
                return FAIL, f"{label} AES dudect emitted {len(vals)} values, want 600"
            cg = [[], []]
            valid = True
            for cls, c1, c2 in zip(vals[0::3], vals[1::3], vals[2::3]):
                cyc = c2 - c1
                if cls not in (0, 1) or cyc <= 0:
                    valid = False
                    break
                cg[cls].append(cyc)
            if valid:
                ag[0].extend(cg[0])
                ag[1].extend(cg[1])
                chunks += 1
        if chunks != 10:
            return FAIL, f"{label} AES counter remained nonmonotonic after {tries} chunks"
        am0, am1, at = _welch(ag)
        if abs(pt) > 4.5 or abs(at) > 4.5:
            return FAIL, (f"{label} P-256 mean={pm0:.1f}/{pm1:.1f} t={pt:.3f}; "
                          f"AES mean={am0:.1f}/{am1:.1f} t={at:.3f}")
        retry = f" dropped={dropped}" if dropped else ""
        notes.append(f"{label} P-256 n={pairs}/{pairs}{retry} mean={pm0:.1f}/{pm1:.1f} t={pt:.3f}; "
                     f"AES n=1000/1000 mean={am0:.1f}/{am1:.1f} t={at:.3f}")
    return PASS, " | ".join(notes)


def c_p12b_arm_aes(tmp: Path) -> tuple[str, str]:
    """ARMv8 AES capability dispatch and emitted Crypto Extension opcodes."""
    arm = ROOT / "compilers/linux/arm64/compiler.arm64"
    if not arm.is_file() or not shutil.which("qemu-aarch64"):
        return FAIL, "ARM64 compiler/qemu-aarch64 missing"
    src = tmp / "arm-aes-have.sov"
    img = tmp / "arm-aes-have"
    src.write_text("main:\n    print hw_have()\n    return 0\n")
    rc, _, err = run([arm, src, "-o", img, "--unsafe"], timeout=600)
    if rc != 0 or not img.is_file():
        return FAIL, f"compile rc={rc} {err.strip()[:80]}"
    rc, out, err = run([img], timeout=120)
    if rc != 0 or out.strip() != "1":
        return FAIL, f"qemu max hw_have output={out.strip()!r} rc={rc} {err.strip()[:60]}"
    b = img.read_bytes()
    ops = {
        "aese": struct.pack("<I", 0x4E284820),
        "aesd": struct.pack("<I", 0x4E285820),
        "aesmc": struct.pack("<I", 0x4E286800),
        "aesimc": struct.pack("<I", 0x4E287821),
    }
    missing = [name for name, op in ops.items() if op not in b]
    if missing:
        return FAIL, "missing ARM opcodes: " + ", ".join(missing)
    return PASS, "qemu-aarch64 hw_have=1; AESE/AESD/AESMC/AESIMC present; NIST vectors in wave5-crypto"


def c_p16_seccomp(tmp: Path) -> tuple[str, str]:
    cases = [
        ("x86-64", ROOT / "compilers/linux/compiler", 41, 257),
        ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64", 198, 56),
    ]
    notes = []
    for label, cc, sockno, openno in cases:
        src, img = tmp / f"sec-{label}.sov", tmp / f"sec-{label}"
        src.write_text(
            "main:\n"
            f"    a: syscall({sockno}, 2, 1, 0, 0, 0, 0)\n"
            f"    b: syscall({openno}, 0 - 100, \"/dev/null\", 0, 0, 0, 0)\n"
            "    print a\n    print b\n    return 0\n"
        )
        rc, _, err = run([cc, src, "-o", img, "--unsafe"], timeout=600)
        if rc != 0 or not img.is_file():
            return FAIL, f"{label} compile rc={rc} {err.strip()[:80]}"
        rc0, out0, _ = run([img], timeout=120)
        granted = tmp / f"sec-{label}-granted"
        brc, _, berr = run([cc, src, "-o", granted, "--unsafe", "--allow-net", "--allow-fs"], timeout=600)
        if brc != 0 or not granted.is_file():
            return FAIL, f"{label} granted compile rc={brc}: {berr[:120]}"
        rc1, out1, _ = run([granted], timeout=120)
        try:
            denied = [int(x) for x in out0.split()]
            allowed = [int(x) for x in out1.split()]
        except ValueError:
            return FAIL, f"{label} non-integer output {out0!r}/{out1!r}"
        emulated = label == "arm64" and platform.machine().lower() not in ("aarch64", "arm64")
        if emulated:
            qemu = shutil.which("qemu-aarch64")
            if not qemu:
                return FAIL, "ARM64 kernel-policy diagnosis requires qemu-aarch64"
            if rc0 != 0 or denied != [-1, -1]:
                return FAIL, f"ARM64 compiler permission guards default={denied} rc={rc0}"
            DETAILS["arm64_seccomp_guest_precheck"] = dict(
                returncode=rc0, stdout=out0, expected_denied=[-1, -1],
                observed_denied=denied, execution_scope="full-system Linux ARM64 guest")
            notes.append("ARM64 default policy observed in the full-system Linux guest; kernel matrix below is authoritative")
        elif rc0 != 0 or denied != [-1, -1]:
            return FAIL, f"{label} default={denied} rc={rc0}, want -1/-1"
        if rc1 != 0 or len(allowed) != 2 or allowed[0] < 0 or allowed[1] < 0:
            return FAIL, f"{label} opt-in={allowed} rc={rc1}"
        if not emulated:
            notes.append(f"{label} default=-1/-1 opt-in={allowed[0]}/{allowed[1]}")
    for mode in ("native", "vm"):
        if mode == "vm" and platform.machine().lower() in ("aarch64", "arm64"):
            continue
        output = tmp / ("kernel-seccomp-" + mode + ".json")
        command = [sys.executable, "-B", ROOT / "tools/verification/kernel_seccomp.py",
                   "--mode", mode, "--output", output]
        if mode == "vm" and not (os.environ.get("SOVREN_ARM64_KERNEL") and
                                 shutil.which(os.environ.get("QEMU_SYSTEM_AARCH64", "qemu-system-aarch64"))):
            # ARM64 policy is only proven by a real AArch64 kernel. Discover the
            # provisioned guest kernel from the gate's own scratch directory first
            # so a fresh checkout needs no exported environment; the exported
            # variable always wins when present.
            for candidate in (ROOT / "tools/verification/arm64-kernel/Image",
                              Path("/root/sovren-arm64-test-kernel")):
                if candidate.is_file() and shutil.which("qemu-system-aarch64") and shutil.which("aarch64-linux-gnu-gcc"):
                    command = [sys.executable, "-B", ROOT / "tools/verification/kernel_seccomp.py",
                               "--mode", mode, "--output", output, "--kernel", candidate]
                    break
        rc, out, err = run(command, timeout=150)
        if rc or not output.is_file():
            return FAIL, f"{mode} kernel enforcement: {(out + err)[-240:]}"
        proof = json.loads(output.read_bytes())
        if not proof["passed"] or len(proof["observed"]) != 4:
            return FAIL, f"{mode} kernel enforcement: {proof['observed']}"
        DETAILS["seccomp_" + mode] = proof
        notes.append(f"{proof['architecture']} {mode}: all four capability combinations, seccomp=2, no_new_privs=1")
    return PASS, "; ".join(notes)


def c_p17_secret(tmp: Path) -> tuple[str, str]:
    bad = tmp / "secret-print.sov"
    bad.write_text("main:\n    secret token: 7\n    print token\n    return 0\n")
    good = tmp / "secret-good.sov"
    good.write_text(
        "child:\n    secret token: 99\n    return 1\n"
        "main:\n    child()\n    print _sov_secret_last_word()\n"
        "    print _sov_secret_last_byte()\n    return 0\n"
    )
    notes = []
    for label, cc in (("x86-64", ROOT / "compilers/linux/compiler"),
                      ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64")):
        bout, gout = tmp / f"secret-bad-{label}", tmp / f"secret-good-{label}"
        _, _, err = run([cc, bad, "-o", bout, "--unsafe"], timeout=600)
        if "secret value cannot be passed to output" not in err or bout.exists():
            return FAIL, f"{label} print rejection missing/produced image: {err.strip()[:90]}"
        rc, _, err = run([cc, good, "-o", gout, "--unsafe"], timeout=600)
        if rc != 0 or not gout.is_file():
            return FAIL, f"{label} valid compile rc={rc} {err.strip()[:80]}"
        rc, out, err = run([gout], timeout=120)
        if rc != 0 or out.split() != ["0", "0"]:
            return FAIL, f"{label} post-scope bytes={out.split()} rc={rc} {err.strip()[:60]}"
        notes.append(f"{label} reject positioned; post-scope=0/0")
    if shutil.which("strace"):
        log = tmp / "secret.strace"
        run(["strace", "-qq", "-e", "trace=mlock,prctl", "-o", log, tmp / "secret-good-x86-64"])
        st = log.read_text(errors="replace")
        if "mlock(" not in st or "PR_SET_DUMPABLE" not in st:
            return FAIL, "strace lacks mlock or PR_SET_DUMPABLE"
        notes.append("strace mlock+PR_SET_DUMPABLE")
    return PASS, "; ".join(notes)


def c_p18_argv_output(tmp: Path) -> tuple[str, str]:
    src = tmp / "argv.sov"
    src.write_text("use arg\nmain:\n    print arg_count()\n    print arg_at(1)\n    return 0\n")
    notes = []
    for label, cc in (("x86-64", ROOT / "compilers/linux/compiler"),
                      ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64")):
        img = tmp / f"argv-{label}"
        rc, _, err = run([cc, src, "-o", img, "--unsafe"], timeout=600)
        if rc != 0 or not img.is_file():
            return FAIL, f"{label} compile rc={rc} {err.strip()[:80]}"
        rc, out, err = run([img, "hello"], timeout=120)
        if rc != 0 or out.split() != ["2", "hello"]:
            return FAIL, f"{label} argv output={out.split()} rc={rc} {err.strip()[:50]}"
        if b"/proc/self/cmdline" in img.read_bytes():
            return FAIL, f"{label} image contains /proc/self/cmdline"
        notes.append(f"{label} argc=2 argv[1]=hello")
    if shutil.which("strace"):
        log = tmp / "argv-openat.strace"
        run(["strace", "-qq", "-e", "trace=openat", "-o", log, tmp / "argv-x86-64", "hello"])
        st = log.read_text(errors="replace")
        if "/proc/" in st or "/etc/" in st:
            return FAIL, "ambient openat probe: " + st.strip()[:100]
        notes.append("strace openat: zero /proc or /etc")
    # Existing compiler output path: refuse a pre-existing nofollow temp and
    # leave its symlink target untouched, then complete an atomic rename.
    cc = ROOT / "compilers/linux/compiler"
    victim, out = tmp / "victim", tmp / "atomic-out"
    victim.write_text("safe")
    os.symlink(victim, Path(str(out) + ".sovtmp"))
    run([cc, ROOT / "tests/hello.sov", "-o", out], timeout=300)
    if victim.read_text() != "safe":
        return FAIL, "O_NOFOLLOW temp path modified symlink target"
    Path(str(out) + ".sovtmp").unlink()
    rc, _, err = run([cc, ROOT / "tests/hello.sov", "-o", out], timeout=300)
    if rc != 0 or not out.is_file() or Path(str(out) + ".sovtmp").exists():
        return FAIL, f"atomic output rc={rc} {err.strip()[:60]}"
    notes.append("O_NOFOLLOW temp + atomic rename")
    return PASS, "; ".join(notes)


def c_p19_inventory() -> tuple[str, str]:
    """Check the maintained source inventory without depending on README headings."""
    readme = (ROOT / "README.md").read_text(errors="replace")
    lock = json.loads((ROOT / "library/stdlib.lock").read_bytes())["files"]
    actual = {p.relative_to(ROOT).as_posix(): sha(p) for p in (ROOT / "library").rglob("*.sov")}
    missing = sorted(set(actual) - set(lock))
    stale = sorted(name for name, digest in actual.items() if name in lock and lock[name] != digest)
    extra = sorted(name for name in lock if name.startswith("library/") and name not in actual)
    if missing or stale or extra:
        return FAIL, f"library lock inventory: missing={missing[:3]}, drift={stale[:3]}, extra={extra[:3]}"
    if "library/stdlib.lock" not in readme or "independently audited" not in readme:
        return FAIL, "README must link the library pins and state the independent audit boundary"
    return PASS, f"{len(actual)} library sources match lock; README links pins and states audit boundary"


def c_p14_canary(tmp: Path) -> tuple[str, str]:
    """Verify the current entropy seed/check contract on both native backends."""
    evidence = tmp / "canary-entropy.json"
    rc, out, err = run([sys.executable, ROOT / "tools/fast/canary_entropy.py",
                        "--arm64-kernel", GUEST_KERNEL, "--output", evidence], timeout=900)
    if rc != 0 or not evidence.is_file():
        return FAIL, f"canary entropy rc={rc}: {(out + err)[-300:]}"
    payload = json.loads(evidence.read_bytes())
    if payload.get("passed") is not True or len(payload.get("lanes", [])) != 2:
        return FAIL, "missing both-ISA entropy evidence"
    return PASS, "; ".join(out.strip().splitlines())



def c_corpus(tmp: Path) -> tuple[str, str]:
    report = tmp / "corpus82.json"
    rc, out, err = run([sys.executable, "-B", "tools/verification/corpus82.py",
                        "--check", "--output", str(report)], timeout=300)
    try:
        doc = json.loads(report.read_text())
    except (OSError, ValueError):
        return FAIL, (out + err).strip().splitlines()[-1][:120] if (out + err).strip() else "no corpus report"
    if rc != 0 or doc.get("pass_all") is not True or doc.get("total") != 82:
        bad = [r["name"] for r in doc.get("rows", []) if not r["passed"]]
        return FAIL, f'{doc.get("passed")}/{doc.get("total")} corpus rows; {", ".join(bad[:4])}'
    locals_report = tmp / "large-locals.json"
    rc, out, err = run([sys.executable, "-B", "tools/fast/large_locals.py",
                        "--output", str(locals_report)], timeout=600)
    try:
        locals_doc = json.loads(locals_report.read_text())
    except (OSError, ValueError):
        return FAIL, "large-local report missing: " + (out + err).strip().splitlines()[-1][:100]
    if rc != 0 or locals_doc.get("pass_all") is not True:
        bad = [r["locals"] for r in locals_doc.get("rows", []) if not r["passed"]]
        return FAIL, f"large locals failed: {bad}"
    counts = "/".join(str(r["locals"]) for r in locals_doc["rows"])
    return PASS, ("82 historical workloads: 75 executed with pinned image/stdout, "
                  "7 retained legacy refusals; locals " + counts + " compiled and executed")


def c_containers(tmp: Path) -> tuple[str, str]:
    rc, out, err = run([sys.executable, "tools/fast/verify_containers.py"], timeout=900)
    m = re.search(r"(\d+)/(\d+) containers verified", out)
    if not m:
        return FAIL, (out + err).strip().splitlines()[-1][:100] if (out + err).strip() else "no verdict"
    n, total = int(m.group(1)), int(m.group(2))
    bad = [ln.split()[0] for ln in out.splitlines() if "STRUCT-FAIL" in ln or "MISSING" in ln]
    if bad:
        return FAIL, f"{n}/{total} STRUCT-OK; failing: {', '.join(bad)}"
    return PASS, f"{n}/{total} containers STRUCT-OK"


def _elf_hardening(path: Path) -> dict:
    b = path.read_bytes()
    phoff = struct.unpack_from("<Q", b, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", b, 54)
    loads, stack, w_x = [], None, False
    for i in range(phnum):
        o = phoff + i * phentsize
        ptype, flags = struct.unpack_from("<II", b, o)
        if ptype == 1:
            loads.append(flags)
            if flags & 0b11 == 0b11:
                w_x = True
        if ptype == 0x6474E551:
            stack = flags
    etype = struct.unpack_from("<H", b, 16)[0]
    return {"type": etype, "loads": loads, "wx": w_x, "gnu_stack": stack,
            "pie": etype == 3}


def c_cli(tmp: Path) -> tuple[str, str]:
    """N09: positional/flags, never a file named like a flag, fail closed."""
    cc = ROOT / "compilers/linux/compiler"
    hello = ROOT / "tests/hello.sov"
    bad = []
    rc, out, _ = run([cc, "--version"])
    if rc != 0 or "sovren" not in out.lower():
        bad.append(f"--version rc={rc}")
    rc, out, _ = run([cc, "--help"])
    if rc != 0 or "usage" not in out.lower():
        bad.append(f"--help rc={rc}")
    rc, _, _ = run([cc, "--nope", hello], cwd=tmp)
    if rc != 2:
        bad.append(f"unknown flag rc={rc}, want 2")
    rc, _, _ = run([cc, str(hello), "-o"], cwd=tmp)
    if rc != 2:
        bad.append(f"dangling -o rc={rc}, want 2")
    if (tmp / "-o").exists() or (tmp / "-o.sovtmp").exists():
        bad.append("created a file named -o")
    rc, _, _ = run([cc, str(hello), "--allow-fs"], cwd=tmp)
    if rc != 0 or not (tmp / "a.out").is_file():
        bad.append(f"positional compile rc={rc} (default a.out missing)")
    rc, _, _ = run([cc, "build", str(hello), "-o", tmp / "b.elf"], cwd=tmp)
    if rc != 0 or not (tmp / "b.elf").is_file():
        bad.append(f"build subcommand rc={rc}")
    rc, out, _ = run([cc, "run", str(hello), "--allow-fs"], cwd=tmp)
    if rc != 0 or "Hello" not in out:
        bad.append(f"run subcommand rc={rc} out={out.strip()[:30]!r}")
    rc, _, _ = run([cc, "run", str(hello), "--unsafe", "--allow-fs"], cwd=tmp)
    if rc != 0:
        bad.append(f"--unsafe rejected rc={rc}")
    if bad:
        return FAIL, "; ".join(bad)
    return PASS, "help/version, explicit --allow-fs positional a.out/run execve, build -o, --unsafe, unknown flag and dangling -o fail closed"


def c_diag(tmp: Path) -> tuple[str, str]:
    """N28: no rc=2 without a file:line:col: error: message, over the corpus."""
    import re as _re
    cc = ROOT / "compilers/linux/compiler"
    srcs = sorted((ROOT / "tests").glob("*.sov")) + sorted((ROOT / "tests/exec").glob("*.sov"))
    silent, malformed, refused = [], [], 0
    pat = _re.compile(r"^[^\s:][^:]*:[0-9]+:[0-9]+: error: .+", _re.M)
    for src in srcs:
        rc, out, err = run([cc, src, "-o", tmp / "d.elf"])
        if rc == 2:
            refused += 1
            text = err.strip()
            if not text:
                silent.append(src.name)
            elif not pat.match(text) and "sovren: " not in text:
                malformed.append(f"{src.name}: {text[:40]}")
        elif rc != 0:
            malformed.append(f"{src.name}: odd rc={rc}")
    # a hand-written syntax error must name a line and a column
    bad = tmp / "diag.sov"
    bad.write_text("main:\n    x: 1\n    y: 1\n    z: nope_nope_nope\n    return 0\n")
    rc, _, err = run([cc, bad, "-o", tmp / "diag.elf"])
    hand = err.strip()
    if rc != 2:
        malformed.append(f"synthetic rc={rc}")
    elif not pat.match(hand):
        malformed.append(f"synthetic message {hand[:60]!r}")
    unmatched = tmp / "unmatched-paren.sov"
    unmatched.write_text("main:\n    print (((1\n")
    rc, _, err = run([cc, unmatched, "-o", tmp / "unmatched-paren.elf"])
    expected = f"{unmatched}:2:15: error: expected ')'"
    if rc != 2 or err.strip() != expected:
        malformed.append(f"unmatched-paren diagnostic rc={rc}: {err.strip()!r}")
    if silent:
        return FAIL, f"{len(silent)} silent rc=2: " + ", ".join(silent[:4])
    if malformed:
        return FAIL, "; ".join(malformed[:4])
    return PASS, f"{refused} refusals all carry file:line:col, e.g. {hand}"


def c_hardening(tmp: Path, want_pie: bool) -> tuple[str, str]:
    """W^X + NX stack on both ELF targets, and (separately) PIE/ASLR.

    hello carries no mutable data, so it must not get an RW segment; a program
    with mutable globals must get one RW and one RX load, never a single RWX.
    """
    cc = ROOT / "compilers/linux/compiler"
    bad, notes = [], []
    mutable = tmp / "mutable.sov"
    mutable.write_text("counter: 0\nstep n:\n    counter: counter + n\n    return counter\n"
                       "main argc argv:\n    print step(argc)\n    print step(argc)\n    return 0\n")
    cases = [
        ("x86-64 mutable", [cc, mutable, "-o", tmp / "mutable.elf"], tmp / "mutable.elf", True),
        ("x86-64 hello", [cc, "tests/hello.sov", "-o", tmp / "h.elf"], tmp / "h.elf", False),
        ("x86-64 fib", [cc, "tests/exec/fib.sov", "-o", tmp / "hb.elf"], tmp / "hb.elf", False),
    ]
    a64 = ROOT / "compilers/linux/arm64/compiler.arm64"
    if a64.is_file():
        cases.append(("arm64 mutable", [a64, mutable, "-o", tmp / "mutable.a64"], tmp / "mutable.a64", True))
        cases.append(("arm64 hello", [a64, "tests/hello.sov", "-o", tmp / "h.a64"], tmp / "h.a64", False))
        cases.append(("arm64 fib", [a64, "tests/exec/fib.sov", "-o", tmp / "hb.a64"], tmp / "hb.a64", False))
    for label, argv, out, has_data in cases:
        rc, _, err = run(argv, timeout=300)
        if rc != 0 or not out.is_file():
            bad.append(f"{label}: compile rc={rc} {err.strip()[:40]}")
            continue
        if has_data:
            rc, stdout, stderr = run([out], timeout=60)
            if (rc, stdout, stderr) != (0, "1\n2\n", ""):
                bad.append(f"{label}: mutable-global execution mismatch rc={rc}")
        h = _elf_hardening(out)
        if h["wx"]:
            bad.append(f"{label}: writable+executable PT_LOAD")
        if h["gnu_stack"] is None:
            bad.append(f"{label}: no PT_GNU_STACK")
        elif h["gnu_stack"] & 0b1:
            bad.append(f"{label}: executable stack")
        rx = [f for f in h["loads"] if f & 0b1]
        rw = [f for f in h["loads"] if f & 0b10 and not f & 0b1]
        if not rx:
            bad.append(f"{label}: no RX PT_LOAD")
        if len(rw) > 1:
            bad.append(f"{label}: {len(rw)} RW PT_LOADs")
        if has_data and not rw and len(h["loads"]) < 2:
            bad.append(f"{label}: code and data share one segment")
        if want_pie and not h["pie"]:
            bad.append(f"{label}: ET_EXEC (no PIE/ASLR)")
        notes.append(f"{label} {'PIE' if h['pie'] else 'ET_EXEC'} "
                     f"loads={['%x' % f for f in h['loads']]} "
                     f"stack={'none' if h['gnu_stack'] is None else '%x' % h['gnu_stack']}")
    if bad:
        return FAIL, "; ".join(bad)
    return PASS, "; ".join(notes)


def c_hardening_pe(tmp: Path) -> tuple[str, str]:
    pe = ROOT / "compilers/windows/compiler"
    out = tmp / "w.exe"
    rc, _, err = run([pe, "tests/hello.sov", "-o", out])
    if rc != 0:
        return FAIL, f"pe compile rc={rc} {err.strip()[:60]}"
    b = out.read_bytes()
    lfanew = struct.unpack_from("<I", b, 0x3C)[0]
    dllchar = struct.unpack_from("<H", b, lfanew + 24 + 70)[0]
    sect, file_align = struct.unpack_from("<II", b, lfanew + 24 + 32)
    machine = struct.unpack_from("<H", b, lfanew + 4)[0]
    bad = []
    if dllchar != 0x4160:
        bad.append(f"DllCharacteristics={dllchar:#x} (N39; require ASLR, NX, high-entropy VA, and CFG)")
    if (sect, file_align) != (0x1000, 0x200):
        bad.append(f"alignment {sect:#x}/{file_align:#x} (N39)")
    d = f"machine={machine:#x} dllchar={dllchar:#x} align={sect:#x}/{file_align:#x}"
    return (FAIL if bad else PASS), ("; ".join(bad) if bad else d)


def c_cross(tmp: Path) -> tuple[str, str]:
    if ARGS.quick:
        return UNV, "skipped by --quick"
    rc, out, err = run([sys.executable, "tools/fast/cross_gate.py", "--output", tmp / "cross-gate.json"], timeout=2700)
    ok = [ln for ln in out.splitlines() if ln.startswith("CROSS PASS")]
    bad = [ln for ln in out.splitlines() if ln.startswith("CROSS FAIL")]
    if bad:
        return FAIL, f"{len(bad)} failing: {bad[0][:90]}"
    if len(ok) != 11:
        return FAIL, f"{len(ok)} facades reported, expected 11 ({err.strip()[:60]})"
    return PASS, f"{len(ok)}/11 facades over the current retained corpus; structural scope only"


def c_autores() -> tuple[str, str]:
    rc, out, err = run([sys.executable, "tools/fast/autores_gate.py"], timeout=900)
    n = out.count("AUTORES PASS")
    bad = [ln for ln in out.splitlines() if "FAIL" in ln or "mismatch" in ln.lower()]
    if bad or n != 8:
        return FAIL, f"{n}/8 autorres rows pass; first problem: {(bad[0] if bad else err.strip())[:80]}"
    return PASS, "8/8 autorres rows"


def c_wasm_exec(tmp: Path) -> tuple[str, str]:
    wc = ROOT / "compilers/webassembly/wasm32-part1/compiler"
    cc = ROOT / "compilers/linux/compiler"
    runner = ROOT / "tools/fast/run_wasi.mjs"
    names = [("hello", "tests/hello.sov"), ("fib", "tests/exec/fib.sov"), ("lcg", "tests/exec/lcg.sov"),
             ("tak", "tests/exec/tak.sov"), ("fnv", "tests/exec/fnv.sov"), ("sortqs", "tests/exec/sortqs.sov")]
    bad, times, sizes = [], [], []
    for name, src in names:
        wasm, elf = tmp / f"{name}.wasm", tmp / f"{name}.elf"
        t0 = time.perf_counter()
        rc, _, err = run([wc, src, "-o", wasm], timeout=300)
        times.append((time.perf_counter() - t0) * 1000)
        if rc != 0 or not wasm.is_file():
            bad.append(f"{name}: compile rc={rc}")
            continue
        sizes.append(wasm.stat().st_size)
        rc2, _, _ = run([cc, src, "-o", elf])
        if rc2 != 0:
            bad.append(f"{name}: native compile rc={rc2}")
            continue
        elf.chmod(elf.stat().st_mode | stat.S_IXUSR)
        wrc, wout, werr = run(["node", runner, wasm], timeout=300)
        lrc, lout, _ = run([elf], timeout=300)
        if wrc != 0:
            bad.append(f"{name}: node rc={wrc} {werr.strip()[:50]}")
        elif lrc != 0 or wout != lout:
            bad.append(f"{name}: exit/stdout differs from native (native rc={lrc})")
    if bad:
        return FAIL, "; ".join(bad[:3])
    return PASS, (f"6/6 node WASI stdout==native, compile {min(times):.0f}-{max(times):.0f} ms, "
                  f"modules {min(sizes)}-{max(sizes)} B")


def c_privacy(tmp: Path) -> tuple[str, str]:
    cc = ROOT / "compilers/linux/compiler"
    plain, used = tmp / "p.elf", tmp / "u.elf"
    rc, _, _ = run([cc, "tests/hello.sov", "-o", plain])
    if rc != 0:
        return FAIL, "hello compile failed"
    leaks = []
    for needle in (b"/" + b"home/", b"/" + b"mnt/c/", b"tools/fast/", b"Elxan", b"sovren/"):
        if needle in plain.read_bytes():
            leaks.append(needle.decode())
    rc, _, _ = run([cc, "tests/exec/strwork.sov", "-o", used])
    rt_leak = rc == 0 and b"tools/fast/rt.sov" in used.read_bytes()
    # strace allowlist on a program that does no I/O
    if shutil.which("strace"):
        log = tmp / "st.log"
        run(["strace", "-f", "-qq", "-o", log, plain], timeout=120)
        calls = set()
        paths = set()
        for ln in log.read_text(errors="replace").splitlines():
            m = re.match(r"\d+\s+(\w+)\(", ln) or re.match(r"(\w+)\(", ln)
            if not m:
                continue
            calls.add(m.group(1))
            if m.group(1) in ("openat", "open") and '"' in ln:
                paths.add(ln.split('"')[1])
        forbidden = calls & {"socket", "connect", "accept", "bind", "uname", "gethostname",
                             "getuid", "geteuid", "getpid", "ioctl"}
        outside = {p for p in paths if "/proc/" in p or "/etc/" in p or p.startswith("/home")}
        if forbidden:
            leaks.append("syscalls " + ",".join(sorted(forbidden)))
        if outside:
            leaks.append("opens " + ",".join(sorted(outside))[:40])
    detail = f"hello leaks={leaks or 'none'}; runtime-path leak (N26)={'yes' if rt_leak else 'no'}"
    return (FAIL if leaks else PASS), detail


def c_n34(tmp: Path) -> tuple[str, str]:
    """N34: a single function may emit more than 4 MiB of text.  Each size is
    compiled and executed; the printed value is the statement count, so a
    truncated image cannot pass by producing no output."""
    cc = ROOT / "compilers/linux/compiler"
    stmt = "    x: x + 1\n"
    bad = []
    seen = []
    for mb in (1, 5, 8):
        n = int(mb * 1024 * 1024 / len(stmt))
        src = tmp / f"big{mb}.sov"
        src.write_text("main:\n    x: 0\n" + stmt * n + "    print x\n    return 0\n")
        img = tmp / f"big{mb}.elf"
        rc, _, err = run([cc, src, "-o", img], timeout=600)
        if rc != 0 or not img.is_file():
            bad.append(f"{mb} MB compile rc={rc} {err.strip()[:40]}")
            continue
        img.chmod(img.stat().st_mode | 0o100)
        rrc, out, _ = run([img], timeout=600)
        got = out.strip()
        want = str(n)
        seen.append(f"{mb} MB -> {img.stat().st_size} B, out={got}")
        if rrc != 0:
            bad.append(f"{mb} MB run rc={rrc}")
        elif got != want:
            bad.append(f"{mb} MB printed {got!r}, want {want}")
        img.unlink(missing_ok=True)
        src.unlink(missing_ok=True)
    if bad:
        return FAIL, "; ".join(bad[:3])
    return PASS, "1/5/8 MB single function compile and run: " + " | ".join(seen)


def c_n08(tmp: Path) -> tuple[str, str]:
    """N08: a reachable call to a runtime helper the runtime does not provide
    must fail the build, not link to a silent 0."""
    cc = ROOT / "compilers/linux/compiler"
    bad = tmp / "nope.sov"
    bad.write_text("main:\n    x: _sov_nonexistent(1)\n    return 0\n")
    rc, _, err = run([cc, bad, "-o", tmp / "nope.elf"])
    ok = tmp / "ok.sov"
    ok.write_text("main:\n    x: 1\n    print x\n    return 0\n")
    rc2, _, _ = run([cc, ok, "-o", tmp / "ok.elf"])
    if rc != 2:
        return FAIL, f"unresolved _sov_* gave rc={rc}, want 2"
    if rc2 != 0:
        return FAIL, f"control program broke: rc={rc2}"
    return PASS, "unresolved _sov_nonexistent() -> rc=2, control program rc=0"


def c_cwd(tmp: Path) -> tuple[str, str]:
    """N26: a program that pulls the runtime must compile identically from any
    working directory.  The probe compiles one source twice, once with the repo
    as CWD and once from a RAM temp dir, and compares the emitted image."""
    cc = ROOT / "compilers/linux/compiler"
    src = ROOT / "tests/exec/strwork.sov"
    a, b = tmp / "cwda.elf", tmp / "cwdb.elf"
    rc, _, err = run([cc, src, "-o", a])
    if rc != 0:
        return UNV, f"probe source does not compile: {err.strip()[:60]}"
    rc, _, err = run([cc, src, "-o", b], cwd=tmp)
    if rc != 0:
        return FAIL, f"compile from a temp CWD fails (rc={rc}): {err.strip()[:70]}"
    if sha(a) != sha(b):
        return FAIL, f"image differs by CWD {sha(a)[:8]} != {sha(b)[:8]}"
    return PASS, "identical image from repo CWD and a temp CWD"


def c_no_cache() -> tuple[str, str]:
    p = ROOT / "tools/no_cache_policy.py"
    if not p.is_file():
        return UNV, "tools/no_cache_policy.py absent"
    rc, out, err = run([sys.executable, "tools/no_cache_policy.py"], timeout=600)
    tail = (out.strip().splitlines() or [err.strip() or "no output"])[-1]
    return (PASS if rc == 0 else FAIL), tail[:100]


def c_timing(tmp: Path) -> tuple[str, str]:
    cc = ROOT / "compilers/linux/compiler"
    src = ROOT / "tools/fast/native_core.sov"

    def measure(argv, n=7) -> list[float]:
        ts = []
        path = Path(argv[-1] if argv[0] == ROOT / "sovren-assembler/sa" else argv[argv.index("-o") + 1])
        for _ in range(n):
            path.unlink(missing_ok=True)
            t0 = time.perf_counter()
            rc, stdout, stderr = run(argv)
            if rc != 0:
                raise RuntimeError(f"timing command failed rc={rc}: {stderr[:160]}")
            ts.append((time.perf_counter() - t0) * 1000)
            if stderr or stdout:
                raise RuntimeError("unexpected build output")
            image = Path(argv[-1] if argv[0] == ROOT / "sovren-assembler/sa" else argv[argv.index("-o") + 1])
            if not image.is_file():
                raise RuntimeError("missing translation output")
            if argv[1] == src:
                if sha(image) != sha(cc):
                    raise RuntimeError("self-compile is not the complete installed image")
            else:
                expected = (0, b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n', b"") if argv[1] == "tests/hello.sov" else (42, b"", b"")
                witness = subprocess.run([image], cwd=ROOT, capture_output=True, timeout=15)
                if (witness.returncode, witness.stdout, witness.stderr) != expected:
                    raise RuntimeError("translation output oracle failed")
        ts.sort()
        return ts

    def insn(argv) -> int:
        """Count the exact client path; virtual PMU counts are not calibrated.

        The native run installs real policy. Only the instrumented run forces
        seccomp installation to return success, since Valgrind needs syscalls
        outside the client's filter. Require exact native/instrumented outputs
        and exact emitted image bytes before using its count.
        """
        traces = Path(os.environ.get("SOVREN_TRACE_DIR", str(tmp / "translation-traces")))
        traces.mkdir(parents=True, exist_ok=True)
        native_trace = traces / "native.strace"
        native = subprocess.run(["strace", "-qq", "-f", "-s", "80", "-o", str(native_trace),
                                 *map(str, argv)], cwd=ROOT, capture_output=True, timeout=300)
        if native.returncode:
            raise RuntimeError("native instruction-control build failed")
        image = Path(argv[argv.index("-o")+1])
        native_image = sha(image)
        calls = [line for line in native_trace.read_text().splitlines()
                 if re.match(r"^(?:\d+\s+)?prctl\(", line)]
        install = next((i for i,line in enumerate(calls,1) if "PR_SET_SECCOMP" in line), None)
        counts = traces / "translation.callgrind"
        command = ["valgrind", "--tool=callgrind", "--dump-instr=yes", "--collect-jumps=yes",
                   "--compress-pos=no", "--callgrind-out-file="+str(counts),
                   "--log-file="+str(traces / "valgrind.log"), *map(str, argv)]
        if install:
            command = ["strace", "-qq", "-f", "-o", str(traces / "instrumenter.strace"),
                       "-e", f"inject=prctl:retval=0:when={install+1}", *command]
        measured = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=300)
        for name,value in [("native.stdout",native.stdout),("native.stderr",native.stderr),
                           ("instrumented.stdout",measured.stdout),("instrumented.stderr",measured.stderr)]:
            (traces / name).write_bytes(value)
        if (measured.returncode,measured.stdout,measured.stderr) != (0,native.stdout,native.stderr) or sha(image)!=native_image:
            raise RuntimeError("instrumentation changed translation result")
        match = re.search(r"^summary:\s+(\d+)\s*$", counts.read_text(), re.M)
        if not match or int(match[1])<=0:
            raise RuntimeError("empty instruction population")
        return int(match[1])
    # The spawn+launch floor is measured with the same harness, so the
    # self-compile row can be read against the plan's C-launcher numbers.
    floor = measure([cc, "tests/hello.sov", "-o", tmp / "f.elf"])
    times = measure([cc, src, "-o", tmp / "t.elf", "--unsafe", "--allow-fs"])
    med = times[len(times) // 2]
    delta = times[0] - floor[0]
    work = insn([cc, src, "-o", tmp / "ti.elf", "--unsafe", "--allow-fs"])
    lock = json.loads(LOCK.read_text()) if LOCK.is_file() else {}
    base = lock.get("compile_body_ms_min")
    insn_lock = lock.get("self_compile_insn")
    timing_input = dict(source_sha256=sha(src), source_bytes=src.stat().st_size,
        includes={str(relative): sha(dependency) for relative, dependency in relative_includes(src)},
        flags=["--unsafe", "--allow-fs"], cpu=platform.processor(),
        machine=platform.machine(), instruction_count_method="callgrind-client-Ir-v1")
    same_input = lock.get("timing_input") == timing_input

    # Compare the assembler only on the shared semantic fixture. Its own
    # self-build accepts a different source language and is not a parity task.
    parity, parity_note = c_sa_parity(tmp)
    if parity != PASS:
        return FAIL, "matched assembler oracle failed: " + parity_note
    sa = ROOT / "sovren-assembler/sa"
    sov_shared = measure([cc, tmp / "sa-parity.sov", "-o", tmp / "shared-sov"])
    sa_shared = measure([sa, tmp / "sa-parity.asm", tmp / "shared-sa"])
    sa_note = (f"matched exit-42 fixture: sov {sov_shared[3]:.3f} ms, "
               f"sa {sa_shared[3]:.3f} ms; identical complete exit/stdout/stderr")

    detail = (f"self-compile min {times[0]:.2f} ms median {med:.2f} ms "
              f"({work:,} insn), launch floor {floor[0]:.2f} ms, body ~{delta:.2f} ms; "
              + sa_note)
    if ARGS.freeze and LOCK.is_file():
        j = json.loads(LOCK.read_text())
        if not same_input:
            historical = {k:v for k,v in j.items() if k != "history"}
            j["history"] = j.get("history", []) + [historical]
        j["self_compile_ms_min"] = round(times[0], 3)
        j["self_compile_ms_median"] = round(med, 3)
        j["launcher_floor_ms_min"] = round(floor[0], 3)
        j["compile_body_ms_min"] = round(delta, 3)
        j["timing_input"] = timing_input
        j["timing_samples_ms"] = dict(self_compile=times, launch=floor)
        if work:
            j["self_compile_insn"] = work
        LOCK.write_text(json.dumps(j, indent=2, sort_keys=True) + "\n")
    # Retain the matched instruction safeguard. Wall samples are diagnostic.
    DETAILS["translation"] = dict(input=timing_input, compiler_sha256=sha(cc),
        self_compile_ms=times, launcher_ms=floor, instructions=work,
        comparable_to_lock=same_input, prior_instructions=insn_lock, assembler_note=sa_note,
        same_input_assembler_parity_proven=True,
        instruction_count_method="callgrind-client-Ir-v1", matched_fixture_ms=dict(sovren=sov_shared,sa=sa_shared),
        instrumentation_scope="Client path under explicit counting-only seccomp injection; native timings retain actual policy")
    if not same_input:
        if ARGS.freeze:
            return PASS, detail + " (adopted changed-input baseline; prior identities/timings retained)"
        return FAIL, detail + " (baseline input differs; review and re-lock required)"
    if insn_lock and work and work > insn_lock * 1.15:
        return FAIL, detail + f" (locked {insn_lock:,} insn, >15% more work)"
    return PASS, detail



def c_noopt(tmp: Path) -> tuple[str, str]:
    """§4.0.2: the pass-off build (compiler.noopt) must agree with the shipped one.

    NOOPT=1 bypasses whole-source DCE, source loop recognition, optimize_task
    and lower_ir_x64. The control retains parser/IR construction, verification,
    correctness checks and security emission. It is temporary and has no user
    flag; tools/fast/translation_cost.py attributes the production pipeline.
    """
    src = ROOT / "tools/fast/native_core.sov"
    if not src.is_file():
        return FAIL, "tools/fast/native_core.sov missing"
    text = src.read_text()
    if "NOOPT: 0" not in text:
        return FAIL, "the core carries no NOOPT switch"
    noopt_src = tmp / "core-noopt.sov"
    noopt_src.write_text(text.replace("NOOPT: 0", "NOOPT: 1", 1))
    stage_relative_includes(src, tmp, text)
    cc = ROOT / "compilers/linux/compiler"
    ncc = tmp / "compiler.noopt"
    rc, _, err = run([cc, "--unsafe", "--allow-fs", noopt_src, "-o", ncc], timeout=600)
    if rc != 0 or not ncc.is_file():
        return FAIL, f"compiler.noopt build rc={rc} {err.strip()[:70]}"
    ncc.chmod(ncc.stat().st_mode | 0o100)
    prog = ROOT / "tests/exec/fnv.sov"
    sizes, outs = {}, {}
    for tag, c in (("noopt", ncc), ("opt", cc)):
        img = tmp / f"noopt-{tag}.bin"
        img.unlink(missing_ok=True)
        rc, _, err = run([c, prog, "-o", img], timeout=300)
        if rc != 0 or not img.is_file():
            return FAIL, f"{tag} compile rc={rc} {err.strip()[:60]}"
        img.chmod(img.stat().st_mode | 0o100)
        sizes[tag] = img.stat().st_size
        rc2, out, _ = run([img], timeout=120)
        if rc2 != 0:
            return FAIL, f"{tag} run rc={rc2}"
        outs[tag] = out
    if outs["noopt"] != outs["opt"]:
        return FAIL, "the pass-off build changes what the program prints"
    if sizes["opt"] > sizes["noopt"]:
        return FAIL, f"passes grew the image ({sizes['opt']} > {sizes['noopt']})"
    def tmin(c: Path) -> float:
        ts = []
        for _ in range(5):
            t = time.perf_counter()
            rc, _out, _err = run([c, "--unsafe", "--allow-fs", src, "-o", tmp / "no-t.bin"], timeout=600)
            if rc == 0:
                ts.append(time.perf_counter() - t)
        return min(ts) * 1000 if ts else 0.0
    t_off, t_on = tmin(ncc), tmin(cc)
    return PASS, (f"compiler.noopt agrees on behaviour; fnv {sizes['noopt']} B -> {sizes['opt']} B "
                  f"(-{sizes['noopt'] - sizes['opt']}); T_noopt {t_off:.2f} ms vs T_opt {t_on:.2f} ms self-compile")


def c_exec_gate(tmp: Path) -> tuple[str, str]:
    p = ROOT / "tools/fast/exec_gate.py"
    if not p.is_file():
        return UNV, "tools/fast/exec_gate.py absent"
    rc, out, err = run([sys.executable, str(p), "--quick"], timeout=1800)
    tail = [ln for ln in out.splitlines() if ln.startswith(("EXEC-GATE", "ROWS"))]
    return (PASS if rc == 0 else FAIL), (tail[-1][:100] if tail else (err.strip()[:90] or "no verdict"))


def c_wave4_exec(tmp: Path) -> tuple[str, str]:
    """Wave 4 execution parity over the verified manifest, timed against gcc -O3.

    This is a correctness gate, not a claim that every workload is faster than
    gcc.  It records the measured ratios in the row detail so a later speed
    change can be judged against the same baseline.
    """
    p = ROOT / "tools/fast/exec_gate.py"
    if not p.is_file():
        return FAIL, "tools/fast/exec_gate.py absent"
    rc, out, err = run([sys.executable, str(p)], timeout=1800)
    rows = [ln for ln in out.splitlines() if ln.startswith("ROWS ")]
    ratios = [ln.strip() for ln in out.splitlines() if "x gcc" in ln]
    if rc != 0:
        return FAIL, (rows[-1] if rows else (err.strip()[:90] or "exec gate failed"))
    if not ratios:
        return FAIL, "no gcc twin ratios measured"
    compact = []
    for ln in ratios[:4]:
        parts = ln.split()
        rat = next((x for x in parts if x.endswith("x") and x[0].isdigit()), "?")
        compact.append(parts[0] + " " + rat)
    return PASS, (rows[-1][:80] + "; " + "; ".join(compact))


def c_goose(tmp: Path) -> tuple[str, str]:
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from goose_population import qualify
    notes = []
    for label, compiler, runner, _signal, _opcode in _wave2_targets():
        scratch = tmp / ("goose-" + label)
        scratch.mkdir(exist_ok=True)
        measured, expected, population = qualify(compiler, " ".join(runner), scratch, kernel=GUEST_KERNEL if label == "arm64" else None)
        DETAILS.setdefault("goose", []).append(dict(lane=label, compiler_sha256=sha(compiler),
            runner=runner, rows=measured, population=population))
        passed = sum(r["passed"] for r in measured)
        notes.append(f"{label} {passed}/{expected}")
        if passed != expected:
            return FAIL, "; ".join(notes)
    return PASS, "; ".join(notes) + "; QEMU execution does not prove native throughput parity"


UNVERIFIED_ROWS = [

]


def write_fixture(path, text):
    sys.path.insert(0, str(ROOT / "tests/gates"))
    from fixture_source import unsafe_tasks
    path.write_text(unsafe_tasks(text))


def c_n06(tmp: Path) -> tuple[str, str]:
    """Freed and reclaimed bytes must read as zero before any reuse."""
    src = tmp / "n06.sov"
    write_fixture(src, "main:\n"
        "    b: _sov_alloc(48)\n"
        "    i: 0\n"
        "    as long as i < 48\n"
        "        poke_byte(b, i, 165)\n"
        "        i: i + 1\n"
        "    dummy: _sov_free(b)\n"
        "    print peek_byte(b, 0)\n"
        "    print peek_byte(b, 1)\n"
        "    p: _sov_alloc(48)\n"
        "    i: 0\n"
        "    as long as i < 48\n"
        "        poke_byte(p, i, 165)\n"
        "        i: i + 1\n"
        "    dummy: _sov_free(p)\n"
        "    print peek_byte(p, 0)\n"
        "    print peek_byte(p, 1)\n"
        "    q: _sov_alloc(48)\n"
        "    print peek_byte(q, 0)\n"
        "    print peek_byte(q, 1)\n"
"    if q is p\n        print 1\n"
        "    dummy: _sov_arena_save()\n"
        "    a: _sov_bump_alloc(64)\n"
        "    i: 0\n"
        "    as long as i < 64\n"
        "        poke_byte(a, i, 165)\n"
        "        i: i + 1\n"
        "    dummy: _sov_arena_restore()\n"
        "    print peek_byte(a, 0)\n"
        "    print peek_byte(a, 1)\n"
        "    return 0\n")
    img = tmp / "n06.bin"
    rc, _, err = run([ROOT / "compilers/linux/compiler", src, "-o", img])
    if rc != 0:
        return FAIL, f"compile rc={rc} {err.strip()[:70]}"
    img.chmod(img.stat().st_mode | 0o100)
    rc, out, err = run([img], timeout=60)
    want = "0\n0\n0\n0\n0\n0\n1\n0\n0\n"
    if rc != 0 or out != want:
        return FAIL, f"rc={rc} out={out!r} want={want!r}"
    return PASS, "bump/class free + reuse and arena reclaim all read 0 0 (never A5)"


def c_n04(tmp: Path) -> tuple[str, str]:
    """strcat builders must stay under 1 MiB peak RSS with identical stdout."""
    cc = ROOT / "compilers/linux/compiler"
    rows_want = {
        "strcat": "240000\n",
        "strcatbuf": "240000\n",
        "strcatbuf2": "240000\n240000\n",
    }
    worst, notes, bad = 0, [], []
    for name, want in rows_want.items():
        src = ROOT / f"tests/exec/{name}.sov"
        img = tmp / f"{name}.bin"
        rc, _, err = run([cc, src, "-o", img])
        if rc != 0:
            bad.append(f"{name}: compile rc={rc} {err.strip()[:40]}")
            continue
        img.chmod(img.stat().st_mode | 0o100)
        t = Path("/usr/bin/time")
        if t.is_file():
            rc, out, terr = run([t, "-f", "%M", img], timeout=300)
            last = terr.strip().splitlines()[-1] if terr.strip() else ""
            m = re.search(r"^(\d+)$", last)
            if not m:
                bad.append(f"{name}: no rss ({terr.strip()[-40:]})")
                continue
            rss = int(m.group(1))
        else:
            rc, out, _ = run([img], timeout=300)
            rss = 0
        if rc != 0 or out != want:
            bad.append(f"{name}: rc={rc} out={out!r}")
            continue
        worst = max(worst, rss)
        notes.append(f"{name} {rss} KiB")
    if bad:
        return FAIL, "; ".join(bad)
    if worst and worst > 1024:
        return FAIL, f"peak RSS {worst} KiB > 1024 KiB ({', '.join(notes)})"
    return PASS, f"peak RSS {worst} KiB <= 1 MiB; stdout exact ({', '.join(notes)})"


def _n07_src(clone_nr: int, flags: int) -> str:
    return f"""n07_c: 0
n07_d: 0
_sov_n07_worker:
    i: 0
    as long as i < 100000
        dummy: atomic_add(n07_c, 1)
        i: i + 1
    dummy: atomic_add(n07_d, 1)
    return 0

main:
    n07_c: _sov_alloc(8)
    n07_d: _sov_alloc(8)
    s: _sov_alloc(262144)
    dummy: atomic_store(n07_c, 0)
    dummy: atomic_store(n07_d, 0)
    i: 0
    as long as i < 4
        top: s + (i + 1) * 65536 - 16
        if syscall({clone_nr}, {flags}, top, 0, 0, 0, 0) is 0
            dummy: _sov_n07_worker()
            stop
        i: i + 1
    as long as atomic_load(n07_d) < 4
        dummy: 0
    print atomic_load(n07_c)
    return 0
"""


def c_n07(tmp: Path) -> tuple[str, str]:
    """4 x 100,000 increments through hardware atomics: exactly 400,000."""
    flags = 0x50F00  # VM|FS|FILES|SIGHAND|THREAD|SYSVSEM
    cases = [("x86-64", ROOT / "compilers/linux/compiler", 56, None)]
    a64 = ROOT / "compilers/linux/arm64/compiler.arm64"
    if a64.is_file() and shutil.which("qemu-aarch64"):
        cases.append(("arm64", a64, 220, "qemu-aarch64"))
    notes, bad = [], []
    for label, cc, nr, emu in cases:
        src = tmp / f"n07-{label}.sov"
        write_fixture(src, _n07_src(nr, flags))
        img = tmp / f"n07-{label}.bin"
        rc, _, err = run([cc, src, "-o", img], timeout=300)
        if rc != 0:
            bad.append(f"{label}: compile rc={rc} {err.strip()[:50]}")
            continue
        img.chmod(img.stat().st_mode | 0o100)
        argv = ([emu] if emu else []) + [img]
        rc, out, err = run(argv, timeout=120)
        if rc != 0 or out.strip() != "400000":
            bad.append(f"{label}: rc={rc} out={out.strip()[:20]!r}")
            continue
        notes.append(f"{label} 400000")
    if bad:
        return FAIL, "; ".join(bad)
    return PASS, "4 threads x 100000 increments: " + ", ".join(notes)


def _wave2_targets():
    qemu = shutil.which("qemu-aarch64")
    targets = [("x86-64", ROOT / "compilers/linux/compiler", [], signal.SIGILL,
                b"\x0f\x0b")]
    arm = ROOT / "compilers/linux/arm64/compiler.arm64"
    if qemu and arm.is_file():
        targets.append(("arm64", arm, [qemu], signal.SIGTRAP,
                        struct.pack("<I", 0xD4200000)))
    return targets


def _compile_target(cc: Path, runner: list[str], src: Path, out: Path, *flags: str):
    out.unlink(missing_ok=True)
    return run([*runner, cc, src, "-o", out, *flags], timeout=300)


def _hardware_trap(rc: int, sig: int) -> bool:
    return rc in (-sig, 128 + sig)


def _quiet_hardware_trap(rc, stdout, stderr, sig):
    return type(rc) is int and _hardware_trap(rc, sig) and stdout == "" and stderr == ""


def c_n10(tmp: Path) -> tuple[str, str]:
    """Checked arithmetic and indexed storage trap in hardware; unsafe bypasses."""
    targets = _wave2_targets()
    if len(targets) != 2:
        return FAIL, "n10-traps requires x86-64 plus ARM64/QEMU"
    positive = tmp / "n10-positive.sov"
    write_fixture(positive, "use core/slice\nmain:\n"
        "    print 17 / 5\n"
        "    print 17 % 5\n"
        "    print 20 + 22\n"
        "    print 50 - 8\n"
        "    print 6 * 7\n"
        "    p: slice_new(24)\n"
        "    dummy: bounds_poke(p, 0, 3, 7)\n"
        "    dummy: bounds_poke(p, 2, 3, 9)\n"
        "    print bounds_i64(p, 0, 3)\n"
        "    print bounds_i64(p, 2, 3)\n")
    want = "3\n2\n42\n42\n42\n7\n9\n"
    traps = {
        "div-zero": "main:\n    print 1 / 0\n",
        "mod-zero": "main:\n    print 1 % 0\n",
        "div-overflow": "main:\n    print -9223372036854775808 / -1\n",
        "mod-overflow": "main:\n    print -9223372036854775808 % -1\n",
        "add-overflow": "add a b:\n    return a + b\nmain:\n    print add(9223372036854775807, 1)\n",
        "sub-overflow": "sub a b:\n    return a - b\nmain:\n    print sub(-9223372036854775808, 1)\n",
        "mul-overflow": "mul a b:\n    return a * b\nmain:\n    print mul(9223372036854775807, 2)\n",
        "bounds-high": "use core/slice\nmain:\n    p: slice_new(24)\n    print bounds_i64(p, 2, 2)\n",
        "bounds-negative": "use core/slice\nmain:\n    p: slice_new(8)\n    print bounds_byte(p, 0 - 1, 1)\n",
        "bounds-store": "use core/slice\nmain:\n    p: slice_new(24)\n    dummy: bounds_poke(p, 2, 2, 99)\n",
    }
    unsafe_flag = tmp / "n10-unsafe-flag.sov"
    write_fixture(unsafe_flag, "main:\n    print 9223372036854775807 + 1\n")
    unsafe_block = tmp / "n10-unsafe-block.sov"
    write_fixture(unsafe_block, "main:\n"
        "    p: _sov_alloc(24)\n"
        "    poke_i64(p, 16, 99)\n"
        "    unsafe:\n"
        "        print peek_i64(p, 16)\n"
        "        print wrap_add(9223372036854775807, 1)\n"
        "        print 7\n")
    notes, bad = [], []
    for label, cc, runner, trap_sig, trap_bytes in targets:
        out = tmp / f"n10-{label}-positive.bin"
        rc, _, err = _compile_target(cc, runner, positive, out)
        if rc != 0 or not out.is_file():
            bad.append(f"{label} positive compile rc={rc} {err.strip()[:50]}")
            continue
        rc, stdout, stderr = run([*runner, out], timeout=60)
        if (rc, stdout, stderr) != (0, want, ""):
            bad.append(f"{label} positive rc={rc} out={stdout!r}")
        for name, source in traps.items():
            src = tmp / f"n10-{name}.sov"
            write_fixture(src, source)
            image = tmp / f"n10-{label}-{name}.bin"
            brc, _, berr = _compile_target(cc, runner, src, image)
            if brc != 0 or not image.is_file():
                bad.append(f"{label} {name} compile rc={brc} {berr.strip()[:40]}")
                continue
            if trap_bytes not in image.read_bytes():
                bad.append(f"{label} {name} lacks machine trap opcode")
                continue
            rrc, rout, rerr = run([*runner, image], timeout=60)
            if not _quiet_hardware_trap(rrc, rout, rerr, trap_sig):
                bad.append(f"{label} {name} rc={rrc} out={rout!r}")
        flag_image = tmp / f"n10-{label}-unsafe-flag.bin"
        brc, _, berr = _compile_target(cc, runner, unsafe_flag, flag_image, "--unsafe")
        rrc, rout, rerr = run([*runner, flag_image], timeout=60) if brc == 0 else (brc, "", berr)
        if rrc != 0 or rout != "-9223372036854775808\n" or rerr:
            bad.append(f"{label} --unsafe rc={rrc} out={rout!r}")
        block_image = tmp / f"n10-{label}-unsafe-block.bin"
        brc, _, berr = _compile_target(cc, runner, unsafe_block, block_image)
        rrc, rout, rerr = run([*runner, block_image], timeout=60) if brc == 0 else (brc, "", berr)
        if rrc != 0 or rout != "99\n-9223372036854775808\n7\n" or rerr:
            bad.append(f"{label} unsafe: rc={rrc} out={rout!r}")
        notes.append(f"{label} 10/10 traps + safe/unsafe positives")
    return (FAIL, "; ".join(bad[:5])) if bad else (PASS, "; ".join(notes))


def c_n32(tmp: Path) -> tuple[str, str]:
    targets = _wave2_targets()
    if len(targets) != 2:
        return FAIL, "n32-floats requires x86-64 plus ARM64/QEMU"
    src = tmp / "n32-floats.sov"
    write_fixture(src, ""
        "main:\n"
        "    print f64_to_i64(1.5 + -0.25)\n"
        "    print f64_to_i64(2.5e2)\n"
        "    print f64_to_i64(6.25e-1 * 8.0)\n"
        "    print f64_to_i64(3 + 1.5)\n"
        "    print 2 + 3 * 4\n"
        "    print 1.5 + -0.25 + 2.5e1\n")
    want = "1\n250\n5\n4\n14\n4628081935820783616\n"
    notes, bad = [], []
    for label, cc, runner, _, _ in targets:
        image = tmp / f"n32-{label}.bin"
        rc, _, err = _compile_target(cc, runner, src, image)
        if rc != 0 or not image.is_file():
            bad.append(f"{label} compile rc={rc} {err.strip()[:50]}")
            continue
        rc, out, stderr = run([*runner, image], timeout=60)
        if (rc, out, stderr) != (0, want, ""):
            bad.append(f"{label} rc={rc} out={out!r}")
            continue
        blob = image.read_bytes()
        if label == "x86-64":
            required = [b"\xf2\x0f\x58", b"\xf2\x0f\x59", b"\xf2\x48\x0f\x2a",
                        b"\x66\x48\x0f\x6e", b"\x66\x48\x0f\x7e"]
            names = "addsd/mulsd/cvtsi2sd/movq"
        else:
            required = [struct.pack("<I", x) for x in
                        (509683712, 509675520, 2657222656, 2657550336, 2657484800)]
            names = "fadd/fmul/scvtf/fmov"
        if any(op not in blob for op in required):
            bad.append(f"{label} missing {names} opcode sequence")
            continue
        notes.append(f"{label} {names}, exact IEEE output")
    # P2.10 bitcasts must preserve raw IEEE payloads and compose in native
    # AXPY and the public matrix API on both maintained emitters.
    for lane in ("x86", "arm64"):
        output = tmp / ("n32-composition-" + lane + ".json")
        kernel_args = ["--arm64-kernel", GUEST_KERNEL] if lane == "arm64" else []
        rc, out, err = run([sys.executable, "-B", ROOT / "tools/verification/library_regressions.py",
                            "--lane", lane, *kernel_args, "--output", output], timeout=180)
        data = json.loads(output.read_bytes()) if output.is_file() else {}
        required = {"P2.10-exact-bitcast-all-exponents", "P2.10-native-AXPY-257-exact-elements",
                    "P2.10-matmul-f64-composition"}
        qualified = {row["name"] for row in data.get("rows", []) if row.get("passed")}
        if rc or not data.get("pass_all") or not required <= qualified:
            bad.append(lane + " P2.10: " + (out + err)[-450:])
        else:
            notes.append(lane + " P2.10: 16,640 exact bitcasts, 257 AXPY elements, matmul_f64")
    return (FAIL, "; ".join(bad)) if bad else (PASS, "; ".join(notes))


def c_n31(tmp: Path) -> tuple[str, str]:
    targets = _wave2_targets()
    if len(targets) != 2:
        return FAIL, "n31-match requires x86-64 plus ARM64/QEMU"
    all_src = tmp / "n31-all.sov"
    all_src.write_text(
        "enum Color:\n    Red\n    Green\n    Blue\n\n"
        "main:\n    c: Green\n"
        "    match c:\n        Red:\n            print 1\n        Green:\n            print 2\n        Blue:\n            print 3\n")
    catch_src = tmp / "n31-catch.sov"
    catch_src.write_text(
        "enum Color:\n    Red\n    Green\n    Blue\n\n"
        "main:\n    c: Blue\n    match c:\n        Red:\n            print 1\n        _:\n            print 9\n")
    miss_src = tmp / "n31-missing.sov"
    miss_src.write_text(
        "enum Color:\n    Red\n    Green\n    Blue\n\n"
        "main:\n    c: Green\n    match c:\n        Red:\n            print 1\n        Green:\n            print 2\n")
    pat = re.compile(r"^.+:\d+:\d+: error: .+", re.M)
    notes, bad = [], []
    for label, cc, runner, _, _ in targets:
        for name, source, want in (("all", all_src, "2\n"), ("catch", catch_src, "9\n")):
            image = tmp / f"n31-{label}-{name}.bin"
            rc, _, err = _compile_target(cc, runner, source, image)
            if rc != 0 or not image.is_file():
                bad.append(f"{label} {name} compile rc={rc} {err.strip()[:50]}")
                continue
            rc, out, stderr = run([*runner, image], timeout=60)
            if (rc, out, stderr) != (0, want, ""):
                bad.append(f"{label} {name} rc={rc} out={out!r}")
        missing = tmp / f"n31-{label}-missing.bin"
        rc, _, err = _compile_target(cc, runner, miss_src, missing)
        if rc != 2 or missing.exists() or not pat.search(err):
            bad.append(f"{label} missing rc={rc} diagnostic={err.strip()[:60]!r}")
        notes.append(f"{label} exhaustive + catch-all pass, missing variant rc=2")
    return (FAIL, "; ".join(bad)) if bad else (PASS, "; ".join(notes))


def c_n36(tmp: Path) -> tuple[str, str]:
    """N36: whole-program DCE - 100 unused helpers and their strings cost 0 bytes.

    A single-pass compiler emits a task body where it finds it, so an unreachable
    task used to be compiled and linked anyway.  This gate pins the cheap,
    observable contract: appending 100 never-called tasks (each with its own
    string literal) must not change the emitted image by a single byte, and both
    images must still run and print the same thing.
    """
    cc = ROOT / "compilers/linux/compiler"
    if not cc.is_file():
        return FAIL, "compilers/linux/compiler missing"
    base = tmp / "n36-base.sov"
    fat = tmp / "n36-fat.sov"
    base.write_text("main:\n    print 42\n    return 0\n")
    filler = []
    for i in range(100):
        filler.append(
            f'unused_helper_{i} k:\n'
            f'    x: {i} * 7\n'
            f'    s: "unused-string-{i}-' + "a" * 24 + '"\n'
            f'    print_str_len(s)\n'
            f'    return x + k\n'
        )
    fat.write_text(base.read_text() + "\n" + "\n".join(filler))
    sizes, outs = {}, {}
    for tag, src in (("base", base), ("fat", fat)):
        img = tmp / f"n36-{tag}.bin"
        img.unlink(missing_ok=True)
        rc, _, err = run([cc, src, "-o", img], timeout=300)
        if rc != 0:
            return FAIL, f"{tag}: compile rc={rc} {err.strip()[:80]}"
        img.chmod(img.stat().st_mode | 0o100)
        sizes[tag] = img.stat().st_size
        rc2, out, _ = run([img], timeout=60)
        if rc2 != 0:
            return FAIL, f"{tag}: run rc={rc2}"
        outs[tag] = out
    if outs["base"] != outs["fat"]:
        return FAIL, f"output differs: {outs['base']!r} vs {outs['fat']!r}"
    if outs["base"].strip() != "42":
        return FAIL, f"unexpected output {outs['base']!r}"
    grew = sizes["fat"] - sizes["base"]
    if grew != 0:
        return FAIL, (f"100 unused tasks grew the image by {grew} B "
                      f"({sizes['base']} -> {sizes['fat']}); whole-program DCE not wired")
    return PASS, (f"100 unused tasks/strings: {sizes['base']} B == {sizes['fat']} B "
                  f"(+0), both print 42")


def c_n40(tmp: Path) -> tuple[str, str]:
    """N40: self tail calls reuse the frame - deep recursion without stack growth.

    `return self(args)` used to be a call, a frame and a leave.  It is now an
    argument reload plus a jump to the post-prologue body label, so the frame
    count stays at one.  The gate proves it two ways: three million levels of
    recursion complete under a 64 KiB stack (a real frame per level would need
    ~140 MiB), and the arithmetic is still exact for sumto, fib and tak.
    """
    cc = ROOT / "compilers/linux/compiler"
    if not cc.is_file():
        return FAIL, "compilers/linux/compiler missing"
    src = tmp / "n40-tco.sov"
    src.write_text(
        "sumto n acc:\n"
"    if n is 0\n        return acc\n"
        "    return sumto(n - 1, acc + n)\n"
        "fib n:\n"
"    if n < 2\n        return n\n"
        "    return fib(n - 1) + fib(n - 2)\n"
        "tak x y z:\n"
        "    if y < x\n"
        "        return tak(tak(x - 1, y, z), tak(y - 1, z, x), tak(z - 1, x, y))\n"
        "    return z\n"
        "main:\n"
        "    print sumto(3000000, 0)\n"
        "    print fib(20)\n"
        "    print tak(18, 12, 6)\n"
        "    return 0\n"
    )
    img = tmp / "n40-tco.bin"
    img.unlink(missing_ok=True)
    rc, _, err = run([cc, src, "-o", img], timeout=300)
    if rc != 0:
        return FAIL, f"compile rc={rc} {err.strip()[:90]}"
    img.chmod(img.stat().st_mode | 0o100)
    want = "4500001500000\n6765\n7"
    budget = 64  # KiB, not MB: one frame per level cannot fit
    t0 = time.perf_counter()
    rc2, out, err2 = run(["bash", "-c", f"ulimit -s {budget}; exec {img}"], timeout=600)
    ms = (time.perf_counter() - t0) * 1000.0
    if rc2 != 0:
        return FAIL, f"run rc={rc2} under {budget} KiB stack {err2.strip()[:70]}"
    if out.strip() != want:
        return FAIL, f"output {out.strip()!r} != {want!r}"
    return PASS, (f"sumto(3000000)={want.splitlines()[0]} fib(20)=6765 tak(18,12,6)=7 "
                  f"under a {budget} KiB stack in {ms:.0f} ms; frame reused, 0 stack growth")


def c_conformance(tmp: Path) -> tuple[str, str]:
    """Retained executable oracle on both ISAs plus the Wave 2 library surface."""
    script = ROOT / "tests/conformance/native.py"
    qemu = shutil.which("qemu-aarch64")
    if not script.is_file() or not qemu:
        return FAIL, "native conformance runner or qemu-aarch64 missing"
    lanes = [
        ("x86-64", ROOT / "compilers/linux/compiler", "", ""),
        ("arm64", ROOT / "compilers/linux/arm64/compiler.arm64", qemu, qemu),
    ]
    notes, bad = [], []
    for label, cc, crunner, runner in lanes:
        report = tmp / f"conformance-{label}.json"
        argv = [sys.executable, script, "--native", cc, "--output", report]
        if crunner:
            argv += ["--compiler-runner", crunner, "--runner", runner, "--arm64-kernel", GUEST_KERNEL]
        rc, out, err = run(argv, timeout=900)
        if report.is_file():
            DETAILS.setdefault("native_conformance", []).append(dict(lane=label, report=json.loads(report.read_text())))
        if rc != 0 or not report.is_file():
            bad.append(f"{label} native rc={rc} {(out + err).strip()[-80:]}")
            continue
        data = json.loads(report.read_text())
        passed = sum(bool(x["oracle_agrees"]) for x in data["results"])
        total = len(data["results"])
        if not data.get("pass_all") or passed != total:
            bad.append(f"{label} native {passed}/{total}")
            continue
        notes.append(f"{label} {passed}/{total}")
    # These are the library entry points changed by Wave 2.  Compile them on
    # both backends in addition to the executable tests/ corpus above.
    modules = [ROOT / "library/bounds.sov", ROOT / "library/array.sov",
               ROOT / "library/sbuf.sov", ROOT / "library/f64.sov",
               ROOT / "library/f64out.sov"]
    for label, cc, crunner, _ in lanes:
        prefix = [crunner] if crunner else []
        for module in modules:
            image = tmp / f"lib-{label}-{module.stem}.bin"
            probe = tmp / f"import-{label}-{module.stem}.sov"
            probe.write_text(f"use {module.stem}\nmain:\n    print 1\n")
            rc, _, err = run([*prefix, cc, probe, "-o", image], timeout=300)
            if rc != 0 or not image.is_file():
                bad.append(f"{label} {module.name} rc={rc} {err.strip()[:40]}")
    if bad:
        return FAIL, "; ".join(bad[:6])
    return PASS, ", ".join(notes) + "; tests corpus + 5 Wave 2 library modules compile on both ISAs"


def c_wave5_crypto(tmp: Path) -> tuple[str, str]:
    """Wave 5: byte-exact RFC/NIST/OpenSSL vectors on both ISAs.

    Each vector is its own image: a fast cipher that returns wrong bytes is a
    regression, not an optimization, and one bad vector must not mask the rest.
    """
    cc = ROOT / "compilers/linux/compiler"
    arm = ROOT / "compilers/linux/arm64/compiler.arm64"
    qemu = shutil.which("qemu-aarch64")
    if not cc.is_file():
        return FAIL, "compilers/linux/compiler missing"
    pt = "Ladies and Gentlemen of the class of " + chr(39) + "99: If I could offer you only one tip for the future, sunscreen would be it."
    prelude = (
        "hx s:\n"
        "    p: _sov_heap_alloc(256)\n"
        "    i: 0\n"
        "    as long as i < _sov_strlen(s)\n"
        "        c: peek_byte(s, i)\n"
        "        d: 0\n"
"        if c >= 48\n            if c <= 57\n                d: c - 48\n"
"        if c >= 97\n            d: c - 87\n"
"        if i % 2 is 0\n            poke_byte(p, i / 2, d * 16)\n"
"        if not\n            poke_byte(p, i / 2, peek_byte(p, i / 2) + d)\n"
        "        i: i + 1\n"
        "    return p\n"
        "ph b n:\n"
        "    i: 0\n"
        "    as long as i < n\n"
        "        print peek_byte(b, i)\n"
        "        i: i + 1\n")
    vecs = [
        ("aes128", "use aes\n", "69c4e0d86a7b0430d8cdb78070b4c55a",
         "main:\n"
         "    k: hx(\"000102030405060708090a0b0c0d0e0f\")\n"
         "    pt: hx(\"00112233445566778899aabbccddeeff\")\n"
         "    cx: _sov_heap_alloc(240)\n"
         "    o: _sov_heap_alloc(240)\n"
         "    nr: ae_expand_k(k, 16, cx)\n"
         "    ae_ecb_enc(cx, nr, pt, o, 1)\n"
         "    ph(o, 16)\n"),
        ("aes256", "use aes\n", "8ea2b7ca516745bfeafc49904b496089",
         "main:\n"
         "    k: hx(\"000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f\")\n"
         "    pt: hx(\"00112233445566778899aabbccddeeff\")\n"
         "    cx: _sov_heap_alloc(240)\n"
         "    o: _sov_heap_alloc(240)\n"
         "    nr: ae_expand_k(k, 32, cx)\n"
         "    ae_ecb_enc(cx, nr, pt, o, 1)\n"
         "    ph(o, 16)\n"),
        ("sha256", "use sha256\n", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
         "main:\n"
         "    h: _sov_heap_alloc(32)\n"
         "    sha256_bytes(\"abc\", 3, h)\n"
         "    ph(h, 32)\n"),
        ("gcm", "use gcm\n", "4a5d95eb9e9ff1b1ee8b684f99565692" + "a66c4727f9c541175b33b673b0d32c7b",
         "main:\n"
         "    k: hx(\"000102030405060708090a0b0c0d0e0f\")\n"
         "    giv: hx(\"000102030405060708090a0b\")\n"
         "    ga: hx(\"feedfacedeadbeeffeedfacedeadbeefabaddad2\")\n"
         "    gp: hx(\"d9313225f88406e5a55909c5aff5269a\")\n"
         "    gc: _sov_heap_alloc(16)\n"
         "    gt: gm_enc(k, giv, ga, 20, gp, 16, gc)\n"
         "    ph(gc, 16)\n    ph(gt, 16)\n"),
        ("chachapoly", "use chachapoly\n",
         ("d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d6"
          "3dbea45e8ca9671282fafb69da92728b1a71de0a9e060b2905d6a5b67ecd3b36"
          "92ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc"
          "3ff4def08e4b7a9de576d26586cec64b6116"
          "1ae10b594f09e26a7e902ecbd0600691"),
         "main:\n"
         "    ck: hx(\"808182838485868788898a8b8c8d8e8f909192939495969798999a9b9c9d9e9f\")\n"
         "    cn: hx(\"070000004041424344454647\")\n"
         "    ca: hx(\"50515253c0c1c2c3c4c5c6c7\")\n"
         "    cp: as text \"" + pt + "\"\n"
         "    cct: _sov_heap_alloc(160)\n"
         "    ctag: cp_seal(ck, cn, ca, 12, cp, 114, cct)\n"
         "    ph(cct, 114)\n    ph(ctag, 16)\n"),
        ("x25519", "use x25519\n", "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552",
         "main:\n"
         "    xa: hx(\"a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4\")\n"
         "    xb: hx(\"e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c\")\n"
         "    xo: _sov_heap_alloc(32)\n"
         "    x19(xo, xa, xb)\n"
         "    ph(xo, 32)\n"),
    ]
    lanes = [("x86-64", cc, [])]
    if arm.is_file() and qemu:
        lanes.append(("arm64", arm, [qemu]))
    notes, bad = [], []
    for label, compiler, runner in lanes:
        passed = 0
        for name, uses, want, body in vecs:
            src = tmp / f"wave5-{label}-{name}.sov"
            write_fixture(src, uses + prelude + body)
            img = tmp / f"wave5-{label}-{name}.bin"
            img.unlink(missing_ok=True)
            rc, _, err = run([*runner, compiler, src, "-o", img], timeout=600)
            if rc != 0 or not img.is_file():
                bad.append(f"{label} {name} compile rc={rc} {err.strip()[:50]}")
                continue
            img.chmod(img.stat().st_mode | 0o100)
            rc, out, err = run([*runner, img], timeout=300)
            if rc != 0:
                bad.append(f"{label} {name} run rc={rc}")
                continue
            try:
                got = bytes(int(x) for x in out.split())
            except ValueError:
                bad.append(f"{label} {name} non-integer output")
                continue
            if got != bytes.fromhex(want):
                bad.append(f"{label} {name} {got.hex()[:32]} != {want[:32]}")
                continue
            passed += 1
        if label == "x86-64":
            # ARM64 still uses the x86-64 syscall table in library/sys_linux.sov,
            # so getrandom is not available there yet; do not hang qemu on it.
            rsrc = tmp / f"wave5-{label}-rand.sov"
            write_fixture(rsrc, "use rand" + chr(10) + "main:" + chr(10) + "    print rand_below(1099511627776)" + chr(10))
            rimg = tmp / f"wave5-{label}-rand.bin"
            rc, _, err = run([*runner, compiler, rsrc, "-o", rimg], timeout=600)
            if rc != 0:
                bad.append(f"{label} rand compile rc={rc}")
            else:
                rimg.chmod(rimg.stat().st_mode | 0o100)
                rc, out, _ = run([*runner, rimg], timeout=300)
                try:
                    r = int(out.strip())
                except ValueError:
                    bad.append(f"{label} rand non-integer")
                    r = -1
                if rc != 0 or r < 0 or r >= (1 << 40):
                    bad.append(f"{label} rand_below(2^40) out of range: {r}")
                else:
                    passed += 1
            notes.append(f"{label} {passed}/7")
        else:
            notes.append(f"{label} {passed}/6 vectors (rand x86-only)")
    # Standalone Ed25519 signing, pinned to RFC 8032 test 1.  Both ISAs run
    # the same byte-exact vector; library scratch uses the persistent heap so
    # scoped-arena reuse cannot alias the allocator metadata.
    ed_pub = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    ed_sig = ("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
              "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
    ed_src = tmp / "wave5-x86-ed-sign.sov"
    ed_text = "use ed25519" + chr(10) + prelude + "main:" + chr(10)
    ed_text = ed_text + "    seed: hx(" + chr(34) + "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60" + chr(34) + ")" + chr(10)
    ed_text = ed_text + "    pub: ed_pub(seed)" + chr(10)
    ed_text = ed_text + "    sig: ed_sign(seed, pub, " + chr(34) + chr(34) + ", 0)" + chr(10)
    ed_text = ed_text + "    ph(pub, 32)" + chr(10)
    ed_text = ed_text + "    ph(sig, 64)" + chr(10)
    ed_text = ed_text + "    print ed_verify(pub, " + chr(34) + chr(34) + ", 0, sig)" + chr(10)
    write_fixture(ed_src, ed_text)
    ed_img = tmp / "wave5-x86-ed-sign.bin"
    rc, _, err = run([cc, ed_src, "-o", ed_img], timeout=600)
    ed_ok = False
    if rc == 0 and ed_img.is_file():
        ed_img.chmod(ed_img.stat().st_mode | 0o100)
        rc, out, _ = run([ed_img], timeout=300)
        try:
            got = bytes(int(x) for x in out.split())
        except ValueError:
            got = b""
        ed_ok = rc == 0 and got == bytes.fromhex(ed_pub + ed_sig) + b""
    if not ed_ok:
        bad.append("x86-64 ed_sign RFC 8032 roundtrip failed")
    else:
        notes.append("x86-64 ed_sign RFC 8032 1/1")
    if arm.is_file() and qemu:
        aed_src = tmp / "wave5-arm-ed-sign.sov"
        write_fixture(aed_src, ed_text)
        aed_img = tmp / "wave5-arm-ed-sign.bin"
        rc, _, err = run([qemu, arm, aed_src, "-o", aed_img], timeout=900)
        aed_ok = False
        if rc == 0 and aed_img.is_file():
            aed_img.chmod(aed_img.stat().st_mode | 0o100)
            rc, out, _ = run([qemu, "-L", "/usr/aarch64-linux-gnu", aed_img], timeout=300)
            try:
                got = bytes(int(x) for x in out.split())
            except ValueError:
                got = b""
            aed_ok = rc == 0 and got == bytes.fromhex(ed_pub + ed_sig) + b"\x01"
        if not aed_ok:
            bad.append("arm64 ed_sign RFC 8032 roundtrip failed " + err.strip()[:40])
        else:
            notes.append("arm64 ed_sign RFC 8032 1/1")
    return (FAIL, "; ".join(bad[:6])) if bad else (PASS, "; ".join(notes))


CERT_HEX = {'badint': '308202cc308201b4a0030201020202012d300d06092a864886f70d01010b050030153113301106035504030c0a576176653520526f6f74301e170d3234303130313030303030305a170d3335303130313030303030305a301b3119301706035504030c1042616420496e7465726d65646961746530820122300d06092a864886f70d01010105000382010f003082010a0282010100bbf94ae77480088b323645cc35e8f1fda3243bece72eac28c2780402bb67647cf783fea067e9fca8d36cf5222bf0c1c0ff5334fb0207c589dfba03efcdcb99c76bcdc972cc4f122e63f62996a0565f7743f9f04fbfc33ff5e5351fafc491551a81a12a3a0f19a238686383ccc60ff365a1e324daa81d36dd00b407776fcff4cb936a607110f008dc1bf601ebb26251a655f084d9a673f931c303aacfd75662c9b0772a3e18003d17faaa12178f83799ea0a3a82d40340876cd09bc93cbdfd1076f6c709ddf3cfe0f379d58309bb972b2df3f28aa7a342c7f9f6cbae0ae59cd4129a12cdde413ebc44c9305347300689a377d1333e274ad2943beeb4e84ba784f0203010001a320301e300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a0300d06092a864886f70d01010b05000382010100479aeeb8c61701404ff10cf0313f9cd6578ab1c06179621a80cf76664b4c4c4df651ae1dac45e74a94d402b4a39164eecd5e4cdae2fbf17f531b8c001e9d2b100df17cda468b12acdf6c30fbc72349b57133ad0f74d8862cb0dc7d7e05fda972bc37eae4b885a1a4a65a928ddfd3fb7a285804439d37d38aedbbeb84cc4acff851803398c7e5c4f9ddde4415afe4bc7cf2a2d282140ca6077d91cfc677f89d52234c1613f1f2f6d04e444a22755baa2375b6902269d603efbbea309dbb092ada4f62c5f70c20bfdf5f15e7d677d96629be41aea1880b9259908f5d06b15da405434b597113880ae2cc3a7b5eddbf3182b756c98f876ec0eeb6ee2d53136dd2b8',
 'badleaf': '308202ef308201d7a0030201020202012e300d06092a864886f70d01010b0500301b3119301706035504030c1042616420496e7465726d656469617465301e170d3234303130313030303030305a170d3335303130313030303030305a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100dce9e88799d9ebce91244bf2ea316ab6ce2863d48b80e4cd8c388c9d9ac1d40971b40771963e6fae86dd7e2160a4bd5bc2d4bd8f995b44915588e6680b64bc67d99f968caf2828c49f38b50833a95be747b1c54e95ba3263c7c42229e0b61501d476bb6985ab804e6130c0a02f3d2974310af3e03e582756b291b28cf98b2fa1dc2540ac721084fcf93ec0f9cfc4998069735cbab029b1934908380859c3121b89f3513c58f3241a9b4b051fef170df9f9ef60e8680660fb114e614ff3063fa08725f270e5c27232d29bd1c8748089fac15ade5d73667f1f11c79b025587a99e46735ab88321284dbaeb64529fd3f4a88e68a0f1318b3085f254fb84243ce93b0203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a0301b0603551d11041430128210746573742e6578616d706c652e636f6d300d06092a864886f70d01010b050003820101003aa2e057a295a627bb7375c2329ba78afefea2aef47687a1ca06de786db3da452bb4cd8d76a967d4c4f7362eb54cade27bef475818ba8295859b48664c73fe34c0ea310f9b53afebd337f2e3644d044d03ddc0491deb2fa47469d15f8991e49f1ff0b81aedfeb4bfb1c4f707a24e210286630dbad8fdb51a98dac9def4bdd07c017e002963565a79cd569cd49ac8a69ed789d2c7b2dd330d619bfd98064b56cc867c580dc7190cab4cb08ecb4e3f6aab8714c11eb502c699d8439be0defdb3f26e1090219f1cc43057e85f3219e6a55de3885a8207842f701d3c77d3dd24871cf6bd5b7831ba75ba3a735796f68a974af99c4140f6b262c7e22ebe56d6297a65',
 'exp': '3082030a308201f2a003020102020168300d06092a864886f70d01010b0500301d311b301906035504030c12576176653520496e7465726d656469617465301e170d3139303130313030303030305a170d3230303130313030303030305a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100c7deecc2dba2b39f6bd91d5125fd79d4314b5c0581a721d92e2f56bff6bf4e3c864695127fec95de4c3b10d6d3afe8b6cc41839e7c78a943b7963648ed7d933d51c7d91ea82438591693fb78f72066c8badba24cb6a69158fab34ad5e5f8aec12bc7958401f7fd4baa22683d3d544cc3aa89c7e492c8903b008d87e47365d3901854399fd676b0d52fe62201e6ff32460fd9228bdd4bd2e005c388a3a07486680efce559c7d29472664acd9298dfe6d565ae9c5a038f405593c3a3a4dc8c8b829435464935f8edd944ace77f7a2b036be32bc76dc02734e105f45eb46522ab88cdc70538d7a400e742d70eb79f81e45eeb98c01fe37f4d9cecbc5c649a46f8e30203010001a3573055300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a030350603551d11042e302c8210746573742e6578616d706c652e636f6d82122a2e77696c642e6578616d706c652e636f6d87047f000001300d06092a864886f70d01010b050003820101001c21bff21c7a147eec59c648105fc11da8a0f66d035e1bbdd802af23a17aff92cd39475c867c13963f8717640b613765c9937f61917e93381518354716f24eca8d48391a4bc727088f690693da8953befe00a80791c442f3006a944030137c62342de65ff5b31181ad1c5b1ee8d77af17edef41dd0f2adf02573aca5722b7838839edfb68aaeeaaf5bc707633b3a7e448ee859c8a5278feac9225f01084f5bc0deb6c48c11f59ea8c693cbe650637f7de2115de08e34f5d0ee4723f7ba360063c3274cc523d898548ad3915217883962995fb69f785ff39773acf354740d898156ee47b834ecbfd4a6a17db5e3969d4e3bff6a8948e4113eb3f48deb5b4c1ed1',
 'inter': '308202d3308201bba003020102020166300d06092a864886f70d01010b050030153113301106035504030c0a576176653520526f6f74301e170d3234303130313030303030305a170d3335303130313030303030305a301d311b301906035504030c12576176653520496e7465726d65646961746530820122300d06092a864886f70d01010105000382010f003082010a0282010100b648f3e6532fe9bfba8b4fb825d9106376b21b8593372e3146adf64ce880c686a57ffed01a35bb0f2bc65fbfd8df883eb454a29274e1ee9a14f5e1ed0e2d910f14993fc1e8e12c1276a3782ee4f75b976b93eeb68b81120c684e7657deb4b002ba15df6cc2b324cec08023d4f3dc0b29088dee03a596b9d00438385fb2128012caac234206deead10cc46b384df23d28ae8dbda5a15ca981436b1a75d00cfbb9fad9c2810780dd7fd806710b08932decca954f3c91352592a072226aa9cd7da8e514dac9d961c62bce78576104440316f87ab2d2c9e89383c19e0fa7c03d9fb02792e8d77a6bf67f59c140b17eb755dcc429a824de07902977b3a8ee7ab542fb0203010001a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186300d06092a864886f70d01010b0500038201010065a92c1c0aed8335fce886aaaa6c0b065ed0e9d8445b9e6611bee793c0a351e5dc183e1c160e15e851ea86e343b34dd72e561cb8bf5da395874a89e787cfce955c52c16039b20d5aea610746dbef740d77a648a4a4507eb30320d50d2c3f025a81836cb9c85c1b26dac2ae93066752281f9bc76c5d12747a980092ec1e5f17221b2de8434dee96c48ee7168be6dc3793b8705d60a36d52d70fa2068743b84339827d483224f7e00ae06ec10040fe2ddd287611a00ef8dbef0acbd4f10275ed5355aec80c8737242966b90cd0daa6b2d1e7432dec5db83038c050506609e5769e12909a9f3e23762c719af1de068c60cad658246699aa99c215e325df8d00b260',
 'leaf': '3082030a308201f2a003020102020167300d06092a864886f70d01010b0500301d311b301906035504030c12576176653520496e7465726d656469617465301e170d3234303130313030303030305a170d3335303130313030303030305a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100c7deecc2dba2b39f6bd91d5125fd79d4314b5c0581a721d92e2f56bff6bf4e3c864695127fec95de4c3b10d6d3afe8b6cc41839e7c78a943b7963648ed7d933d51c7d91ea82438591693fb78f72066c8badba24cb6a69158fab34ad5e5f8aec12bc7958401f7fd4baa22683d3d544cc3aa89c7e492c8903b008d87e47365d3901854399fd676b0d52fe62201e6ff32460fd9228bdd4bd2e005c388a3a07486680efce559c7d29472664acd9298dfe6d565ae9c5a038f405593c3a3a4dc8c8b829435464935f8edd944ace77f7a2b036be32bc76dc02734e105f45eb46522ab88cdc70538d7a400e742d70eb79f81e45eeb98c01fe37f4d9cecbc5c649a46f8e30203010001a3573055300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a030350603551d11042e302c8210746573742e6578616d706c652e636f6d82122a2e77696c642e6578616d706c652e636f6d87047f000001300d06092a864886f70d01010b0500038201010081080467336801493937609aa1123a6087ec0b846f34ab0a3eaba8da8d21bbd5accc9354215a11f3f0d32786b05098abe4a1b7a059f2e15f6fcc202f7379a43b42de3a297618514630f4e1e750970588ff60ce7a586b2b861d7ae17f20fd6fbd95b1aa67880f712ad907d0ed9dabb4dba401944f3d78a02385277398b3c0b907e1d41303798b1400f7d904025bf8cf57e2f3d453d520f5364f19635a23a1d8809667599dfbd4b00edc5ab1ed210531237b9f58a9a26594c24ac9c6210c24bbf7651c2cd0aecede65c54e334d82892b968855b18bb25c39853d69301e19bae4d3cacec792931912d0c075e1caa0eb43a8eecfeb3b9b7feb92e0780e7495d25a21',
 'root': '308202cb308201b3a003020102020165300d06092a864886f70d01010b050030153113301106035504030c0a576176653520526f6f74301e170d3234303130313030303030305a170d3335303130313030303030305a30153113301106035504030c0a576176653520526f6f7430820122300d06092a864886f70d01010105000382010f003082010a0282010100edcc6887dc3739bbd3a6235a22cfcb24655add1c7128df270ba9d84200640f2c029e2190b032d380974b44e31230c4b650d215e4df46b5671accd0b213a3d0c019d927b75448ade25cd663ebec3edc5fbf15e111d0e1ff71555c819f2a5092166df2bdfaddfc374b5f281f9fc020a5401513f1291f1a5d2684516cdda2bf71302c2532e70590076d0ef9c659eba36729fcfcdedd0c9c45daf3c2414af60e09836726dd9adb0665217df19865b127ee8b223b7491cc07b940c88322fc67b5aa455af5008fde8ff2d0a439574b46f07b28866ee81994f795ed09ae2c9722d358b1ff22473a284a36b3496c414d36d48c293e71b368a26f6dd5ed52289a9e21170d0203010001a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186300d06092a864886f70d01010b050003820101007192193f0b2be1fc70ea5bc31cb1e6343f1c269798715f0cf0f9481224d0f4c54cd7ddf62aa36df693561d5d17dca6dacf022242c6f10e7fe28320b286b17b65d274be0a4dc8c79965d50ecd08bf437b7929e82986820aed3a9b6ed10da20db0c1737d8c15c410285f7539fa8b7cd4593594f0c3a09b48279315a1c2fdf459400a00ec408adb7a87d9209a0e0365bec0dabf4cc210e7deec3cdb4ca3dc400636100f02584c560260521ab2ce5f205acdd4d18ded078d25e072c9c010d37230fa823119dc84e472e6570875a8aa99f8b84b29bcab9e10ef3b2f3ffaf680edf70062ffc2eab9e4c3afaad49bb1d4becf685acd6ef20e2aafdf5f8a66fe7f0260e3',
 'uinter': '308202d4308201bca003020102020200ca300d06092a864886f70d01010b050030153113301106035504030c0a4f7468657220526f6f74301e170d3234303130313030303030305a170d3335303130313030303030305a301d311b301906035504030c124f7468657220496e7465726d65646961746530820122300d06092a864886f70d01010105000382010f003082010a0282010100aa6935a79796ed48ac5caeb3df090d0466a385ddb8d0d361632e5675d5f39f5e630f56f87cbd80316250561b440b2392bba7f06af0c020973f096939194a01c949459978d8f5e27c44ad2a574ab556fdb3c3e3a89c89af68fba2c350de4833be44e72454e1849974ee5391db796bcbb12304193c524e478d58ab5ebd12bbc430a4328fb98841ae56f284c56759167becd23ebd5557d0e5a937804cf6218122b8332e90cb7734f76fb90bf26130f540cc2b27ab1304b67aadd4eb26180946606b301dc282f809c6e375d09d8925c4684adc7d98443c465d87aafbed72eca4993b3430844d19776cb0fdef7e96441ecace1867cd1970e4572f27023257a277008b0203010001a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186300d06092a864886f70d01010b05000382010100429609fb09e0cc7a99f5fb7df16545e4600d0835852e083be827beeda8b3202e80411880615cf473d92f64a350030d9f643deccd52c3cc91899fb9fba6921729677f9b49c32e2f5577a04acfb68a2f87cb8b2e5a0bc157891f9a9f3774b26384296c33c4c016f14a05763ef3b6b75fdaa6a7be77539c072c1575aff5949d98625d4245a872a6c5404c4a8903e083c15ae7efff4b2e5df051ae3db98e3e69bd2f70fd92edcc108665bac35315fa131e083efbf1eba9de1667f9a0b7ea39c7c4f846a00050ce252f8cf4ef8d469e5981d3bd3f46a009c53523437b5221d9a946b2e2badd8f42d8a97e7658b2700b10b2b434f978b087119aee976dc0834a938ad9',
 'uleaf': '308202f1308201d9a003020102020200cb300d06092a864886f70d01010b0500301d311b301906035504030c124f7468657220496e7465726d656469617465301e170d3234303130313030303030305a170d3335303130313030303030305a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100a1356ed1167813c98511c5582de8b194ae49711388a212f72f5c48dba1798123b0eab6d93093268c8ab484658b36e382a5a23c4606f7fb640437dd3d46fe64e1dba59e359190c03a4d02d5725ae5ca5fb023b46011a3e9c773e1e1ecf5d856614339882513341b3ec687d7743bde53a2a25c9add64a9a295e333cfe8b665047e04f8b4b9684df0b4dd3c62c017dc6e876c8565dc3c6c90c670025785dabc999f1f6daf5aa7b5055985c1b6907e0f45e471ca49a207a778e1f063ba30d65931a1fbaff2044d523e9498109d6113d20610065f14cd3579337d3fb3a9204c1eac17b572f2a4a7fbf29b62c6c51107e0611ff2e93c46197040dce37771b8d259f97d0203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a0301b0603551d11041430128210746573742e6578616d706c652e636f6d300d06092a864886f70d01010b050003820101004e03c2a7bf5c67aa4d9efb9be4d4ceeb9045952e3c3cd7311d4a7a403ad00e67d96a210b94a5b992f23e7f0ab43b6b53111c2f28055d245e25226c07c103957dc0583a61b2eef138055c05c549a5d19ce81b815903ed4669b6ef0a9e549d3aa19524d2a2874eed314a3f80a0366318674f07bdf2a5a116a001e5680665ded3fb6e81f82200d61cdaefc3fd6eda09c11fb5dd29d7e839492522e6070bf9cd514ceebfa2a5ce4f831f145d2a5451dcc69af33e79730244ac0a32c99964091b9b0ab0c349dad1b347dd19e6ad84d347e91389b8c1a05b62dc1178226a5d1becfe287f0c9ab83025699c8a04fbfa61aaf758b6e9499dc8ee23896483689383a12333',
 'uroot': '308202cc308201b4a003020102020200c9300d06092a864886f70d01010b050030153113301106035504030c0a4f7468657220526f6f74301e170d3234303130313030303030305a170d3335303130313030303030305a30153113301106035504030c0a4f7468657220526f6f7430820122300d06092a864886f70d01010105000382010f003082010a0282010100c0186932d7e7f5ca50a58fdb7051fe26a35fced57ee8017bf565960e904beec77c36b6c30b53502dea91e52f4568905e96d20d5dc61e6155a1b93944be52f36123da00518797ffdd42d835ae0a1c47d9d39988b19c1166ed0e05e478001bc2b40ae5175b0adc2fc4be701f6ab84cfa2ce85b9d47e493bb93a8ca892c7bdd69fab75ea3768c982762b80b136731d2dfbc386414b9e53add35398a45d6c50d456482553fa6a3afcc47896bac3706fbdaf15577b5cc7352350a678cebfb981fb1d07d619d0e2b098bfb0ae7b9b1e0985f657f9bad9f760ed122a620634ee9a6251c3107644291f5f3ad5bfe90faf29e194edd51d8ee155e63fa62ea3d3ccffc0cbf0203010001a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186300d06092a864886f70d01010b050003820101005e2825dce113bd0fd0789763b6aa96c57f55c1dc0c5c658b14089eb43b48aacdd914a339ba0e2db342ca30cc0683d21f7cbbbd9ce7a176d01a29adb4ab4ed9d9ba140e2dd36eb36c26dd14b62b70f659fe9a89672b41c98bf9092e5795fdec850dcf9c4f0648e61937936591d336015f59f621afcdd3ec5bc6ec9d35374fac16d7fa7967083842a5f1a7ef13ac5ef524cd8b299c78f6b73f29d055d8758e28d29b93502e52371c85feacdaf244bba4c30f4992e7e72d3f64621e524aacd0ac4731e83d16100fd9a43a0b8bb092a532dedfd1d560b4ae92c229cf99c37d9a027c7f7d2ca18d391752963675e7e92dec66cca7d3e59c301106a170db6e1435e4c3'}

CERT_HEX.update({'r4096_root': '308204c3308202aba003020102020101300d06092a864886f70d01010b05003011310f300d06035504030c06527234303936301e170d3236313131373139303830395a170d3335303230343139303830395a3011310f300d06035504030c0652723430393630820222300d06092a864886f70d01010105000382020f003082020a0282020100b9b4ce9c3f47e4f8be49cbd382cca8bea2140fede82036f3092b634450416a61fea488e2dabf493c77dd1120c740d9cc28f6d539a140fa4c8c8045467c917f6ad991932e5465869cb29c0de8fa9df2ca06158eca087ff089e19f143ee70648ba9a0bfae695c736e0c680903bc529a75cc5cea2801e3da08de393626a1f24e359aae23b16475d0158279452fd24d061f6a4857d883532ca214a79dbd32d0aaf8ad0382a98e1e1f707915874180a51c09a91f3373798fb4f92c6958961fe37664bac0b2750c505e32be4e3133bd6f4c81ed491ef7287469f56f1e65c4e51487d8f57c468d2897f5941e1d6a08d616a1b0821835e955df3116d558a3afed9cbdf6869812c3fcf2d0f58b5a7f0025652948a73093c163a4b262ed509fc07669990b4ef1fba8baf8bd90d4a39f17f86963720096567214c38fbe77ab3a63e71149020dc5fb24d081746855e128421b4eea8ff5fbe8c752c61b35642124ed189e20e34c5d838fcc7be842534ed6422020abb053974045c163506b97bf6c5f8e3db733ef874acc501beba9bae0f9575f5d0a6607b2a96439e5ad8c1f40063b935ee287f38cb9973dc988aa57629108b2137dad67db4b431b5d757d543c005b8e2369e2379619bb1ec654eb42ccd5ba6846e6411c7bed88e0216e095138c156d085fd55e5f04a07fe229d477f241000ef2798ff766643c45cb0add2bb3b44467e44888f30203010001a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186300d06092a864886f70d01010b0500038202010030676b64dad4689865843a9774b30d06b7f229ee87f6f16d5b5e92d12845eaf07cb801e198f4777cb4ce1c9cca685d648b854a1692482992a81798a3b463d29909e3c9ae3713aa8860be210424b70305121bd0119c3e9ed9ef35e6358ee918cf219fae9fc6d2d2cba49d1883240e081c3439727b34b4933dc2f59484505f6f253375ea16da796c08c7b2686adedb10f6b6b9f7e4725c0e2ea680174fb788003f82df55d16494837d09d919d70e786dd4dc3b814b52249b092df6aab25ba516e782e09f85b0b157e367285e4c21c0e801f9f7fa7ba153e5845f8e783d9394984ba5773f6e0ee8d22457ef4ebdd9cdb64a64681d137d0f23c8484f2bb7fc78e31be0174b7b84df8599a85f7d08d0c1e2bb819546feab8f6fb7e7c9efd2fd67c1ebf0493254a9effa0c0ee53d46e1c05e445d6b5b555b03e6b84ae69801c180a8ff9eeaae7a40901b4cc36074e8b3fb3c2de444992915ce4c48cf4c6f1d68b1c12717f2f7159fce97b1aecf8e34947c9fd01ed760e092d3e76dd391b987a7fdcf8eed42520b98c6c57f38db2853f500dbf84051b2a2610b1c16fda75ff1eb1721c8ee5fac15e7a4fce79df9a84cc52e938ffe8c1aa067a9350f0f798fec2bae383f990a03570263e3b8c5d22e96b881e548e91c8d99199db06fed173d9ab8cae4279533363c4ca2ce349273c1971a188ad001518dac708d59f03a511e510d9a816d', 'r4096_inter': '308203be308201a6a003020102020102300d06092a864886f70d01010b05003011310f300d06035504030c06527234303936301e170d3236313131373139303830395a170d3335303230343139303830395a300c310a300806035504030c014930820122300d06092a864886f70d01010105000382010f003082010a0282010100f0789ee094729adac831df110a077086cf92f64b1a73e2cd0a095235f0ade687b26e66c5ad6a007330bf5873e237b6fd62d43a6861ca958aabfa3d2b7f887685d186979cb3dd82857df7bdc5a9e3bf34d4b98dc55b08a0817186065a36de12f8f6a9410f4675b92be56bdffe6719e9fdfb779f54ad287e11b713fe5b427ee5edbd45757d6858bd95b0f46650b4a624762f6e78eefef505be9218ca394933867c17335184c86ce0a17908c26bb38ad4f616de4346ef66a733bd9f3770a6865cfb688af6048d19a0114a7eba5a7d87a5ebc21e9816239a98e6ae6f7d71caebc1e32b776b199e6f6a34441a99e9bc42db9ab9bcf157a77ee81718c3202b300a71910203010001a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186300d06092a864886f70d01010b050003820201008339877c407844ea1ba479a22c336b8de7e0aeaec9d6cfd675dd7d21456c789b10a977df48c608974cae8858e5104368cb20daad57b2b0352d4d0b0c41f906cd9ad0bbc1b8586f4b6872c5dc347ac3680b1976c3427a3d7185eedc8f6ea03aa662791f47245e9f9fbf50c2fd06cf574b9dfd99faa6a6140394302a73336810a05322c41ab62ac7510614d63495d79b29175b566ec98db963e45f5e599d2ce2f9a6db2a0e8d68c65c78187497dc3a0b49ff6af2a53351b0c6df66ba19fd896e0f6de5a9e3fee251087dad7cf8d45dd8a7fffc92a5dfae16fd553e5b4b91a5e4ba7f860fe928ac336409839b897e086be0a6f4bcbd41a26d67afc312c66940f620c3e70d1f02d5af348d38838684d773fe0a8efadb9741e2eba347276a6a09f0c344cd1d15745ee9be365205d6384f3e33371a05b1ffa24d3da0707baadf8bfcc6bf28ea1da4b01a41e16453a5b24d4ab8d5c96b71530fbd17f874b0ce83b2801b1d1fb58b13efc017890ceead5ed32786cbfaeb4aaedfb8bbe676bcbeff72e68d655b34de8ab4accefbd9026a9a2e9479d822728410947bd015f7e6cde4bc46fae1eb7a3c44cd9e5125ce8f7cf9495c831abf35d0cd7aa82456b0aedbe8f01ec2b5726fcf859f0a22ecf711ce3778dde40cca0258b3b967fea3ac504bf84c15e1fb15619b7f4cfed03470034ddeee94cd697a2b4bf4213d229c8cb4733a65298f', 'r4096_leaf': '308202df308201c7a003020102020103300d06092a864886f70d01010b0500300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a02820101009274b34826b510ec63805a6954a15390010fb8d1ac76d9f10418f0b7ce66cc975ba64fea936a0fe9b4d221fd929311806c2387558e480062d088b84985d16eb027677aef6759b9801c324268bd1ccba2c4f846bddc30029fb88c9e0ced34bea458ce4747426cbd5078523a52eeb480b5cde4b88dbfb626f3bcfa16cd8c7df479a161f53df3121e050b66192cd269cd3c39da4c6cf67d6009c5595f4ed56afb5e2bf37eba0447a5b74d7e202119d0a366cba680551a20e128e6840dee6afeb6f4263e750251449ab5532d09c5ba5d6dabf8e977f97d2498684db246f1e04b91fb18aa2f4a2ef71c2e25cbdee75f0c3fc1fa920aafb6359b19f99bf5ad97b648330203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a0301b0603551d11041430128210746573742e6578616d706c652e636f6d300d06092a864886f70d01010b05000382010100bd904b4823abb3a7319e825bd42edbcfa94843af33ccfe8c4d17e9b289e278ceb1b594c8cedc1cc367f11ea22677e2b2dda35ee8e5765f91083801ce18f44d42a2546d322aeaabf6882834c821cc87e7aa3fee26744a8df05697b0d1767bb5a874884bb888363928f25c2f85ea285379fc818041565d2aa6151fcd5e1730bce391db8d2dc4202400a402f0f70930aef7632c874e0992c508bca2ee504d472eeb9177fdc11fbc96a16ffece1ff7da0170b026144a4b022003b845b38e3421929801c8a2286f5afd33fa747ef114fcf5eef92cd5597516392666e4fce7608bf7b09531befe2930f9dea89e5e2481be349dc08e81d2023929f5409dc180031cb2f3', 'r4096_bad': '308202df308201c7a003020102020103300d06092a864886f70d01010b0500300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a02820101009274b34826b510ec63805a6954a15390010fb8d1ac76d9f10418f0b7ce66cc975ba64fea936a0fe9b4d221fd929311806c2387558e480062d088b84985d16eb027677aef6759b9801c324268bd1ccba2c4f846bddc30029fb88c9e0ced34bea458ce4747426cbd5078523a52eeb480b5cde4b88dbfb626f3bcfa16cd8c7df479a161f53df3121e050b66192cd269cd3c39da4c6cf67d6009c5595f4ed56afb5e2bf37eba0447a5b74d7e202119d0a366cba680551a20e128e6840dee6afeb6f4263e750251449ab5532d09c5ba5d6dabf8e977f97d2498684db246f1e04b91fb18aa2f4a2ef71c2e25cbdee75f0c3fc1fa920aafb6359b19f99bf5ad97b648330203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff0404030205a0301b0603551d11041430128210746573742e6578616d706c652e636f6d300d06092a864886f70d01010b05000382010100bd904b4823abb3a7319e825bd42edbcfa94843af33ccfe8c4d17e9b289e278ceb1b594c8cedc1cc367f11ea22677e2b2dda35ee8e5765f91083801ce18f44d42a2546d322aeaabf6882834c821cc87e7aa3fee26744a8df05697b0d1767bb5a874884bb888363928f25c2f85ea285379fc818041565d2aa6151fcd5e1730bce391db8d2dc4202400a402f0f70930aef7632c874e0992c508bca2ee504d472eeb9177fdc11fbc96a16ffece1ff7da0170b026144a4b022003b845b38e3421929801c8a2286f5afd33fa747ef114fcf5eef92cd5597516392666e4fce7608bf7b09531befe2930f9dea89e5e2481be349dc08e81d2023929f5409dc180031cb2f2', 'pss256_root': '3082032d308201e1a003020102020101304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a20302012030123110300e06035504030c0752707373323536301e170d3236313131373139303830395a170d3335303230343139303830395a30123110300e06035504030c075270737332353630820122300d06092a864886f70d01010105000382010f003082010a02820101009cdf4a7571897d451ca52d4e68820877483a0c027b542ab744124d18076862657af35ad30a69649e1984c0ffaa3a4730c0555d88ebba184ba72cbf7f18f7f6d15c0b5f05277fe6653d688193d68b5cfa66ff631dbc83e208d40724b706e1530afc9d0d84a1655c20c4bfc2c9c15b3aeb1b5dc89b12aa9bcf787f2cc4ce97d62ede8e4c9c7a017e90c07cdf2256cae7d6826b08341b0119ba20e87845d60404da91531c436d5a0d48fe358432634ffb1ebb17ad6d28637be616d21c02db960326e5cd77bc406b9222bba8c7e15308686c762290afab1218b8074f76f6ee870f603f085c4052e98b81a9b5b0833991e1cc3015eaa162f8925e1d43a0ae3e821c1d0203010001a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a20302012003820101004e0e15cee3f2f3e019f1f985836eca334ac596409698e54dde86f5d365db21d530f72df5d676fa3c5a33238050640e755abd5afe88125ce13ee3758265175ed38480a3e8ab0b1bbff2caeb8d74907bf7a3be0f38906d0b2ed4784099fb3c2b1a0947fb4e0ef99043cf94d71e16e46ee17d06f18e493c80d25301581473de5ba7b1f03bfdf749589d0b68040c2172ab4192a098d741f7904ce0dac10843cc7c41d835458fdd8da758ecac7846f2ffd48f58fb31b0e2821a6ecc0e26235096f9c192b58ec794a8198c1422f076e1c5580743b8ca5a36bcbacc5d70a53e2005b0247b39a665eaa49e0b63b5d2da98a9f4fff33ef5d18abb87f4aa290ad91962d98b', 'pss256_inter': '30820327308201dba003020102020102304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a20302012030123110300e06035504030c0752707373323536301e170d3236313131373139303830395a170d3335303230343139303830395a300c310a300806035504030c014930820122300d06092a864886f70d01010105000382010f003082010a0282010100cc0ad287b1e10b7adc82b8ef54ca9fcf068ea2a59d87100191cccfb28561bed9abfda48028cb8a5a088fdf10b55e300af09c026797922555af3908fb835904a1604189024259dd015dd45e849b25da0ae9a1ec35a1f90d537460c3530a1f2fb9f29a971e36d42fc55775662806d1e7c0789a00a648d78361ea915112269e0f0d22792468a846a634d820e90e6dacfb7bf3b5133e2ebbec73e04f51927c0bce695d64222f225bca6276d8628bd13db6f852f884483ba097011ad5c7daa24c35d1aaf8f6a650bba681f949457af2cceb1e5acfab55e1877c37b6fcc21eb1e3b9407bc613e274a403317961d3fb561d9aade8d535c7110d101a6cdfe3c6f2bf16c30203010001a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a20302012003820101003508413fc87d58e8a285ff7852138ec4812f7878f653a82ad5e7c0921457f04e1e080fc3883631fb90a48390ab95418257d5746c35e73b478aef64b5dfcda8343a789c61c4ebca516a67d1ae35172816ee01ffe453be49aa086a398c30fe2d748419d7c2e63384fbfc6610aaff432388cdf44e6ab33236b5f38fa244dc512bcdfdaad0fd7d9001d83c1dad75821b86220b437ac0c161d6150e4b923e3293bfac3458bb0fc8c50331e7830716acfa529fb8e613c17bf8374e811651a43305ae2bb12e331fc36012324cb865b441ab72dcc56e4b32e847255bc8746f82639ee2a9363623ff38a643742a7b5cd59efb4f2263f6798db414c333c8b4c2c65475fd02', 'pss256_leaf': '30820347308201fba003020102020103304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a203020120300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100d0a228a97c82bb20d6f9a7453d6034f8d228f44be09d8ef92e9eb528ea9cead3a48009fc263e27716f4a82222e5389b4a206e188695c6babb5edf451292214c63eacd567e2cabd7271928299beee6771cf0496e70c5d14b28e45f25c98b190bf7ed46df976e73a56729fbbf74e2f8f192b01521843982bd7cbdce3fc9667acbc32330612989c0da06fad803a02a3fe606fc8657d87433371456297f5519b79f9a21696de298b63725131a784eaeab9d83f3add2f6d0d82d78bba85c7a20e88a4fa5cc6156988e7d609cb79a05ec35e2251a9d044bab5eb74c1eef8ebb75dfb3d9b98fd5f913a654900cd7dcf08dcaf42aa623e1f8350581bd000e7a893d57c910203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a203020120038201010026c9df2601c801b05864012b231409b65efca4a0ee1752631920e91846aa2aa423836e65f5d76a8f7867cdd06b253845e897eb2a36bae8651e9e25c987b60a8fac867e1e0ef3fd6be80afeab8f1734deb08e728dbefaf2502f57ff54d2a7d71fe139a409b38b0c9af140de8fad8a4da5c19fd0091876e4f0e793c0ab89ea6b46eff5c140d43733025b74f361deae0c6656a072ddb8feba8a87bebdbb9bace6277224ec5ac7270d71dae03ac45aae4a9b0d52bd8a2f83781425835a65c45dcf7e5c382d1be1f2c030108df8f1b1a3037892a6f75dfaa3cb12abdebb2443ac6763bab2ea58541b7b3e665d1b6b8a547b45f8503e2fa7a45906c40b35425692697a', 'pss256_bad': '30820347308201fba003020102020103304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a203020120300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a0282010100d0a228a97c82bb20d6f9a7453d6034f8d228f44be09d8ef92e9eb528ea9cead3a48009fc263e27716f4a82222e5389b4a206e188695c6babb5edf451292214c63eacd567e2cabd7271928299beee6771cf0496e70c5d14b28e45f25c98b190bf7ed46df976e73a56729fbbf74e2f8f192b01521843982bd7cbdce3fc9667acbc32330612989c0da06fad803a02a3fe606fc8657d87433371456297f5519b79f9a21696de298b63725131a784eaeab9d83f3add2f6d0d82d78bba85c7a20e88a4fa5cc6156988e7d609cb79a05ec35e2251a9d044bab5eb74c1eef8ebb75dfb3d9b98fd5f913a654900cd7dcf08dcaf42aa623e1f8350581bd000e7a893d57c910203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a203020120038201010026c9df2601c801b05864012b231409b65efca4a0ee1752631920e91846aa2aa423836e65f5d76a8f7867cdd06b253845e897eb2a36bae8651e9e25c987b60a8fac867e1e0ef3fd6be80afeab8f1734deb08e728dbefaf2502f57ff54d2a7d71fe139a409b38b0c9af140de8fad8a4da5c19fd0091876e4f0e793c0ab89ea6b46eff5c140d43733025b74f361deae0c6656a072ddb8feba8a87bebdbb9bace6277224ec5ac7270d71dae03ac45aae4a9b0d52bd8a2f83781425835a65c45dcf7e5c382d1be1f2c030108df8f1b1a3037892a6f75dfaa3cb12abdebb2443ac6763bab2ea58541b7b3e665d1b6b8a547b45f8503e2fa7a45906c40b35425692697b', 'pss384_root': '3082032d308201e1a003020102020101304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013030123110300e06035504030c0752707373333834301e170d3236313131373139303830395a170d3335303230343139303830395a30123110300e06035504030c075270737333383430820122300d06092a864886f70d01010105000382010f003082010a028201010087fc7107dbe5b0f2edb236966ad01f2e9e494e4f325feb0bb38327e6dcddb0f2a1dec656fd1d31f99a101599772010b46a97669e020db2556e70bcdcf30966197df4abc08c426290a35b8b3f6a36c43307f1daa9d49ffcda4f2ccae140349144d72e68402fcc1c7d2ee4bd8e2aa1013614c7a6ba04c0cf98743535395b05155156308adf299477b20f7c8d03c3d91ffec895bef719355ac09791f79d0153dfca2aa73678ee6c3d9028f181088804fe651efd0ddb0e4e69f620a6c12e5dd89356988cd8dd2d500499d5198c414c8981ca7591c60a3bc5e6df658d31d907be49e089c9955a280fac32ae66fe446182dec028fd12b2aaaf844773c17e8bfcf9dd270203010001a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013003820101006b94ad7428dc508248edd1f7e897b7a84fc41c40b99b16da0c83268495754250e2f2dcd28bc2c6b8ad5730d75e42b30525d5a9a93b70f97de07c6ef009840b792a18dbb8eaf0820a6d81431e06bc01e3f2c7611e8edca2d188295d93bae88e92cf1b8ba00e9927c6f868676bb0f43c7e3bc83b27385d73b255adb59d59c26edccfb80064497156d7783a1d02c4f7199820e0bc2c283f106a0a6cb8d451b4dc1048a60b34f03027e1355ebf4ea4998099e3bf86ef518c806e1b623e22b778e2b6ece2b569278b84bbbafa7b2c44547a809072837598545e2acd9269b4e7736db33a73c7a08f145b0b314b26e44749ffcbb20a076b3205a08688456f811b330abd', 'pss384_inter': '30820327308201dba003020102020102304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013030123110300e06035504030c0752707373333834301e170d3236313131373139303830395a170d3335303230343139303830395a300c310a300806035504030c014930820122300d06092a864886f70d01010105000382010f003082010a0282010100cdf2642827f06882f075e41d53f961fbaf17e7fcc0f68b1b75ff2ff5901837b0cc81903ff4e22dc5b7b712ac6c66962b68bc6d6db84fddf5441764375013b8b704e6e32b8517a0f2f7798e74f975082165715d31c6674fb28fcbad8b4a84b0a93f5204a40f9f7520e1864092d5c641d22b8cc58f80fdd13fc75b8af5680a54cc7e4e93d3911dbd0811135cd73bb375379e50acbc736895470ca80d3f131753d6d5169166a199ce75e272eee5ac98e18d253bc810bc21caf387c8334811c21104ebb440e387aa56524f591c3d699591ebdec992e0f2ea326d46776a29d77da27eaa7a015cc23d263870b8f77a618fe707bc3878366e9cdf50b3325b71809ec3970203010001a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013003820101001393fb3f52c4cce33459a4606dad1360e343e2736e9e822ebd6ea71b34876d4626e180e460f3e7a3135c2142d8569d197c19aac454c63a02b2ae4bb4741edcc561b302be83060b8aae20ecfbd89305fcc18b6c13a39627e02997a858e1653d124c3d5b4a811f8ed2d9716817dcf3e5f32527473a4b889f4fc9b4d0b7d16b55f4c7f147f793546f3f34ad337fbf4dbd969b8b08768cbd83740f29070839410388731187fa60d54274c0235785c38e41fda6fb8e3968fc5d30ce3a0553e8ad0a404dda951c737c59fd4c0bb0cfa5fb8c51cbe0501b8c5e376e24a8b585ef478ac4bca3252198db9a0e9496de32702b4479d5e156c588f098d02c093c392be9467e', 'pss384_leaf': '30820347308201fba003020102020103304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a203020130300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a02820101009eb14598369c947ff010d16f7d6afc1c5fdc56e28f54cc03d7a9f7fecc999ab870dc82b75ee0add5593d0e0f8008d756078db0cf882630b6322d792c1627a16d3f0d48c4ee8ed9006db1957693008c017ac95a51d737980c71fce9cb9112d7cbb4381d75072ab5e74866d384589038b07db8a4fe5fa34a22e4c6d6ed2237d8ce4a2a82583de9db44e6c883615b44036300e6720d66a65e323bf29a658be9d2eb70bfedfb6e501eced3be01cd1cfaa5e730b36b37ce35a8a76ab21578ed7de51b593000cc4e1e3945fbe13b76fbd61bd4536f395508f0388e6dac59304d983a183cbd1fc5d7a3707b102896dc28f2221e4573da50f6b86da42b6aa9603eae2d890203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013003820101009922b0dadfb11c6db982e9cf3a55135a26b64ac1b986b36cf6bbae04f7c51d71ceadfc1e7b721433adb3eeaecc6626c5040941eec7eb2863d2cd26ca56daebb17fafac980f61570d76c85e046cf3e33f623c7334a6526656389f6935b5a41dd6996f6e8cc0dcdba7e2ad74e63d2808d640bcb1e01161557d4416ead885e8c99e6d70dcc083b0e68f5c5ef20c187bb6f570bc6d48f235500959551811fb62ee2c522609d4922b8926641562e17f736af19cbf6cad64fc0b5277458afe1d75c92dd9e26797b48d1472d6e1adf5642ad7f619e6c78e8bebfab38a04916af6e548076ef03c62f7e9aa431effea4df9c3921be4665346ba30b217b40cc882858a53ea', 'pss384_bad': '30820347308201fba003020102020103304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a203020130300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d30820122300d06092a864886f70d01010105000382010f003082010a02820101009eb14598369c947ff010d16f7d6afc1c5fdc56e28f54cc03d7a9f7fecc999ab870dc82b75ee0add5593d0e0f8008d756078db0cf882630b6322d792c1627a16d3f0d48c4ee8ed9006db1957693008c017ac95a51d737980c71fce9cb9112d7cbb4381d75072ab5e74866d384589038b07db8a4fe5fa34a22e4c6d6ed2237d8ce4a2a82583de9db44e6c883615b44036300e6720d66a65e323bf29a658be9d2eb70bfedfb6e501eced3be01cd1cfaa5e730b36b37ce35a8a76ab21578ed7de51b593000cc4e1e3945fbe13b76fbd61bd4536f395508f0388e6dac59304d983a183cbd1fc5d7a3707b102896dc28f2221e4573da50f6b86da42b6aa9603eae2d890203010001a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a20302013003820101009922b0dadfb11c6db982e9cf3a55135a26b64ac1b986b36cf6bbae04f7c51d71ceadfc1e7b721433adb3eeaecc6626c5040941eec7eb2863d2cd26ca56daebb17fafac980f61570d76c85e046cf3e33f623c7334a6526656389f6935b5a41dd6996f6e8cc0dcdba7e2ad74e63d2808d640bcb1e01161557d4416ead885e8c99e6d70dcc083b0e68f5c5ef20c187bb6f570bc6d48f235500959551811fb62ee2c522609d4922b8926641562e17f736af19cbf6cad64fc0b5277458afe1d75c92dd9e26797b48d1472d6e1adf5642ad7f619e6c78e8bebfab38a04916af6e548076ef03c62f7e9aa431effea4df9c3921be4665346ba30b217b40cc882858a53eb', 'ec_root': '308201313081d7a003020102020101300a06082a8648ce3d040302300e310c300a06035504030c03526563301e170d3236313131373139303830395a170d3335303230343139303830395a300e310c300a06035504030c035265633059301306072a8648ce3d020106082a8648ce3d03010703420004539b9f1efa036d338f65d1eb6b379c9e710e8f729de0b6719df2da05cafe3cbf89afb72b1514a56d8ef4c6e2fe7a367012ae63de6b03e87eb3cacfa87d7556c6a326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186300a06082a8648ce3d0403020349003046022100a14b9f82ddb8a9457e9a2ab5bcf00876167d4c70a90fbc40eeda28a651c25dab022100a021af987765f244535311aa01ca0da59f826b86472c6b4676e59882e2c430f9', 'ec_inter': '3082012d3081d5a003020102020102300a06082a8648ce3d040302300e310c300a06035504030c03526563301e170d3236313131373139303830395a170d3335303230343139303830395a300c310a300806035504030c01493059301306072a8648ce3d020106082a8648ce3d03010703420004deda8bd6425241ee276fa4e87bad67790fae18611947b1d49baf68490a0e975f3fba82222f37853488fa5c4690792a6981eb45ca5f9a186d1a4778b61bc876a6a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186300a06082a8648ce3d04030203470030440220140be80a9a67df12fddadb7d3eccdaaa9708d518d9931d1c7e2413922632314e02204345f67a930ac9b5d6e60d795f9b84e97623556f4c3b61687ac65712353a57ca', 'ec_leaf': '308201523081f9a003020102020103300a06082a8648ce3d040302300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d3059301306072a8648ce3d020106082a8648ce3d0301070342000476c108035f31cdffe422b9765aa04df8a201da63624bfc794053cbdfdc812c0a04c11a6c9c24f62503d2c4b7941a6c30ac08186528a8ad517a44073546e3616da33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d300a06082a8648ce3d0403020348003045022100a57e0b451b469786c927e8632651555796da714be69d6e62ed4aac716543db10022068b37c18e27c1d86d90bb971abbc7f255bd8ca744c9703518565ee6c8bd3be71', 'ec_bad': '308201523081f9a003020102020103300a06082a8648ce3d040302300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d3059301306072a8648ce3d020106082a8648ce3d0301070342000476c108035f31cdffe422b9765aa04df8a201da63624bfc794053cbdfdc812c0a04c11a6c9c24f62503d2c4b7941a6c30ac08186528a8ad517a44073546e3616da33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d300a06082a8648ce3d0403020348003045022100a57e0b451b469786c927e8632651555796da714be69d6e62ed4aac716543db10022068b37c18e27c1d86d90bb971abbc7f255bd8ca744c9703518565ee6c8bd3be70', 'ed_root': '3081f03081a3a003020102020101300506032b6570300e310c300a06035504030c03526564301e170d3236313131373139303830395a170d3335303230343139303830395a300e310c300a06035504030c03526564302a300506032b65700321009a427bb8957af510fb2292ff13a2ef322d8ce41f95a35e7def4f2d97b01e4fcca326302430120603551d130101ff040830060101ff020101300e0603551d0f0101ff040403020186300506032b65700341002b80683b6b7a58afcff96ea60f0c1fa681c5e13da5ab6d18fe78c2736092b24a0389e75665d81616893fdfdba97c395325bc31146ebec3181f9b35a72157720d', 'ed_inter': '3081ee3081a1a003020102020102300506032b6570300e310c300a06035504030c03526564301e170d3236313131373139303830395a170d3335303230343139303830395a300c310a300806035504030c0149302a300506032b65700321000da431372f9bbfc94850cf4d4db1b63ace374f8355ff7014be1baed283ae6197a326302430120603551d130101ff040830060101ff020100300e0603551d0f0101ff040403020186300506032b65700341002a7e19b633ce45bbcd2d147f48cbbc28ebd7d208a8619b2aeacb90ce300fe5e2739ce3295f40f0de30dd390dc081537e69816bd03680aa06d05cd683c436520e', 'ed_leaf': '308201123081c5a003020102020103300506032b6570300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d302a300506032b6570032100d292f0a25bbbde529f1736a40461566260be42f641a2e4194e6f708f989927b5a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d300506032b65700341004cb37ee34e3ebcf1d3e8cd216856efa6453113b1cd3aa959a64656a2d85ade967078271f9e9a1bb5c29d4e0e671bb1b86169564c9165af592aeced9221d04f08', 'ed_bad': '308201123081c5a003020102020103300506032b6570300c310a300806035504030c0149301e170d3236313131373139303830395a170d3335303230343139303830395a301b3119301706035504030c10746573742e6578616d706c652e636f6d302a300506032b6570032100d292f0a25bbbde529f1736a40461566260be42f641a2e4194e6f708f989927b5a33d303b300c0603551d130101ff04023000300e0603551d0f0101ff040403020780301b0603551d11041430128210746573742e6578616d706c652e636f6d300506032b65700341004cb37ee34e3ebcf1d3e8cd216856efa6453113b1cd3aa959a64656a2d85ade967078271f9e9a1bb5c29d4e0e671bb1b86169564c9165af592aeced9221d04f09'})


def c_wave5_tls_pkix(tmp: Path) -> tuple[str, str]:
    """Wave 5B: TLS 1.3 key_share bounds/downgrade, PKIX chain, N03 caps."""
    cc = ROOT / "compilers/linux/compiler"
    if not cc.is_file():
        return FAIL, "compilers/linux/compiler missing"
    lines = ["use tls", "main:", "    b: _sov_heap_alloc(512)", "    o: _sov_heap_alloc(64)"]
    share = b"\x00\x1d\x00\x20" + bytes(range(32))
    def sh(ver=b"\x03\x03", ext=None, sentinel=None, keylen=32, trunc=0):
        if ext is None:
            ext = b"\x00\x2b\x00\x02\x03\x04" + b"\x00\x33\x00\x24\x00\x1d" + keylen.to_bytes(2, "big") + bytes(range(keylen))
        body = ver + (sentinel if sentinel is not None else bytes([7]) * 32) + b"\x00" + b"\x13\x01\x00" + len(ext).to_bytes(2, "big") + ext
        h = b"\x02" + len(body).to_bytes(3, "big") + body
        return h[:trunc] if trunc else h
    cases = [
        ("valid", sh()),
        ("trunc", sh(trunc=40)),
        ("key0", sh(keylen=0)),
        ("key33", sh(keylen=33)),
        ("down1", sh(sentinel=b"DOWNGRD\x01")),
        ("down0", sh(sentinel=b"DOWNGRD\x00")),
        ("ver12", sh(ext=b"\x00\x2b\x00\x02\x03\x03" + b"\x00\x33\x00\x24\x00\x1d\x00\x20" + bytes(range(32)))),
    ]
    for name, hs in cases:
        lines.append("    # " + name)
        for j, x in enumerate(hs):
            lines.append(f"    poke_byte(b, {j}, {x})")
        lines.append(f"    print tl13_sh_parse(b, {len(hs)}, o)")
    lines.append("    return 0")
    src = tmp / "wave5-tls-parse.sov"
    img = tmp / "wave5-tls-parse.bin"
    write_fixture(src, "\n".join(lines) + "\n")
    rc, _, err = run([cc, src, "-o", img], timeout=600)
    if rc != 0 or not img.is_file():
        return FAIL, f"tls parse compile rc={rc} {err.strip()[:80]}"
    img.chmod(img.stat().st_mode | 0o100)
    rc, out, err = run([img], timeout=300)
    want_tls = [1, 0, 0, 0, 0, 0, 0]
    try:
        got_tls = [int(x) for x in out.split()]
    except ValueError:
        return FAIL, "tls parse non-integer output"
    if rc != 0 or got_tls != want_tls:
        return FAIL, f"tls parse {got_tls} != {want_tls}"
    hx = (
        "hx s:\n"
        "    n: str_len(s)\n"
        "    p: _sov_heap_alloc(n / 2 + 8)\n"
        "    i: 0\n"
        "    as long as i < n\n"
        "        c: peek_byte(s, i)\n"
        "        d: 0\n"
"        if c >= 48\n            if c <= 57\n                d: c - 48\n"
"        if c >= 97\n            d: c - 87\n"
"        if i % 2 is 0\n            poke_byte(p, i / 2, d * 16)\n"
"        if i % 2 is 1\n            poke_byte(p, i / 2, peek_byte(p, i / 2) + d)\n"
        "        i: i + 1\n"
        "    return p\n"
    )
    pl = ["use tls", hx, "main:", "    tc: tl_context_new()", "    offs: _sov_heap_alloc(64)"]
    for k in ("root", "inter", "leaf", "exp", "uleaf", "uinter", "badint", "badleaf"):
        pl.append('    ' + k + ': hx("' + CERT_HEX[k] + '")')
        pl.append(f"    registered: tl_cert_register(tc, {k}, {len(bytes.fromhex(CERT_HEX[k]))})")
    pl += [
        "    poke_i64(offs, 0, leaf)", "    poke_i64(offs, 8, inter)", "    dummy: tl_trust_add(tc, root, " + str(len(bytes.fromhex(CERT_HEX["root"]))) + ")",
        '    print tl_chain_check(tc, offs, 2, "test.example.com")',
        '    print tl_chain_check(tc, offs, 2, "other.example.com")',
        '    print tl_chain_check(tc, offs, 2, "127.0.0.1")',
        '    print tl_chain_check(tc, offs, 2, "a.wild.example.com")',
        '    print tl_chain_check(tc, offs, 2, "a.b.wild.example.com")',
        "    poke_i64(offs, 0, exp)", '    print tl_chain_check(tc, offs, 2, "test.example.com")',
        "    poke_i64(offs, 0, uleaf)", "    poke_i64(offs, 8, uinter)", '    print tl_chain_check(tc, offs, 2, "test.example.com")',
        "    poke_i64(offs, 0, badleaf)", "    poke_i64(offs, 8, badint)", '    print tl_chain_check(tc, offs, 2, "test.example.com")',
        "    print tl_cert_ca_ok(tc, badint, 1, 0)",
        "    return 0",
    ]
    if pl and pl[-1].strip() == "return 0":
        pl.pop()
    extra_kinds = ("r4096", "pss256", "pss384", "ec", "ed")
    for kind in extra_kinds:
        # The bounded context admits 16 certificate spans. Each independent
        # chain gets a fresh context; previous cases cannot exhaust its table.
        pl += ["    tl_context_free(tc)", "    tc: tl_context_new()"]
        for k in ("root", "inter", "leaf", "bad"):
            pl.append("    " + kind + "_" + k + ': hx("' + CERT_HEX[kind + "_" + k] + '")')
            pl.append(f"    registered: tl_cert_register(tc, {kind}_{k}, {len(bytes.fromhex(CERT_HEX[kind + '_' + k]))})")
        pl.append("    dummy: tl_trust_add(tc, " + kind + "_root, " + str(len(bytes.fromhex(CERT_HEX[kind + "_root"]))) + ")")
        pl.append("    poke_i64(offs, 0, " + kind + "_leaf)")
        pl.append("    poke_i64(offs, 8, " + kind + "_inter)")
        pl.append('    print tl_chain_check(tc, offs, 2, "test.example.com")')
        pl.append("    poke_i64(offs, 0, " + kind + "_bad)")
        pl.append('    print tl_chain_check(tc, offs, 2, "test.example.com")')
    pl.append("    tl_context_free(tc)")
    pl.append("    return 0")
    psrc = tmp / "wave5-pkix.sov"
    pimg = tmp / "wave5-pkix.bin"
    write_fixture(psrc, "\n".join(pl) + "\n")
    rc, _, err = run([cc, psrc, "-o", pimg], timeout=900)
    if rc != 0 or not pimg.is_file():
        return FAIL, f"pkix compile rc={rc} {err.strip()[:80]}"
    pimg.chmod(pimg.stat().st_mode | 0o100)
    rc, out, err = run([pimg], timeout=600)
    want_pkix = [1, 0, 1, 1, 0, 0, 0, 0, 0] + [1, 0] * 5
    try:
        got_pkix = [int(x) for x in out.split()]
    except ValueError:
        return FAIL, "pkix non-integer output"
    if rc != 0 or got_pkix != want_pkix:
        return FAIL, f"pkix {got_pkix} != {want_pkix}"
    csrc = tmp / "wave5-cap.sov"
    cimg = tmp / "wave5-cap.bin"
    write_fixture(csrc, "use sys\nmain:\n"
        "    cap_deny(CAP_FS)\n"
        "    print cap_enforce(CAP_FS)\n"
        "    print cap_enforce(CAP_NET)\n"
        "    cap_allow(CAP_FS)\n"
        "    print cap_enforce(CAP_FS)\n"
        "    cap_deny(CAP_NET)\n"
        "    print cap_enforce(CAP_NET)\n"
        "    return 0\n")
    rc, _, err = run([cc, csrc, "-o", cimg], timeout=300)
    if rc != 0 or not cimg.is_file():
        return FAIL, f"cap compile rc={rc} {err.strip()[:80]}"
    cimg.chmod(cimg.stat().st_mode | 0o100)
    rc, out, err = run([cimg], timeout=120)
    want_cap = [0, 1, 1, 0]
    try:
        got_cap = [int(x) for x in out.split()]
    except ValueError:
        return FAIL, "cap non-integer output"
    if rc != 0 or got_cap != want_cap:
        return FAIL, f"cap {got_cap} != {want_cap}"
    qemu = shutil.which("qemu-aarch64")
    arm = ROOT / "compilers/linux/arm64/compiler.arm64"
    if not qemu or not arm.is_file():
        return FAIL, "ARM64 TLS/PKIX parity requires compiler.arm64 and qemu-aarch64"
    arm_cases = [
        (src, tmp / "wave5-tls-parse-arm.bin", want_tls, "tls"),
        (psrc, tmp / "wave5-pkix-arm.bin", want_pkix, "pkix"),
        (csrc, tmp / "wave5-cap-arm.bin", want_cap, "cap"),
    ]
    arm_notes = []
    for asrc, aimg, want, label in arm_cases:
        aimg.unlink(missing_ok=True)
        rc, _, err = run([qemu, arm, asrc, "-o", aimg], timeout=900)
        if rc != 0 or not aimg.is_file():
            return FAIL, "arm64 " + label + " compile rc=" + str(rc) + " " + err.strip()[:80]
        aimg.chmod(aimg.stat().st_mode | 0o100)
        rc, out, err = run([qemu, aimg], timeout=900)
        try:
            got = [int(x) for x in out.split()]
        except ValueError:
            return FAIL, "arm64 " + label + " non-integer output"
        if rc != 0 or got != want:
            return FAIL, "arm64 " + label + " " + str(got) + " != " + str(want)
        arm_notes.append(label + " " + str(len(got)) + "/" + str(len(want)))
    return PASS, "x86-64: tls 7/7, pkix 19/19, cap 4/4; arm64: " + ", ".join(arm_notes)

def c_wave6_cli_ffi(tmp: Path) -> tuple[str, str]:
    """Wave 6: direct .sov CLI and C FFI, x86-64 and ARM64."""
    sov = ROOT / "sov"
    if not sov.is_file():
        return FAIL, "sov CLI missing"
    env0 = dict(os.environ)
    hello = tmp / "w6-hello.sov"
    write_fixture(hello, "main:\n    print 7\n    return 0\n")
    bad = tmp / "w6-bad.sov"
    write_fixture(bad, "main:\n    x: no_such_thing(\n")
    out = tmp / "w6-hello.bin"
    rc, o, e = run([sov, "build", hello, "-o", out], env=env0, timeout=300)
    if rc != 0 or not out.is_file():
        return FAIL, f"cli build rc={rc} {e.strip()[:70]}"
    out.chmod(out.stat().st_mode | 0o100)
    rc, o, e = run([out], timeout=120)
    if rc != 0 or o.strip() != "7":
        return FAIL, f"cli build output {o.strip()!r} rc={rc}"
    rc, o, e = run([sov, "run", hello], env=env0, timeout=300)
    if rc != 0 or o.strip() != "7":
        return FAIL, f"cli run rc={rc} {o.strip()!r}"
    rc, o, e = run([sov, "run", hello, "--", "a", "b c"], env=env0, timeout=300)
    if rc != 0 or o.strip() != "7":
        return FAIL, f"cli run args rc={rc}"
    rc, o, e = run([sov, "check", hello], env=env0, timeout=300)
    if rc != 0:
        return FAIL, f"cli check valid rc={rc}"
    rc, o, e = run([sov, "check", bad], env=env0, timeout=300)
    if rc != 2 or "error:" not in (o + e):
        return FAIL, f"cli check invalid rc={rc} err={e.strip()[:70]!r}"
    td = tmp / "w6-tests"
    td.mkdir(exist_ok=True)
    write_fixture(td / "pass_test.sov", "main:\n    return 0\n")
    write_fixture(td / "fail_test.sov", "main:\n    return 1\n")
    rc, o, e = run([sov, "test", td / "pass_test.sov"], env=env0, timeout=300)
    if rc != 0 or "1 passed" not in o:
        return FAIL, f"cli test pass rc={rc} {o.strip()[:70]!r}"
    rc, o, e = run([sov, "test", td / "fail_test.sov"], env=env0, timeout=300)
    if rc != 1 or "FAIL " not in o or '"passed": false' not in o:
        return FAIL, f"cli test fail rc={rc} {o.strip()[:70]!r}"
    fn = td / "fn_test.sov"
    write_fixture(fn, "test_one:\n    return 0\ntest_two:\n    return 0\n")
    rc, o, e = run([sov, "test", fn], env=env0, timeout=300)
    if rc != 0 or "1/1 passed" not in o or "PASS " not in o:
        return FAIL, f"cli test functions rc={rc} {o.strip()[:70]!r}"
    csrc = tmp / "w6lib.c"
    write_fixture(csrc, "int add7(int x){return x+7;}\n"
        "int first(const char *s){return s[0];}\n")
    libx = tmp / "libw6x.so"
    rc, o, e = run(["gcc", "-shared", "-fPIC", "-O2", csrc, "-o", libx], timeout=300)
    if rc != 0:
        return FAIL, f"gcc shared library rc={rc} {e.strip()[:70]}"
    ffi = tmp / "w6-ffi.sov"
    write_fixture(ffi, "use cffi\nmain:\n"
        f"    h: c_open(\"{libx}\")\n"
"    if h is 0\n        return 1\n"
        "    a: c_find(h, \"add7\")\n"
        "    print cfunc(a, 35, 0, 0, 0, 0, 0)\n"
        "    b: c_find(h, \"first\")\n"
        "    print cfunc(b, \"A\", 0, 0, 0, 0, 0)\n"
        "    l: c_open(\"/lib/x86_64-linux-gnu/libc.so.6\")\n"
        "    s: c_find(l, \"strlen\")\n"
        "    print cfunc(s, \"hello\", 0, 0, 0, 0, 0)\n"
        "    return 0\n")
    img = tmp / "w6-ffi.bin"
    rc, o, e = run([ROOT / "compilers/linux/compiler", ffi, "-o", img, "--allow-fs"], timeout=300)
    if rc != 0 or not img.is_file():
        return FAIL, f"ffi compile rc={rc} {e.strip()[:70]}"
    img.chmod(img.stat().st_mode | 0o100)
    rc, o, e = run([img, "--allow-fs"], timeout=120)
    if rc != 0 or o.split() != ["42", "65", "5"]:
        return FAIL, f"ffi x86 output {o.strip()!r} rc={rc}"
    cap = tmp / "w6-cap.sov"
    write_fixture(cap, "use cffi\nmain:\n"
        "    cap_deny(CAP_FS)\n"
        f"    print c_open(\"{libx}\")\n"
        "    return 0\n")
    cimg = tmp / "w6-cap.bin"
    rc, o, e = run([ROOT / "compilers/linux/compiler", cap, "-o", cimg], timeout=300)
    if rc != 0 or not cimg.is_file():
        return FAIL, f"cap ffi compile rc={rc} {e.strip()[:70]}"
    cimg.chmod(cimg.stat().st_mode | 0o100)
    rc, o, e = run([cimg], timeout=120)
    if rc != 0 or o.strip() != "0":
        return FAIL, f"ffi N03 not fail closed: {o.strip()!r}"
    miss = tmp / "w6-miss.sov"
    write_fixture(miss, "use cffi\nmain:\n"
        "    print c_open(\"/no/such/library.so\")\n"
        "    print c_find(0, \"x\")\n"
        "    return 0\n")
    mimg = tmp / "w6-miss.bin"
    rc, o, e = run([ROOT / "compilers/linux/compiler", miss, "-o", mimg, "--allow-fs"], timeout=300)
    if rc != 0 or not mimg.is_file():
        return FAIL, f"missing lib compile rc={rc}"
    mimg.chmod(mimg.stat().st_mode | 0o100)
    rc, o, e = run([mimg, "--allow-fs"], timeout=120)
    if rc != 0 or o.split() != ["0", "0"]:
        return FAIL, f"ffi unresolved not fail closed: {o.strip()!r}"
    qemu = shutil.which("qemu-aarch64")
    arm = ROOT / "compilers/linux/arm64/compiler.arm64"
    cross = shutil.which("aarch64-linux-gnu-gcc")
    if not qemu or not arm.is_file() or not cross:
        return FAIL, "ARM64 CLI/FFI requires qemu-aarch64, compiler.arm64 and aarch64-linux-gnu-gcc"
    liba = tmp / "libw6a.so"
    rc, o, e = run([cross, "-shared", "-fPIC", "-O2", csrc, "-o", liba], timeout=300)
    if rc != 0:
        return FAIL, f"arm64 shared library rc={rc} {e.strip()[:70]}"
    enva = dict(env0)
    ahello = tmp / "w6-hello-arm.bin"
    rc, o, e = run([sov, "build", hello, "--target", "linux-arm64", "-o", ahello], env=enva, timeout=600)
    if rc != 0 or not ahello.is_file():
        return FAIL, f"arm64 cli build rc={rc} {e.strip()[:70]}"
    ahello.chmod(ahello.stat().st_mode | 0o100)
    rc, o, e = run([qemu, "-L", "/usr/aarch64-linux-gnu", ahello], timeout=300)
    if rc != 0 or o.strip() != "7":
        return FAIL, f"arm64 cli build output {o.strip()!r}"
    rc, o, e = run([sov, "run", hello, "--target", "linux-arm64"], env=enva, timeout=600)
    if rc == 0 or "not the host" not in o + e:
        return FAIL, f"foreign cli run must require its runner: rc={rc} {(o + e).strip()!r}"
    rc, o, e = run([sov, "check", hello, "--target", "linux-arm64"], env=enva, timeout=600)
    if rc != 0:
        return FAIL, f"arm64 cli check valid rc={rc}"
    rc, o, e = run([sov, "check", bad, "--target", "linux-arm64"], env=enva, timeout=600)
    if rc != 2:
        return FAIL, f"arm64 cli check invalid rc={rc}"
    rc, o, e = run([sov, "test", td / "pass_test.sov", "--target", "linux-arm64"], env=enva, timeout=600)
    if rc != 0 or "1 passed" not in o:
        return FAIL, f"arm64 cli test pass rc={rc} {o.strip()[:70]!r}"
    rc, o, e = run([sov, "test", td / "fail_test.sov", "--target", "linux-arm64"], env=enva, timeout=600)
    if rc != 1:
        return FAIL, f"arm64 cli test fail rc={rc}"
    affi = tmp / "w6-ffi-arm.sov"
    write_fixture(affi, "use cffi\nmain:\n"
        "    h: c_open(\"/job/libw6a.so\")\n"
"    if h is 0\n        return 1\n"
        "    a: c_find(h, \"add7\")\n"
        "    print cfunc(a, 35, 0, 0, 0, 0, 0)\n"
        "    b: c_find(h, \"first\")\n"
        "    print cfunc(b, \"A\", 0, 0, 0, 0, 0)\n"
        "    return 0\n")
    aimg = tmp / "w6-ffi-arm.bin"
    rc, o, e = run([qemu, "-L", "/usr/aarch64-linux-gnu", arm, affi, "-o", aimg, "--allow-fs"], timeout=900)
    if rc != 0 or not aimg.is_file():
        return FAIL, f"arm64 ffi compile rc={rc} {e.strip()[:70]}"
    aimg.chmod(aimg.stat().st_mode | 0o100)
    rc, o, e = run([qemu, "-L", "/usr/aarch64-linux-gnu", aimg, "--allow-fs"], timeout=300,
                   guest_inputs={"libw6a.so":liba})
    if rc != 0 or o.split() != ["42", "65"]:
        return FAIL, f"arm64 ffi output {o.strip()!r} rc={rc}"
    return PASS, "x86-64: build/run/check/test + ffi 3/3, N03, unresolved; arm64: explicit target build/check/test, QEMU execution + ffi 2/2; foreign native-run refusal verified"

def c_wave7_docs_hygiene(tmp: Path) -> tuple[str, str]:
    """Wave 7: public docs, security policy, license, version/help, path hygiene."""
    readme = ROOT / "README.md"
    security = ROOT / "docs/SECURITY.md"
    license_file = ROOT / "LICENSE"
    notices = ROOT / "docs/THIRD_PARTY_NOTICES.md"
    toc = readme.read_text(errors="replace") if readme.is_file() else ""
    sec = security.read_text(errors="replace") if security.is_file() else ""
    lic = license_file.read_text(errors="replace") if license_file.is_file() else ""
    ntc = notices.read_text(errors="replace") if notices.is_file() else ""
    if not toc:
        return FAIL, "README.md missing or empty"
    if not sec:
        return FAIL, "docs/SECURITY.md missing or empty"
    if not lic:
        return FAIL, "LICENSE missing or empty"
    if not ntc:
        return FAIL, "docs/THIRD_PARTY_NOTICES.md missing"
    if "early evaluation" not in toc.lower() or "v0.1.0" not in sec:
        return FAIL, "README must state evaluation scope; SECURITY must identify the supported alpha"
    for cmd in ("sov build", "sov run", "sov check", "sov test"):
        if cmd not in toc:
            return FAIL, f"README omits {cmd}"
    ffi_source = (ROOT / "library/arch/cffi.sov").read_text()
    if "c_open" not in ffi_source or "c_find" not in ffi_source:
        return FAIL, "maintained C FFI module omits its open/find interface"
    for word in ("W^X", "ET_DYN", "mlock", "PR_SET_DUMPABLE", "CAP_"):
        if word not in sec:
            return FAIL, f"docs/SECURITY.md omits {word}"
    if "independent third-party audit" not in sec and "independent third-party" not in sec:
        return FAIL, "docs/SECURITY.md omits the crypto audit boundary"
    if "RFC" not in ntc and "NIST" not in ntc:
        return FAIL, "docs/THIRD_PARTY_NOTICES.md has no RFC/NIST vector attribution"
    if "PROPRIETARY" not in lic.upper() and "PROPRIETARY" not in lic.upper():
        return FAIL, "LICENSE does not look like the project license"
    sov = ROOT / "sov"
    rc, o, e = run([sov, "--version"], timeout=60)
    if rc != 0 or "0.1.0" not in (o + e):
        return FAIL, f"sov --version rc={rc} output={(o + e).strip()[:60]!r}"
    rc, o, e = run([sov, "--help"], timeout=60)
    help_text = o + e
    if rc != 0:
        return FAIL, f"sov --help rc={rc}"
    for token in ("build", "run", "check", "test"):
        if token not in help_text:
            return FAIL, f"sov --help omits {token}"
    rc, o, e = run([sov, "build", "--help"], timeout=60)
    for token in ("-o", "--target", "--unsafe", "--allow-fs", "--allow-net", "--help"):
        if rc != 0 or token not in o + e:
            return FAIL, f"sov build --help omits {token}"
    # Personal/developer paths must not ship in docs or source.
    needles = ["/Users/" + "Elxan", "/mnt/" + "c/", "/" + "root/", "/" + "home/"]
    bad = []
    public_sources = [ROOT / name for name in ("README.md", "docs/SECURITY.md", "docs/SYNTAX.md", "sov")]
    public_sources += list((ROOT / "library").rglob("*.sov"))
    public_sources += list((ROOT / "compilers").rglob("*.sov"))
    for p in public_sources:
        if not p.is_file() or p.suffix not in (".sov", ".py", ".md"):
            continue
        if "/.git/" in str(p):
            continue
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        for needle in needles:
            if needle in text:
                bad.append(str(p.relative_to(ROOT)))
                break
    if bad:
        return FAIL, "hardcoded developer path in: " + ", ".join(sorted(set(bad))[:5])
    return PASS, "README evaluation scope, SECURITY alpha/audit boundary, LICENSE/notices, CLI version/help; no developer paths in public docs or compiler/library sources (historical evidence and verifier negative controls excluded)"

def c_tooling(tmp, section):
    output = tmp / (section + ".json")
    rc, stdout, err = run([sys.executable, "-B", ROOT / "tools/fast/agent8_tooling_gate.py",
                           "--section", section, "--output", output], timeout=180)
    if rc or not output.is_file():
        return FAIL, (stdout + err)[-600:]
    data = json.loads(output.read_bytes())
    if data["compiler_sha256"] != sha(ROOT / "compilers/linux/compiler"):
        return FAIL, "tooling compiler identity mismatch"
    if len(data["rows"]) != 1 or data["rows"][0]["id"] != section or not data["rows"][0]["passed"]:
        return FAIL, "missing or failing " + section + " execution"
    DETAILS[section] = data
    return PASS, ", ".join(data["rows"][0]["checks"])


def c_required_report(tmp, name, script):
    out = tmp / (name + ".json")
    cmd = [sys.executable, "-B", ROOT / script, "--output", out]
    if name == "Z1":
        cmd += ["--artifact", tmp / "zero.elf"]
    rc, stdout, stderr = run(cmd, timeout=600)
    if not out.is_file():
        return FAIL, (stdout + stderr)[-500:]
    result = json.loads(out.read_bytes())
    if name == "E4":
        # E4 timing is diagnostic; correctness determines acceptance.
        measurements = result.get("measurements", [])
        rows = [row for measurement in measurements for row in measurement.get("rows", [])]
        exact = [row for row in rows if row.get("name") == "copy"
                 and row.get("bytes_per_operation") == 8388608
                 and row.get("operations") == 32]
        ms = exact[0].get("median_ms", {}).get("sov") if len(exact) == 1 else None
        result["single_process_copy_median_ms"] = ms
        result["timing_role"] = "diagnostic_only"
    DETAILS[name] = result
    if name == "wasm-features":
        ok = result["all_profiles_execute"] and len(result["rows"]) == 10
        note = f"{sum(r['passed'] for r in result['rows'])}/10 profiles, " + ", ".join(
            r["name"] + "=" + str(r["passed"]) for r in result["features"])
    else:
        if result["compiler_sha256"] != sha(ROOT / "compilers/linux/compiler"):
            return FAIL, "measured compiler mismatch"
        if name == "E1":
            proof_path = tmp / "E1-integer-ranges.json"
            proof_rc, proof_stdout, proof_stderr = run([
                sys.executable, "-B", ROOT / "tools/fast/unsigned_division.py",
                "--output", proof_path], timeout=120)
            if proof_rc or not proof_path.is_file():
                return FAIL, "integer range proof: " + (proof_stdout + proof_stderr)[-500:]
            proof = json.loads(proof_path.read_bytes())
            DETAILS["E1-integer-ranges"] = proof
            if not proof.get("passed") or proof.get("compiler_sha256") != result["compiler_sha256"]:
                return FAIL, "integer range proof failed or compiler identity changed"
            ms = statistics.median(result["samples_ns"]["optimized"]) / 1e6
            ok = result["target_met"] and ms <= 5.15
            note = f"{ms:.3f} ms; ceiling 5.15 ms; {proof['execution_cases']} integer range cases"
        elif name == "driver-runtime":
            ok = result["passed"]
            note = "exhaustive ordinary capability policy; fail-closed standalone startup; unprivileged 1 MiB output and ptrace denial"
        elif name == "E4":
            correctness = result.get("correctness", {})
            expected_rows = {("set", 8388608, 32), ("copy", 8388608, 32),
                             ("set", 67108864, 1), ("copy", 67108864, 1)}
            row_ids = {(row.get("name"), row.get("bytes_per_operation"),
                        row.get("operations")) for row in rows}
            sample_shape = all(set(row.get("samples_ns", {})) == {"sov", "glibc"}
                               and all(len(row["samples_ns"][lane]) == 7
                                       for lane in ("sov", "glibc")) for row in rows)
            medians_match = sample_shape and all(
                row.get("median_ms", {}).get(lane) ==
                statistics.median(row["samples_ns"][lane]) / 1e6
                for row in rows for lane in ("sov", "glibc"))
            valid_population = (len(measurements) == 2 and len(rows) == 4
                                and row_ids == expected_rows and sample_shape and medians_match
                                and all(measurement.get("correct") is True
                                        and len(measurement.get("rows", [])) == 2
                                        for measurement in measurements)
                                and all(row.get("byte_equal") is True for row in rows))
            ok = (result.get("passed") is True and correctness.get("passed") is True
                  and correctness.get("full_outputs_equal") is True
                  and correctness.get("guard") == "542610 page-boundary and forward-overlap cases passed"
                  and all(m.get("compiler_sha256") == result["compiler_sha256"] for m in measurements)
                  and all(type(t) is int and t > 0 for row in rows
                          for samples in row.get("samples_ns", {}).values() for t in samples)
                  and valid_population)
            shown = f"{ms:.3f}" if isinstance(ms, (int, float)) else "missing"
            note = (f"{shown} ms diagnostic median; "
                    "exact bytes, fixed sample population, page-boundary and overlap checks")
        else:
            ok = result["status"] == "VERIFIED" and result["security"]["bytes"] <= 282
            note = f"{result['security']['bytes']} bytes, exit(0); regular image controls verified"
    return (PASS if rc == 0 and ok else FAIL), note


def c_global_registers(tmp):
    """P2.4: force physical banks and execute source/native allocation proofs."""
    expected = sha(ROOT / "compilers/linux/compiler")
    scripts = (("banks", "register_banks.py"),
               ("coalescing", "register_coalesce.py"),
               ("vectors", "float_values.py"),
               ("vector-ssa", "vector_values.py"),
               ("native-passes", "compiler_passes.py"),
               ("ymm", "loop_vectors.py"))
    proofs = {}
    for name, script in scripts:
        output = tmp / ("P2.4-" + name + ".json")
        rc, stdout, stderr = run([sys.executable, "-B", ROOT / "tools/fast" / script,
                                  "--output", output], timeout=600)
        if rc or not output.is_file():
            return FAIL, name + ": " + (stdout + stderr)[-700:]
        proof = json.loads(output.read_bytes())
        if not proof.get("passed"):
            return FAIL, name + ": allocation proof failed"
        if name == "banks":
            lanes = {row["architecture"]: row for row in proof["rows"]}
            for lane, count, path in (("x86-64", 14, "compilers/linux/compiler"),
                                      ("arm64", 27, "compilers/linux/arm64/compiler.arm64")):
                row = lanes.get(lane, {})
                if (row.get("forced_homes") != count or not row.get("passed") or
                    row.get("compiler_sha256") != sha(ROOT / path)):
                    return FAIL, lane + ": incomplete or stale physical-bank proof"
        elif proof.get("compiler_sha256") != expected:
            return FAIL, name + ": measured compiler mismatch"
        if name == "ymm" and (len(proof["rows"]) != 39 or
                               not all(row.get("pass") for row in proof["rows"])):
            return FAIL, "YMM scalar fallback, tail or alias proof incomplete"
        proofs[name] = proof
    DETAILS["P2.4"] = proofs
    return PASS, "14 x86 / 27 ARM64 homes, ABI banks, spill costs, coalescing, XMM, vector SSA spills, extended call chains and 39 YMM cases"


def c_image_sizes(names):
    measured = {name: (ROOT / name).stat().st_size for name in names}
    DETAILS.setdefault("compiler_image_bytes", {}).update(measured)
    return PASS, "; ".join(f"{name}: {size:,} B" for name,size in measured.items()) + "; standalone executable sizes recorded; no packaging cap"


def c_fleet_language(tmp):
    output = tmp / "language-fleet.json"
    rc, stdout, err = run([sys.executable, "-B", ROOT / "tools/language_gate.py", "--output", output])
    if not output.is_file():
        return FAIL, (stdout + err)[-400:]
    proof = json.loads(output.read_bytes())
    DETAILS["fleet_language"] = proof
    return (PASS if rc == 0 and proof.get("full_language_complete") else FAIL), proof.get("error", "39-target certificate inventory")


def c_t1():
    # T1 is a fresh measurement with complete input identity and default passes.
    # No earlier JSON, timing lock or optimization-off lane can satisfy it.
    from t1_gate import measure
    with tempfile.TemporaryDirectory(prefix="mg-T1-") as td:
        proof = measure(Path(td) / "T1.json")
    DETAILS["T1"] = proof
    ms, rate = proof["median_ms"], proof["decimal_mb_s"]
    if proof["errors"] or ms is None:
        return FAIL, "live default self-build failed: " + str(proof["errors"])[-400:]
    return (PASS if proof["passed"] else FAIL), f"{ms:.3f} ms, {rate:.3f} MB/s; floor 30 MB/s"


def c_sa_parity(tmp):
    # The tools accept different source grammars. Drive both from one hashed
    # semantic fixture and compare their observable process results.
    spec = {"schema": 1, "return_code": 42, "stdout": "", "stderr": ""}
    nl = chr(10)
    spec_path = tmp / "sa-parity-spec.json"
    spec_path.write_text(json.dumps(spec, sort_keys=True, separators=(",", ":")) + nl)
    code = spec["return_code"]
    sov_source = tmp / "sa-parity.sov"
    asm_source = tmp / "sa-parity.asm"
    sov_image = tmp / "sa-parity-sov"
    asm_image = tmp / "sa-parity-sa"
    sov_source.write_text("main:" + nl + "    return " + str(code) + nl)
    asm_source.write_text(nl.join([
        "format ELF64 executable 3", "entry _start", "_start:",
        "    mov rax, 60", "    mov rdi, " + str(code), "    syscall", ""
    ]))

    builds = (
        ("sovren", [ROOT / "compilers/linux/compiler", sov_source, "-o", sov_image]),
        ("sa", [ROOT / "sovren-assembler/sa", asm_source, asm_image]),
    )
    for label, command in builds:
        rc, stdout, stderr = run(command, timeout=30)
        if rc != 0:
            diagnostic = (stderr or stdout).strip()[:240]
            evidence = dict(proven=False, fixture=spec, fixture_sha256=sha(spec_path),
                            build=label, rc=rc, diagnostic=diagnostic)
            DETAILS["sa_parity"] = evidence
            return FAIL, f"{label} failed to build the shared fixture: {diagnostic}"

    results = {}
    for label, image in (("sovren", sov_image), ("sa", asm_image)):
        rc, stdout, stderr = run([image], timeout=15)
        results[label] = dict(returncode=rc, stdout=stdout, stderr=stderr,
                              image_sha256=sha(image))
    sov, assembler = results["sovren"], results["sa"]
    passed = (sov["returncode"] == code and assembler["returncode"] == code
              and sov["stdout"] == spec["stdout"] and assembler["stdout"] == spec["stdout"]
              and sov["stderr"] == spec["stderr"] and assembler["stderr"] == spec["stderr"])
    evidence = dict(proven=passed, fixture=spec, fixture_sha256=sha(spec_path),
                    source_sha256={"sovren": sha(sov_source), "sa": sha(asm_source)},
                    results=results)
    DETAILS["sa_parity"] = evidence
    if "translation" in DETAILS:
        DETAILS["translation"]["same_input_assembler_parity_proven"] = passed
    if not passed:
        return FAIL, "shared fixture result mismatch: " + json.dumps(evidence, sort_keys=True)
    return PASS, f"shared fixture {code}: Sovren and sa have identical exit/output behavior"

def c_full_conformance(tmp):
    notes = []
    kernel=os.environ.get('SOVREN_ARM64_KERNEL', str(GUEST_KERNEL))
    native_arm=platform.system()=='Linux' and platform.machine() in ('aarch64','arm64')
    if not native_arm and (not kernel or not Path(kernel).is_file()):
        return FAIL, 'ARM64 conformance requires native Linux ARM64 or SOVREN_ARM64_KERNEL'
    arm_options=[] if native_arm else ['--arm64-kernel',kernel]
    for label, path, runner in (("x64", "compilers/linux/compiler", []),
                                ("arm64-native" if native_arm else "arm64-linux-guest",
                                 "compilers/linux/arm64/compiler.arm64", arm_options)):
        output = tmp / ("full-language-" + label + ".json")
        cc = ROOT / path
        rc, stdout, err = run([sys.executable, "-B", ROOT / "tools/verification/conformance.py",
            "--compiler", cc, *runner, "--output", output], timeout=900)
        if rc or not output.is_file():
            return FAIL, label + ": " + (stdout + err)[-450:]
        data = json.loads(output.read_bytes())
        if not data["pass_all"] or data["total"] != 233 or data["passed"] != 233 or data["compiler_sha256"] != sha(cc):
            return FAIL, label + ": missing, stale, or failing corpus"
        notes.append(f"{label} 233/233 ({data['accepted_execution']} execute, {data['accepted_trap']} trap, {data['accepted_rejection']} reject)")
    return PASS, "; ".join(notes)


def evaluate(name, function, *arguments, known=""):
    """A broken check remains a failure and cannot discard subsequent evidence."""
    global ACTIVE_CHECK
    ACTIVE_CHECK = name
    try:
        status, detail = function(*arguments)
    except Exception as exc:
        status, detail = FAIL, f"{type(exc).__name__}: {exc}"
    row(name, status, detail, known=known)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="treat ledger-known defects as fatal too")
    ap.add_argument("--json", default="")
    ap.add_argument("--artifacts", type=Path, help="retain raw gate outputs in a new directory")
    a = ap.parse_args()
    global ARGS
    ARGS = a
    if a.artifacts is not None:
        a.artifacts.mkdir(parents=True, exist_ok=False)
        tmp = a.artifacts.resolve()
    else:
        tmp = Path(tempfile.mkdtemp(prefix="mg-", dir=str(EXIT_TMP)))
    global GUEST_EVIDENCE
    GUEST_EVIDENCE = tmp
    t0 = time.perf_counter()
    provenance = dict(revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        dirty=subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).splitlines(),
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        platform=platform.platform(), python=sys.version, affinity=sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else [])
    try:
        evaluate("lock", c_lock)
        evaluate("fixed-point", c_fixed_point, tmp)
        evaluate("driver-runtime", c_required_report, tmp, "driver-runtime", "tools/fast/driver_runtime_gate.py")
        evaluate("P2.4", c_global_registers, tmp)
        evaluate("hw-cycles", c_hw_cycles, tmp)
        evaluate("p12b-arm-aes", c_p12b_arm_aes, tmp)
        evaluate("p13-dudect", c_p13_dudect, tmp)
        evaluate("p14-canary", c_p14_canary, tmp)
        evaluate("p16-seccomp", c_p16_seccomp, tmp)
        evaluate("p17-secret", c_p17_secret, tmp)
        evaluate("p18-argv-output", c_p18_argv_output, tmp)
        evaluate("p19-inventory", c_p19_inventory)
        evaluate("retained-corpus", c_corpus, tmp)
        evaluate("containers", c_containers, tmp)
        evaluate("n34-scale", c_n34, tmp)
        evaluate("n08-unresolved", c_n08, tmp)
        evaluate("n06-wipe", c_n06, tmp)
        evaluate("n04-strcat-rss", c_n04, tmp)
        evaluate("n07-atomics", c_n07, tmp)
        evaluate("n10-traps", c_n10, tmp)
        evaluate("n32-floats", c_n32, tmp)
        evaluate("n31-match", c_n31, tmp)
        evaluate("wave5-crypto", c_wave5_crypto, tmp)
        evaluate("wave5-tls-pkix", c_wave5_tls_pkix, tmp)
        evaluate("wave6-cli-ffi", c_wave6_cli_ffi, tmp)
        evaluate("wave7-docs-hygiene", c_wave7_docs_hygiene, tmp)
        evaluate("n36-dce", c_n36, tmp)
        evaluate("n40-tco", c_n40, tmp)
        evaluate("compiler.noopt", c_noopt, tmp)
        evaluate("conformance", c_conformance, tmp)
        evaluate("conformance-233", c_full_conformance, tmp)
        evaluate("language-fleet", c_fleet_language, tmp)
        evaluate("dwarf-debugger", c_tooling, tmp, "debug")
        evaluate("lsp", c_tooling, tmp, "lsp")
        evaluate("cli-surface", c_cli, tmp)
        evaluate("diag-clean", c_diag, tmp)
        evaluate("hardening-wx", c_hardening, tmp, False)
        evaluate("hardening-pie", c_hardening, tmp, True, known=KNOWN["hardening-elf"])
        evaluate("hardening-pe", c_hardening_pe, tmp)
        evaluate("autores", c_autores)
        evaluate("wasm-exec", c_wasm_exec, tmp)
        evaluate("exec-gate", c_exec_gate, tmp)
        evaluate("wave4-exec", c_wave4_exec, tmp)
        evaluate("privacy", c_privacy, tmp)
        evaluate("cwd-independence", c_cwd, tmp, known=KNOWN["cwd-independence"])
        evaluate("no-cache-policy", c_no_cache)
        evaluate("Z1", c_required_report, tmp, "Z1", "tools/fast/z1_gate.py")
        evaluate("Z2", c_image_sizes, ["compilers/linux/compiler", "compilers/linux/arm64/compiler.arm64"])
        evaluate("Z3", c_image_sizes, ["compilers/windows/compiler.exe"])
        evaluate("E1", c_required_report, tmp, "E1", "tools/fast/e1_array_sum_gate.py")
        evaluate("E4", c_required_report, tmp, "E4", "tools/fast/e4_gate.py")
        evaluate("wasm-features", c_required_report, tmp, "wasm-features", "tools/verification/wasm_capabilities.py")
        evaluate("translation", c_timing, tmp)
        evaluate("T1", c_t1)
        evaluate("sa-parity", c_sa_parity, tmp)
        evaluate("cross-gate", c_cross, tmp)
        evaluate("goose-16", c_goose, tmp)
        for name, why in UNVERIFIED_ROWS:
            row(name, UNV, why)
    finally:
        if a.artifacts is None:
            shutil.rmtree(tmp, ignore_errors=True)
    dt = time.perf_counter() - t0
    fails = [r for r in rows if r[1] == FAIL]
    new = [r for r in fails if not r[3]]
    known = [r for r in fails if r[3]]
    unv = [r for r in rows if r[1] == UNV]
    ok = [r for r in rows if r[1] == PASS]
    print(f"\nWAVE2 {len(ok)} PASS / {len(new)} NEW FAIL / {len(known)} KNOWN OPEN / "
          f"{len(unv)} UNVERIFIED in {dt:.1f}s")
    if new:
        print("REGRESSIONS: " + ", ".join(r[0] for r in new))
    if known:
        print("KNOWN OPEN: " + ", ".join(f"{r[0]}({r[3]})" for r in known))
    if a.json:
        Path(a.json).write_text(json.dumps(
            {"provenance": provenance, "details": DETAILS, "commands": COMMANDS,
             "roadmap_goals": {"standalone_compiler": {"size_cap_enabled": False,
                 "measured_bytes": (ROOT/"compilers/linux/compiler").stat().st_size,
                 "scope": "Complete native compiler executable; former launcher-only 100,000-byte cap retired by user request"},
                 "same_input_assembler_parity": DETAILS.get("sa_parity", {"proven": False})},
             "rows": [{"check": n, "status": s, "detail": d, "known": k}
                      for n, s, d, k in rows],
             "seconds": round(dt, 2)}, indent=2) + "\n")
    fatal = new or (a.strict and known) or (not a.quick and unv)
    return 1 if fatal else 0


if __name__ == "__main__":
    raise SystemExit(main())
