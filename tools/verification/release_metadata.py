#!/usr/bin/env python3
"""Verify source-only snapshots and refusal of stale qualification evidence."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/release"))
from library_snapshot import snapshot
from qualification_report import capture, gate_summary, identity, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before, rows = identity(), []
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()

    def check(name, condition):
        rows.append(dict(name=name, passed=bool(condition)))

    def refuses(name, operation):
        try:
            operation()
        except ValueError as error:
            rows.append(dict(name=name, passed=True, diagnostic=str(error)))
        else:
            check(name, False)

    import importlib.util
    spec = importlib.util.spec_from_file_location("release_pins_controls", ROOT / "tools/release_pins.py")
    release_pins = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release_pins)
    pair = ["library/native/sovren_webgpu.c", "library/native/sovren_webgpu.h"]
    check("public-native-adapter-and-header-shipped-together", release_pins.native_public_sources(pair) == pair)
    refuses("public-native-adapter-without-header-refused", lambda: release_pins.native_public_sources(pair[:1]))
    check("native-source-inventory-is-explicit", release_pins.native_public_sources(
        [*pair, "library/native/unpinned.dll", "work/private.h"]) == pair)

    from common import source_inventory_sha256
    inventory = ["tests/a.sov:lower", "tests/A.sov:upper", "bin/sov.py:entry"]
    windows_order, posix_order = sorted(inventory, key=str.casefold), sorted(inventory)
    check("source-inventory-order-is-host-independent", windows_order != posix_order and
          source_inventory_sha256(windows_order) == source_inventory_sha256(posix_order))
    check("source-inventory-preserves-path-case", source_inventory_sha256(["tests/A.sov:same"]) !=
          source_inventory_sha256(["tests/a.sov:same"]))

    evidence = ROOT / "tools/fast/evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".release-metadata-", dir=evidence) as td:
        directory = Path(td)
        destination = directory / "snapshot"
        with redirect_stdout(io.StringIO()):
            snapshot(destination, commit)
            snapshot(destination, commit, check=True)
        manifest = json.loads((destination / "LIBRARY_SOURCES.json").read_bytes())
        names = sorted(manifest["files"])
        check("source-only-snapshot-Git-and-SHA256-roundtrip", bool(names) and
              set(names) == {p.relative_to(ROOT).as_posix() for p in (ROOT / "library").rglob("*.sov")})
        facade_count = len(list((ROOT / "library/nonportable").glob("*.sov")))
        readme = (destination / "README.md").read_text(encoding="utf-8")
        check("snapshot-facades-exclude-implementation-fragments", f"and {facade_count} nonportable facades." in readme)
        check("snapshot-generated-metadata-uses-LF", all(b"\r" not in (destination / name).read_bytes()
              for name in ("README.md", "LIBRARY_SOURCES.json", ".gitattributes")))
        refuses("nonempty-snapshot-output-refused", lambda: snapshot(destination, commit))
        refuses("unknown-source-commit-refused", lambda: snapshot(directory / "unknown", "0" * 40))
        refuses("snapshot-inside-library-tree-refused", lambda: snapshot(ROOT / "library/.publication", commit))
        first = destination / names[0]
        original = first.read_bytes()
        first.write_bytes(original + b"# altered publication\n")
        refuses("changed-publication-bytes-refused", lambda: snapshot(destination, commit, check=True))
        first.write_bytes(original)
        manifest["origin_commit"] = "0" * 40
        (destination / "LIBRARY_SOURCES.json").write_text(json.dumps(manifest))
        refuses("changed-publication-provenance-refused", lambda: snapshot(destination, commit, check=True))

        proof = dict(kind="verification-fixture", commit=commit, pass_all=True, input_drift=False,
                     input_sha256={"bin/sov.py": before["bin/sov.py"]}, rows=[dict(name="control", passed=True)])
        check("matching-evidence-recognized", gate_summary(proof, before)["passed"])
        changed = json.loads(json.dumps(proof))
        changed["input_sha256"]["bin/sov.py"] = "0" * 64
        check("changed-source-evidence-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(proof))
        changed["input_sha256"]["@verification-sources"] = "0" * 64
        check("changed-aggregate-identity-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(proof))
        changed["rows"][0]["passed"] = False
        check("forged-PASS-with-failed-row-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(proof))
        changed["input_drift"] = True
        check("drifted-evidence-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(proof))
        changed["complete_sweep"] = True
        check("incomplete-sweep-inventory-refused", not gate_summary(changed, before)["passed"])

        registry = json.loads((ROOT / "library/registry.json").read_bytes())
        publication = dict(kind="unauthenticated-public-library-publication", http_status=200,
            all_source_sha256_bytes_git_blob_records_equal=True, source=registry["source"],
            files=len(registry["files"]), input_sha256={name: before[name] for name in
                ("@library-tree", "library/registry.json", "library/stdlib.lock")})
        check("matching-publication-inputs-recognized", gate_summary(publication, before)["passed"])
        changed = json.loads(json.dumps(publication))
        changed["input_sha256"].pop("@library-tree")
        check("unbound-publication-tree-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(publication))
        changed["input_sha256"]["@library-tree"] = "0" * 64
        check("changed-publication-tree-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(publication))
        changed["input_sha256"]["library/stdlib.lock"] = "0" * 64
        check("changed-publication-lockfile-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(publication))
        changed["input_drift"] = True
        check("drifted-publication-refused", not gate_summary(changed, before)["passed"])
        changed = json.loads(json.dumps(publication))
        changed["source"]["commit"] = "0" * 40
        check("different-publication-commit-refused", not gate_summary(changed, before)["passed"])

        path, receipt_path = directory / "raw.json", directory / "qualification.json"
        path.write_text(json.dumps(proof), encoding="utf-8")
        receipt = capture(["probe=" + str(path)], receipt_path)
        check("captured-evidence-portable-and-pinned", receipt["gates"]["probe"]["passed"] and
              (ROOT / receipt["gates"]["probe"]["receipt"]).is_file())
        changed = json.loads(json.dumps(receipt))
        changed["input_sha256"]["bin/sov.py"] = "0" * 64
        refuses("stale-source-receipt-refused-before-render", lambda: render(changed, receipt_path, True))
        changed = json.loads(json.dumps(receipt))
        changed["source_identity_sha256"] = "0" * 64
        refuses("changed-source-identity-digest-refused", lambda: render(changed, receipt_path, True))
        changed = json.loads(json.dumps(receipt))
        changed["gates"]["probe"]["passed"] = False
        refuses("edited-gate-summary-refused-before-render", lambda: render(changed, receipt_path, True))
        changed = json.loads(json.dumps(receipt))
        changed["kind"], changed["release_accepted"] = "integrated-acceptance", True
        refuses("open-worker-candidate-cannot-claim-acceptance", lambda: render(changed, receipt_path, True))
        refuses("duplicate-gate-name-refused", lambda: capture(["probe=" + str(path)] * 2, receipt_path))
        refuses("qualification-receipt-overwrite-refused", lambda: capture(["qualification=" + str(path)], receipt_path))
        (directory / "probe.json").write_text("{}")
        refuses("changed-raw-evidence-refused-before-render", lambda: render(receipt, receipt_path, True))
    result = dict(schema=1, kind="release-metadata-verification", commit=commit,
                  dirty_state=subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=ROOT).decode(),
                  captured_utc=datetime.now(timezone.utc).isoformat(), host=platform.platform(),
                  input_sha256=before, input_drift=before != identity(), rows=rows,
                  scope="snapshot bytes/provenance and report freshness/refusal controls; no release publication")
    result["pass_all"] = not result["input_drift"] and all(row["passed"] for row in rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} release-metadata controls")
    return 0 if result["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
