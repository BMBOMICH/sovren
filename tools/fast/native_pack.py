"""Deterministic bounded LZ4-block storage of maintained instruction templates."""
import base64


def packed(data):
    """Greedy LZ4 block. This is generation-time compression, never a build cache."""
    out = bytearray()
    table = {}
    anchor = i = 0
    def length(n):
        while n >= 255:
            out.append(255)
            n -= 255
        out.append(n)
    while i + 4 <= len(data):
        key = data[i:i+4]
        prior = table.get(key, -1)
        table[key] = i
        if prior < 0 or i - prior > 65535:
            i += 1
            continue
        end = i + 4
        while end < len(data) and data[end] == data[prior + end - i]:
            end += 1
        literals, match = i - anchor, end - i - 4
        out.append((min(literals, 15) << 4) | min(match, 15))
        if literals >= 15:
            length(literals - 15)
        out += data[anchor:i]
        out += (i - prior).to_bytes(2, "little")
        if match >= 15:
            length(match - 15)
        for j in range(i + 1, end - 3):
            table[data[j:j+4]] = j
        i = anchor = end
    literals = len(data) - anchor
    out.append(min(literals, 15) << 4)
    if literals >= 15:
        length(literals - 15)
    out += data[anchor:]
    return base64.b64encode(out).decode().rstrip("=")
