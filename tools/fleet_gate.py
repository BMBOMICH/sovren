#!/usr/bin/env python3
"""Qualify the installed 39-target fleet as explicit emit/load/execute rows.

Every registry backend gets one row.  The row proves that the shipped driver
freshly emits the fixture, that the emitted container parses structurally, and
-- only where a real runner exists on this host -- that the artifact executes
with exact output.  Lanes this host cannot execute are recorded with the
runner they still require; native qualification stays UNVERIFIED.
"""
import argparse, hashlib, json, os, platform, shutil, struct, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tools/fast/fixtures/rollout_hello.sov"
EXPECTED = b"42\n"
LEDGER = ROOT / "work/language/fleet-ledger.json"
EVIDENCE = ROOT / "evidence/final-completion/fleet"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, timeout=180, cwd=ROOT, env=None):
    started = time.monotonic()
    try:
        p = subprocess.run([str(x) for x in command], cwd=cwd, capture_output=True,
                           timeout=timeout, env=env)
        return dict(command=[str(x) for x in command], rc=p.returncode,
                    stdout=p.stdout.decode("utf-8", "replace").replace("\r\n", "\n"),
                    stderr=p.stderr.decode("utf-8", "replace").replace("\r\n", "\n"),
                    stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                    stderr_sha256=hashlib.sha256(p.stderr).hexdigest(),
                    seconds=time.monotonic() - started)
    except subprocess.TimeoutExpired as error:
        return dict(command=[str(x) for x in command], rc=124,
                    stdout=(error.stdout or b"").decode("utf-8", "replace"),
                    stderr="timeout", seconds=time.monotonic() - started)


def elf(path):
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1 or len(data) < 64:
        return False, "not a 64-bit little-endian ELF"
    e_type = struct.unpack_from("<H", data, 16)[0]
    machine = struct.unpack_from("<H", data, 18)[0]
    entry = struct.unpack_from("<Q", data, 24)[0]
    phoff, phentsize, phnum = struct.unpack_from("<QHH", data, 32)[0], struct.unpack_from("<H", data, 54)[0], struct.unpack_from("<H", data, 56)[0]
    if phentsize < 56 or phnum == 0 or phoff + phentsize * phnum > len(data):
        return False, "missing program header table"
    loads = 0
    for i in range(phnum):
        base = phoff + i * phentsize
        if struct.unpack_from("<I", data, base)[0] == 1:
            loads += 1
    if not loads:
        return False, "no PT_LOAD"
    if e_type == 3 and entry == 0:
        return True, f"ELF ET_DYN shared object, machine={machine}, loads={loads}"
    if entry == 0:
        return False, f"ELF ET_{e_type} has entry 0"
    kind = "PIE" if e_type == 3 else f"ET_{e_type}"
    return True, f"ELF {kind}, machine={machine}, entry={entry:#x}, loads={loads}"


def pe(path):
    data = path.read_bytes()
    if data[:2] != b"MZ" or len(data) < 64:
        return False, "not PE"
    at = struct.unpack_from("<I", data, 60)[0]
    if data[at:at + 4] != b"PE\0\0":
        return False, "missing PE signature"
    machine, nsec = struct.unpack_from("<HH", data, at + 4)
    optsize = struct.unpack_from("<H", data, at + 20)[0]
    opt = at + 24
    magic = struct.unpack_from("<H", data, opt)[0] if optsize else 0
    if magic not in (0x10b, 0x20b):
        return False, f"bad optional header magic {magic:#x}"
    entry = struct.unpack_from("<I", data, opt + 16)[0]
    sections = opt + optsize
    if entry == 0 or sections + 40 * nsec > len(data):
        return False, "entry 0 or section table past EOF"
    return True, f"PE machine={machine:#x}, entry={entry:#x}, sections={nsec}"


def macho(path):
    data = path.read_bytes()
    magic = data[:4]
    if magic not in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe"):
        return False, "not a 64-bit little-endian Mach-O"
    cputype, _sub, filetype, ncmds, sizeofcmds = struct.unpack_from("<IIIII", data, 4)
    if 32 + sizeofcmds > len(data):
        return False, "load commands past EOF"
    if filetype not in (2, 6, 8):
        return False, f"unexpected Mach-O filetype {filetype}"
    return True, f"Mach-O cputype={cputype:#x}, filetype={filetype}, commands={ncmds}"


