#!/usr/bin/env python3
"""Qualify immutable native template sharing and source-update bootstrap.

Optional positional arguments select a private compiler and JSON receipt.
No new production syntax, compiler switches, translations or persistent cache.
"""
import hashlib,json,os,re,resource,struct,subprocess,sys,tempfile
from pathlib import Path
from compiler_pack import reference
from gen_compiler_native import compile_kernels,NAMES,all_body_bytes,fingerprint
from native_pack import packed
from source_dependencies import stage_relative_includes
ROOT=Path(__file__).resolve().parents[2]
MAGIC=3555676654224297806

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def run(command):
    result=subprocess.run(list(map(str,command)),cwd=ROOT,capture_output=True,timeout=15)
    if result.returncode or result.stdout or result.stderr:
        raise AssertionError((list(map(str,command)),result.returncode,result.stdout[-2000:],result.stderr[-2000:]))

def seed(source):
    match=re.search(r'ni_bytes: native_unpack\("([^"]+)",(\d+),',source)
    assert match and len(match[1])==int(match[2])
    n,data=reference(match[1].encode(),1048576)
    assert n>0
    return match,bytes(data[:n])

def table(image):
    data=image.read_bytes();found=[];start=0
    executable=[]
    ph=struct.unpack_from('<Q',data,32)[0]
    for i in range(struct.unpack_from('<H',data,56)[0]):
        typ,flags,off,va,_,size,_,_=struct.unpack_from('<IIQQQQQQ',data,ph+i*56)
        if typ==1:
            assert flags&3!=3,'writable executable segment'
            if flags&1:executable.append((off,off+size,va))
    magic=struct.pack('<Q',MAGIC)
    while True:
        at=data.find(magic,start)
        if at<0:break
        start=at+1
        if at+40>len(data):continue
        _,np,nc,n,version=struct.unpack_from('<5Q',data,at)
        if not (0<np and np*64<=1048576-880640 and 0<nc and nc*10<4096*7 and 40<n<=1048576 and at+n<=len(data)):continue
        if not any(lo<=at and at+n<=hi for lo,hi,_ in executable):continue
        p=at+40;pool=[]
        for _ in range(np):
            nn=data[p];p+=1;name=data[p:p+nn].decode();p+=nn
            length,digest=struct.unpack_from('<IQ',data,p);p+=12
            pool.append((name,length,digest))
        entries=[]
        for _ in range(nc):
            code,size,mn,nn=struct.unpack_from('<qQQQ',data,p);p+=32
            name=data[p:p+nn].decode();p+=nn
            meta=data[p:p+mn];p+=mn
            assert 0<nn<256 and p<=at+n
            if size:
                assert code<0 and at+code+size<=at
                assert any(lo<=at+code and at+code+size<=hi for lo,hi,_ in executable)
            entries.append(dict(name=name,code=data[at+code:at+code+size],meta=meta))
        assert p==at+n
        found.append(dict(offset=at,bytes=n,version=version,pool=pool,entries=entries))
    assert len(found)==1,('unique immutable table',[(x['offset'],x['bytes']) for x in found])
    return found[0]

def chain(compiler,source,directory,label):
    previous=compiler;rows=[]
    for generation in range(1,6):
        out=directory/(label+'-'+str(generation))
        run([previous,source,'-o',out,'--unsafe','--allow-fs'])
        rows.append(dict(generation=generation,bytes=out.stat().st_size,sha256=sha(out)))
        if len(rows)>=3 and rows[-1]['sha256']==rows[-2]['sha256']:
            return out,rows
        previous=out
    raise AssertionError(('no fixed point',label,rows))

