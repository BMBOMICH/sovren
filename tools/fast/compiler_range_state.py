"""Independent integer interval oracle for the native range-pass state gate."""
from compiler_passes import qget, qput, iget, fields, ROW, TMP

VDEF = 90000
SIDE = 98304
CONST_ROW = 1400
MAXIMUM = (1 << 63) - 2


def signed(value):
    return value - (1 << 64) if value >> 63 else value


def reference(a, first, end, top, locals_count, iv):
    def definition(v):
        if not 0 < v <= top:
            return None
        row = iget(a, VDEF + v * 4) - 1
        return (row, fields(a, row)) if row >= 0 else None

    def literal(v):
        for _ in range(8):
            node = definition(v)
            if node is None:
                return -1
            _, (w0, w1, op, d, x, y) = node
            if op == 31:
                return signed(qget(a, SIDE + (y - 1) * 8)) if w0 & (1 << 16) else x - 1
            if op != 36:
                return -1
            v = x
        return -1

    def seed(v):
        for _ in range(8):
            node = definition(v)
            if node is None or not first <= node[0] < end:
                return -1
            _, (_, _, op, _, x, y) = node
            if op == 31:
                return literal(v)
            if op == 13:
                bounds = [b for b in (literal(x), literal(y)) if b >= 0]
                return min(bounds, default=-1)
            if op == 20 and literal(y) > 0:
                return literal(y) - 1
            if op != 36:
                return -1
            v = x
        return -1

    def expression(v, slot, assumed, depth=0):
        if depth > 8:
            return -1
        node = definition(v)
        if node is None or not first <= node[0] < end:
            return -1
        _, (_, _, op, _, x, y) = node
        if op == 31:
            return literal(v)
        if op == 27:
            return assumed if x - 1 == slot else -1
        if op == 36:
            return expression(x, slot, assumed, depth + 1)
        if op == 13:
            return seed(v)
        if op not in (16, 18, 20, 22, 24):
            return -1
        left = expression(x, slot, assumed, depth + 1)
        right = expression(y, slot, assumed, depth + 1)
        if min(left, right) < 0:
            return -1
        if op in (16, 22):
            result = left + right
        elif op in (18, 24):
            result = left * right
        else:
            return literal(y) - 1 if literal(y) > 0 else -1
        return result if result <= MAXIMUM else -1

    def local_bound(slot):
        values = []
        for row in range(first, end):
            _, _, op, d, x, _ = fields(a, row)
            if (op == 34 and x - 1 == slot) or (op == 30 and d - 1 == slot):
                return -1
            if op == 26 and d - 1 == slot:
                values.append(x)
        proposals = [seed(v) for v in values]
        if not proposals or min(proposals) < 0 or max(proposals) > MAXIMUM:
            return -1
        upper = max(proposals)
        return upper if all(0 <= expression(v, slot, upper) <= upper for v in values) else -1

    def bound(v):
        return signed(qget(a, TMP + v * 8)) - 1 if 0 < v <= top else -1

    changes = 0
    for row in range(first, end):
        w0, _, op, d, x, y = fields(a, row)
        upper = literal(d) if op == 31 else bound(x) if op == 36 else 1 if 3 <= op <= 10 else -1
        if op == 27 and end - first <= 512 and locals_count <= 64:
            upper = local_bound(x - 1)
        left, right = bound(x), bound(y)
        if op == 13 and literal(y) >= 0:
            upper = literal(y)
        if min(left, right) >= 0:
            if op in (16, 22) and left + right <= MAXIMUM:
                upper = left + right
            if op in (18, 24) and left * right <= MAXIMUM:
                upper = left * right
            if op in (19, 20) and literal(y) > 0:
                upper = left // literal(y) if op == 19 else min(left, literal(y) - 1)
        divisor = literal(y) if op in (19, 20) else -1
        pow2_remainder = op == 20 and left >= 0 and 1 < divisor <= 2147483648 and divisor & (divisor - 1) == 0
        if op in (19, 20) and ((0 <= left <= 2147483647 and divisor > 0) or pow2_remainder):
            qput(a, ROW + row * 16, w0 | (128 << 16))
        if upper >= 0:
            if 0 < d <= top and upper <= MAXIMUM:
                qput(a, TMP + d * 8, upper + 1)
            if op in (16, 18):
                flags = (w0 >> 16) & 255
                qput(a, ROW + row * 16, w0 - op - ((flags & 64) << 16) +
                     (0 if flags & 8 else 8 << 16) + (22 if op == 16 else 24))
                changes += 1
    return changes, 0 if changes else iv

def configure_recurrence_case(a, case):
    from compiler_passes import KNOWN
    first, top = 1, 64
    variant = case % 8
    seed_value = (0, 1, 17, 2147483647)[(case // 8) % 4]
    modulus = (2, 16, 2147483648, 17)[(case // 32) % 4]
    multiplier = 1103515245
    if variant == 1:
        seed_value = -1
    if variant == 4:
        seed_value, multiplier = MAXIMUM, 2
    rows = [
        (31, 1, 0, 0), (26, 1, 1, 0), (27, 2, 1, 0),
        (31, 3, 0, 0), (18, 4, 2, 3), (31, 5, 0, 0),
        (16, 6, 4, 5), (31, 7, 0, 0), (20, 8, 6, 7),
        (26, 1, 8, 0), (27, 9, 1, 0), (20, 10, 9, 7),
        (0, 0, 0, 0)]
    if variant == 2:
        rows[-1] = (34, 11, 1, 0)
    if variant == 3:
        rows[-1] = (30, 1, 0, 0)
    if variant == 5:
        rows[9] = (26, 1, 11, 0)
        rows[-1] = (41, 11, 0, 0)
    if variant == 6:
        modulus -= 1
        rows[8] = (13, 8, 6, 7)
    if variant == 7:
        rows[6] = (17, 6, 4, 5)
    for v, value in ((1, seed_value), (3, multiplier), (5, 12345), (7, modulus)):
        qput(a, KNOWN + v * 8, value)
    for offset, (op, d, x, y) in enumerate(rows):
        qput(a, ROW + (first + offset) * 16, op | ((64 if op in (16, 18) else 0) << 16) | (d << 48))
        qput(a, ROW + (first + offset) * 16 + 8, (x << 8) | (y << 32))
    return first, first + len(rows), top, 1