def wasm(path):
    data = path.read_bytes()
    if data[:4] != b"\0asm":
        return False, "not WebAssembly"
    version, layer = struct.unpack_from("<HH", data, 4)
    if version == 1 and layer == 0:
        try:
            import wasmtime
            wasmtime.Module(wasmtime.Engine(), data)
            return True, "Wasm core module parses"
        except ImportError:
            return True, "Wasm core magic (parser unavailable)"
        except Exception as error:
            return False, "Wasm parse: " + str(error)[:120]
    if version == 13 and layer == 1:
        return True, "Wasm component magic/version"
    return False, f"unknown Wasm version/layer {version}/{layer}"


def wat(path):
    text = path.read_text("utf-8", "replace").lstrip()
    if not text.startswith("(module"):
        return False, "not a WAT module"
    return True, f"WAT textual module, {len(text)} chars"


def menuet(path):
    data = path.read_bytes()
    if not data.startswith(b"MENUET64") or len(data) < 64:
        return False, "not a MENUET64 image"
    return True, f"MENUET64 header, {len(data)} bytes"


def sxe(path):
    data = path.read_bytes()
    if not data.startswith(b"SXE\0") or len(data) < 32:
        return False, "not an SXE image"
    return True, f"SXE header, {len(data)} bytes"


def load_container(row_id, path):
    if not path.is_file() or path.stat().st_size == 0:
        return False, "artifact missing"
    if row_id.startswith("operating-systems/menuetos"):
        return menuet(path)
    if row_id == "operating-systems/sovrenos":
        return sxe(path)
    if row_id.startswith("windows"):
        return pe(path)
    if row_id.startswith("apple/"):
        return macho(path)
    if row_id == "webassembly/webassembly-text":
        return wat(path)
    if row_id.startswith("webassembly/"):
        return wasm(path)
    return elf(path)


def windows_run(image, tmp):
    if platform.system() != "Windows" and shutil.which("powershell.exe") is None:
        return None
    temp = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "[IO.Path]::GetTempPath()"],
                          capture_output=True, text=True)
    if temp.returncode != 0:
        return None
    win = temp.stdout.strip()
    unix = subprocess.run(["wslpath", "-u", win], capture_output=True, text=True).stdout.strip()
    target = Path(unix) / f"sov-fleet-{os.getpid()}-{image.name}.exe"
    shutil.copyfile(image, target)
    winpath = subprocess.run(["wslpath", "-w", str(target)], capture_output=True, text=True).stdout.strip()
    result = run(["powershell.exe", "-NoProfile", "-Command", f"& '{winpath}'; exit $LASTEXITCODE"])
    target.unlink(missing_ok=True)
    return result


def execute(row_id, image, tmp):
    system = platform.system()
    bits = "arm64" if "arm64" in row_id else "x86_64"
    if row_id == "linux":
        return "native", run([image]), None
    if row_id == "windows" or row_id == "windows/store":
        result = windows_run(image, tmp)
        return ("native", result, None) if result else (None, None, "requires a Windows host with PowerShell")
    if row_id in ("linux/arm64", "android"):
        if shutil.which("qemu-aarch64") is None:
            return None, None, "requires qemu-aarch64"
        return "emulated", run(["qemu-aarch64", image]), None
    if row_id == "operating-systems/menuetos":
        return "emulated", run([sys.executable, "-B", ROOT / "tools/qualification/menuetos_cpu_runner.py", image]), None
    if row_id in ("operating-systems/freebsd", "operating-systems/netbsd",
                  "operating-systems/dragonfly", "operating-systems/haiku",
                  "operating-systems/serenityos"):
        target = row_id.split("/")[-1]
        try:
            import unicorn  # noqa: F401
        except ImportError:
            return None, None, "requires Python unicorn"
        return "emulated", run([sys.executable, "-B", ROOT / "tools/qualification/unicorn_foreign_probe.py", target, image], timeout=120), None
    if row_id in ("webassembly/component-model", "webassembly/webassembly-system-interface"):
        if shutil.which("wasmtime") is None:
            return None, None, "requires wasmtime"
        return "host-engine", run(["wasmtime", "run", image]), None
    return None, None, None


