#!/usr/bin/env python3
"""Lower selected retained integer algorithms to audited native implementation C.

This developer generator handles a deliberately bounded statement/expression
subset. It is not called by the shipped compiler. Evaluation order, wrapping
arithmetic and the existing callbacks are preserved. Program parsing and every
optimization remain live work on each translation; no input or output is cached.
"""
import argparse
from pathlib import Path
import re
from keyword_ids import function

ROOT = Path(__file__).resolve().parent
NAMES = ["expr_lvl", "primary", "unary_expr", "load_name", "do_call", "apply_op", "st_decl", "st_if", "st_return",
         "lir_x_take", "lir_x_reuse", "lir_x_iprom", "lir_x_ipup",
         "lir_x_ipsafe", "lir_x_ipbusy", "lir_x_ipval", "lir_x_bce",
         "lir_x_rng_init", "lir_x_rng_fold", "lir_x_bc_loop",
         "dce_fact", "source_lines", "sov_mark",
         "lower_ir_x64", "cfg_dominators", "ir_verify", "close_task",
         "top_line", "compile_src", "body_line", "dce_scan",
         "lir_x_ivals", "lir_x_pin", "lir_x_reads", "lir_x_rng_get",
         "lir_x_immprep", "lir_x_ucnt", "lir_x_ipend", "lir_x_vreg",
         "lir_x_lreg", "lir_x_slp_match", "lir_x_slp_mem", "lir_x_vec_match",
         "lir_x_vdef", "lir_x_lhom", "lir_x_xhom", "cfg_dom_walk",
         "source_maybe_sugar", "dbytes", "dstrz", "native_hex",
         "native_reloc", "native_graphref", "native_body", "native_one",
         "native_callfix", "native_add", "emit_compiler_native", "native_entryid", "native_spanok", "native_graphdata", "emit_hex"]
# Additional bounded integer pass drivers retain their source implementations.
NAMES += ["cfg_new", "cfg_edge", "cfg_rpo", "cfg_dom", "cfg_inter",
          "cfg_reset", "cfg_leave", "cfg_intervals", "cfg_need_iv",
          "fx_init", "fx_insr", "fx_ist", "fx_short", "fx_set", "fx_site",
          "fx_build", "fx_widen", "fx_relax", "lir_x_getr", "lir_x_get",
          "lir_x_put", "lir_x_vslot", "lir_x_imv", "lir_x_srslot",
          "lir_x_fldx", "lir_x_fstx", "lir_x_movrr", "lir_x_vec_get",
          "lir_x_mbyte", "lir_x_immr", "lir_x_ldfm", "lir_x_x2r",
          "lir_x_xmov", "lir_x_iscall", "lir_x_aimm", "lir_x_imul_imm",
          "lir_x_vec_mem", "lir_x_ret", "lir_x_stom", "lir_x_ldrr",
          "lir_x_vec_base", "lir_x_margs", "lir_x_cnst2", "lir_x_call",
          "lir_x_xfree", "lir_x_luse", "lir_x_ucnt1", "lir_x_ucnt2",
          "lir_x_uread", "lir_x_umap", "lir_x_negr", "lir_x_notr",
          "lir_x_r2x", "lir_x_xsts", "lir_x_dominates", "lir_x_lprom",
          "lir_x_fvals", "lir_x_jhome", "lir_x_jcheck", "lir_x_jvalue",
          "ips_run", "ips_recfg", "ips_clone", "ips_eval", "ips_save",
          "ips_target", "ips_plain", "ips_put", "ips_value", "ips_freads",
          "eskip", "kw_at", "stmt_at", "is_text", "cexpr", "close_block",
          "open_task", "print_one", "loc_bind", "ir_call_rec", "pop_reg"]
INLINE = ("is_wordc", "kind_of", "val_of", "set_val", "set_kind",
          "is_sov", "lir_x_defs", "lir_x_reads", "lir_x_pure",
          "lir_x_lreg", "lir_x_vreg", "lir_x_lhom", "lir_x_xhom")

PREC = {"or":1,"and":2,"=":3,"is":3,"!=":3,"<":3,">":3,"<=":3,">=":3,
        "|":4,"^":5,"&":6,"<<":7,">>":7,"+":8,"-":8,"*":9,"/":9,"%":9}
