"""Versioned complete-program Sovren/SA pairs; input-byte rates are separate."""
from pathlib import Path
import argparse,hashlib,json
HEADER='format ELF64 executable 3\nentry _start\nsegment readable executable\n_start:\n'
EXIT='mov eax,60\nmov edi,7\nsyscall\n'

def sources(kind,n):
    want=dict(rc=7,stdout='',stderr='',semantic_units=n)
    if kind=='tiny':return 'main:\n    return 7\n',HEADER+EXIT,want,[]
    if kind=='hello':
        want['stdout']='hello\n'
        return "main:\n    print 'hello'\n    return 7\n",HEADER+'mov eax,1\nmov edi,1\nlea rsi,[message]\nmov edx,6\nsyscall\n'+EXIT+"segment readable writeable\nmessage db 'hello',10\n",want,[]
    if kind=='comments':return ('# translation comment with ordinary words and spaces\n')*n+'main:\n    return 7\n',('; translation comment with ordinary words and spaces\n')*n+HEADER+EXIT,want,[]
    if kind=='expressions':
        want['rc']=(7+n)%256
        return 'main:\n    x: 7\n'+('    x: x + 1\n')*n+'    return x\n',HEADER+'mov edi,7\n'+('add edi,1\n')*n+'mov eax,60\nsyscall\n',want,[]
    if kind=='sum-loop':
        want['rc']=(n*(n-1)//2)%256
        sov='main:\n    i: 0\n    x: 0\n    as long as i < '+str(n)+'\n        x: x + i\n        i: i + 1\n    return band(x, 255)\n'
        asm=HEADER+'xor edi,edi\nxor ecx,ecx\nagain:\ncmp rcx,'+str(n)+'\njae done\nadd rdi,rcx\ninc rcx\njmp again\ndone:\nand edi,255\nmov eax,60\nsyscall\n'
        return sov,asm,want,[]
    if kind=='expression-heavy':
        x=7
        for _ in range(n):x=((x+3)*5)%257
        want['rc']=x%256
        sov='main:\n    x: 7\n'+('    x: (x + 3) * 5 % 257\n')*n+'    return x\n'
        asm=HEADER+'mov edi,7\nmov ecx,257\n'+('add edi,3\nimul edi,edi,5\nmov eax,edi\nxor edx,edx\ndiv ecx\nmov edi,edx\n')*n+'mov eax,60\nsyscall\n'
        return sov,asm,want,[]
    if kind in ['backward-chain','forward-chain']:
        sov=[];asm=[]
        for i in range(n):
            final=(i==0 if kind=='backward-chain' else i==n-1)
            nxt=i-1 if kind=='backward-chain' else i+1
            sov.append(f'f{i}:\n    return '+('7' if final else f'f{nxt}()')+'\n')
            asm.append(f'f{i}:\n'+('mov eax,7\nret\n' if final else f'jmp f{nxt}\n'))
        entry=n-1 if kind=='backward-chain' else 0
        return ''.join(sov)+f'main:\n    return f{entry}()\n',HEADER+f'call f{entry}\nmov edi,eax\nmov eax,60\nsyscall\n'+''.join(asm),want,[]
    if kind in ['function-names','long-names']:
        prefix='f' if kind=='function-names' else 'f'+('ordinary_long_name_'*6)
        sov='main:\n    return 7\n';asm=HEADER+EXIT
        for i in range(n):
            name=prefix+str(i);sov+=name+':\n    return 0\n';asm+=name+':\nret\n'
        return sov,asm,want,['--no-dce']
    if kind=='static-data':
        data='ordinary data '*n;chunks=[data[i:i+256] for i in range(0,len(data),256)] or [''];want['rc']=len(data)%256
        sov='main:\n    sum: 0\n';asm=HEADER+'xor edi,edi\n'
        for i,chunk in enumerate(chunks):
            sov+=f'    value: "{chunk}"\n    sum: sum + _sov_strlen(value)\n'
            asm+=f'call skip{i}\ndb "{chunk}",0\nskip{i}:\npop rsi\ncall length\nadd edi,eax\n'
        sov+='    return sum % 256\n';asm+='mov eax,60\nsyscall\nlength:\nxor eax,eax\nnext:\ncmp byte [rsi+rax],0\nje done\ninc rax\njmp next\ndone:\nret\n'
        return sov,asm,want,[]
    if kind in ['byte-emission','three-byte-emission']:
        values=[144] if kind=='byte-emission' else [72,137,216];total=n*len(values);checksum=n*sum(values)
        want['semantic_units']=total
        sov='# unsafe-module\nbuffer: 0\nposition: 0\nemit value:\n    poke_byte(buffer, position, value)\n    position: position + 1\nmain:\n'
        sov+=f'    buffer: _sov_heap_alloc({max(1,total)})\n    emit:\n'+('        '+' '.join(map(str,values))+'\n')*n
        sov+=f'    if position is not {total}\n        return 1\n    i: 0\n    sum: 0\n    as long as i < position\n        sum: sum + peek_byte(buffer, i)\n        i: i + 1\n    if sum is not {checksum}\n        return 2\n    return 7\n'
        asm=HEADER+f'mov eax,9\nxor edi,edi\nmov esi,{max(1,total)}\nmov edx,3\nmov r10d,34\nmov r8,-1\nxor r9d,r9d\nsyscall\nmov [buffer],rax\n'
        asm+=''.join(f'mov edi,{value}\ncall emit\n' for _ in range(n) for value in values)
        asm+=f'cmp qword [position],{total}\njne bad\nmov rsi,[buffer]\nxor eax,eax\nxor ecx,ecx\nverify:\ncmp rcx,{total}\njae done\nmovzx edx,byte [rsi+rcx]\nadd rax,rdx\ninc rcx\njmp verify\ndone:\ncmp rax,{checksum}\njne bad\n'+EXIT
        asm+='bad:\nmov eax,60\nmov edi,1\nsyscall\nemit:\nmov rax,[buffer]\nmov rcx,[position]\nmov [rax+rcx],dil\ninc qword [position]\nret\nsegment readable writeable\nbuffer dq 0\nposition dq 0\n'
        return sov,asm,want,[]
    if kind=='globals':
        want['rc']=(n*(n-1)//2)%256
        sov=''.join(f'g{i}: {i}\n' for i in range(n))+'main:\n    sum: 0\n'+''.join(f'    sum: sum + g{i}\n' for i in range(n))+'    return band(sum, 255)\n'
        asm=HEADER+'xor edi,edi\n'+''.join(f'add rdi,[g{i}]\n' for i in range(n))+'and edi,255\nmov eax,60\nsyscall\nsegment readable writeable\n'+''.join(f'g{i} dq {i}\n' for i in range(n))
        return sov,asm,want,[]
    raise ValueError(kind)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    rows=[];definitions=[('tiny',1),('hello',1)]
    definitions+=[(k,n) for k in ['comments','expressions','sum-loop','expression-heavy','backward-chain','forward-chain','function-names','long-names','static-data','byte-emission','three-byte-emission','globals'] for n in [1,10,100,1000,10000,40000]]
    definitions+=[('function-names',200000),('function-names',400000),('forward-chain',200000),('byte-emission',500000)]
    for kind,n in definitions:
        sv,asm,want,flags=sources(kind,n);name=kind+'-'+str(n);sp=a.output/(name+'.sov');apath=a.output/(name+'.asm');sp.write_text(sv);apath.write_text(asm)
        rows.append(dict(id=name,kind=kind,size=n,sovren_source=str(sp),sa_source=str(apath),sovren_source_sha256=sha(sp),sa_source_sha256=sha(apath),sovren_input_bytes=sp.stat().st_size,sa_input_bytes=apath.stat().st_size,
            flags=flags,expected=want,comparison_lane='corresponding-program with recorded target/format differences',
            unit='declared semantic units per complete translation; source/dependency/expanded/emitted byte rates separate',
            correctness_status='fresh-execution-qualification-required',speed_status='unmeasured'))
    report=dict(schema=1,generator_sha256=sha(Path(__file__)),rows=rows,
        coverage='Initial useful-work families and original large cliff counterparts. Language/syntax/import/edits/full-self/original pure-SA axes remain additional required rows.',
        no_translation_result_cache=True,complete=False)
    (a.output/'pairs.json').write_text(json.dumps(report,indent=2)+'\n');print('Generated',len(rows),'complete-program pairs, including large cliffs; all require fresh qualification.',flush=True)
if __name__=='__main__':main()
