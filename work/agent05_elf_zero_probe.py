from __future__ import annotations

import hashlib
import json
import platform
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/verification"))
from security_cet import inspect


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=180, check=True)


cc = ROOT / "compilers/linux/compiler"
core = ROOT / "tools/fast/native_core.sov"
with tempfile.TemporaryDirectory(prefix="agent05-elf-zero-") as td:
    d = Path(td)
    g1, g2 = d / "compiler.g1", d / "compiler.g2"
    run([str(cc), str(core), "-o", str(g1), "--unsafe", "--allow-fs"])
    run([str(g1), str(core), "-o", str(g2), "--unsafe", "--allow-fs"])
    assert g1.read_bytes() == g2.read_bytes(), "candidate compiler did not reach a byte fixed point"
    cases = {
        "zero": ("main:\n    return 0\n", b""),
        "hello": ("main:\n    print 42\n    return 0\n", b"42\n"),
        "mutable": ("counter: 0\nstep x:\n    counter: counter + x\n    return counter\nmain argc argv:\n    print step(argc)\n    return 0\n", b"1\n"),
    }
    rows = {}
    for name, (source, expected_stdout) in cases.items():
        src, image = d / f"{name}.sov", d / name
        src.write_text(source)
        build = run([str(g2), str(src), "-o", str(image)])
        proof = inspect(image)
        execution = run([str(image)])
        assert execution.stdout == expected_stdout, (name, execution.stdout)
        phdrs = run(["readelf", "-lW", str(image)]).stdout.decode()
        assert "GNU_PROPERTY" in phdrs and "GNU_STACK" in phdrs, phdrs
        rows[name] = {
            "source_sha256": sha(src), "image_sha256": sha(image), "bytes": image.stat().st_size,
            "compiler_sha256": sha(g2), "compiler_exit": build.returncode,
            "inspect": proof, "expected_stdout_sha256": hashlib.sha256(expected_stdout).hexdigest(),
            "observed_stdout_sha256": hashlib.sha256(execution.stdout).hexdigest(),
            "execution_exit": execution.returncode, "program_headers": phdrs,
        }
    git = ["git", "-c", f"safe.directory={ROOT}"]
    status = subprocess.run([*git, "status", "--porcelain"], cwd=ROOT, capture_output=True, check=True).stdout.decode()
    diff = subprocess.run([*git, "diff", "--binary"], cwd=ROOT, capture_output=True, check=True).stdout
    receipt = {
        "schema": 1, "name": "elf-zero-return-cet-source-rebuild", "measured_utc": datetime.now(timezone.utc).isoformat(),
        "commit": subprocess.run([*git, "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip(),
        "branch": subprocess.run([*git, "branch", "--show-current"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip(),
        "dirty_state": status, "dirty_diff_sha256": hashlib.sha256(diff).hexdigest(),
        "sources": {"compiler_seed": sha(cc), "native_core": sha(core)},
        "commands": {
            "generation1": [str(cc), str(core), "-o", "<tmp>/compiler.g1", "--unsafe", "--allow-fs"],
            "generation2": ["<tmp>/compiler.g1", str(core), "-o", "<tmp>/compiler.g2", "--unsafe", "--allow-fs"],
            "generation_fixed_point": g1.read_bytes() == g2.read_bytes(),
        },
        "runner": {"os": platform.platform(), "kernel": platform.release(), "machine": platform.machine()},
        "cases": rows,
        "limits": ["PT_GNU_PROPERTY and CET bits are structural; physical IBT/SHSTK enforcement is not established by this run."],
    }
out = Path("/mnt/c/Users/Elxan/Documents/Codex/sovren-completion-2026-11-30/evidence/agent-05/receipts/elf-zero-return-cet-source-rebuild.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps({"passed": True, "receipt": str(out), "cases": {k: v["inspect"] for k, v in rows.items()}}, indent=2))