TOKEN = re.compile(r'\s*("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[A-Za-z_]\w*|[0-9]+|!=|<=|>=|<<|>>|[^\s])')

class Lower:
    def __init__(self, globals, signatures):
        self.globals, self.signatures = globals, signatures
        self.calls, self.fields, self.serial = set(), set(), 0
        self.dependencies, self.deps = {}, set()
    def temp(self):
        self.serial += 1
        return f"a_{self.serial}"
    def var(self,name):
        if name in self.globals and name not in self.locals:
            self.fields.add(name)
            return name
        return "v_"+name
    def call(self,name,args):
        builtin = dict(peek_byte="(I)*(B*)({0}+{1})",peek_i32="(I)*(W*)({0}+{1})",
                       peek_i64="*(I*)({0}+{1})",peek_ptr="*(I*)({0}+{1}*8)",
                       poke_byte="(*(B*)({0}+{1})=(B){2},(I){2})",
                       poke_i32="(*(W*)({0}+{1})=(W){2},(I){2})",
                       poke_i64="(*(I*)({0}+{1})={2},(I){2})",
                       bor="(I)((U){0}|(U){1})",band="(I)((U){0}&(U){1})",
                       bxor="(I)((U){0}^(U){1})",bnot="(I)~(U){0}",
                       bshl="(I)((U){0}<<((U){1}&63))",bshr="(I)((U){0}>>((U){1}&63))",
                       bsar="({0}>>((U){1}&63))",wrap_add="(I)((U){0}+(U){1})",
                       wrap_sub="(I)((U){0}-(U){1})",wrap_mul="(I)((U){0}*(U){1})")
        names=[self.temp() for _ in args]
        prefix="".join(f"I {n}={a};" for n,a in zip(names,args))
        if name in builtin: result=builtin[name].format(*names)
        elif name in INLINE:
            self.deps.add(name)
            result="compiler_inline_"+name+"("+",".join(names)+")"
        else:
            if name not in self.signatures: raise ValueError((name,"unsupported intrinsic"))
            assert len(args)==self.signatures[name],(name,len(args),self.signatures[name])
            self.calls.add(name)
            result="sov_"+name+"("+",".join(names)+")"
        return "({"+prefix+result+";})"
    def expr(self,text):
        self.tokens=TOKEN.findall(text);self.pos=0
        result=self.binary(1)
        assert self.pos==len(self.tokens),(text,self.tokens[self.pos:])
        return result
    def binary(self,minimum):
        left=self.atom()
        while self.pos<len(self.tokens):
            op=self.tokens[self.pos];prec=PREC.get(op,0)
            if prec<minimum:break
            self.pos+=1
            if op=="is" and self.pos<len(self.tokens) and self.tokens[self.pos]=="not":
                self.pos+=1;op="!="
            right=self.binary(prec+1)
            cop={"is":"==","=":"==","and":"&&","or":"||"}.get(op,op)
            if op in ("and","or"):left=f"({left}{cop}{right})"
            else:
                a,b=self.temp(),self.temp()
                if op==">>":operation=f"((U){a}>>((U){b}&63))"
                elif op=="<<":operation=f"((U){a}<<((U){b}&63))"
                else:operation=f"({a}{cop}{b})"
                left=f"({{I {a}={left};I {b}={right};(I){operation};}})"
        return left
    def atom(self):
        t=self.tokens[self.pos];self.pos+=1
        if t in ("-","not","+"):
            return "("+{"-":"-","not":"!","+":"+"}[t]+self.atom()+")"
        if t=="(":
            value=self.binary(1);assert self.tokens[self.pos]==")";self.pos+=1;return value
        if t[0] in "\"'":
            # Inline, RIP-relative literal bytes need no external rodata or
            # absolute address fixup. Numeric asm labels are local to each use.
            import ast
            raw=ast.literal_eval(t).encode()+b"\0"
            name=self.temp()
            seq=",".join(map(str,raw))
            return '({I '+name+';__asm__ volatile("lea 1f(%%rip),%0\\n\\tjmp 2f\\n1:\\n\\t.byte '+seq+'\\n2:" : "=r"('+name+'));'+name+';})'
        if t[0].isdigit():return f"((I){t}UL)"
        if self.pos<len(self.tokens) and self.tokens[self.pos]=="(":
            self.pos+=1;args=[]
            if self.tokens[self.pos]!=")":
                while True:
                    args.append(self.binary(1))
                    if self.tokens[self.pos]!=",":break
                    self.pos+=1
            assert self.tokens[self.pos]==")";self.pos+=1
            return self.call(t,args)
        assert re.fullmatch(r"[A-Za-z_]\w*",t),t
        return self.var(t)
    def task(self,source,name):
        self.deps=set()
        raw=function(source,name)
        # Stop before adjacent global cells included by the historical extractor.
        lines=[]
        for line in raw.splitlines()[1:]:
            if line and not line[0].isspace() and not line.startswith("#"):break
            tokens=TOKEN.findall(line)
            if "#" in tokens: tokens=tokens[:tokens.index("#")]
            if not tokens:continue
            indent=len(line)-len(line.lstrip())
            lines.append((indent," ".join(tokens)))
        header=raw.splitlines()[0];args=header[:-1].split()[1:]
        assigned={m.group(1) for _,line in lines if (m:=re.match(r"(\w+) : ",line))}
        self.locals=set(args)|(assigned-self.globals)
        out=["I k_compiler_auto_"+name+"("+(",".join("I v_"+a for a in args) or "void")+"){" ]
        if self.locals-set(args):out.append("  I "+",".join("v_"+n+"=0" for n in sorted(self.locals-set(args)))+";")
        levels=[]
        for indent,line in lines:
            while levels and levels[-1]>=indent:
                levels.pop();out.append("  "*len(levels)+"}")
            prefix="  "*(len(levels)+1)
            if line=="if not":out.append(prefix+"else {");levels.append(indent)
            elif line.startswith("if "):out.append(prefix+"if("+self.expr(line[3:])+"){" );levels.append(indent)
            elif line.startswith("as long as "):out.append(prefix+"while("+self.expr(line[11:])+"){" );levels.append(indent)
            elif line.startswith("return "):out.append(prefix+"return "+self.expr(line[7:])+";")
            elif line=="leave":out.append(prefix+"break;")
            elif line.startswith("print "):
                self.calls.add("native_print")
                out.append(prefix+"sov_native_print("+self.expr(line[6:])+");")
            else:
                m=re.match(r"(\w+) : (.*)",line)
                if m:out.append(prefix+self.var(m.group(1))+"="+self.expr(m.group(2))+";")
                else:out.append(prefix+self.expr(line)+";")
        while levels:levels.pop();out.append("  "*len(levels)+"}")
        out.append("  return 0;\n}")
        self.dependencies[name]=set(self.deps)
        return "\n".join(out)

