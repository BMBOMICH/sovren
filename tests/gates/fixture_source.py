"""Canonical source generation for raw ABI test transports only.

These crypto/PKIX fixtures intentionally inspect bytes and call raw APIs.
The generated source spells a lexical unsafe boundary before compilation.
This does not change compiler parsing, secret-flow rules, or any oracle.
"""
import re

def unsafe_tasks(source):
    lines=source.splitlines(True);out=[];i=0
    task=re.compile(r"^[A-Za-z_]\w*(?: [^:\n]*)?:\s*$")
    while i<len(lines):
        line=lines[i];out.append(line);i+=1
        if not task.fullmatch(line.rstrip("\n")):continue
        end=i
        while end<len(lines) and (not lines[end].strip() or lines[end][0].isspace() or lines[end].lstrip().startswith("#")):
            end+=1
        out.append("    unsafe:\n")
        out.extend("    "+x if x.strip() else x for x in lines[i:end])
        i=end
    return "".join(out)
