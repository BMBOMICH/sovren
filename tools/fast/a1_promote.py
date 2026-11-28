"""A1 promotion: addressed scalars become native `[rbp-N]` locals.

The transpiler forced every scalar whose address is taken (`&i`, `&ublk`) into
the emulated `fr` shadow frame, so each read and write became
`peek_i64(wrap_add(fr,K),0)` / `poke_i64(wrap_add(fr,K),0,...)`.  The engine
already expresses the address of a native local directly (`addr_of v` is a
`lea rax,[rbp-8*slot]`), so those scalars stay native locals.

Three edits, all in the transpiler:

1. A1p - a scalar no longer becomes a frame slot just because its address is
   taken.  Arrays and aggregates still do: they are genuinely memory objects.

2. A1p2/A1p3 - a scalar that has no initialiser and is only ever written
   through its address (an out-parameter such as `memcpy(&part, ...)`) has no
   store to hoist it, so it is declared (zeroed) at the top of the task.

3. A1p5 - width.  A native local is a full 8-byte slot, but a callee writing
   through `addr_of x` writes only `sizeof x` bytes.  For `int ublk` holding -1
   the slot is 0xFFFFFFFFFFFFFFFF; a 4-byte write of the block index 7 leaves
   0xFFFFFFFF00000007, and reading the whole slot yields a negative number.
   The frame version never had the problem because it read back with
   `peek_i32` (4 bytes, sign-extended).  Reads of an addressed narrow local
   therefore apply the same widening as a memory read of that width, which is
   exactly `cast()` on the declared type.  Stored values are already cast, so
   this restores the frame semantics without restoring the frame.
"""
from pathlib import Path

P = Path(__file__).resolve().parent / 'port_source.py'
s = P.read_text()

EDITS = [
    # ---- A1p: addressed scalars stay native locals ----
    ("""            if array(ty(n)) or aggregate(ty(n)) or n['id'] in addressed:
                z,al=sizealign(ty(n));off=self.reserve(z,al);self.bindings[n['id']]=('mem',off)
            else:self.bindings[n['id']]=('var','v'+str(i)+'_'+n['name'])""",
     """            if array(ty(n)) or aggregate(ty(n)):
                z,al=sizealign(ty(n));off=self.reserve(z,al);self.bindings[n['id']]=('mem',off)
            else:self.bindings[n['id']]=('var','v'+str(i)+'_'+n['name'])
        # A native local written only through its address has no store to hoist
        # it, so it is declared at the top of the task instead.  Every addressed
        # narrow scalar also has to be read back at its declared width.
        for n in walk(fn):
            if n['id'] in gnames or n['id'] not in addressed:continue
            if self.bindings[n['id']][0]!='var':continue
            if sizealign(ty(n))[0]<8:self.addressed_widen.add(n['id'])
            if n.get('kind')!='VarDecl':continue
            if any(x.get('kind') not in ('AlignedAttr','UnusedAttr') for x in n.get('inner',[])):continue
            self.addressed_var_only.add(n['id'])"""),

    # ---- A1p5: an addressed narrow local is read at its declared width ----
    ("""            form,v=self.bindings[did];return v if form=='var' else read('wrap_add(fr, '+str(v)+')',ty(n))""",
     """            form,v=self.bindings[did]
            if form=='var':
                if did in self.addressed_widen:return self.cast(v,ty(n))
                return v
            return read('wrap_add(fr, '+str(v)+')',ty(n))"""),

    # the set the widening reads consult
    ("""        self.addressed_var_only=set()""",
     """        self.addressed_var_only=set();self.addressed_widen=set()"""),
]

for i, (old, new) in enumerate(EDITS):
    assert s.count(old) == 1, (i, s.count(old), old.splitlines()[0][:70])
    s = s.replace(old, new, 1)

P.write_text(s)
print('port_source.py: A1p + A1p2/A1p3 + A1p5 read-width applied')
