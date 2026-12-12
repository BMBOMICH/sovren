"""Fresh-process evidence utilities. No result is reused as a build cache."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
try:
    import resource
except ImportError:
    resource = None
import signal
import subprocess
import tempfile
import time
from sweep_receipts import NONCE_ENV

ROOT = Path(__file__).resolve().parents[2]
COMPILERS = ("compilers/linux/compiler", "compilers/linux/arm64/compiler.arm64")
INPUTS = (*COMPILERS, "tools/fast/native_core.sov", "tools/fast/native_core_arm64.sov",
          "tools/fast/rt.sov", "tools/fast/rt_arm64.sov")
LIMIT = 1024 * 1024 * 1024

def constrain():
    def terminated(signum, frame):
        raise SystemExit(124)
    signal.signal(signal.SIGTERM, terminated)
    if resource is None:
        from native_windows import memory_job
        global _memory_job
        _memory_job = memory_job()
    else:
        # OpenBSD exposes no RLIMIT_AS; the native fleet still bounds the run
        # with RLIMIT_CORE and the per-check watchdog rather than inventing a
        # ceiling the kernel does not implement.
        if hasattr(resource, "RLIMIT_AS"):
            soft, hard = resource.getrlimit(resource.RLIMIT_AS)
            wanted = LIMIT if hard == resource.RLIM_INFINITY else min(LIMIT, hard)
            if soft == resource.RLIM_INFINITY or soft > wanted:
                try:
                    resource.setrlimit(resource.RLIMIT_AS, (wanted, hard))
                except (OSError, ValueError):
                    # Darwin exposes RLIMIT_AS but rejects lowering it for
                    # some processes. The per-check watchdog still applies.
                    pass
        if hasattr(resource, "RLIMIT_CORE"):
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def pins(paths=INPUTS):
    result = {p: sha((ROOT / p).read_bytes()) for p in paths}
    # The authored grammar is authoritative input. The renderer-owned block
    # depends on this report, so exclude only that block to avoid a hash cycle.
    import re
    grammar = (ROOT / "docs/SYNTAX.md").read_bytes()
    begin, end = b"<!-- FINAL-EVIDENCE:BEGIN -->", b"<!-- FINAL-EVIDENCE:END -->"
    if grammar.count(begin) != grammar.count(end) or grammar.count(begin) > 1:
        raise ValueError("invalid generated grammar evidence boundaries")
    grammar = re.sub(re.escape(begin) + rb".*?" + re.escape(end), b"", grammar, flags=re.S)
    result["@syntax-authority"] = sha(grammar.rstrip() + b"\n")
    library = sorted((ROOT / "library").rglob("*.sov"))
    inventory = "\\n".join(p.relative_to(ROOT).as_posix() + ":" + sha(p.read_bytes()) for p in library)
    result["@library-tree"] = sha(inventory.encode())
    for p in ("bin/sov.py", "bin/sov", "sov", "install.sh", "install.ps1",
              "release-files.json", "library/stdlib.lock", "library/registry.json",
              "compilers/registry.json", "tests/conformance/full_language_cases.json",
              "tools/fast/fixtures/rollout_hello.sov",
              "tools/verification/fixtures/sovrenos/inputs.tar.xz"):
        result[p] = sha((ROOT / p).read_bytes())
    registry = json.loads((ROOT / "compilers/registry.json").read_bytes())
    drivers = {e.get("executable") for e in registry["entries"]}
    for entry in registry["entries"]:
        drivers.update(row.get("path") for row in entry.get("native_host_executables", []))
    release = json.loads((ROOT / "release-files.json").read_bytes())
    drivers.update(release["files"])
    drivers.update(("sovren-assembler/sa","sovren-assembler/sa.asm","compilers/linux/arm64/compiler.hosted"))
    for name in sorted(n for n in drivers if n):
        path = ROOT / name
        result[name] = sha(path.read_bytes()) if path.is_file() else "MISSING"
    audit = []
    for base in ("tools/verification", "tools/release", "tools/fast", "tests", "bin"):
        for p in sorted((ROOT / base).rglob("*")):
            if p.is_file() and not {"evidence", "__pycache__"}.intersection(p.parts) and (
                    base == "tests" or p.suffix in (".py", ".sh", ".sov", ".c", ".S", ".json", ".in", ".h", ".md")):
                audit.append(p.relative_to(ROOT).as_posix() + ":" + sha(p.read_bytes()))
    # Target bridges are authored outside tools/fast; include their actual
    # sources, not only the emitted driver and a historical bridge receipt.
    for p in sorted((ROOT / "tools").glob("native_*")):
        if p.is_file() and p.suffix in (".c", ".S", ".h"):
            audit.append(p.relative_to(ROOT).as_posix() + ":" + sha(p.read_bytes()))
    for workflow in sorted((ROOT / ".github/workflows").glob("*.yml")):
        audit.append(workflow.relative_to(ROOT).as_posix() + ":" + sha(workflow.read_bytes()))
    for name in ("bootstrap.sh", "tools/install_local.py", "tools/release_pins.py",
                 "tools/legacy_suite.py", "tools/p0_gate.py", "tools/p0_reduce.py",
                 "tools/registry_refresh.py", "tools/p2_syntax_fuzz.c", "tools/native_syntax.c",
                 "tools/rebuild_fleet.py", "tools/fleet_gate.py"):
        audit.append(name + ":" + sha((ROOT / name).read_bytes()))
    result["@verification-sources"] = sha("\\n".join(audit).encode())
    return result

def run(command, cwd=ROOT, env=None, timeout=15):
    start = time.monotonic()
    try:
        if os.name == "nt":
            from native_windows import run as windows_run
            result = windows_run(command)
            return dict(result, seconds=round(time.monotonic() - start, 6))
        import shutil
        if shutil.which("timeout"):
            p = subprocess.run(["timeout", "-k", "2s", f"{timeout}s", *map(str, command)],
                               cwd=cwd, env=env, capture_output=True, timeout=timeout+3)
        else:
            # BSD/macOS do not ship GNU timeout. Kill the fresh process group.
            process = subprocess.Popen(list(map(str, command)), cwd=cwd, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
            try:
                stdout, stderr = process.communicate(timeout=timeout)
                p = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate(timeout=2)
                p = subprocess.CompletedProcess(command, 124, stdout, stderr)
        return {"rc": p.returncode, "stdout": p.stdout.decode("utf-8", "replace"),
                "stderr": p.stderr.decode("utf-8", "replace"),
                "seconds": round(time.monotonic() - start, 6)}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"rc": 125, "stdout": "", "stderr": str(exc),
                "seconds": round(time.monotonic() - start, 6)}

def report(kind, rows, output, before, *,
           execution_scope="x86-64 WSL/Linux; ARM64 only where an explicit QEMU runner is recorded",
           **extra):
    after = pins()
    drift = before != after
    passed = sum(r.get("passed") is True for r in rows)
    result = dict(schema=1, kind=kind, input_sha256=before, input_drift=drift,
                  session_nonce=os.environ.get(NONCE_ENV),
                  rows=rows, total=len(rows), passed=passed,
                  pass_all=bool(rows) and passed == len(rows) and not drift,
                  memory_limit_bytes=LIMIT, process_timeout_seconds=15,
                  execution_scope=execution_scope, **extra)
    if output:
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as temp:
            pending = Path(temp.name)
            try:
                json.dump(result, temp, indent=2, sort_keys=True)
                temp.write("\n")
                temp.close()
                pending.replace(output)
            finally:
                pending.unlink(missing_ok=True)
    for row in rows:
        if row.get("passed") is not True:
            print("FAIL " + json.dumps(row, sort_keys=True)[:1800], flush=True)
    print(f"{kind}: {result['passed']}/{len(rows)}" + (" INPUT DRIFT" if drift else ""), flush=True)
    return 0 if result["pass_all"] else 1
