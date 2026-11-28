"""Registry-based source/CLI discovery. Does not confer mode certification."""
from pathlib import Path
import argparse,hashlib,json,re

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def task(text,name):
    m=re.search(r'^'+re.escape(name)+r'(?:[ \t]+[^:\n]+)?:[ \t]*\n',text,re.M)
    if not m:return ''
    end=m.end()
    for line in text[end:].splitlines(True):
        if line.strip() and not line.startswith((' ','\t','#')):break
        end+=len(line)
    return text[m.start():end]

def discover(root):
    registry=json.loads((root/'compilers/registry.json').read_text())
    rows=[]
    for entry in registry['entries']:
        paths=set();missing=[];active=set()
        def visit(path):
            path=path.resolve()
            if path in active:missing.append(dict(kind='cycle',path=str(path)));return
            if path in paths:return
            paths.add(path);active.add(path)
            text=path.read_text(errors='replace')
            for line in text.splitlines():
                if line.startswith('include '):
                    name=line[8:].split('#',1)[0].strip()
                    choices=[path.parent/name,root/name,root/'compilers/linux'/name,root/'library'/name]
                    found=next((x for x in choices if x.is_file()),None)
                    if found:visit(found)
                    else:missing.append(dict(kind='include',source=str(path.relative_to(root)),name=name))
                elif line.startswith('use '):
                    name=line[4:].split('#',1)[0].strip().split()[0]
                    choices=[root/'library'/(name+'.sov'),path.parent/(name+'.sov'),root/(name+'.sov')]
                    found=next((x for x in choices if x.is_file()),None)
                    if found:visit(found)
                    else:missing.append(dict(kind='use-dynamic-or-missing',source=str(path.relative_to(root)),name=name))
            active.remove(path)
        visit(root/entry['source'])
        texts=[(p,p.read_text(errors='replace')) for p in sorted(paths)]
        parser='\n'.join(task(t,n) for _,t in texts for n in ['main'])
        flags=sorted(set(re.findall(r'"(--[a-zA-Z0-9][a-zA-Z0-9-]*(?:=)?)"',parser)))
        source_pins={str(p.relative_to(root)):sha(p) for p in sorted(paths)}
        row=dict(id=entry['id'],source=entry['source'],executable=entry['executable'],
            executable_sha256=sha(root/entry['executable']),source_pins=source_pins,
            discovered_parser_flags=flags,discovery_method='main task string literals, includes/use closure',
            discovery_limits='Grouped/dynamic imports, external configuration and mode semantics still need qualification.',
            source_graph_unresolved=missing,wasm_profile=entry.get('wasm_profile'),
            mode_certification_complete=False)
        rows.append(row)
    assert len(rows)==40 and len({r['id'] for r in rows})==40
    return dict(schema=1,root=str(root),registry_sha256=sha(root/'compilers/registry.json'),entries=rows,
        required_matrix=json.loads((root/'compilers/required-matrix.json').read_text()),speed_complete=False)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    result=discover(a.root.resolve());a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print('Discovered',len(result['entries']),'drivers;',sum(len(e['discovered_parser_flags']) for e in result['entries']),'driver/flag rows; source graph unresolved',sum(len(e['source_graph_unresolved']) for e in result['entries']),flush=True)
