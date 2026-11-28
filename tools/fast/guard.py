"""Collapse redundant transpiler goto-guards.

The transpiler lowers C `goto`/`continue` into a flag:

        t9: 0
        if t9 is 0
            <stmt A>
        if t9 is 0
            <stmt B>

When no statement between two `if F is 0` guards assigns F, the second guard is
dead: F has the same value it had at the first guard, and dropping the guard
line leaves B's body at the same indent, i.e. inside the first guard's block.
Exits in A (return / leave) behave identically in both forms.
"""
import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
lines = p.read_text().split("\n")
GUARD = re.compile(r"^(\s*)if (t\w+) is 0$")

removed = 0
out = []
i = 0
while i < len(lines):
    line = lines[i]
    m = GUARD.match(line)
    if not m:
        out.append(line)
        i += 1
        continue
    indent, flag = m.group(1), m.group(2)
    # find the line that closed the previous block at this indent
    j = i - 1
    while j >= 0 and (len(lines[j]) - len(lines[j].lstrip()) > len(indent) or lines[j].strip() == ""):
        j -= 1
    prev_ok = j >= 0 and lines[j] == indent + "if " + flag + " is 0"
    if prev_ok:
        # no reassignment of the flag inside the previous guard's block
        reassigned = any(re.match(r"^\s*" + re.escape(flag) + r":", lines[k]) for k in range(j + 1, i))
        if not reassigned:
            removed += 1
            i += 1
            continue
    out.append(line)
    i += 1

p.write_text("\n".join(out))
print("%s: dropped %d redundant goto-guards" % (p.name, removed))
