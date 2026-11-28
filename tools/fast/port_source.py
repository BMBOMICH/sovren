"""Build a reviewable Sovren source port from the prototype's typed syntax.

This is a development tool. The resulting compiler contains Sovren tasks and
uses no C compiler, C engine image, or translation cache at runtime.
"""
from pathlib import Path
import ast, json, re, struct

ROOT = Path(__file__).resolve().parents[2]
TREE = json.loads(Path('/tmp/m7/port-ast.json').read_text())
SOURCE = (ROOT/'tools/fast_singlepass.c').read_text()
OUT = ROOT/'tools/fast/pure_engine.sov'
nodes = {}
def walk(n):
    if n.get('kind'):
        yield n
        for c in n.get('inner', []): yield from walk(c)
for n in walk(TREE):
    if 'id' in n: nodes[n['id']] = n

def ty(n): return n.get('type',{}).get('qualType','void')
def clean(t):
    t = re.sub(r'\b(const|volatile|restrict|__restrict)\b', '', t)
    return ' '.join(t.split())
def own(n):
    loc = n.get('loc',{})
    return 'offset' in loc and 'includedFrom' not in loc and (
        not loc.get('file') or loc['file'].endswith('fast_singlepass.c'))

records = {}
aliases = {}
for n in walk(TREE):
    if n.get('kind') == 'RecordDecl' and n.get('completeDefinition'):
        records[n['id']] = n
        if n.get('name'): aliases[n.get('tagUsed','struct')+' '+n['name']] = n['id']
        loc = n.get('loc', {})
        line = loc.get('line')
        if not line and own(n): line = SOURCE.count('\n', 0, loc['offset']) + 1
        if line: aliases['@'+str(line)+':'+str(loc.get('col',0))] = n['id']
    if n.get('kind') == 'TypedefDecl':
        tag = next((x.get('ownedTagDecl',{}).get('id') for x in walk(n) if x.get('ownedTagDecl')), None)
        aliases[n['name']] = tag or clean(n.get('type',{}).get('desugaredQualType', ty(n)))

field_offsets, sizes = {}, {}
def record_id(t):
    t = clean(t)
    if t in records: return t
    found = aliases.get(t)
    if found in records: return found
    if found and found != t: return record_id(found)
    m = re.search(r':(\d+):(\d+)\)',t)
    if m: return aliases['@'+m[1]+':'+m[2]]
    raise ValueError(('record type', t))
def array(t):
    m = re.match(r'^(.*?)(\[.*\])$',clean(t))
    if not m: return None
    dims = re.findall(r'\[([^\]]*)\]',m[2])
    return m[1], dims
def element(t):
    a = array(t)
    if a: return a[0]+''.join('['+x+']' for x in a[1][1:])
    t = clean(t)
    if t.endswith('*'): return t[:-1].strip()
    raise ValueError(('not a pointer',t))
