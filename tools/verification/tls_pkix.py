#!/usr/bin/env python3
"""Individually bounded TLS parser, PKIX and capability fixtures on either ISA."""
import argparse
import importlib.util
from pathlib import Path
import tempfile
from common import ROOT, constrain, pins, report, run, sha
import sys
sys.path.insert(0,str(ROOT/"tools/fast"))
from fixture_source import unsafe_tasks

# Each PKIX result is independently compiled and executed: expensive RSA cases
# cannot consume the deadline of a later negative test.
PKIX = (
    ("rsa-valid", ("leaf", "inter"), "root", "test.example.com", 1),
    ("dns-mismatch", ("leaf", "inter"), "root", "other.example.com", 0),
    ("ip-san", ("leaf", "inter"), "root", "127.0.0.1", 1),
    ("wildcard", ("leaf", "inter"), "root", "a.wild.example.com", 1),
    ("wildcard-depth", ("leaf", "inter"), "root", "a.b.wild.example.com", 0),
    ("expired", ("exp", "inter"), "root", "test.example.com", 0),
    ("untrusted", ("uleaf", "uinter"), "root", "test.example.com", 0),
    ("invalid-ca-chain", ("badleaf", "badint"), "root", "test.example.com", 0),
    ("invalid-ca-usage", ("badint",), None, None, 0),
) + tuple((kind + "-" + state, (kind + "_" + leaf, kind + "_inter"),
           kind + "_root", "test.example.com", want)
          for kind in ("r4096", "pss256", "pss384", "ec", "ed")
          for state, leaf, want in (("valid", "leaf", 1), ("bad-signature", "bad", 0)))
