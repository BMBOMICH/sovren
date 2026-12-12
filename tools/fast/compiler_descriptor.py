"""Decode maintained native descriptors for independent gate selection checks.

This reads source metadata on each invocation; it never compiles or caches an
artifact. Structural relocation correctness is separately checked against GCC
by compiler_metadata.py.
"""
import re
import struct
from compiler_pack import reference
from keyword_ids import function

def entries(core):
    init = function(core, "native_init")
    encoded, count = re.search(r'ni_bytes: native_unpack\("([^"]+)",(\d+),', init).groups()
    assert len(encoded) == int(count)
    size = int(re.search(r"if ni_bytes is not (\d+)", init)[1])
    total = int(re.findall(r"as long as ni_i < (\d+)", init)[-1])
    n, buf = reference(encoded.encode(), 1048576)
    assert n == size
    raw = bytes(buf[:n])
    at, symbols = 0, []
    for _ in range(total):
        width = raw[at]; at += 1
        symbols.append(raw[at:at+width].decode())
        at += width + 12
    result = {}
    while at < n:
        index, width, metadata = struct.unpack_from("<HII", raw, at); at += 10
        result[symbols[index]] = raw[at:at+width], raw[at+width:at+width+metadata]
        at += width + metadata
    assert at == n
    return result

def signature(core, name):
    code, meta = entries(core)[name]
    assert code, name
    at, sites = 0, []
    while at < len(meta):
        tag = chr(meta[at]); at += 1
        if tag == "G":
            at += 12
        elif tag in ("B", "D", "C"):
            at += 2 + (tag == "C")
        else:
            assert tag in ("K", "T"), tag
        count = struct.unpack_from("<H", meta, at)[0]; at += 2
        for _ in range(count):
            sites.append(struct.unpack_from("<H", meta, at)[0]); at += 2
            if tag in ("D", "K"): at += 1
    assert at == len(meta)
    spans = []
    start = 0
    for off in sorted(sites):
        spans.append(code[start:off]); start = off + 4
    spans.append(code[start:])
    value = max(spans, key=len)
    assert len(value) >= 16, (name, len(value))
    return value

def main_variant(core, body):
    original = function(core, "main")
    assert core.count(original) == 1
    return core.replace(original, body + "\n", 1)
