#!/usr/bin/env python3
"""Create a reproducible, pinned ZIP for an explicitly configured HTTPS host.

This maintenance tool never publishes or uploads a release.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
from sov_install import checked, below, locked_library

def package(output, root=ROOT):
    root = root.resolve()
    release = json.loads((root / "release-files.json").read_bytes())
    if release["schema"] != 1 or release["algorithm"] != "sha256":
        raise ValueError("unsupported release manifest")
    library = locked_library(root, release)
    if (library["schema"], library["algorithm"], library["text_eol"]) != (1, "sha256", "lf"):
        raise ValueError("unsupported library lockfile")
    names = set(release["common"])
    for profile in release["profiles"].values():
        names.update(profile)
    files = {name: checked(root, name, release["files"][name]) for name in names}
    for name, digest in library["files"].items():
        if not name.startswith("library/") or not name.endswith(".sov"):
            raise ValueError("invalid library pin: " + name)
        files[name] = checked(root, name, {"sha256": digest, "text_lf": True})
    files["release-files.json"] = (root / "release-files.json").read_bytes().replace(b"\r\n", b"\n")
    if output.resolve() in {below(root, name).resolve() for name in files}:
        raise ValueError("release archive cannot replace a package input")
    # Pin ZIP order, timestamps, mode and compression. No intermediate tree,
    # generated code, downloaded installer, or cached build is involved.
    # Engines are already final native images. Deflate level 1 keeps the full
    # pinned multi-profile transport fixture bounded without recompiling,
    # omitting members, or changing installed compiler bytes.
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            zf.writestr(item, data, compresslevel=1)
    raw = output.read_bytes()
    return {"archive": str(output), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "profiles": sorted(release["profiles"]), "pinned_files": len(files),
            "published": False}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    try:
        print(json.dumps(package(args.output), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("package: " + str(exc), file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
