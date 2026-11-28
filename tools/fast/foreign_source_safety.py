#!/usr/bin/env python3
"""Give trusted foreign compiler internals explicit lexical unsafe boundaries."""
import re

def lexical_source(text):
    pattern=re.compile(r"^([A-Za-z_][A-Za-z_0-9]*(?:[ \t]+[^:\n]+)?:[ \t]*\n)((?:[ \t][^\n]*\n|[ \t]*\n|#[^\n]*\n)*)",re.M)
    def wrap(match):
        header,body=match.groups()
        meaningful=[line for line in body.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if not meaningful:
            return match[0]
        # Idempotent when a previous generation already wrapped this whole task.
        indent=min(len(line)-len(line.lstrip()) for line in meaningful)
        if meaningful[0].strip()=="unsafe:" and all(
                len(line)-len(line.lstrip())>indent for line in meaningful[1:]):
            return match[0]
        prefix=" "*indent
        return header+prefix+"unsafe:\n"+"".join("  "+line if line.strip() and not line.startswith("#") else line
                                                  for line in body.splitlines(keepends=True))
    text = pattern.sub(wrap, text)
    # The bootstrap checks loop exits conservatively even for these guarded
    # optimizer scans. Zero means "no candidate", so an empty scan follows
    # the existing rejection path rather than reading an undefined local.
    initial = {
        "ips_save": ("ipss_qop", "ipss_q"),
        "lir_x_unroll_tail": ("lut_v",),
        "lir_x_vec_byte": ("lvb_root",),
        "lower_ir_x64": ("lxo_qop", "lxo_q"),
    }
    for task, names in initial.items():
        head = re.compile(r"(?m)^(" + re.escape(task) + r"(?: [^\n:]*)?:\n  unsafe:\n)")
        for name in names:
            # Repeated generation must not duplicate an initializer.
            if not re.search(head.pattern + r"(?:    [^\n]*\n)*?    " + name + r": 0\n", text):
                text = head.sub(lambda m: m[1] + "    " + name + ": 0\n", text, count=1)
    return text
