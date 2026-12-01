#!/usr/bin/env python3
"""Canonical 82-workload corpus: 64 executed images plus 18 matching refusals.

The historical 82-file inventory is not recoverable byte-for-byte: its fragment
provider (inc/*.sov) and the frozen reference compiler are gone.  This corpus
is therefore a documented reconstruction over retained, canonical sources:

  executed (64) = every tests/exec/*.sov plus the first 17 deterministic
                  tests/*.sov after the retired legacy fixtures are excluded;
  refusals (18) = the 7 retained legacy fixtures that still depend on the lost
                  fragment provider, plus 11 canonical fixtures for removed
                  syntax/CLI modes.

No row claims byte identity with the lost reference.  Each executed row proves
a deterministic image and deterministic process result; each refusal proves a
diagnostic rejection and no image.  --write records the expected values after a
live run; --check reproduces them and fails on any drift.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools/verification") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools/verification"))
from common import pins  # noqa: E402

COMPILER = ROOT / "compilers/linux/compiler"
MANIFEST = ROOT / "tools/fast/targets/corpus82.json"

LEGACY = [
    "tests/addons.sov", "tests/all.sov", "tests/fast.sov", "tests/kacpi_test.sov",
    "tests/macos-check.sov", "tests/macos-run.sov", "tests/run.sov",
]
REJECT = [
    ("tests/workloads/reject/arrow.sov", []),
    ("tests/workloads/reject/double-semicolon.sov", []),
    ("tests/workloads/reject/use-colon.sov", []),
    ("tests/workloads/reject/do-alias.sov", []),
    ("tests/workloads/reject/repeat-times.sov", []),
    ("tests/workloads/reject/print-times.sov", []),
    ("tests/workloads/reject/compound-plus.sov", []),
    ("tests/workloads/reject/and-symbol.sov", []),
    ("tests/workloads/reject/or-symbol.sov", []),
    ("tests/workloads/reject/immutable-reassign.sov", []),
    ("tests/workloads/reject/legacy-flag.sov", ["--syntax-reference"]),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, timeout=60):
    try:
        p = subprocess.run([str(x) for x in command], capture_output=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, b"", b"timeout"


def build(src, image, flags=()):
    return run([COMPILER, src, "-o", image, *flags])


def normalize(text, src):
    return text.decode("utf-8", "replace").replace(str(src), "<source>").strip()


def executable_row(src):
    with tempfile.TemporaryDirectory(prefix="corpus82-") as td:
        image = Path(td) / "program"
        rc, out, err = build(src, image)
        if rc != 0 or not image.is_file():
            return None, f"compile rc={rc} {normalize(err, src)[:120]}"
        first = sha(image.read_bytes())
        rc, out, err = build(src, image)
        if rc != 0 or sha(image.read_bytes()) != first:
            return None, f"image is not deterministic rc={rc}"
        rc, stdout, stderr = run([image], timeout=30)
        if rc != 0 or stderr:
            return None, f"execution rc={rc} stderr={normalize(stderr, src)[:80]}"
        return dict(name=src.relative_to(ROOT).as_posix(), kind="execute",
                    source=src.relative_to(ROOT).as_posix(), source_sha256=sha(src.read_bytes()),
                    flags=[], args=[], expect_rc=rc, stdout_sha256=sha(stdout),
                    stdout_bytes=len(stdout), image_sha256=first,
                    command=[str(COMPILER), src.relative_to(ROOT).as_posix(), "-o", "<image>"]), None


def refusal_row(src, flags=()):
    with tempfile.TemporaryDirectory(prefix="corpus82-r-") as td:
        image = Path(td) / "program"
        rc, out, err = build(src, image, flags)
        text = normalize(err, src)
        line = text.splitlines()[-1] if text else ""
        diagnostic = bool(re.search(r":\d+:\d+: error: ", text)) or "unknown option:" in text
        if rc != 2 or image.exists() or not diagnostic or out:
            return None, f"expected rc=2 diagnostic and no image; got rc={rc} diagnostic={diagnostic}"
        return dict(name=src.relative_to(ROOT).as_posix(), kind="refuse",
                    source=src.relative_to(ROOT).as_posix(), source_sha256=sha(src.read_bytes()),
                    flags=list(flags), args=[], expect_rc=2, error_line=line,
                    command=[str(COMPILER), src.relative_to(ROOT).as_posix(), "-o", "<image>", *flags]), None


def deterministic(src):
    row, why = executable_row(src)
    return row, why


def candidates():
    execs = sorted((ROOT / "tests/exec").glob("*.sov"))
    tops = [p for p in sorted((ROOT / "tests").glob("*.sov"))
            if p.relative_to(ROOT).as_posix() not in LEGACY]
    chosen, rejected = [], []
    for src in execs:
        row, why = deterministic(src)
        (chosen if row else rejected).append(row or (src.relative_to(ROOT).as_posix(), why))
    return chosen, tops, rejected


def write_manifest():
    executed, tops, rejected = candidates()
    if len(executed) != 47:
        raise SystemExit(f"expected 47 tests/exec images, got {len(executed)}: {rejected}")
    for src in tops:
        if len(executed) >= 64:
            break
        row, why = deterministic(src)
        if row:
            executed.append(row)
        else:
            rejected.append((src.relative_to(ROOT).as_posix(), why))
    if len(executed) != 64:
        raise SystemExit(f"could only select {len(executed)}/64 executed rows; rejected={rejected}")
    refusals = []
    for rel in LEGACY:
        row, why = refusal_row(ROOT / rel)
        if not row:
            raise SystemExit(f"{rel}: {why}")
        refusals.append(row)
    for rel, flags in REJECT:
        row, why = refusal_row(ROOT / rel, flags)
        if not row:
            raise SystemExit(f"{rel}: {why}")
        refusals.append(row)
    rows = executed + refusals
    manifest = dict(schema=1, kind="corpus-82", composition=dict(executed=len(executed), refused=len(refusals)),
                    provenance="Reconstructed over retained canonical sources; not byte-identical to the lost 2026-11 reference.",
                    rejected_candidates=rejected, rows=rows)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"corpus82: wrote {len(rows)} rows ({len(executed)} execute, {len(refusals)} refuse)")
    print("rejected candidates:", rejected)
    return 0


def check_manifest(output=None, shard=None):
    manifest = json.loads(MANIFEST.read_text())
    rows = manifest["rows"]
    if len(rows) != 82:
        raise SystemExit(f"manifest has {len(rows)} rows, expected 82")
    selected = list(enumerate(rows))
    if shard:
        index, count = (int(x) for x in shard.split("/"))
        if index < 1 or index > count:
            raise SystemExit("shard must be i/n")
        selected = [(i, row) for i, row in selected if i % count == index - 1]
    results = []
    for _, row in selected:
        src = ROOT / row["source"]
        passed, detail = False, ""
        if sha(src.read_bytes()) != row["source_sha256"]:
            detail = "source changed"
        elif row["kind"] == "execute":
            fresh, why = executable_row(src)
            if fresh and fresh["image_sha256"] == row["image_sha256"] and fresh["stdout_sha256"] == row["stdout_sha256"]:
                passed, detail = True, "image " + row["image_sha256"][:12] + " stdout " + str(row["stdout_bytes"]) + " B"
            else:
                detail = why or "image/stdout drift"
        else:
            fresh, why = refusal_row(src, row["flags"])
            if fresh and fresh["error_line"] == row["error_line"]:
                passed, detail = True, fresh["error_line"]
            else:
                detail = why or "diagnostic drift"
        results.append(dict(name=row["name"], kind=row["kind"], passed=passed, detail=detail,
                            source_sha256=row["source_sha256"], flags=row["flags"]))
    report = dict(schema=1, kind="corpus-82", manifest=MANIFEST.relative_to(ROOT).as_posix(),
                  shard=shard, manifest_total=len(rows),
                  total=len(results), passed=sum(r["passed"] for r in results),
                  executed=sum(r["kind"] == "execute" for r in results),
                  refused=sum(r["kind"] == "refuse" for r in results),
                  rows=results, input_sha256=pins())
    report["pass_all"] = report["passed"] == report["total"] and (shard is not None or report["total"] == 82)
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for row in results:
        if not row["passed"]:
            print("FAIL " + json.dumps(row, sort_keys=True)[:1200], file=sys.stderr)
    print("corpus82: " + str(report["passed"]) + "/" + str(report["total"]),
          file=sys.stderr if output else sys.stdout)
    return 0 if report["pass_all"] else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--output")
    ap.add_argument("--shard")
    a = ap.parse_args()
    if a.write:
        return write_manifest()
    return check_manifest(a.output, a.shard)


if __name__ == "__main__":
    raise SystemExit(main())
