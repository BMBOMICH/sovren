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

def relocation_sites(code, meta):
    """Validate the descriptor grammar before masking four-byte relocations.

    compiler_metadata.py independently compares this metadata with the assembler
    relocations. Guard/dependency records cannot hide executable bytes.
    """
    at, sites = 0, []
    while at < len(meta):
        tag = chr(meta[at]); at += 1
        assert tag in ("G", "B", "D", "C", "K", "T"), tag
        width = 12 if tag == "G" else 3 if tag == "C" else 2 if tag in ("B", "D") else 0
        assert at + width + 2 <= len(meta), (tag, at)
        at += width
        count = struct.unpack_from("<H", meta, at)[0]; at += 2
        assert tag not in ("G", "B") or count == 0, tag
        for _ in range(count):
            width = 3 if tag in ("D", "K") else 2
            assert at + width <= len(meta), (tag, at)
            off = struct.unpack_from("<H", meta, at)[0]; at += width
            assert off + 4 <= len(code), (tag, off, len(code))
            sites.append(off)
    assert at == len(meta)
    sites.sort()
    assert all(a + 4 <= b for a, b in zip(sites, sites[1:])), sites
    return sites

def body_pattern(core, name):
    """Match the complete body, allowing only audited relocation fields to vary."""
    code, meta = entries(core)[name]
    assert code, name
    pieces, start = [], 0
    for off in relocation_sites(code, meta):
        pieces.extend((re.escape(code[start:off]), b"[\\s\\S]{4}"))
        start = off + 4
    pieces.append(re.escape(code[start:]))
    return re.compile(b"".join(pieces))

def body_matches(core, name, image):
    return [match.start() for match in body_pattern(core, name).finditer(image)]

def signature(core, name):
    code, meta = entries(core)[name]
    assert code, name
    spans, start = [], 0
    for off in relocation_sites(code, meta):
        spans.append(code[start:off]); start = off + 4
    spans.append(code[start:])
    value = max(spans, key=len)
    assert len(value) >= 16, (name, len(value))
    return value

def main_variant(core, body):
    original = function(core, "main")
    assert core.count(original) == 1
    return core.replace(original, body + "\n", 1)
