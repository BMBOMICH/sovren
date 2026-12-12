#!/usr/bin/env python3
"""Generate the leaf kernels from relocation-free assembly."""
from compact_emitters import compact
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BEGIN = "# BEGIN generated text find kernels\n"
END = "# END generated text find kernels\n"


def run(*args):
    return subprocess.check_output(["timeout", "-k", "2s", "15s", *map(str, args)], cwd=ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sov-text-find-") as tmp:
        obj = Path(tmp) / "k.o"
        run("as", "--64", "-o", obj, ROOT / "kernels_find.S")
        if b"There are no relocations" not in run("readelf", "-r", obj):
            raise SystemExit("text find kernels must have no relocations")
        blob_path = Path(tmp) / "find.text"
        run("objcopy", "-O", "binary", "--only-section=.text", obj, blob_path)
        blob = blob_path.read_bytes()
        c3_obj = Path(tmp) / "c3.o"
        c3_text_path = Path(tmp) / "c3.text"
        run("as", "--64", "-o", c3_obj, ROOT / "kernels_c3.S")
        run("objcopy", "-O", "binary", "--only-section=.text", c3_obj, c3_text_path)
        c3_text = c3_text_path.read_bytes()

        def symbol_bytes(obj_path, text, symbol):
            matches = []
            for line in run("nm", "-S", "--defined-only", obj_path).decode().splitlines():
                fields = line.split()
                if len(fields) == 4 and fields[3] == symbol:
                    matches.append((int(fields[0], 16), int(fields[1], 16)))
            if len(matches) != 1:
                raise SystemExit(f"expected one {symbol} symbol")
            offset, size = matches[0]
            return text[offset:offset + size]

        if symbol_bytes(obj, blob, "k_byte_find") != symbol_bytes(c3_obj, c3_text, "k_find"):
            raise SystemExit("kernels_c3 k_find and text-find k_byte_find differ")
        emitters = []
        for line in run("nm", "-S", "--defined-only", obj).decode().splitlines():
            off, size, _, name = line.split()
            i = int(off, 16)
            data = blob[i:i + int(size, 16)]
            task = name.replace("k_text_", "emit_text_", 1)
            addr = "vmm_addr"
            if name == "k_byte_find":
                task, addr = "emit_find", "vfd_addr"
            elif name == "k_byte_find_scalar":
                task, addr = "emit_bfind", "vfd_addr"
            rows = [task + ":", f"  {addr}: clen"]
            for start in range(0, len(data), 8):
                chunk = data[start:start + 8]
                if len(chunk) == 8:
                    rows.extend([f"  poke_i64(code,clen,{int.from_bytes(chunk, 'little')})",
                                 "  clen: clen + 8"])
                else:
                    for byte in chunk:
                        rows.extend([f"  poke_byte(code,clen,{byte})", "  clen: clen + 1"])
            emitters.append("\n".join([*rows, "  return 0", ""]))
    core = ROOT / "native_core.sov"
    source = core.read_text()
    lo = source.index(BEGIN)
    hi = source.index(END, lo) + len(END)
    generated = compact(BEGIN + "".join(emitters) + END)
    if args.write:
        core.write_text(source[:lo] + generated + source[hi:])
    elif generated != source[lo:hi]:
        raise SystemExit("stale generated text find kernels")
    print(f"{len(blob)} generated text find bytes match assembly")


if __name__ == "__main__":
    main()