def generate_with_dependencies():
    source=(ROOT/"native_core.sov").read_text()
    globals=set(re.findall(r"^([A-Za-z_]\w*): [^\n]*$",source,re.M))
    signatures={m.group(1):len((m.group(2) or "").split()) for m in re.finditer(r"^([A-Za-z_]\w*)(?: ([A-Za-z_0-9 ]+))?:$",source,re.M)}
    signatures["native_print"] = 1
    lower=Lower(globals,signatures)
    helpers=[lower.task(source,name).replace("I k_compiler_auto_"+name+"(",
             "static inline __attribute__((always_inline)) I compiler_inline_"+name+"(",1) for name in INLINE]
    bodies=[lower.task(source,name) for name in NAMES]
    dependencies={name:set(values) for name,values in lower.dependencies.items()}
    changed=True
    while changed:
        changed=False
        for name,values in dependencies.items():
            extra=set().union(*(dependencies.get(dep,set()) for dep in values))-values if values else set()
            if extra:values.update(extra);changed=True
    text="/* Generated selected integer algorithms; see gen_compiler_algorithms.py. */\n"
    text+="\n".join("G("+name+");" for name in sorted(lower.fields))+"\n"
    text+="\n".join("extern I sov_"+name+"("+(",".join(["I"]*signatures[name]) or "void")+");" for name in sorted(lower.calls))+"\n"
    return text+"\n".join(helpers+bodies)+"\n",dependencies

def generate():
    return generate_with_dependencies()[0]

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--write",action="store_true");a=ap.parse_args()
    generated=generate();p=ROOT/"kernels_compiler_algorithms.inc"
    if a.write:p.write_text(generated)
    else:assert p.read_text()==generated,"stale selected native algorithms"
    print(len(NAMES),"integer algorithms; explicit sequenced evaluation")
if __name__=="__main__":main()