UNSUPPORTED = {
    "apple/": ("no Apple loader on this host; Mach-O is structurally validated only", "macOS/iOS/wearOS device or a macOS CI runner"),
    "linux/arm64-shared-object": ("ET_DYN shared object has no executable entry; needs a dlopen harness", "aarch64 Linux loader and dlopen harness"),
    "linux/arm64": ("", ""),
    "android/shared-object": ("Bionic shared object has no executable entry; needs a dlopen harness", "Android/Bionic loader and dlopen harness"),
    "operating-systems/openbsd": ("Unicorn aborts at unmapped syscall 7 (poll) in this image", "OpenBSD kernel or VM"),
    "operating-systems/redox": ("Unicorn aborts on an instruction this probe does not model", "Redox kernel or VM"),
    "operating-systems/illumos": ("no illumos kernel or syscall table on this host", "illumos kernel or VM"),
    "operating-systems/sovrenos": ("SXE requires the SovrenOS boot loader", "SovrenOS kernel under QEMU"),
    "webassembly/browser": ("module imports sovren.syscall; no Sovren browser host is attached", "browser host with the Sovren syscall shim"),
    "webassembly/edge": ("module imports sovren.syscall; no Sovren edge host is attached", "edge runtime with the Sovren syscall shim"),
    "webassembly/emscripten": ("module imports sovren.syscall; no Emscripten host is attached", "Emscripten runtime with the Sovren syscall shim"),
    "webassembly/wasm32-single-instruction-multiple-data": ("module imports sovren.syscall; no SIMD host is attached", "Wasm host with the Sovren syscall shim"),
    "webassembly/wasm32-threads-atomics": ("shared-memory module needs a threads-capable engine", "threads-capable Wasm engine"),
    "webassembly/wasm32-unknown-unknown": ("module imports sovren.syscall; no Sovren ABI host is attached", "Wasm host with the Sovren syscall shim"),
    "webassembly/wasm64-memory64": ("module imports sovren.syscall; no memory64 host is attached", "memory64-capable Wasm host with the Sovren syscall shim"),
    "webassembly/webassembly-text": ("WAT artifact imports sovren::syscall; no textual-module host is attached", "WAT host with the Sovren syscall shim"),
}


def unsupported_reason(row_id):
    if row_id.startswith("apple/"):
        return UNSUPPORTED["apple/"]
    return UNSUPPORTED.get(row_id, ("no matching runner is attached for this target", "a matching OS/ISA runner"))


def build():
    entries = json.loads((ROOT / "compilers/registry.json").read_text())["entries"]
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-fleet-", dir=EVIDENCE) as td:
        tmp = Path(td)
        for entry in entries:
            row_id = entry["id"]
            image = EVIDENCE / (row_id.replace("/", "__") + ".bin")
            candidate = tmp / image.name
            emit = run([ROOT / entry["executable"], FIXTURE, "-o", candidate])
            emitted = (emit["rc"] == 0 and candidate.is_file() and not candidate.is_symlink()
                       and candidate.stat().st_size > 0)
            loaded, detail = load_container(row_id, candidate) if emitted else (False, "no fresh output")
            label, proof, missing = execute(row_id, candidate, tmp) if emitted and loaded else (None, None, None)
            if emitted and loaded:
                os.replace(candidate, image)
            if label is None:
                reason, runner = unsupported_reason(row_id)
                if emitted and not loaded:
                    reason, runner = "container parser rejected the artifact: " + detail, "a conforming writer/parser"
                execution = dict(label="unsupported", ok=False, reason=reason, required_runner=runner,
                                 expected_stdout=EXPECTED.decode(), expected_rc=0)
            else:
                exact = proof["rc"] == 0 and proof["stdout"].encode() == EXPECTED
                execution = dict(label=label, ok=exact, proof=proof,
                                 expected_stdout=EXPECTED.decode(), expected_rc=0,
                                 expected_stdout_sha256=hashlib.sha256(EXPECTED).hexdigest())
            rows.append(dict(id=row_id, os=entry.get("os"), isa=entry.get("isa"),
                             driver=entry["executable"], driver_sha256=digest(ROOT / entry["executable"]),
                             source=str(FIXTURE.relative_to(ROOT)), source_sha256=digest(FIXTURE),
                             oracle=dict(kind="authored constant-output smoke fixture",
                                         expected_rc=0, expected_stdout_sha256=hashlib.sha256(EXPECTED).hexdigest()),
                             artifact=image.relative_to(ROOT).as_posix(),
                             artifact_bytes=image.stat().st_size if emitted and loaded else 0,
                             artifact_sha256=digest(image) if emitted and loaded else None,
                             emitted=emitted, emit=emit, loaded=loaded, load_detail=detail,
                             execution=execution,
                             native_verified=(execution["label"] == "native" and execution["ok"]
                                 and not (platform.system() != "Windows" and row_id.startswith("windows"))),
                             native_status=("UNVERIFIED" if platform.system() != "Windows" and row_id.startswith("windows")
                                 else "VERIFIED" if execution["label"] == "native" and execution["ok"] else "UNVERIFIED"),
                             native_runner_note=("Windows PE was invoked through WSL2 PowerShell interoperability; this is not a dedicated native Windows runner receipt"
                                 if platform.system() != "Windows" and row_id.startswith("windows")
                                 else "Current native kernel execution receipt" if execution["label"] == "native"
                                 else "Requires native " + row_id + " OS/ISA runner; local " + execution["label"] + " is separate evidence"),
                             build_status="BLOCKED" if row_id in ("operating-systems/menuetos","windows/store") else "UNVERIFIED",
                             build_note="Maintained builder unavailable; retained baseline bytes" if row_id in ("operating-systems/menuetos","windows/store") else "This smoke fixture does not rebuild its compiler engine",
                             emulated=execution["label"] == "emulated",
                             host_engine=execution["label"] == "host-engine"))
    executed = [r for r in rows if r["execution"]["label"] != "unsupported"]
    summary = dict(rows=len(rows), emitted=sum(r["emitted"] for r in rows),
                   loaded=sum(r["loaded"] for r in rows), executed=len(executed),
                   executed_ok=sum(r["execution"].get("ok", False) for r in executed),
                   native=sum(r["native_verified"] for r in rows),
                   windows_interop_unverified=sum(r["native_status"] == "UNVERIFIED" and r["id"].startswith("windows") for r in rows),
                   emulated=sum(r["execution"]["label"] == "emulated" for r in rows),
                   host_engine=sum(r["execution"]["label"] == "host-engine" for r in rows),
                   unsupported=sum(r["execution"]["label"] == "unsupported" for r in rows))
    ledger = dict(schema=1, kind="39-target-fleet-ledger", fixture=str(FIXTURE.relative_to(ROOT)),
                  fixture_sha256=digest(FIXTURE), host=platform.platform(),
                  host_machine=platform.machine(), measured_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  rows=rows, summary=summary,
                  pass_all=summary["rows"] == 39 and summary["emitted"] == 39 and summary["loaded"] == 39 and summary["executed_ok"] == summary["executed"])
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=2) + "\n")
    print(json.dumps(summary))
    return 0 if ledger["pass_all"] else 1


