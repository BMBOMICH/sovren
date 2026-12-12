"""Author narrow lexical raw-ABI scopes in generated test fixtures.

This helper never compiles, reads compiler output, changes an oracle, or scopes
private compiler sources. Pure statements retain checked arithmetic. Raw APIs
and their transitive wrappers are acknowledged only at the statement that uses
them. Safety fixtures use the safe handle ABI and remain outside these scopes.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
TASK = re.compile(r"^(?:private )?([A-Za-z_]\w*)(?: [^:\n]*)?:\s*$")
SAFE = set("wrap_add wrap_sub wrap_mul _sov_slice_new _sov_slice_len _sov_slice_sub _sov_slice_free _sov_secret_active _sov_secret_last_word _sov_secret_last_byte _sov_secret_wipe_failures".split())
RAW = set("rt_fault_exit peek_byte peek_i64 peek_i32 peek_ptr poke_byte poke_i64 poke_i32 cfunc syscall addr_of arena_alloc atomic_add atomic_load atomic_store atomic_swap atomic_cas array_sum array_sum_i64 array_sum_f64 dot_product dot_product_i64 dot_product_f64 simd_strlen simd_copy simd_find simd_memmem simd_set simd_eq sw_sha256 hw_crc32 hw_sha256 hw_ecb_enc hw_ecb_dec hw_aesctr hw_chacha20 hw_matmul_f64 hw_sin_fma wipe".split())

def _code(source):
    # Preserve offsets/newlines while ignoring strings and comments.
    out=[];quote=None;comment=False;escape=False
    for c in source:
        if c == "\n":
            out.append(c);comment=False;escape=False
        elif comment:out.append(" ")
        elif quote:
            out.append(" ")
            if escape:escape=False
            elif c == "\\":escape=True
            elif c == quote:quote=None
        elif c in (chr(34),chr(39)):quote=c;out.append(" ")
        elif c == "#":comment=True;out.append(" ")
        else:out.append(c)
    return "".join(out)

def _raw(name):
    return name not in SAFE and (name.startswith("_sov_") or name in RAW)

def _tasks(source):
    lines=_code(source).splitlines();result={};current=None
    for line in lines:
        match=TASK.fullmatch(line)
        if match:
            current=match.group(1);result.setdefault(current,[])
        elif line and not line[0].isspace():current=None
        elif current:result[current].append(line)
    return result

def _effects(source):
    runtime=(ROOT/"tools/fast/rt.sov").read_text()
    texts=[source,runtime];seen=set();pending=[(source,ROOT/"library")]
    while pending:
        text,base=pending.pop()
        for line in _code(text).splitlines():
            match=re.fullmatch(r"(?:use|include) ([^\s]+)\s*",line)
            if not match:continue
            name=match.group(1)
            target=(ROOT/"library"/(name+".sov")) if line.startswith("use ") else base/name
            target=target.resolve()
            if target in seen or not target.is_file():continue
            seen.add(target);data=target.read_text();texts.append(data);pending.append((data,target.parent))
    nodes={}
    for text in texts:
        for name,body in _tasks(text).items():nodes.setdefault(name,[]).extend(body)
    calls={name:set(re.findall(r"\b([A-Za-z_]\w*)\s*\(","\n".join(body))) for name,body in nodes.items()}
    required={name for name,body in nodes.items() if name not in SAFE and
              (any(_raw(n) for n in calls[name]) or re.search(r"\b(?:unsafe|addr_of|wipe)\b|\bas (?:ptr|text)\b","\n".join(body)))}
    while True:
        added={name for name in nodes if name not in SAFE and calls[name] & required}-required
        if not added:break
        required.update(added)
    return required

def unsafe_tasks(source):
    lines=source.splitlines(True);clean=_code(source).splitlines(True);effects=_effects(source)
    def needs(text):
        words=re.findall(r"\b([A-Za-z_]\w*)\s*\(",text)
        return any(_raw(word) or word in effects for word in words) or bool(re.search(r"\b(?:addr_of|wipe)\b|\bas (?:ptr|text)\b",text))
    out=[];i=0;unsafe_indent=None
    while i<len(lines):
        line=lines[i];code=clean[i];indent=len(code)-len(code.lstrip())
        if code.strip() and unsafe_indent is not None and indent<=unsafe_indent:unsafe_indent=None
        if code.strip()=="unsafe:":unsafe_indent=indent
        if not code.strip() or unsafe_indent is not None or not line[:1].isspace() or not needs(code):
            out.append(line);i+=1;continue
        end=i+1
        # A raw condition owns its whole control construct, including siblings
        # such as if-not; explicit safe bounds tests never use a raw condition.
        control=code.lstrip().startswith(("if ","as long as ","match ","repeat "))
        if control:
            while end<len(lines):
                next_code=clean[end];n=len(next_code)-len(next_code.lstrip())
                if next_code.strip() and n<=indent:
                    if n==indent and next_code.strip()=="if not":end+=1;continue
                    break
                end+=1
        else:
            while end<len(lines):
                next_code=clean[end];n=len(next_code)-len(next_code.lstrip())
                if n!=indent or not needs(next_code) or next_code.lstrip().startswith(("if ","as long as ","match ","repeat ")):break
                end+=1
        out.append(" "*indent+"unsafe:\n")
        out.extend("    "+x if x.strip() else x for x in lines[i:end]);i=end
    return "".join(out)


def relocated_core(source):
    """Keep canonical relative includes valid in a private /tmp compiler."""
    for name in ('borrow_check.sov', 'float_narrow.sov'):
        source = source.replace('include ' + name, 'include ' + str(ROOT/'tools/fast'/name))
    return source
