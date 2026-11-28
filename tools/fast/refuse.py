"""Pipeline step: put the self-assignment refusal guard where it can work.

`port_refuse_self_assignment` reads the engine's own local table, which
compile_fn fills while it hoists this function's parameters and locals.  The
guard therefore has to sit after `tp = f->body` and immediately before the body
parse - not at the top of the function, where the table is still empty and the
check silently passes everything (and mis-fires elsewhere).

The statement is matched literally and the insertion is asserted, so the guard
can never be dropped silently the way a `tN:` anchor allowed it to be.
"""
import re
import sys
from pathlib import Path

P = Path(sys.argv[1] if len(sys.argv) > 1 else "tools/fast/pure_engine.sov")
src = P.read_text()

ANCHOR = re.compile(r"^(    pg_\d+_tp: peek_i64\(wrap_add\(v0_f, 136\), 0\))$", re.M)
GUARD = "    if port_refuse_self_assignment(v0_f) != 0\n        return 0 - 1"

hits = list(ANCHOR.finditer(src))
assert len(hits) == 1, "compile_fn body anchor: %d matches" % len(hits)
if GUARD in src:
    print("refuse.py: guard already present")
    raise SystemExit(0)

line = hits[0]
src = src[:line.end()] + "\n" + GUARD + src[line.end():]
# The runtime now carries the guard task's own definition (it is inlined rather
# than included), so count the call form, not the bare name.
assert src.count("port_refuse_self_assignment(v0_f)") == 1
P.write_text(src)
print("refuse.py: refusal guard inserted before the compile_fn body parse")