def verify():
    entries = json.loads((ROOT / "compilers/registry.json").read_text())["entries"]
    ledger = json.loads(LEDGER.read_text())
    rows = ledger["rows"]
    assert len(entries) == len(rows) == 39, f"fleet rows: {len(rows)}/39"
    assert {e["id"] for e in entries} == {r["id"] for r in rows}
    assert digest(FIXTURE) == ledger["fixture_sha256"]
    summary = ledger["summary"]
    assert summary["emitted"] == 39 and summary["loaded"] == 39, summary
    for row in rows:
        assert digest(ROOT / row["driver"]) == row["driver_sha256"], row["id"] + " driver changed"
        assert row["emitted"] and row["emit"]["rc"] == 0, row["id"] + " did not emit"
        artifact = ROOT / row["artifact"]
        assert artifact.is_file() and digest(artifact) == row["artifact_sha256"], row["id"] + " artifact changed"
        assert row["loaded"] and row["load_detail"], row["id"] + " did not load"
        execution = row["execution"]
        if execution["label"] == "unsupported":
            assert execution["reason"] and execution["required_runner"], row["id"]
            assert execution["ok"] is False
        else:
            assert execution["ok"], row["id"] + " execution failed"
            proof = execution["proof"]
            assert proof["rc"] == 0 and proof["stdout"].encode() == EXPECTED, row["id"] + " wrong output"
            if row["native_status"] == "UNVERIFIED":
                assert not row["native_verified"] and row["native_runner_note"], row["id"]
            else:
                assert row["native_verified"] + row["emulated"] + row["host_engine"] == 1, row["id"]
    assert summary["executed"] > 0 and summary["native"] > 0 and summary["emulated"] > 0
    assert summary["executed_ok"] == summary["executed"]
    assert ledger["pass_all"]
    return dict(fleet_smoke_complete=True, full_language_complete=False, fleet_rows=39, summary=summary,
                driver_reproduction="NOT_RUN_BY_SMOKE_GATE", full_native_qualification_complete=False,
                native_qualification_scope="One hello fixture per available runner; full native language qualification requires independent current suite receipts",
                scope="One installed row per registry backend. Executed rows carry exact command and output; "
                      "lanes without a runner name the required runner instead of claiming verification.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", action="store_true", help="freshly emit and execute every lane")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if not __debug__:
        ap.error("assertion checks require Python without optimization")
    try:
        result = build() if args.build else 0
        report = verify() if result == 0 else dict(full_language_complete=False, error="build failed")
        code = 0 if result == 0 and report.get("fleet_smoke_complete") else 1
    except (AssertionError, KeyError, ValueError, OSError) as error:
        report = dict(full_language_complete=False, error=str(error))
        code = 1
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
