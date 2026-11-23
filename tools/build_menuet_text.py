"""Use the Menuet image address range when classifying text output."""
from pathlib import Path
import re
ROOT = Path(__file__).resolve().parents[1]
shared = (ROOT/'compilers/shared/bsd_cx86.sov').read_text()
start = shared.index('emit_print:\n')
end = shared.index('    emit3(72, 137, 216)\n    mov_rdi_rax()', start)
prefix = shared[:start]
body = shared[start:end]
a = body.index('    if has_vm is 1\n')
body = body[:a] + '''    # Menuet images map literals above 4096, below the Unix text floor.
    emit2(72, 61)
    emit4(4096)
    n1: jae()
    n2: n1
'''
shared = prefix + body + shared[end:]
(ROOT/'compilers/shared/menuet_cx86.sov').write_text(shared)
(ROOT/'library/menuet_cx86.sov').write_text('# unsafe-module\ninclude compilers/shared/menuet_cx86.sov\n')
path = ROOT/'compilers/operating-systems/menuetos/compiler.sov'
text = path.read_text()
assert 'use bsd_cx86\n' in text or 'use menuet_cx86\n' in text
path.write_text(text.replace('use bsd_cx86\n', 'use menuet_cx86\n'))
