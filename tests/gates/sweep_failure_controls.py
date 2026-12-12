#!/usr/bin/env python3
"""Exercise the production sweep coordinator with real bounded synthetic child processes."""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/verification"))
import full_sweep

COMPILER = "compilers/linux/compiler"
PIN = "b" * 64
INPUTS = {COMPILER: PIN}
NORMAL = """import json, os, pathlib, signal, sys
p = pathlib.Path(sys.argv[-1])
name = sys.argv[1]
session = os.environ.get('SOVREN_VERIFICATION_SESSION')
d = dict(schema=1, kind='fixture', execution_scope='synthetic child', input_drift=False,
         input_sha256={'compilers/linux/compiler':'b'*64}, session_nonce=session,
         pass_all=True, passed=1, total=1, rows=[{'name':'oracle','passed':True}],
         compiler_sha256='b'*64)
if name == 'empty':
    d.update(rows=[],total=0,passed=0)
elif name == 'known-failure':
    d.update(rows=[{'name':'oracle','passed':False}],passed=0)
elif name == 'fabricated':
    d = {'pass_all':True}
elif name == 'stale':
    d.update(session_nonce='old')
elif name == 'wrong-compiler':
    d.update(compiler_sha256='c'*64)
elif name == 'unsupported':
    d.update(pass_all=False,passed=0,rows=[{'name':'target','passed':False,'status':'unsupported'}])
elif name == 'wrong-population':
    d.update(total=3)
elif name == 'wrong-pins':
    d.update(input_sha256={'compilers/linux/compiler':'a'*64})
if name == 'no-output':
    sys.exit(0)
if name == 'partial-json':
    p.write_bytes(b'{"pass_all": tr')
    sys.exit(0)
p.write_text(json.dumps(d))
if name == 'killed':
    os.kill(os.getpid(),signal.SIGKILL)
sys.exit(1 if name in {'unsupported','child-failed'} else 0)
"""


def one(case, root, expected, *, focus=False, omit=False, drift=False):
    command = [sys.executable, "-B", "-c", NORMAL, case, "--compiler", COMPILER]
    if case == "timeout":
        command = ["timeout", "-k", "0.1s", "0.15s", sys.executable, "-c", "import time; time.sleep(30)"]
    checks = [] if omit else [dict(id="synthetic", command=command, json_output=True)]
    out = root / (case + ".json")
    argv = ["full_sweep.py", "--output", str(out), "--raw-dir", str(root / (case + "-raw"))]
    if focus:
        argv.extend(["--only", "synthetic"])
    log = io.StringIO()
    snapshots = iter((INPUTS, {COMPILER: "a"*64} if drift else INPUTS))
    with (patch.object(full_sweep, "plan", lambda: checks),
          patch.object(full_sweep, "pins", lambda: next(snapshots)),
          patch.object(sys, "argv", argv), redirect_stdout(log)):
        try:
            code = full_sweep.main()
        except SystemExit as error:
            code = error.code
    report = json.loads(out.read_bytes()) if out.exists() else None
    released = bool(report and report["pass_all"])
    ok = (code == expected if not omit else isinstance(code, str) and "empty sweep population" in code)
    passed = ok and released == (expected == 0 and not omit)
    return {"name": case, "passed": passed, "status": code, "expected_status": expected,
            "report": report, "overview": log.getvalue(), "argv": argv}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--raw-dir", type=Path)
    args = p.parse_args()
    cases = [("success", 0, {}), ("focus", 2, {"focus": True}), ("drift", 1, {"drift": True}),
             ("missing-population", 1, {"omit": True})]
    cases.extend((name, 1, {}) for name in (
        "empty", "known-failure", "fabricated", "stale", "wrong-compiler", "unsupported",
        "wrong-population", "wrong-pins", "no-output", "partial-json", "killed", "child-failed", "timeout"))
    if args.raw_dir:
        args.raw_dir.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="sov-m07-") as td:
        raw = args.raw_dir or Path(td)
        rows = [one(case, raw, expect, **flags) for case, expect, flags in cases]
    result = {"scope": "bounded synthetic checks; exercises actual full_sweep child-launch and receipt handling",
              "source_sha256": {
                  n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest()
                  for n in ("tools/verification/full_sweep.py", "tools/verification/sweep_receipts.py",
                            "tests/gates/sweep_failure_controls.py")},
              "rows": rows, "passed": sum(r["passed"] for r in rows), "total": len(rows),
              "pass_all": all(r["passed"] for r in rows)}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{result['passed']}/{result['total']} coordinator controls passed")
    return 0 if result["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
