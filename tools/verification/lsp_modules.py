#!/usr/bin/env python3
"""Exercise real LSP module visibility, textual includes and binding identity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from common import pins
from developer_tools import frames, replies

ROOT = Path(__file__).resolve().parents[2]

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    before, rows = pins(), []
    with tempfile.TemporaryDirectory(prefix='sov-lsp-module-') as td:
        root = Path(td) / 'project'
        root.mkdir()
        a, b, main, helpers, call = [root / name for name in ('a.sov','b.sov','main.sov','helpers.sov','call.sov')]
        outside = root.parent / 'external.sov'
        a.write_text('pub counter: 1\nprivate hidden:\n    return counter\nprivate secret_only:\n    return 9\npub answer:\n    counter: counter + 1\n    return hidden()\n')
        b.write_text('private hidden:\n    return 2\npub answer:\n    return hidden()\n')
        main.write_text('mod a\nmod b\ninclude helpers.sov\nmain hidden:\n    print a.answer()\n    print b.answer()\n    print outside()\n    print secret_only()\n    print answer()\n    print \'answer\'\n    return hidden\n')
        helpers.write_text('include ../external.sov\nhelper:\n    return 5\n')
        outside.write_text('outside:\n    return 11\n')
        call.write_text('compute:\n    return 3\nmain compute:\n    print compute()\n    print compute\n')
        library = root / 'library.sov'
        library.write_text('use num\nmain:\n    print num_text(42)\n    print num.num_text(42)\n')
        number_source = ROOT / 'library/core/num.sov'
        number_line = next(i for i,line in enumerate(number_source.read_text().splitlines()) if line.startswith('num_text '))
        def params(path, line, word, occurrence=0):
            text = path.read_text().splitlines()[line]
            start = -1
            for _ in range(occurrence + 1):
                start = text.index(word, start + 1)
            return dict(textDocument=dict(uri=path.as_uri()), position=dict(line=line, character=start))
        requests = [dict(id=1, method='initialize', params=dict(rootUri=root.as_uri()))]
        controls = [
            (2,'textDocument/definition',params(a,7,'hidden')),
            (3,'textDocument/definition',params(main,4,'answer')),
            (4,'textDocument/definition',params(main,5,'answer')),
            (5,'textDocument/definition',params(main,7,'secret_only')),
            (6,'textDocument/definition',params(main,8,'answer')),
            (7,'textDocument/definition',params(main,6,'outside')),
            (8,'textDocument/definition',params(a,6,'counter',1)),
            (9,'textDocument/definition',params(call,3,'compute')),
            (10,'textDocument/definition',params(call,4,'compute')),
            (11,'textDocument/references',dict(params(a,7,'hidden'),context=dict(includeDeclaration=True))),
            (12,'textDocument/rename',dict(params(main,5,'answer'),newName='renamed')),
            (13,'textDocument/references',dict(params(call,3,'compute'),context=dict(includeDeclaration=True))),
            (14,'textDocument/references',dict(params(call,4,'compute'),context=dict(includeDeclaration=True))),
            (15,'textDocument/rename',dict(params(main,7,'secret_only'),newName='exposed')),
            (16,'textDocument/rename',dict(params(a,6,'counter'),newName='hidden')),
            (17,'textDocument/definition',params(main,9,'answer')),
            (18,'textDocument/rename',dict(params(main,9,'answer'),newName='changed')),
            (19,'textDocument/references',dict(params(a,6,'counter'),context=dict(includeDeclaration=True))),
            (21,'textDocument/definition',params(library,2,'num_text')),
            (22,'textDocument/definition',params(library,3,'num_text')),
            (23,'textDocument/definition',dict(textDocument=dict(uri=a.as_uri()),position=[])),
            (24,'textDocument/definition',params(main,4,'answer')),
        ]
        requests += [dict(id=i,method=method,params=p) for i,method,p in controls]
        requests += [dict(id=20,method='shutdown'),dict(method='exit')]
        command = [sys.executable,'-B',str(ROOT/'bin/sov.py'),'lsp']
        result = subprocess.run(command,input=frames(requests),capture_output=True,timeout=15,
                                env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
        decoded = {item['id']:item for item in replies(result.stdout) if 'id' in item}
        def definition(i,path,line):
            value = decoded[i].get('result')
            return bool(value) and value['uri']==path.as_uri() and value['range']['start']['line']==line
        def refs(i):
            return decoded[i].get('result',[])
        checks = {
            'clean-protocol-exit':result.returncode==0 and not result.stderr,
            'duplicate-private-names-stay-in-owner':definition(2,a,1),
            'qualified-first-module-export':definition(3,a,5),
            'qualified-second-module-export':definition(4,b,2),
            'other-module-private-inaccessible':decoded[5].get('result','missing') is None,
            'mod-does-not-flatten-exports':decoded[6].get('result','missing') is None,
            'explicit-unopened-dependency-outside-root':definition(7,outside,0),
            'global-cell-update-keeps-global-binding':definition(8,a,0),
            'explicit-call-selects-task-over-parameter':definition(9,call,0),
            'bare-value-selects-parameter':definition(10,call,2),
            'private-references-confined-to-owner':len(refs(11))==2 and all(r['uri']==a.as_uri() for r in refs(11)),
            'qualified-rename-correct-files':set(decoded[12].get('result',{}).get('changes',{}))=={main.as_uri(),b.as_uri()},
            'qualified-rename-only-bound-member':sum(map(len,decoded[12].get('result',{}).get('changes',{}).values()))==2,
            'task-references-exclude-shadowing-parameter':{r['range']['start']['line'] for r in refs(13)}=={0,3},
            'parameter-references-exclude-explicit-call':{r['range']['start']['line'] for r in refs(14)}=={2,4},
            'inaccessible-private-rename-refused':decoded[15].get('error',{}).get('code')==-32602,
            'same-module-collision-refused':decoded[16].get('error',{}).get('code')==-32602,
            'string-is-not-a-definition-reference':decoded[17].get('result','missing') is None,
            'string-rename-refused':decoded[18].get('error',{}).get('code')==-32602,
            'global-cell-references-include-updates':len(refs(19))==4 and all(r['uri']==a.as_uri() for r in refs(19)),
            'use-facade-transitive-public-export':definition(21,number_source,number_line),
            'qualified-use-facade-reexport':definition(22,number_source,number_line),
            'malformed-position-refused':decoded[23].get('error',{}).get('code')==-32602,
            'request-after-malformed-position-succeeds':definition(24,a,5),
        }
        rows = [dict(name=name,passed=passed) for name,passed in checks.items()]
        fixture_hashes={p.name:sha(p.read_bytes()) for p in (a,b,main,helpers,outside,call,library)}
    data=dict(schema=1,kind='native-LSP-module-protocol',commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip(),
              dirty_state=subprocess.check_output(['git','status','--porcelain=v1'],cwd=ROOT).decode(),host=platform.platform(),
              input_sha256=before,input_drift=before!=pins(),rows=rows,command=command,fixture_sha256=fixture_hashes,
              response_sha256=sha(result.stdout),stderr=result.stderr.decode('utf-8','replace'),responses=list(decoded.values()),
              scope='actual stdio protocol; canonical module/index binding behavior independent of target code generation')
    data['pass_all']=not data['input_drift'] and all(row['passed'] for row in rows)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    for row in rows:
        if not row['passed']:print('FAIL '+row['name'])
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} LSP module controls")
    return 0 if data['pass_all'] else 1

if __name__=='__main__':
    raise SystemExit(main())
