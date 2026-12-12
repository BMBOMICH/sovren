"""Independent Python implementations of all sixteen canonical Goose workloads."""
import sys


def sum_values():
    total = 0
    for value in range(1, 10_000_001):
        total += value
    return total


def push():
    values = []
    for value in range(200_000):
        values.append(value)
    total = 0
    for value in values:
        total += value
    return total


def strlist():
    value = ""
    for _ in range(2_000):
        value += "0123456789abcdef0123456789abcdef"
    return len(value)


def records():
    values = [(index * 2654435761) % 1000003 for index in range(10_000)]
    total = 0
    for index, value in enumerate(values):
        total += value * (index % 7 + 1)
    return total


def tree():
    def node(depth):
        return 1 if depth == 0 else 1 + node(depth - 1) + node(depth - 1)
    total = 0
    for _ in range(1_024):
        total += node(10)
    return total


def interp():
    program = bytes((1, 2, 3, 0))
    accumulator, position = 0, 0
    for _ in range(1_000_000):
        opcode = program[position]
        if opcode == 1:
            accumulator += 3
        if opcode == 2:
            accumulator += 5
        if opcode == 3:
            accumulator += 7
        position += 1
        if position >= 3:
            position = 0
    return accumulator


def graph():
    count = 20_000
    seen = bytearray(count)
    queue, head, visited = [0], 0, 0
    seen[0] = 1
    while head < len(queue):
        current = queue[head]
        head += 1
        visited += 1
        for neighbor in ((current + 1) % count, (current * 7 + 3) % count):
            if not seen[neighbor]:
                seen[neighbor] = 1
                queue.append(neighbor)
    return visited


def words():
    data = bytearray(262_144)
    for index in range(len(data)):
        data[index] = 32 if index % 7 == 6 else 97 + index % 26
    counts = [0] * 26
    for character in data:
        if character >= 97:
            counts[character - 97] += 1
    return sum(count * (index + 1) for index, count in enumerate(counts))


def particles():
    positions = [index * 977 for index in range(1_024)]
    velocities = [3 + index % 11 for index in range(1_024)]
    for _ in range(200):
        for index in range(1_024):
            value = positions[index] + velocities[index]
            if value > 1_000_000_000:
                value %= 1_000_000_007
            positions[index] = value
    return sum(value % 1_000 for value in positions)


def sexp():
    source = "((a(b(c(d(e))))) ((f)(g)) (h(i(j))))"
    depth, peak, nodes = 0, 0, 0
    for character in source:
        if character == "(":
            depth += 1
            nodes += 1
            peak = max(peak, depth)
        if character == ")":
            depth -= 1
    return f"{nodes}\n{peak}"


def lru():
    keys, values = [-1] * 256, [0] * 256
    hits, sequence = 0, 12_345
    for _ in range(200_000):
        sequence = (sequence * 1103515245 + 12345) % 2147483648
        key = (sequence // 65536) % 1024
        slot = key % 256
        if keys[slot] == key:
            hits += 1
            values[slot] += 1
        else:
            keys[slot], values[slot] = key, 1
    return hits


def scene():
    lit = 0
    for y in range(240):
        for x in range(320):
            dx, dy = x - 160, y - 120
            if dx * dx + dy * dy < 10_000:
                lit += 1
    return lit


def calc():
    value = 1
    for _ in range(2_000_000):
        value = (value * 1664525 + 1013904223) % 1000000007
    return value


def bintrees():
    left, right, keys = [], [], []
    sequence = 7
    for _ in range(20_000):
        sequence = (sequence * 1103515245 + 12345) % 2147483648
        value = sequence % 100003
        if not keys:
            keys.append(value)
            left.append(-1)
            right.append(-1)
            continue
        current = 0
        while True:
            links = left if value < keys[current] else right
            following = links[current]
            if following >= 0:
                current = following
                continue
            links[current] = len(keys)
            keys.append(value)
            left.append(-1)
            right.append(-1)
            break
    return len(keys)


def respond():
    value = 1
    for _ in range(5_000_000):
        value = (value * 1103515245 + 12345) % 2147483648
        if value % 3 == 0:
            value += 7
    return value


def blur():
    width, height = 256, 256
    values = [index % 251 for index in range(width * height)]
    output = [0] * len(values)
    for _ in range(3):
        for y in range(height):
            for x in range(width):
                index = y * width + x
                total = values[index]
                if x > 0:
                    total += values[index - 1]
                if x < width - 1:
                    total += values[index + 1]
                output[index] = total // 3
        values[:] = output
    return sum(value % 1000 for value in values)


WORKLOADS = dict(sum=sum_values, push=push, strlist=strlist, records=records, tree=tree,
                 interp=interp, graph=graph, words=words, particles=particles, sexp=sexp,
                 lru=lru, scene=scene, calc=calc, bintrees=bintrees, respond=respond, blur=blur)

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in WORKLOADS:
        raise SystemExit("supply one canonical Goose workload name")
    print(WORKLOADS[sys.argv[1]]())
