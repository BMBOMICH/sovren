#!/usr/bin/env python3
"""Run production rebuild entry points against fresh, faulting compiler fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
TOOL = "tools/rebuild_fleet.py"
EMITTERS = "tests/gates/rebuild_fleet.py"
OLD = b"original installed bytes\n"
NEW = b"new artifact with a complete payload\n"
EMITTER = '''#!/usr/bin/env python3
import json
from pathlib import Path
import sys

r = Path.cwd()
mode = (r / "mode").read_text()
source, output = Path(sys.argv[1]), Path(sys.argv[3])
with (r / "steps.jsonl").open("a") as log:
    log.write(json.dumps(dict(kind="sample", argv=sys.argv)) + "\\n")
if source.name == "hello.sov" and mode == "emitter-smoke-fails":
    output.write_bytes(b"incomplete")
    sys.exit(6)
if source.name == "hello.sov" and mode == "emitter-smoke-missing":
    sys.exit(0)
output.write_bytes(b"object:" + source.read_bytes())
'''
COMPILER = '''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time

r = Path.cwd()
mode = (r / "mode").read_text()
source, output = Path(sys.argv[1]), Path(sys.argv[3])
second = output.name.endswith("b")
new = b"new artifact with a complete payload\\n"

def log(**fields):
    with (r / "steps.jsonl").open("a") as f:
        f.write(json.dumps(fields) + "\\n")

def done(status, data=None):
    if data is not None:
        output.write_bytes(data)
    log(kind="exit", exit=status, output=output.name, bytes_hex=None if data is None else data.hex())
    sys.exit(status)

log(kind="compiler", argv=sys.argv, mode=mode, mode_bits=stat.S_IMODE(output.parent.stat().st_mode),
    output_existed=output.exists())
if mode == "first-fails" and not second:
    done(7)
if mode == "first-missing" and not second:
    done(0)
if second:
    if mode == "second-fails":
        done(9)
    if mode == "second-missing":
        done(0)
    if mode == "empty-output":
        done(0, b"")
    if mode == "partial-write":
        done(28, new[:8])
    if mode == "short-success":
        done(0, new[:8])
    if mode == "killed":
        output.write_bytes(new[:8])
        log(kind="signal", signum=signal.SIGKILL, bytes_hex=new[:8].hex())
        os.kill(os.getpid(), signal.SIGKILL)
    if mode == "timeout":
        output.write_bytes(new[:8])
        log(kind="timeout", bytes_hex=new[:8].hex())
        time.sleep(60)
    if mode == "leaked-child":
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        done(0, new)
    if mode == "symlink-output":
        output.symlink_to(r / "mode")
        done(0)
    if mode == "fifo-output":
        os.mkfifo(output)
        done(0)
    if mode == "different" or (mode == "mixed-batch" and source.name == "bad.sov"):
        done(0, new[::-1])
if mode.startswith("emitter-"):
    if mode == "emitter-unstable" and second:
        done(0, (r / "emitter").read_bytes() + b"# unstable\\n")
    done(0, (r / "emitter").read_bytes())
done(0, new)
'''


CASES = {
    "stable": (0, "rebuilt=1", 2),
    "different": (1, "UNSTABLE", 2),
    "second-fails": (1, "COMPILE-FAIL exit 9", 2),
    "first-fails": (1, "COMPILE-FAIL exit 7", 1),
    "second-missing": (1, "MISSING-OUTPUT", 2),
    "first-missing": (1, "MISSING-OUTPUT", 1),
    "empty-output": (1, "EMPTY-OUTPUT", 2),
    "timeout": (1, "TIMEOUT", 2),
    "partial-write": (1, "COMPILE-FAIL exit 28", 2),
    "short-success": (1, "UNSTABLE", 2),
    "killed": (1, "COMPILE-FAIL exit -9", 2),
    "leaked-child": (1, "LEAKED-CHILD", 2),
    "symlink-output": (1, "INVALID-OUTPUT", 2),
    "fifo-output": (1, "INVALID-OUTPUT", 2),
    "mixed-batch": (1, "no files promoted", 4),
    "empty-registry": (1, "empty or invalid registry", 0),
    "no-recipe": (1, "no source/executable recipe", 0),
    "pack-protected": (1, "requires a target-specific pack recipe", 0),
    "duplicate-target": (1, "duplicate destination", 0),
    "emitter-stable": (0, "1 installed", 2),
    "emitter-unstable": (1, "UNSTABLE", 2),
    "emitter-smoke-fails": (1, "COMPILE-FAIL exit 6", 2),
    "emitter-smoke-missing": (1, "MISSING-OUTPUT", 2),
    "emitter-empty": (1, "empty experimental Linux emitter suite", 0),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    st = path.stat()
    return dict(sha256=digest(path.read_bytes()), inode=st.st_ino, device=st.st_dev,
                bytes=st.st_size, mtime_ns=st.st_mtime_ns, mode=st.st_mode & 0o777)


def fixture(root, case):
    for rel in (TOOL, EMITTERS):
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    compiler = root / "compilers/linux/compiler"
    compiler.parent.mkdir(parents=True)
    compiler.write_bytes(COMPILER.encode())
    compiler.chmod(0o755)
    (root / "mode").write_text(case)
    (root / "emitter").write_bytes(EMITTER.encode())
    destinations = []
    entries = []
    if case.startswith("emitter-"):
        if case != "emitter-empty":
            folder = compiler.parent / "experimental"
            folder.mkdir()
            (folder / "compiler.sov").write_text("fixture source\n")
            destinations.append(folder / "compiler")
    else:
        if case != "empty-registry":
            for name in (("good", "bad") if case == "mixed-batch" else ("good",)):
                source = root / f"{name}.sov"
                source.write_text(f"synthetic source for {name}\n")
                output = root / "compilers/test" / name
                output.parent.mkdir(exist_ok=True)
                destinations.append(output)
                entries.append(dict(id=name, source=source.relative_to(root).as_posix(),
                                    executable=output.relative_to(root).as_posix()))
            if case == "duplicate-target":
                entries.append(dict(entries[0], id="dup"))
            if case == "pack-protected":
                entries[0]["driver_pack"] = {"path": "protected.pack"}
            if case == "no-recipe":
                entries[0]["source"] = None
        (root / "compilers/registry.json").write_text(json.dumps({"entries": entries}) + "\n")
    for path in destinations:
        path.write_bytes(OLD)
        path.chmod(0o715)
    return compiler, destinations


def run_case(case, expected, artifacts):
    status, marker, calls = expected
    with tempfile.TemporaryDirectory(prefix=f"sov-m04-{case}-") as temp:
        root = Path(temp)
        # The scripts derive ROOT from __file__; no production paths are patched.
        compiler, destinations = fixture(root, case)
        scratch = root / "scratch"
        scratch.mkdir(mode=0o700)
        before = [identity(path) for path in destinations]
        legacy = EMITTERS if case.startswith("emitter-") else TOOL
        command = [sys.executable, "-B", str(root / legacy), "--timeout", "1.5"]
        if legacy == EMITTERS:
            command.append("--install")
        proc = subprocess.run(command, cwd=root, capture_output=True,
                              env=dict(os.environ, TMPDIR=str(scratch)), timeout=15)
        after = [identity(path) for path in destinations]
        event_path = root / "steps.jsonl"
        raw_steps = event_path.read_bytes() if event_path.is_file() else b""
        steps = [json.loads(line) for line in raw_steps.splitlines()]
        builds = [event for event in steps if event["kind"] == "compiler"]
        outputs = [event["argv"][-1] for event in builds]
        expected_data = EMITTER.encode() if case == "emitter-stable" else NEW
        atomic = (len(after) == len(before) == 1 and after[0]["inode"] != before[0]["inode"]
                  and after[0]["device"] == before[0]["device"] and after[0]["mode"] == 0o755)
        safe = ((atomic and destinations[0].read_bytes() == expected_data) if status == 0 else before == after)
        clean = not any(scratch.iterdir()) and not list(root.rglob(".fleet-rebuild-*"))
        fresh = (len(builds) == calls == len(set(outputs))
                 and all(not b["output_existed"] for b in builds)
                 and all(b["mode_bits"] == 0o700 for b in builds if legacy == TOOL))
        rows = [dict(path=dest.relative_to(root).as_posix(), before=a, after=b)
                for dest, a, b in zip(destinations, before, after)]
        result = dict(case=case, command=command, rc=proc.returncode, expected_rc=status,
                      stdout=proc.stdout.decode("utf-8", "replace"), stderr=proc.stderr.decode("utf-8", "replace"),
                      expected_diagnostic=marker, synthetic_compiler_sha256=digest(compiler.read_bytes()),
                      artifacts=rows, steps=steps, scratch_clean=clean, fresh_paths=fresh,
                      destination_ok=safe,
                      passed=proc.returncode == status and marker.encode() in proc.stdout and safe and clean and fresh)
        if artifacts:
            out = artifacts / case
            out.mkdir(parents=True, exist_ok=True)
            for name, data in (("stdout", proc.stdout), ("stderr", proc.stderr), ("steps.jsonl", raw_steps),
                               ("fixture-compiler", compiler.read_bytes()), ("emitter", EMITTER.encode())):
                (out / name).write_bytes(data)
            for i, dest in enumerate(destinations):
                (out / f"before-{i}.bin").write_bytes(OLD)
                (out / f"after-{i}.bin").write_bytes(dest.read_bytes())
            for p in root.glob("*.sov"):
                shutil.copyfile(p, out / p.name)
            registry = root / "compilers/registry.json"
            if registry.is_file():
                shutil.copyfile(registry, out / "registry.json")
            result["raw_sha256"] = {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())}
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--artifacts", type=Path, help="directory for raw fixtures and byte oracles")
    a = parser.parse_args()
    if os.name != "posix":
        parser.error("requires POSIX signals and filesystem semantics")
    rows = [run_case(case, expected, a.artifacts) for case, expected in CASES.items()]
    passed = sum(row["passed"] for row in rows)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    report = dict(schema=1, kind="fleet-rebuild-negative-controls", revision=revision,
                  python=sys.version, python_sha256=digest(Path(sys.executable).read_bytes()), host=platform.platform(),
                  input_sha256={p: digest((ROOT / p).read_bytes()) for p in (TOOL, EMITTERS, Path(__file__).relative_to(ROOT).as_posix())},
                  rows=rows, total=len(CASES), passed=passed, pass_all=passed == len(CASES))
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(total=len(CASES), passed=passed, pass_all=report["pass_all"],
                          failed=[r for r in rows if not r["passed"]])))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
