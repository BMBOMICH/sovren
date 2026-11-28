#!/usr/bin/env python3
"""Maintenance-only, fail-closed translation of the retained Wasm oracle to Sovren.

Clang supplies typed C syntax. The generated .sov retains explicit integer widths,
record copies, short circuit evaluation, pointer scaling and control flow.
Shipping drivers never invoke Clang, Python, C or a linker.
"""
from pathlib import Path
import argparse, ast, json, re, subprocess, tempfile
ROOT=Path(__file__).resolve().parents[2]
def children(n):return n.get("inner",[])
def typ(n):return n.get("type",{}).get("qualType","void")
def clean(t):return re.sub(r"\b(const|volatile|restrict|struct)\b","",t).strip()
class Translator:
 def __init__(self,tree):
  self.tree=tree;self.alias={"U":"unsigned long long","I":"long long","D":"unsigned int","B":"unsigned char","Alloc":"void *","Write":"void *"}
  self.records={};self.fields={};self.enums={};self.globals={};self.output=[];self.initial=[];self.counter=0
  last=None
  for n in children(tree):
   if n.get("kind")=="RecordDecl" and n.get("completeDefinition"):last=n
   if n.get("kind")=="TypedefDecl" and last and typ(n).startswith("struct "):
    name=n["name"];off=0;align=1;fs=[]
    for f in children(last):
     size,al=self.layout(typ(f));off=(off+al-1)//al*al
     self.fields[f["id"]]=(off,typ(f));fs.append((off,typ(f)))
     off+=size;align=max(align,al)
    self.records[name]=((off+align-1)//align*align,align,fs);last=None
   if n.get("kind")=="EnumDecl":
    value=0
    for e in children(n):
     if children(e):value=self.const(children(e)[0])
     self.enums[e["id"]]=value;value+=1
  for n in children(tree):
   if n.get("kind")=="VarDecl":
    name="wb_g_"+n["name"];self.globals[n["id"]]=name
    size,al=self.layout(typ(n));init=children(n)[-1] if children(n) else None
    raw=self.constant_bytes(init,typ(n)) if init else bytes(size)
    self.output.append(name+": 0")
    self.initial.append((name,raw))
 def layout(self,t):
  t=clean(t)
  m=re.fullmatch(r"(.*)\[(\d+)\]",t)
  if m:
   z,a=self.layout(m[1]);return z*int(m[2]),a
  if "*" in t:return 8,8
  if t in self.alias:return self.layout(self.alias[t])
  if t in self.records:return self.records[t][:2]
  if t in ("char","signed char","unsigned char"):return 1,1
  if t in ("short","unsigned short"):return 2,2
  if t in ("int","unsigned int"):return 4,4
  if t in ("long","unsigned long","long long","unsigned long long"):return 8,8
  if t=="void":return 0,1
  raise ValueError(("unknown type",t))
 def aggregate(self,t):return clean(t) in self.records or "[" in t
 def unsigned(self,t):
  t=clean(t)
  return "*" in t or t in ("U","D","B","Alloc","Write") or t.startswith("unsigned")
 def pointee(self,t):
  t=clean(t)
  if t.endswith("*"):return t[:-1].strip()
  m=re.fullmatch(r"(.*)\[\d+\]",t)
  if m:return m[1]
  raise ValueError(("not a pointer",t))
 def const(self,n):
  k=n.get("kind")
  if "value" in n and k in ("IntegerLiteral","CharacterLiteral","ConstantExpr"):return int(n["value"])
  if k=="DeclRefExpr":return self.enums[n["referencedDecl"]["id"]]
  if k in ("ImplicitCastExpr","CStyleCastExpr","ParenExpr","ConstantExpr"):return self.const(children(n)[0])
  if k=="ImplicitValueInitExpr":return 0
  if k=="UnaryOperator":
   v=self.const(children(n)[0]);return {"-":lambda:-v,"+":lambda:v,"~":lambda:~v,"!":lambda:int(not v)}[n["opcode"]]()
  if k=="BinaryOperator":
   a,b=map(self.const,children(n));return {"+":lambda:a+b,"-":lambda:a-b,"*":lambda:a*b,"<<":lambda:a<<b,"|":lambda:a|b,"&":lambda:a&b}[n["opcode"]]()
  raise ValueError(("not constant",k,n))
 def constant_bytes(self,n,t):
  size,_=self.layout(t)
  if n.get("kind")=="StringLiteral":return ast.literal_eval(n["value"]).encode("latin1")+b"\0"
  if n.get("kind")=="InitListExpr":
   parts=children(n) or n.get("array_filler",[])[1:]
   ct=clean(t)
   if ct in self.records:items=self.records[ct][2]
   else:
    et=self.pointee(t);z,_=self.layout(et);items=[(i*z,et) for i in range(size//z)]
   out=bytearray(size)
   for (off,et),part in zip(items,parts):
    raw=self.constant_bytes(part,et);out[off:off+len(raw)]=raw
   return bytes(out)
  return (self.const(n)&((1<<(size*8))-1)).to_bytes(size,"little")
 def emit(self,s):self.lines.append("  "*self.ind+s)
 def temp(self,expr):
  self.counter+=1;v="w"+str(self.counter);self.emit(v+": "+expr);return v
 def cast(self,v,t):
  if self.aggregate(t) or "*" in t or clean(t) in ("void","Alloc","Write"):return v
  z,_=self.layout(t)
  if z==8:return v
  if self.unsigned(t):return "band("+v+","+str((1<<(z*8))-1)+")"
  return "bsar(bshl("+v+","+str(64-z*8)+"),"+str(64-z*8)+")"
 def addr(self,n):
  k=n.get("kind");ch=children(n)
  if k in ("ParenExpr","ImplicitCastExpr"):return self.addr(ch[0])
  if k=="DeclRefExpr":
   i=n["referencedDecl"]["id"]
   if i in self.globals:return self.globals[i]
   return "wf + "+str(self.locals[i][0])
  if k=="MemberExpr":
   base=self.expr(ch[0]) if n["isArrow"] else self.addr(ch[0])
   off,_=self.fields[n["referencedMemberDecl"]]
   return self.temp(base+" + "+str(off))
  if k=="ArraySubscriptExpr":
   base=self.expr(ch[0]);index=self.expr(ch[1]);z,_=self.layout(typ(n))
   return self.temp(base+" + ("+index+") * "+str(z))
  if k=="UnaryOperator" and n["opcode"]=="*":return self.expr(ch[0])
  raise ValueError(("address",k,n))
 def read(self,a,t):
  if self.aggregate(t):return a
  z,_=self.layout(t)
  return self.temp(self.cast("peek_"+("byte" if z==1 else "i"+str(z*8))+"("+a+",0)",t))
 def store(self,a,t,v):
  if self.aggregate(t):
   self.emit("dummy: wb_copy("+a+","+v+","+str(self.layout(t)[0])+")")
  else:
   z,_=self.layout(t);self.emit("poke_"+("byte" if z==1 else "i"+str(z*8))+"("+a+",0,"+v+")")
 def init(self,a,t,n):
  k=n.get("kind");ct=clean(t)
  if k=="ImplicitValueInitExpr":
   self.emit("dummy: wb_zero("+a+","+str(self.layout(t)[0])+")");return
  if k=="InitListExpr":
   self.emit("dummy: wb_zero("+a+","+str(self.layout(t)[0])+")")
   parts=children(n)
   if not parts:parts=n.get("array_filler",[])[1:]
   if ct in self.records:items=self.records[ct][2]
   else:
    et=self.pointee(t);z,_=self.layout(et);items=[(i*z,et) for i in range(self.layout(t)[0]//z)]
   for (off,et),part in zip(items,parts):
    if part.get("kind")!="ImplicitValueInitExpr":self.init(a+" + "+str(off),et,part)
   return
  if k=="StringLiteral" and "[" in t:
   raw=ast.literal_eval(n["value"]).encode("latin1")+b"\0"
   for i,v in enumerate(raw):self.emit("poke_byte("+a+","+str(i)+","+str(v)+")")
   return
  self.store(a,t,self.expr(n))
 def binary(self,op,a,b,at,bt,rt):
  if op in ("+","-") and "*" in at:
   if "*" in bt:
    return "(("+a+") - ("+b+")) / "+str(self.layout(self.pointee(at))[0])
   z,_=self.layout(self.pointee(at));b="("+b+") * "+str(z)
  elif op=="+" and "*" in bt:
   z,_=self.layout(self.pointee(bt));a="("+a+") * "+str(z)
  fun={"&":"band","|":"bor","^":"bxor","<<":"bshl",">>":"bshr" if self.unsigned(at) else "bsar"}
  if op in ("/","%") and self.unsigned(at):e=("wb_udiv" if op=="/" else "wb_urem")+"("+a+","+b+")"
  elif op in fun:e=fun[op]+"("+a+","+b+")"
  elif op in ("<",">","<=",">=") and self.unsigned(at):
   e="bxor("+a+",9223372036854775808) "+op+" bxor("+b+",9223372036854775808)"
  else:e="("+a+") "+{"==":"is","!=":"is not"}.get(op,op)+" ("+b+")"
  return self.cast(e,rt)
 def expr(self,n):
  k=n.get("kind");ch=children(n);t=typ(n)
  if k in ("IntegerLiteral","CharacterLiteral"):return str(int(n["value"])&((1<<64)-1))
  if k=="DeclRefExpr":
   i=n["referencedDecl"]["id"]
   if i in self.enums:return str(self.enums[i])
   if n["referencedDecl"]["kind"]=="FunctionDecl":return "wb_"+n["referencedDecl"]["name"]
   return self.read(self.addr(n),t)
  if k=="StringLiteral":return n["value"] # Clang has already escaped C text.
  if k in ("ParenExpr","ConstantExpr"):return self.expr(ch[0])
  if k in ("ImplicitCastExpr","CStyleCastExpr"):
   if n.get("castKind")=="ArrayToPointerDecay":return self.addr(ch[0]) if ch[0]["kind"]!="StringLiteral" else self.expr(ch[0])
   return self.cast(self.expr(ch[0]),t)
  if k in ("MemberExpr","ArraySubscriptExpr"):return self.read(self.addr(n),t)
  if k=="UnaryExprOrTypeTraitExpr":
   assert n["name"]=="sizeof"
   return str(self.layout(n.get("argType",{}).get("qualType",typ(ch[0]) if ch else ""))[0])
  if k=="UnaryOperator":
   op=n["opcode"]
   if op=="&":return self.addr(ch[0])
   if op=="*":return self.read(self.addr(n),t)
   if op in ("++","--"):
    a=self.addr(ch[0]);v=self.read(a,t);delta=self.layout(self.pointee(t))[0] if "*" in t else 1
    z=self.temp(self.cast(v+(" + " if op=="++" else " - ")+str(delta),t));self.store(a,t,z)
    return v if n.get("isPostfix") else z
   v=self.expr(ch[0])
   return self.temp(self.cast({"!":"("+v+") is 0","~":"bnot("+v+")","-":"0 - ("+v+")","+":v}[op],t))
  if k in ("BinaryOperator","CompoundAssignOperator"):
   op=n["opcode"]
   if op=="=":
    a=self.addr(ch[0]);v=self.expr(ch[1]);self.store(a,typ(ch[0]),v);return v
   if k=="CompoundAssignOperator":
    a=self.addr(ch[0]);old=self.read(a,typ(ch[0]));v=self.expr(ch[1])
    z=self.temp(self.binary(op[:-1],old,v,typ(ch[0]),typ(ch[1]),t));self.store(a,typ(ch[0]),z);return z
   if op==",":self.expr(ch[0]);return self.expr(ch[1])
   if op in ("&&","||"):
    v=self.expr(ch[0]);z=self.temp("("+v+") is not 0")
    self.emit("if "+z+(" is 1" if op=="&&" else " is 0"));self.ind+=1
    v=self.expr(ch[1]);self.emit(z+": ("+v+") is not 0");self.ind-=1;return z
   a=self.expr(ch[0]);b=self.expr(ch[1]);return self.temp(self.binary(op,a,b,typ(ch[0]),typ(ch[1]),t))
  if k=="ConditionalOperator":
   c=self.expr(ch[0]);v=self.temp("0");self.emit("if "+c+" is not 0");self.ind+=1
   a=self.expr(ch[1]);self.emit(v+": "+a);self.ind-=1;self.emit("if not");self.ind+=1
   b=self.expr(ch[2]);self.emit(v+": "+b);self.ind-=1;return v
  if k=="CallExpr":
   fn=ch[0]
   while fn["kind"] in ("ImplicitCastExpr","ParenExpr"):fn=children(fn)[0]
   if fn["kind"]=="MemberExpr":
    assert fn["name"] in ("alloc","write");name="wb_"+fn["name"]+"_callback"
   else:
    assert fn["kind"]=="DeclRefExpr";name="wb_"+fn["referencedDecl"]["name"]
   args=[self.expr(x) for x in ch[1:]]
   return self.temp(name+"("+",".join(args)+")")
  raise ValueError(("expression",k,n))
 def return_(self,n):
  v=self.expr(children(n)[0]) if children(n) else "0"
  if self.aggregate(self.returntype):
   v=self.temp("wb_clone("+v+","+str(self.layout(self.returntype)[0])+")")
  else:v=self.temp(v)
  self.emit("wb_sp: wf");self.emit("return "+v)
 def stmt(self,n):
  k=n.get("kind");ch=children(n)
  if not k:return
  if k=="CompoundStmt":
   for x in ch:self.stmt(x)
  elif k=="DeclStmt":
   for x in ch:
    if children(x):self.init("wf + "+str(self.locals[x["id"]][0]),typ(x),children(x)[-1])
  elif k=="IfStmt":
   c=self.expr(ch[0]);self.emit("if "+c+" is not 0");self.ind+=1;self.stmt(ch[1]);self.ind-=1
   if len(ch)>2:self.emit("if not");self.ind+=1;self.stmt(ch[2]);self.ind-=1
  elif k=="ReturnStmt":self.return_(n)
  elif k in ("ForStmt","WhileStmt","DoStmt"):
   if k=="ForStmt":self.stmt(ch[0]);cond,step,body=ch[2],ch[3],ch[4]
   elif k=="WhileStmt":cond,body=ch;step=None
   else:body,cond=ch;step=None
   stop=self.temp("0");self.emit("as long as "+stop+" is 0");self.ind+=1
   if k!="DoStmt" and cond.get("kind"):
    c=self.expr(cond);self.emit("if "+c+" is 0");self.ind+=1;self.emit("leave");self.ind-=1
   # Single-iteration inner loop gives C continue its exact for-step semantics.
   self.emit("as long as 1 is 1");self.ind+=1;self.flow.append(("loop",stop));self.stmt(body);self.flow.pop();self.emit("leave");self.ind-=1
   self.emit("if "+stop+" is 1");self.ind+=1;self.emit("leave");self.ind-=1
   if step:self.expr(step)
   if k=="DoStmt":
    c=self.expr(cond);self.emit("if "+c+" is 0");self.ind+=1;self.emit(stop+": 1");self.ind-=1
   self.ind-=1
  elif k=="BreakStmt":
   kind,stop=self.flow[-1]
   if kind=="loop":self.emit(stop+": 1")
   self.emit("leave")
  elif k=="ContinueStmt":
   assert self.flow[-1][0]=="loop";self.emit("leave")
  elif k=="SwitchStmt":
   value=self.expr(ch[0]);active=self.temp("0")
   self.emit("as long as 1 is 1");self.ind+=1;self.flow.append(("switch",None))
   def label(node):
    nk=node.get("kind");cc=children(node)
    if nk=="CaseStmt":
     test=self.expr(cc[0]);self.emit("if "+value+" is "+test);self.ind+=1;self.emit(active+": 1");self.ind-=1;label(cc[1])
    elif nk=="DefaultStmt":self.emit(active+": 1");label(cc[0])
    else:
     self.emit("if "+active+" is 1");self.ind+=1;self.stmt(node);self.ind-=1
   for x in children(ch[1]):label(x)
   self.flow.pop();self.emit("leave");self.ind-=1
  else:self.expr(n)
 def function(self,n):
  self.locals={};off=0
  def alloc(x):
   nonlocal off
   if x.get("kind") in ("VarDecl","ParmVarDecl"):
    z,a=self.layout(typ(x));off=(off+a-1)//a*a;self.locals[x["id"]]=(off,typ(x));off+=z
   for c in children(x):alloc(c)
  alloc(n)
  params=[x for x in children(n) if x.get("kind")=="ParmVarDecl"]
  self.lines=["wb_"+n["name"]+(" "+" ".join("wp"+str(i) for i in range(len(params))) if params else "")+":"]
  self.ind=1;self.flow=[];self.returntype=typ(n).split(" (")[0]
  self.emit("wf: wb_sp");self.emit("wb_sp: wb_sp + "+str((off+15)//16*16))
  self.emit("if wb_sp > wb_stack_end");self.ind+=1;self.emit("stop 74");self.ind-=1
  for i,p in enumerate(params):self.store("wf + "+str(self.locals[p["id"]][0]),typ(p),"wp"+str(i))
  self.stmt(next(x for x in children(n) if x.get("kind")=="CompoundStmt"))
  self.emit("wb_sp: wf");self.emit("return 0");self.output.extend(self.lines);self.output.append("")
 def translate(self):
  for n in children(self.tree):
   if n.get("kind")=="FunctionDecl" and any(x.get("kind")=="CompoundStmt" for x in children(n)):self.function(n)
  self.output+=["wb_init:","  wb_sp: syscall(9,0,8388608,3,34,0 - 1,0)","  if wb_sp < 0","    stop 74","  wb_stack_end: wb_sp + 8388608"]
  for name,raw in self.initial:
   self.output.append("  "+name+": wb_alloc_callback("+str(len(raw))+")")
   for i in range(0,len(raw),120):self.output.append('  dummy: wb_hex('+name+' + '+str(i)+',"'+raw[i:i+120].hex()+'",'+str(len(raw[i:i+120])*2)+')')
  self.output+=["  return 0"]
  return "# Generated by translate_wasm.py from the retained typed oracle.\n# No C compiler or Python is involved when this .sov emitter runs.\n"+"\n".join(self.output)+"\n"
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",type=Path,default=ROOT/"tools/fast/wasm_writer.sov");a=ap.parse_args()
 p=subprocess.run(["timeout","-k","2s","15s","clang","-Xclang","-ast-dump=json","-fsyntax-only",str(ROOT/"tools/wasm/wasm_backend.c")],capture_output=True,check=True)
 a.output.write_text(Translator(json.loads(p.stdout)).translate())
 print(str(a.output))
if __name__=="__main__":main()