def sizealign(t):
    t = clean(t)
    a = array(t)
    if a:
        z,al = sizealign(element(t)); return z*int(a[1][0]),al
    if '*' in t: return 8,8
    if t in aliases and aliases[t] != t and aliases[t] not in records: return sizealign(aliases[t])
    primitive = {'void':(1,1),'char':(1,1),'signed char':(1,1),'unsigned char':(1,1),
                 'short':(2,2),'unsigned short':(2,2),'short int':(2,2),'unsigned short int':(2,2),
                 'int':(4,4),'unsigned int':(4,4),'long':(8,8),'unsigned long':(8,8),
                 'long int':(8,8),'unsigned long int':(8,8),'long long':(8,8),'unsigned long long':(8,8),
                 'long long int':(8,8),'unsigned long long int':(8,8),'float':(4,4),'double':(8,8),
                 '_Bool':(1,1),'__int128':(16,16),'unsigned __int128':(16,16)}
    if t in primitive: return primitive[t]
    if t.startswith('enum '): return 4,4
    rid = record_id(t)
    if rid in sizes: return sizes[rid]
    rec = records[rid]; at = 0; align = 1
    for f in rec.get('inner',[]):
        if f['kind'] != 'FieldDecl': continue
        z,al = sizealign(ty(f)); align = max(align,al)
        off = 0 if rec['tagUsed']=='union' else (at+al-1)//al*al
        field_offsets[f['id']] = off
        at = max(at,z) if rec['tagUsed']=='union' else off+z
    sizes[rid] = ((at+align-1)//align*align,align)
    return sizes[rid]

def record_field_offset(t,name):
    rid=record_id(t);sizealign(t);rec=records[rid]
    for f in rec.get('inner',[]):
        if f.get('kind')!='FieldDecl':continue
        off=field_offsets[f['id']]
        if f.get('name')==name:return off
        if f.get('name'):continue
        try:return off+record_field_offset(ty(f),name)
        except (KeyError,ValueError):pass
    raise KeyError((t,name))

constants = {};constant_names = {}
for enum in (x for x in walk(TREE) if x.get('kind')=='EnumDecl'):
    value = -1
    for e in enum.get('inner',[]):
        if e['kind']!='EnumConstantDecl': continue
        vals = [x['value'] for x in walk(e) if x.get('kind')=='ConstantExpr' and 'value' in x]
        value = int(vals[0]) if vals else value+1
        constants[e['id']] = value
        constant_names[e['name']] = value

def number(v):
    v = int(v) & ((1<<64)-1)
    return str(v) if v < (1<<63) else '(0 - '+str((1<<64)-v)+')'
def signed(t):
    t=clean(t)
    if t in aliases and aliases[t]!=t and aliases[t] not in records: return signed(aliases[t])
    return 'unsigned' not in t and '*' not in t
def aggregate(t): return bool(array(t)) or (clean(t) not in ('void',) and '*' not in t and sizealign(t)[0]>8)
def read(addr,t):
    z,_=sizealign(t)
    if array(t) or z>8: return addr
    if z==8:return 'peek_i64('+addr+', 0)'
    if z==4:
        s='peek_i32('+addr+', 0)'
        return 'bsar(bshl('+s+', 32), 32)' if signed(t) else s
    if z==2:return 'band(peek_i32('+addr+', 0), 65535)'
    return 'peek_byte('+addr+', 0)'

functions = {n['name']:n for n in TREE['inner'] if n.get('kind')=='FunctionDecl' and own(n) and
             any(c.get('kind')=='CompoundStmt' for c in n.get('inner',[]))}
gvars = [n for n in TREE['inner'] if n.get('kind')=='VarDecl' and own(n)]
for fn in functions.values():
    gvars.extend(n for n in walk(fn) if n.get('kind')=='VarDecl' and n.get('storageClass')=='static')
# The only assembly payload is the independently assembled program runtime.
runtime = next(n for n in TREE['inner'] if n.get('kind')=='VarDecl' and n.get('name')=='FRT_BLOB')
gvars.append(runtime)
gnames = {n['id']:'pg_'+str(i)+'_'+n['name'] for i,n in enumerate(gvars)}
# Globals are numbered by declaration order, so a numeric name baked into a
# hand-written source file silently retargets as soon as any static is added
# before it.  The runtime therefore spells such a reference `@gnames:name@` and
# it is resolved here, against the same table the port body uses.
gname_by_src = {n['name']: gnames[n['id']] for n in gvars}
strings = {}
def literal(n):
    value = n['value']
    try: data=ast.literal_eval('b'+value)
    except (ValueError,SyntaxError): data=ast.literal_eval(value).encode('latin1')
    if data not in strings: strings[data]='pl_'+str(len(strings))
    return strings[data]
def uncast(n):
    while n.get('kind') in ('ImplicitCastExpr','ParenExpr','CStyleCastExpr','ConstantExpr') and n.get('inner'): n=n['inner'][0]
    return n

class Function:
    def __init__(self,fn):
        self.fn=fn;self.lines=[];self.indent=1;self.temps=0;self.offset=0;self.bindings={};self.loops=[];self.switches=[];self.discard=False
        self.params=[x for x in fn.get('inner',[]) if x['kind']=='ParmVarDecl']
        addressed=set()
        for n in walk(fn):
            if n.get('kind')=='UnaryOperator' and n.get('opcode')=='&':
                q=uncast(n['inner'][0])
                if q['kind']=='DeclRefExpr':addressed.add(q['referencedDecl']['id'])
        self.argblock={}
        stored=set()
        for n in walk(fn):
            if n.get('kind')=='BinaryOperator' and n.get('opcode')=='=':
                q=uncast(n['inner'][0])
                if q.get('kind')=='DeclRefExpr':stored.add(q['referencedDecl']['id'])
            if n.get('kind')=='UnaryOperator' and n.get('opcode') in ('++','--'):
                q=uncast(n['inner'][0])
                if q.get('kind')=='DeclRefExpr':stored.add(q['referencedDecl']['id'])
            if n.get('kind')=='DeclStmt':
                for d in n.get('inner',[]):
                    if any(x.get('kind') not in ('AlignedAttr','UnusedAttr') for x in d.get('inner',[])):
                        stored.add(d['id'])
        self.addressed_var_only=set();self.addressed_widen=set()
        for i,n in enumerate(x for x in walk(fn) if x.get('kind') in ('ParmVarDecl','VarDecl')):
            if n['id'] in gnames:continue
            if array(ty(n)) or aggregate(ty(n)):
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
            self.addressed_var_only.add(n['id'])
        for n in walk(fn):
            if n.get('kind')=='CompoundLiteralExpr':self.argblock[n['id']]=self.reserve(sizealign(ty(n))[0],8)
            if n.get('kind')=='CallExpr':
                f=uncast(n['inner'][0]).get('referencedDecl',{}).get('name','')
                if f not in functions or len([x for x in functions[f].get('inner',[]) if x['kind']=='ParmVarDecl'])>7:
                    self.argblock[n['id']]=self.reserve(max(8,len(n['inner'])*8),8)
    def reserve(self,n,al=8):
        self.offset=(self.offset+al-1)//al*al;at=self.offset;self.offset+=n;return at
    def emit(self,s):self.lines.append('    '*self.indent+s)
    def temp(self,e):
        v='t'+str(self.temps);self.temps+=1;self.emit(v+': '+e);return v
    def addr(self,n):
        k=n['kind']; cs=n.get('inner',[])
        if k in ('ParenExpr','ImplicitCastExpr'):return self.addr(cs[0])
        if k=='StringLiteral':return literal(n)
        if k=='DeclRefExpr':
            d=n['referencedDecl'];did=d['id']
            if did in gnames:return gnames[did] if array(ty(n)) or aggregate(ty(n)) else 'addr_of '+gnames[did]
            form,v=self.bindings[did]
            if form=='mem':return 'wrap_add(fr, '+str(v)+')'
            return 'addr_of '+v
        if k=='UnaryOperator' and n['opcode']=='*':return self.expr(cs[0])
        if k=='ArraySubscriptExpr':return 'wrap_add('+self.expr(cs[0])+', wrap_mul('+self.expr(cs[1])+', '+str(sizealign(ty(n))[0])+'))'
        if k=='MemberExpr':
            base=self.expr(cs[0]) if n.get('isArrow') else self.addr(cs[0])
            target=element(ty(cs[0])) if n.get('isArrow') else ty(cs[0]);sizealign(target)
            return 'wrap_add('+base+', '+str(field_offsets[n['referencedMemberDecl']])+')'
        if k=='CompoundLiteralExpr':return 'wrap_add(fr, '+str(self.argblock[n['id']])+')'
        raise ValueError(('lvalue',k,n.get('name')))
    def store(self,n,v):
        q=uncast(n)
        if q['kind']=='DeclRefExpr':
            did=q['referencedDecl']['id']
            if did in gnames and not array(ty(q)) and not aggregate(ty(q)):
                self.emit(gnames[did]+': '+self.cast(v,ty(q)));return
            b=self.bindings.get(did)
            if b and b[0]=='var':self.emit(b[1]+': '+self.cast(v,ty(q)));return
        self.write(self.addr(n),ty(n),v)
    def write(self,addr,t,v):
        z,_=sizealign(t)
        if array(t) or z>8:self.emit('pc_copy('+addr+', '+v+', '+str(z)+')')
        elif z==8:self.emit('poke_i64('+addr+', 0, '+v+')')
        elif z==4:self.emit('poke_i32('+addr+', 0, '+v+')')
        elif z==2:
            self.emit('poke_byte('+addr+', 0, band('+v+', 255))');self.emit('poke_byte('+addr+', 1, band(bshr('+v+', 8), 255))')
        else:self.emit('poke_byte('+addr+', 0, '+v+')')
    def cast(self,v,t):
        z,_=sizealign(t)
        if array(t) or z>=8:return v
        if z==4:return 'bsar(bshl('+v+', 32), 32)' if signed(t) else 'band('+v+', 4294967295)'
        return 'band('+v+', '+str((1<<(8*z))-1)+')'
    def expr(self,n):
        k=n['kind'];cs=n.get('inner',[])
        discard=self.discard;self.discard=False
        if k in ('ParenExpr','ConstantExpr'):return self.expr(cs[0])
        if k=='ImplicitCastExpr':
            if n.get('castKind')=='ArrayToPointerDecay':return self.addr(cs[0])
            return self.cast(self.expr(cs[0]),ty(n)) if n.get('castKind') in ('IntegralCast','IntegralToBoolean') else self.expr(cs[0])
        if k=='CStyleCastExpr':return self.cast(self.expr(cs[0]),ty(n))
        if k in ('IntegerLiteral','CharacterLiteral','FloatingLiteral'):return number(int(float(n['value'])) if k=='FloatingLiteral' else int(n['value']))
        if k=='StringLiteral':return literal(n)
        if k=='ImplicitValueInitExpr':return '0'
        if k=='DeclRefExpr':
            d=n['referencedDecl'];did=d['id']
            if did in constants:return number(constants[did])
            if d['kind']=='FunctionDecl':return 'addr_of pf_'+d['name']
            if did in gnames:return gnames[did]
            if d['name']=='stderr':return '2'
            if d['name']=='stdout':return '1'
            form,v=self.bindings[did]
            if form=='var':
                if did in self.addressed_widen:return self.cast(v,ty(n))
                return v
            return read('wrap_add(fr, '+str(v)+')',ty(n))
        if k in ('MemberExpr','ArraySubscriptExpr'):return read(self.addr(n),ty(n))
        if k=='UnaryExprOrTypeTraitExpr':return str(sizealign(n.get('argType',{}).get('qualType',ty(cs[0]) if cs else 'void'))[0])
        if k=='UnaryOperator':
            op=n['opcode'];q=cs[0]
            if op=='&':return self.addr(q)
            if op=='*':return read(self.expr(q),ty(n))
            if op in ('++','--'):
                step=sizealign(element(ty(q)))[0] if '*' in ty(q) else 1
                if discard and uncast(q).get('kind')=='DeclRefExpr':
                    self.store(q, ('wrap_add' if op=='++' else 'wrap_sub')+'('+self.expr(q)+', '+str(step)+')')
                    return ''
                old=self.temp(self.expr(q))
                value=self.temp(('wrap_add' if op=='++' else 'wrap_sub')+'('+old+', '+str(step)+')');self.store(q,value)
                return old if n.get('isPostfix') else value
            v=self.expr(q)
            return {'!':'('+v+' is 0)','~':'bnot('+v+')','-':'wrap_sub(0, '+v+')','+':v}[op]
        if k in ('BinaryOperator','CompoundAssignOperator'):
            op=n['opcode']
            if op=='=':
                v=self.expr(cs[1])
                if discard:self.store(cs[0],v);return ''
                if re.match(r'^t\d+$',v):self.store(cs[0],v);return v
                v=self.temp(v);self.store(cs[0],v);return v
            if op==',':self.expr(cs[0]);return self.expr(cs[1])
            if op in ('&&','||'):
                left=self.expr(cs[0]);result=self.temp('0' if op=='&&' else '1')
                self.emit('if '+left+(' != 0' if op=='&&' else ' is 0'));self.indent+=1
                right=self.expr(cs[1]);self.emit(result+': ('+right+' != 0)');self.indent-=1;return result
            compound=k=='CompoundAssignOperator'
            if compound:op=op[:-1]
            left=self.expr(cs[0]);right=self.expr(cs[1])
            pointers='*' in ty(cs[0]) or array(ty(cs[0]))
            if pointers and op in ('+','-'):
                z=sizealign(element(ty(cs[0])))[0]
                # z is sizeof(element): the scale a pointer difference is
                # divided by, and the scale an integer index is multiplied by.
                # For a byte element both are 1, and wrapping them is not free:
                # wrap_div(X,1) lowers to cqto+idiv (25-40 cycles) whose result
                # is X, and wrap_mul(I,1) is a no-op the builtin already folds.
                if '*' in ty(cs[1]) or array(ty(cs[1])):
                    if z==1:value='wrap_sub('+left+', '+right+')'
                    else:value='wrap_div(wrap_sub('+left+', '+right+'), '+str(z)+')'
                else:
                    if z==1:value=('wrap_add' if op=='+' else 'wrap_sub')+'('+left+', '+right+')'
                    else:value=('wrap_add' if op=='+' else 'wrap_sub')+'('+left+', wrap_mul('+right+', '+str(z)+'))'
            elif op in ('+','-','*','/','%','&','|','^','<<','>>'):
                name={'+':'wrap_add','-':'wrap_sub','*':'wrap_mul','/':'wrap_div','%':'wrap_mod','&':'band','|':'bor','^':'bxor','<<':'bshl','>>':'bsar' if signed(ty(cs[0])) else 'bshr'}[op]
                value=name+'('+left+', '+right+')'
            else:value='('+left+' '+('is' if op=='==' else '!=' if op=='!=' else op)+' '+right+')'
            if compound:
                if not discard:value=self.temp(value)
                self.store(cs[0],value)
            return value
        if k=='ConditionalOperator':
            condition=self.expr(cs[0]);v=self.temp('0');self.emit('if '+condition+' != 0');self.indent+=1
            self.emit(v+': '+self.expr(cs[1]));self.indent-=1;self.emit('if not');self.indent+=1
            self.emit(v+': '+self.expr(cs[2]));self.indent-=1;return v
        if k=='CallExpr':
            callee=uncast(cs[0])['referencedDecl']['name']
            if callee=='tok_kw':
                token=self.expr(cs[1]);keyword=self.expr(cs[2])
                kind=read('wrap_add('+token+', '+str(record_field_offset('Tok','kind'))+')','int')
                ident=read('wrap_add('+token+', '+str(record_field_offset('Tok','id'))+')','uint32_t')
                return '(('+kind+' is '+str(constant_names['T_IDENT'])+') and ('+ident+' is '+keyword+'))'
            if callee=='tok_is':
                spelling=uncast(cs[2])
                if spelling.get('kind')=='StringLiteral':
                    try:data=ast.literal_eval('b'+spelling['value'])
                    except (ValueError,SyntaxError):data=ast.literal_eval(spelling['value']).encode('latin1')
                    if len(data) in (1,2):
                        token=self.expr(cs[1])
                        kind=read('wrap_add('+token+', '+str(record_field_offset('Tok','kind'))+')','int')
                        length=read('wrap_add('+token+', '+str(record_field_offset('Tok','n'))+')','size_t')
                        pointer=read('wrap_add('+token+', '+str(record_field_offset('Tok','p'))+')','const uint8_t *')
                        tests=['('+kind+' is '+str(constant_names['T_PUNCT'])+')','('+length+' is '+str(len(data))+')']
                        for i,b in enumerate(data):
                            tests.append('(peek_byte(wrap_add('+pointer+', '+str(i)+'), 0) is '+str(b)+')')
                        return '('+' and '.join(tests)+')'
            values=[self.expr(x) for x in cs[1:]]
            if callee in functions and len([x for x in functions[callee].get('inner',[]) if x['kind']=='ParmVarDecl'])<=7:
                call='pf_'+callee+'('+', '.join(values)+')'
                if discard:self.emit(call);return ''
                return call
            addr='wrap_add(fr, '+str(self.argblock[n['id']])+')'
            for i,v in enumerate(values):self.emit('poke_i64('+addr+', '+str(i*8)+', '+v+')')
            return self.temp(('pf_' if callee in functions else 'pc_')+callee+'('+addr+')')
        if k=='CompoundLiteralExpr':
            addr=self.addr(n);self.initialize(addr,ty(n),cs[0]);return addr
        raise ValueError(('expression',k,n.get('opcode'),self.fn['name']))
    def initialize(self,addr,t,n):
        z,_=sizealign(t)
        if n['kind']=='ImplicitValueInitExpr':self.emit('pc_set('+addr+', 0, '+str(z)+')');return
        if n['kind']!='InitListExpr':self.write(addr,t,self.expr(n));return
        self.emit('pc_set('+addr+', 0, '+str(z)+')')
        a=array(t)
        if a:
            et=element(t);width=sizealign(et)[0];items=n.get('inner',[])
            if 'array_filler' in n:items=n['array_filler'][1:]
            for i,v in enumerate(items):
                if v.get('kind')=='ImplicitValueInitExpr':continue
                self.initialize('wrap_add('+addr+', '+str(i*width)+')',et,v)
        else:
            rid=record_id(t);sizealign(t)
            fields=[x for x in records[rid]['inner'] if x['kind']=='FieldDecl']
            if 'field' in n:fields=[nodes[n['field']['id']]]
            for f,v in zip(fields,n.get('inner',[])):
                if v.get('kind')=='ImplicitValueInitExpr':continue
                self.initialize('wrap_add('+addr+', '+str(field_offsets[f['id']])+')',ty(f),v)
    def block(self,n):
        for c in n.get('inner',[]):
            if self.loops and self.loops[-1]:
                self.emit('if '+self.loops[-1]+' is 0');self.indent+=1;self.stmt(c);self.indent-=1
            else:self.stmt(c)
    def stmt(self,n):
        k=n.get('kind');cs=n.get('inner',[])
        if not k:return
        if k=='CompoundStmt':self.block(n);return
        if k=='DeclStmt':
            for d in cs:
                if d['id'] in gnames:continue
                init=next((x for x in d.get('inner',[]) if x['kind'] not in ('AlignedAttr','UnusedAttr')),None)
                if init:
                    form,v=self.bindings[d['id']]
                    if form=='mem':self.initialize('wrap_add(fr, '+str(v)+')',ty(d),init)
                    else:self.emit(v+': '+self.cast(self.expr(init),ty(d)))
            return
        if k=='ReturnStmt':
            v=self.expr(cs[0]) if cs else '0'
            if self.offset:v=self.temp(v);self.emit('port_sp: saved_sp')
            self.emit('return '+v);return
        if k=='IfStmt':
            self.emit('if '+self.expr(cs[0])+' != 0');self.indent+=1;self.stmt(cs[1]);self.indent-=1
            if len(cs)>2:self.emit('if not');self.indent+=1;self.stmt(cs[2]);self.indent-=1
            return
        if k in ('WhileStmt','ForStmt','DoStmt'):
            if k=='ForStmt':
                init,_,condition,increment,body=cs
                self.stmt(init);condition=condition if condition.get('kind') else None
            elif k=='WhileStmt':condition,body=cs;increment=None
            else:body,condition=cs;increment=None
            flag=self.temp('0') if any(x.get('kind')=='ContinueStmt' for x in walk(body)) else None
            first=self.temp('1') if k=='DoStmt' else None
            self.emit('as long as 1 > 0');self.indent+=1
            if first:self.emit('if '+first+' is 0');self.indent+=1
            if condition:self.emit('if '+self.expr(condition)+' is 0 -> leave')
            if first:self.indent-=1;self.emit(first+': 0')
            if flag:self.emit(flag+': 0')
            self.loops.append(flag);self.stmt(body);self.loops.pop()
            if increment and increment.get('kind'):self.expr(increment)
            self.indent-=1;return
        if k=='ContinueStmt':self.emit(self.loops[-1]+': 1');return
        if k=='BreakStmt':
            if not self.switches:self.emit('leave')
            else:self.emit(self.switches[-1]+': 1')
            return
        if k=='SwitchStmt':
            value=self.temp(self.expr(cs[0]));hit=self.temp('0');done=self.temp('0')
            self.switches.append(done)
            def case(n):
                kind=n['kind'];children=n.get('inner',[])
                if kind=='CaseStmt':
                    self.emit('if '+value+' is '+self.expr(children[0])+' -> '+hit+': 1')
                    case(children[1]);return
                if kind=='DefaultStmt':self.emit(hit+': 1');case(children[0]);return
                self.emit('if '+hit+' != 0 and '+done+' is 0');self.indent+=1;self.stmt(n);self.indent-=1
            for c in cs[1].get('inner',[]):case(c)
            self.switches.pop();return
        if k in ('NullStmt',):return
        self.discard=True
        v=self.expr(n)
        if v:self.emit(v)

    def declare_uninitialised(self):
        seen=set(); decl=[]
        for idx,l in enumerate(self.lines):
            m=re.match(r'^(\s*)(v\d+_\w+):\s*(.*)$', l)
            if not m: continue
            ind,name,rhs=m.group(1),m.group(2),m.group(3)
            if name not in seen and re.search(r'(?<![\w])'+name+r'(?![\w(])', rhs):
                decl.append((idx,ind+name+': 0'))
            seen.add(name)
        for idx,line in reversed(decl):
            self.lines.insert(idx, line)
        return len(decl)
    def build(self):
        params='pa' if len(self.params)>7 else ' '.join('a'+str(i) for i in range(len(self.params)))
        if self.offset:
            self.emit('saved_sp: port_sp');self.emit('fr: wrap_add(port_stack, saved_sp)');self.emit('port_sp: wrap_add(saved_sp, '+str((self.offset+15)//16*16)+')')
            self.emit('if port_sp > 16777216 -> syscall(60, 3)')
        for i,p in enumerate(self.params):
            value='peek_i64(pa, '+str(i*8)+')' if len(self.params)>7 else 'a'+str(i)
            form,v=self.bindings[p['id']]
            if form=='var':self.emit(v+': '+self.cast(value,ty(p)))
            else:self.write('wrap_add(fr, '+str(v)+')',ty(p),value)
        # A native local written only through its address (an out-parameter such
        # as &part passed to memcpy) has no direct store to hoist it.
        for did in sorted(self.addressed_var_only):
            self.emit(self.bindings[did][1]+': 0')
        self.stmt(next(x for x in self.fn['inner'] if x['kind']=='CompoundStmt'))
        self.declare_uninitialised()
        if self.offset:self.emit('port_sp: saved_sp')
        self.emit('return 0')
        return 'pf_'+self.fn['name']+' '+params+':\n'+'\n'.join(self.lines)+'\n'

def build():
    chunks=[]
    for fn in functions.values():
        if fn['name']=='phase_mark':chunks.append('pf_phase_mark name:\n    return 0\n');continue
        function=Function(fn);task=function.build()
        if fn['name']=='compile_fn':
            task=re.sub(r'(    t\d+: pf_block\()',
                        '    if port_refuse_self_assignment(v0_f) != 0 -> return 0 - 1\n'+r'\1',task,count=1)
        if fn['name']=='lexer_directive':
            locals_by_name={x['name']:function.bindings[x['id']] for x in walk(fn) if x.get('kind') in ('ParmVarDecl','VarDecl') and x['id'] in function.bindings}
            inc=locals_by_name['include'][1];directory=locals_by_name['dir'][1];name_offset=locals_by_name['name'][1]
            guard='    if '+inc+' != 0\n        if port_include_found('+directory+', wrap_add(fr, '+str(name_offset)+')) is 0 -> return 0 - 1\n'
            task=re.sub(r'(    v\d+_file: 0\n)',guard+r'\1',task,count=1)
        chunks.append(task)
    initfn={'name':'initialize','inner':[]};f=Function(initfn)
    # Allocate all static data before applying pointer-valued initializers.
    for n in gvars:
        if array(ty(n)) or aggregate(ty(n)):f.emit(gnames[n['id']]+': _sov_alloc('+str(sizealign(ty(n))[0])+')')
    for n in gvars:
        init=next((x for x in n.get('inner',[]) if x.get('kind') not in ('AlignedAttr','UnusedAttr')),None)
        if not init:continue
        if array(ty(n)) or aggregate(ty(n)):f.initialize(gnames[n['id']],ty(n),init)
        else:f.emit(gnames[n['id']]+': '+f.expr(init))
    # Literal storage is initialized first, then arrays of literal pointers.
    litlines=[]
    for data,name in strings.items():
        litlines.append('    '+name+': _sov_alloc('+str(len(data)+1)+')')
        payload=data+b'\0'
        for i in range(0,len(payload),8):
            part=payload[i:i+8]
            if len(part)==8:litlines.append('    poke_i64('+name+', '+str(i)+', '+number(int.from_bytes(part,'little'))+')')
            else:
                for j,b in enumerate(part):
                    if b:litlines.append('    poke_byte('+name+', '+str(i+j)+', '+str(b)+')')
    decls=[gnames[n['id']]+': 0' for n in gvars]+[v+': 0' for v in strings.values()]
    text='# Pure Sovren port of the direct-emission single-pass engine.\n# C is not used at build/run time by this source.\n'
    runtime_text = (ROOT/'tools/fast/port_runtime.sov').read_text()
    def resolve_ref(m):
        name = m.group(1)
        assert name in gname_by_src, 'runtime references unknown global %s' % name
        return gname_by_src[name]
    runtime_text = re.sub(r'@gnames:([A-Za-z_][A-Za-z0-9_]*)@', resolve_ref, runtime_text)
    text+=runtime_text+'\n\n'+'\n'.join(decls)+'\n\n'
    text+='port_initialize:\n    port_stack: _sov_alloc(16777216)\n'+'\n'.join(litlines)+'\n'+'\n'.join(f.lines)+'\n    return 0\n\n'
    text+='\n'.join(chunks)
    OUT.write_text(text)
    Path('/tmp/m7/port-layout.json').write_text(json.dumps({'struct_sizes':sizes,'globals':{n['name']:sizealign(ty(n))[0] for n in gvars},'functions':list(functions)},indent=2))
    print('PURE SOURCE',len(text.encode()),'bytes',len(text.splitlines()),'lines',len(functions),'tasks')

if __name__=='__main__':build()