def main():
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    compiler=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'compilers/linux/compiler'
    output=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None
    source=(ROOT/'tools/fast/native_core.sov').read_text();match,blob=seed(source)
    kernels=compile_kernels();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-template-storage-') as temporary:
        d=Path(temporary);sp=d/'compiler.sov';sp.write_text(source)
        stage_relative_includes(ROOT/'tools/fast/native_core.sov',d,source)
        final,stages=chain(compiler,sp,d,'canonical');actual=table(final)
        assert match[1].encode() not in final.read_bytes(),'seed literal retained in fixed point'
        assert actual['version']==fingerprint(blob)
        byname={row['name']:row for row in actual['entries']}
        for key,(code,relocs) in kernels.items():
            observed=bytearray(byname[NAMES[key]]['code']);expected=bytearray(code)
            assert len(observed)==len(expected),(key,len(observed),len(expected))
            for at,*_ in relocs:observed[at:at+4]=expected[at:at+4]=bytes(4)
            assert observed==expected,(key,'immutable implementation bytes differ')
        body=all_body_bytes(source)['native_init']
        assert struct.unpack_from('<IQ',byname['native_init']['meta'],1)==(len(body),fingerprint(body))
        rows.append(dict(name='all-implementation-bytes-and-fixups',passed=True,implementations=len(kernels),
            table_bytes=actual['bytes'],table_version=actual['version'],fixed_point=stages))
        # Altering the retained initializer must retain its seed literal.
        changed=source.replace('native_init:\n','native_init:\n  native_count: native_count\n',1)
        altered=d/'altered.sov';altered.write_text(changed);image=d/'altered'
        run([final,altered,'-o',image,'--unsafe','--allow-fs'])
        assert match[1].encode() in image.read_bytes(),'edited initializer bypassed its complete body guard'
        rows.append(dict(name='edited-initializer-declines-specialization',passed=True,sha256=sha(image)))
        # A derived frontend may decline every native template. It must still
        # emit a working compiler when no table mapping was initialized.
        from build_shared import replace_task
        unavailable=replace_task(source,'native_init',lambda _:
            'native_init:\n  native_ready: 0 - 1\n  return 0\n')
        declined=d/'declined.sov';declined.write_text(unavailable)
        fallback=d/'fallback'
        run([final,declined,'-o',fallback,'--unsafe','--allow-fs'])
        recovered,stages=chain(fallback,sp,d,'unavailable-template-recovery')
        assert recovered.read_bytes()==final.read_bytes(),'template decline changed recovered compiler'
        rows.append(dict(name='unavailable-template-table-falls-back-and-recovers',passed=True,
            fallback_sha256=sha(fallback),fixed_point=stages))
        # Give a valid template a harmless extra byte. An older installed
        # table must yield to the new retained seed, then reach a new fixed
        # point carrying that byte and the new complete template identity.
        np=len(actual['pool']);at=0
        for _ in range(np):at+=1+blob[at]+12
        changed_blob=bytearray(blob);selected=None
        while at<len(blob):
            index,size,mn=struct.unpack_from('<HII',blob,at)
            name=actual['pool'][index][0]
            if name=='p3_id_hash':
                code_at=at+10;selected=(name,size,code_at)
                changed_blob[code_at+size:code_at+size]=b'\x90'
                struct.pack_into('<I',changed_blob,at+2,size+1)
                break
            at+=10+size+mn
        assert selected
        replacement=packed(bytes(changed_blob));transition=source[:match.start(1)]+replacement+source[match.end(1):]
        transition=transition.replace('"'+replacement+'",'+str(len(match[1]))+',','"'+replacement+'",'+str(len(replacement))+',',1)
        transition=transition.replace('if ni_bytes is not '+str(len(blob)),'if ni_bytes is not '+str(len(changed_blob)),1)
        old_version=fingerprint(blob);new_version=fingerprint(changed_blob)
        init=all_body_bytes(transition)['native_init']
        updated=init.replace(str(old_version).encode(),str(new_version).encode())
        transition=transition.replace(init.decode(),updated.decode(),1)
        transition=transition.replace('poke_i32(code,ni_meta_out + 1,'+str(len(body))+')','poke_i32(code,ni_meta_out + 1,'+str(len(updated))+')',1)
        transition=transition.replace('poke_i64(code,ni_meta_out + 5,'+str(fingerprint(body))+')','poke_i64(code,ni_meta_out + 5,'+str(fingerprint(updated))+')',1)
        transitioned=d/'transition.sov';transitioned.write_text(transition)
        result,stages=chain(final,transitioned,d,'transition');fresh=table(result)
        assert fresh['version']==new_version and new_version!=old_version
        selected_row=next(row for row in fresh['entries'] if row['name']==selected[0])
        assert len(selected_row['code'])==selected[1]+1 and selected_row['code'][-1:]==b'\x90'
        assert replacement.encode() not in result.read_bytes()
        rows.append(dict(name='updated-template-seed-replaces-older-table',passed=True,
            previous_version=old_version,version=new_version,fixed_point=stages))
    report=dict(passed=True,pass_all=True,compiler_sha256=sha(compiler),source_sha256=hashlib.sha256(source.encode()).hexdigest(),rows=rows,
        scope='ELF x86-64; immutable table and every native implementation; exact initializer guard and changed-template bootstrap')
    if output:output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(passed=True,implementations=len(kernels),checks=len(rows))))
    return 0
if __name__=='__main__':raise SystemExit(main())
