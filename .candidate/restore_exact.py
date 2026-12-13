"""Restore reviewed Git blob bytes before native candidate identity checks."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess

def restore(root):
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    manifest_bytes=subprocess.check_output(['git','show',commit+':.candidate/input-identities.json'],cwd=root)
    manifest=json.loads(manifest_bytes)
    rows=[*manifest['files'],*manifest['generated_helpers']]
    names=[row['path'] for row in rows]
    if len(names)!=len(set(names)):raise ValueError('Duplicate reviewed path')
    for name in names:
        path=Path(name)
        if path.is_absolute() or '..' in path.parts or '\n' in name or '\r' in name or (root/path).is_symlink():
            raise ValueError('Invalid reviewed path: '+name)
    requests=''.join(commit+':'+name+'\n' for name in names).encode()
    response=subprocess.run(['git','cat-file','--batch'],cwd=root,input=requests,capture_output=True,check=True).stdout
    offset=0;payloads=[]
    for row in rows:
        end=response.index(b'\n',offset);header=response[offset:end].split();offset=end+1
        if len(header)!=3 or header[1]!=b'blob':raise ValueError('Missing reviewed blob: '+row['path'])
        count=int(header[2]);data=response[offset:offset+count];offset+=count
        if response[offset:offset+1]!=b'\n':raise ValueError('Truncated Git batch response')
        offset+=1
        if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('Committed blob does not match reviewed identity: '+row['path'])
        payloads.append((row,data))
    if offset!=len(response):raise ValueError('Unexpected Git batch data')
    changed=[];diagnostics=[]
    for row,data in payloads:
        path=root/row['path']
        if not path.is_file() or path.read_bytes()!=data:
            raw=path.read_bytes() if path.is_file() else None
            diagnostics.append(dict(path=row['path'],before_sha256=hashlib.sha256(raw).hexdigest() if raw is not None else None,
                before_bytes=len(raw) if raw is not None else None,expected_bytes=len(data),
                checkout_crlf_conversion=raw==data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n') if raw is not None else False))
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);changed.append(row['path'])
        if os.name!='nt':path.chmod(row['mode'])
    (root/'.candidate/input-identities.json').write_bytes(manifest_bytes)
    out=root/'candidate-ci';out.mkdir(exist_ok=True)
    receipt=dict(commit=commit,reviewed_candidate=manifest['local_candidate_manifest_sha256'],
        checked=len(rows),restored=changed,diagnostics=diagnostics,passed=True,
        policy='Validate every committed blob against the reviewed manifest before restoring exact bytes. Hashes are never normalized.')
    (out/'checkout-restoration.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('Reviewed committed blobs:',len(rows),'checkout files restored:',len(changed))
    return receipt

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path);a=ap.parse_args()
    restore(a.root.resolve() if a.root else Path(__file__).resolve().parents[1])
