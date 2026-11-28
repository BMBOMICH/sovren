"""GDB helper for the fast bootstrap; load with `source` inside GDB."""
import gdb
from pathlib import Path

symbols = {n: int(v, 16) for n, k, v in
           (s.split() for s in Path('/tmp/m7/gen1.map').read_text().splitlines())}

class Returned(gdb.FinishBreakpoint):
    def __init__(self, name):
        super().__init__(internal=True)
        self.name = name
    def stop(self):
        print(self.name, 'RETURN', int(gdb.parse_and_eval('$rax')))
        return False

class Entered(gdb.Breakpoint):
    def __init__(self, name):
        super().__init__('*' + str(symbols[name]), internal=True)
        self.name = name
        self.hits = 0
    def stop(self):
        self.hits += 1
        if self.hits >= 3:
            self.enabled = False
        print(self.name, 'ARG', hex(int(gdb.parse_and_eval('$rdi'))))
        if self.name in ('length', 'is_task_hdr', 'starts', '_sov_strlen'):
            print(gdb.execute('x/s $rdi', to_string=True).strip())
        Returned(self.name)
        return False

for name in ('lower_closure_source_valid',):
    Entered(name)