CASES = ("parse", "cap", "pss-parameters") + tuple(row[0] for row in PKIX)
HX = """hx s:
    n: str_len(s)
    p: _sov_heap_alloc(n / 2 + 8)
    i: 0
    as long as i < n
        c: peek_byte(s, i)
        d: 0
        if c >= 48
            if c <= 57
                d: c - 48
        if c >= 97
            d: c - 87
        if i % 2 is 0
            poke_byte(p, i / 2, d * 16)
        if i % 2 is 1
            poke_byte(p, i / 2, peek_byte(p, i / 2) + d)
        i: i + 1
    return p
"""
def fixture(name, certs):
    if name == "pss-parameters":
        profiles = [bytes.fromhex(x) for x in ['304106092a864886f70d01010a3034a00f300d06096086480165030402010500a11c301a06092a864886f70d010108300d06096086480165030402010500a203020120', '304106092a864886f70d01010a3034a00f300d06096086480165030402020500a11c301a06092a864886f70d010108300d06096086480165030402020500a203020130']]
        cases = [(profiles[0], 32), (profiles[1], 48)]
        for source in profiles:
            for at in (12, 30, 47, 60, 66):
                mutated = bytearray(source); mutated[at] ^= 1
                cases.append((bytes(mutated), 0))
            cases += [(source + b"\x00", 0), (source[:-1], 0)]
        lines = ["use tls", HX, "main:", "    tc: tl_context_new()",
                 "    spans: _sov_heap_alloc(256)", "    poke_i64(tc, 216, spans)",
                 "    poke_i64(tc, 224, 1)"]
        for index, (data, _) in enumerate(cases):
            # Extra complete TLV rejects trailing data through its declared span.
            if index >= 2 and data.endswith(b"\x00") and len(data) == 68:
                data = bytes([48, 66]) + data[2:]
            lines += [f'    p: hx("{data.hex()}")',
                      "    poke_i64(spans, 0, p)", f"    poke_i64(spans, 8, {len(data)})",
                      "    poke_i64(tc, 232, 0)", "    print tl_sig_pss(tc, p, 0)"]
        lines += ["    tl_context_free(tc)", "    return 0", ""]
        return "\n".join(lines), [want for _, want in cases]
    if name == "cap":
        return ("use sys\nmain:\n"
                "    cap_deny(CAP_FS)\n    print cap_enforce(CAP_FS)\n"
                "    print cap_enforce(CAP_NET)\n    cap_allow(CAP_FS)\n"
                "    print cap_enforce(CAP_FS)\n    cap_deny(CAP_NET)\n"
                "    print cap_enforce(CAP_NET)\n    return 0\n"), [0, 1, 1, 0]
    if name == "parse":
        def sh(ext=None, sentinel=None, keylen=32, trunc=0):
            if ext is None:
                ext = (b"\x00\x2b\x00\x02\x03\x04\x00\x33\x00\x24\x00\x1d"
                       + keylen.to_bytes(2, "big") + bytes(range(keylen)))
            body = (b"\x03\x03" + (sentinel if sentinel is not None else bytes([7]) * 32)
                    + b"\x00\x13\x01\x00" + len(ext).to_bytes(2, "big") + ext)
            h = b"\x02" + len(body).to_bytes(3, "big") + body
            return h[:trunc] if trunc else h
        packets = [sh(), sh(trunc=40), sh(keylen=0), sh(keylen=33),
                   sh(sentinel=b"DOWNGRD\x01"), sh(sentinel=b"DOWNGRD\x00"),
                   sh(ext=b"\x00\x2b\x00\x02\x03\x03\x00\x33\x00\x24\x00\x1d\x00\x20" + bytes(range(32)))]
        lines = ["use tls", "main:", "    tc: tl_context_new()", "    b: _sov_heap_alloc(512)", "    o: _sov_heap_alloc(64)"]
        for packet in packets:
            lines += [f"    poke_byte(b, {j}, {x})" for j, x in enumerate(packet)]
            lines += [f"    print tl13_sh_parse(tc, b, {len(packet)}, o)"]
        return "\n".join(lines + ["    tl_context_free(tc)", "    return 0", ""]), [1, 0, 0, 0, 0, 0, 0]
    _, chain, root, host, want = next(r for r in PKIX if r[0] == name)
    lines = ["use tls", HX, "main:", "    tc: tl_context_new()", "    offs: _sov_heap_alloc(64)"]
    for key in dict.fromkeys((*chain, *((root,) if root else ()))):
        lines.append(f'    {key}: hx("{certs[key]}")')
        lines.append(f"    registered: tl_cert_register(tc, {key}, {len(bytes.fromhex(certs[key]))})")
    if root:
        lines.append(f"    dummy: tl_trust_add(tc, {root}, {len(bytes.fromhex(certs[root]))})")
    for i, key in enumerate(chain):
        lines.append(f"    poke_i64(offs, {i * 8}, {key})")
    lines.append(f'    print tl_chain_check(tc, offs, {len(chain)}, "{host}")' if host
                 else f"    print tl_cert_ca_ok(tc, {chain[0]}, 1, 0)")
    return "\n".join(lines + ["    tl_context_free(tc)", "    return 0", ""]), [want]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane", choices=("x86", "arm64"), required=True)
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    constrain(); before = pins()
    spec = importlib.util.spec_from_file_location("tls_cert_inventory", ROOT / "tools/fast/master_gate.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    text, expected = fixture(a.case, mod.CERT_HEX)
    compiler = ROOT / ("compilers/linux/compiler" if a.lane == "x86"
                       else "compilers/linux/arm64/compiler.arm64")
    runner = [] if a.lane == "x86" else ["qemu-aarch64"]
    with tempfile.TemporaryDirectory(prefix="sov-tls-pkix-") as td:
        source = Path(td) / "input.sov"; image = Path(td) / "program"
        source.write_text(unsafe_tasks(text))
        build = run([*runner, compiler, source, "-o", image])
        execution = run([*runner, image]) if build["rc"] == 0 and image.is_file() else None
        try:
            got = [int(x) for x in execution["stdout"].split()] if execution else None
        except ValueError:
            got = None
        ok = bool(execution and execution["rc"] == 0 and not execution["stderr"] and got == expected)
        row = dict(name=a.case, passed=ok, expected=expected, observed=got, build=build, execute=execution)
    return report("tls-pkix", [row], a.output, before, lane=a.lane, runner=runner,
                  source_sha256=sha(text.encode()), fixture_count=len(expected))
if __name__ == "__main__":
    raise SystemExit(main())
