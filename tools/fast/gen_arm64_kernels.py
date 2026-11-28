#!/usr/bin/env python3
"""Regenerate ARM64 kernels embedded in native_core_arm64.sov."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ASM = ROOT / "tools/fast/arm64_kernels.S"
CORE = ROOT / "tools/fast/native_core_arm64.sov"


def run(args: list[str]) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="update embedded code and offsets")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sov-arm64-kernels-") as td:
        obj, blob_path = Path(td) / "kernels.o", Path(td) / "kernels.bin"
        run(["aarch64-linux-gnu-as", ASM, "-o", str(obj)])
        run(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j", ".text", obj, blob_path])
        symbols = {}
        for row in run(["aarch64-linux-gnu-nm", "-n", "--defined-only", obj]).splitlines():
            match = re.match(r"([0-9a-fA-F]+) [Tt] (sov_arm_(?:copy|set|crc|crc_soft|sha))\Z", row)
            if match:
                symbols[match.group(2)] = int(match.group(1), 16)
        required = {"sov_arm_copy", "sov_arm_set", "sov_arm_crc", "sov_arm_crc_soft", "sov_arm_sha"}
        assert set(symbols) == required, symbols
        blob = blob_path.read_bytes()
        assert len(blob) % 4 == 0
        words = [int.from_bytes(blob[i:i + 4], "little") for i in range(0, len(blob), 4)]
        core = CORE.read_text()
        marker = "emit_arm_kernels:\n  ak_base: clen\n"
        begin = core.index(marker) + len(marker)
        finish = core.index("  arm_copy_addr:", begin)
        embedded = "".join(f"  emit4({word})\n" for word in words)
        updated = core[:begin] + embedded + core[finish:]
        copy_off, set_off = symbols["sov_arm_copy"], symbols["sov_arm_set"]
        crc_off, crc_soft_off = symbols["sov_arm_crc"], symbols["sov_arm_crc_soft"]
        sha_off = symbols["sov_arm_sha"]
        offsets = {
            r"arm_copy_addr: ak_base \+ \d+": f"arm_copy_addr: ak_base + {copy_off}",
            r"arm_set_addr: ak_base \+ \d+": f"arm_set_addr: ak_base + {set_off}",
            r"a64_patch26\(ak_hw,ak_base\s*\+\s*\d+\)": f"a64_patch26(ak_hw,ak_base + {crc_off})",
            r"a64_patch_cbz\(ak_crc_soft,ak_base\s*\+\s*\d+\)": f"a64_patch_cbz(ak_crc_soft,ak_base + {crc_soft_off})",
            r"a64_patch26\(ak_sha_hw,ak_base\s*\+\s*\d+\)": f"a64_patch26(ak_sha_hw,ak_base + {sha_off})",
        }
        for pattern, replacement in offsets.items():
            updated, count = re.subn(pattern, replacement, updated, count=1)
            assert count == 1, pattern
        if a.write:
            CORE.write_text(updated)
        print(json.dumps({
            "updated": a.write,
            "kernel_bytes": len(blob),
            "kernel_sha256": hashlib.sha256(blob).hexdigest(),
            "symbols": symbols,
            "source_matches": updated == core,
        }, indent=2))


if __name__ == "__main__":
    main()
