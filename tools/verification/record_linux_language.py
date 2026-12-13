#!/usr/bin/env python3
"""Record the two Linux execution lanes. Never overwrite a qualified fleet ledger."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from common import ROOT, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "work/language/ledger.json")
    parser.add_argument("--arm64-kernel", type=Path, help="Use the real Linux ARM64 kernel in a full-system guest")
    parser.add_argument("--artifacts", type=Path, help="Retain all raw reports and guest inputs")
    args = parser.parse_args()
    artifacts = args.artifacts or args.output.with_suffix('.artifacts')
    artifacts.mkdir(parents=True, exist_ok=False)
    if args.output.exists() and json.loads(args.output.read_bytes()).get("scope") != "linux-execution-only":
        parser.error("use a separate output to retain the existing fleet ledger")
    corpus = ROOT / "tests/conformance/full_language_cases.json"
    packets = []
    for target, compiler, runner in (("linux", "compilers/linux/compiler", []),
             ("linux/arm64", "compilers/linux/arm64/compiler.arm64", ["--runner", "qemu-aarch64"])):
        with tempfile.TemporaryDirectory(prefix="linux-language-") as td:
            proof = artifacts / (target.replace('/', '-') + '-conformance.json')
            selected_runner = runner
            if target == 'linux/arm64' and args.arm64_kernel:
                selected_runner = ["--arm64-kernel", str(args.arm64_kernel), "--artifacts", str(artifacts / 'arm64-guest')]
            cmd = [sys.executable, "-B", ROOT / "tools/verification/conformance.py",
                   "--compiler", ROOT / compiler, *selected_runner, "--output", proof]
            with (artifacts / (target.replace('/', '-') + '.log')).open('xb') as stream:
                status = subprocess.run(cmd, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            if status.returncode:
                raise RuntimeError('Conformance failed; raw report and log retained at ' + str(proof))
            report = json.loads(proof.read_bytes())
        names = {c["name"] for c in json.loads(corpus.read_bytes())}
        assert report["pass_all"] and not report["input_drift"]
        assert report["passed"] == report["total"] == len(names) == 233
        assert {r["name"] for r in report["rows"]} == names
        assert report["corpus_sha256"] == sha(corpus.read_bytes())
        assert report["compiler_sha256"] == sha((ROOT / compiler).read_bytes())
        packets.append(dict(id=target, compiler=compiler, compiler_sha256=report["compiler_sha256"],
            runner=("full-system-linux-arm64" if target == 'linux/arm64' and args.arm64_kernel else report["runner"] or "native"),
            report_path=str(proof), report_sha256=sha(proof.read_bytes()), passed_cases=report["passed"],
            executed=report["accepted_execution"], trapped=report["accepted_trap"],
            refused=report["accepted_rejection"], cases=[{
                "name": r["name"], "source_sha256": r["source_sha256"], "image_sha256": r["image_sha256"],
                "expectation": r["expectation"], "passed": r["passed"], "build_rc": r["build"]["rc"], "diagnostic": r["build"]["stderr"].split(": error: ")[-1].strip() if r["build"]["rc"] else None,
                "execution": {key: r["execute"][key] for key in ("rc", "stdout", "stderr")} if r["execute"] else None,
                "legacy_refusal": (r["legacy_control"] or {}).get("verified_rejection")
            } for r in report["rows"]]))
    result = dict(schema=1, scope="linux-execution-only", language_complete=False,
                  fixture_sha256=sha(corpus.read_bytes()),
                  target_count_required=39, targets=packets)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
