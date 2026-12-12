"""Fresh CLI builds for each discovered flag, without claiming output semantics."""
from pathlib import Path
import argparse,hashlib,json,os,struct,subprocess,sys,tempfile,time
from inventory import discover,sha
RETIRED=['--cache','--state','--serve','--warm','--mkdsug','--uncached','--no-ac','--no-learn']

def kind(p):
    b=p.read_bytes()
    if b[:4]==b'\x7fELF':
        return dict(format='ELF',bits=64 if b[4]==2 else 32,type=int.from_bytes(b[16:18],'little'),machine=int.from_bytes(b[18:20],'little'))
    if b[:2]==b'MZ':return dict(format='PE')
    if b[:4]==b'\0asm':return dict(format='Wasm',version=b[4:8].hex())
    if b[:4] in [bytes.fromhex('cffaedfe'),bytes.fromhex('cefaedfe')]:return dict(format='Mach-O')
    if b.lstrip().startswith(b'(module'):return dict(format='WAT')
    if b.lstrip().startswith(b'<!DOCTYPE') or b'<!doctype' in b[:100].lower():return dict(format='HTML')
    if b.lstrip().startswith((b'import ',b'const ',b'//',b'export ',b'function ',b'let ')):return dict(format='text-wrapper-or-source')
    return dict(format='other',first_bytes=b[:16].hex())

def run(cmd,root):
    start=time.perf_counter_ns()
    try:
        p=subprocess.run(list(map(str,cmd)),cwd=root,capture_output=True,timeout=60)
        return dict(rc=p.returncode,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'),diagnostic_seconds=(time.perf_counter_ns()-start)/1e9)
    except subprocess.TimeoutExpired:return dict(rc='timeout',stdout='',stderr='',diagnostic_seconds=(time.perf_counter_ns()-start)/1e9)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--target',action='append');a=ap.parse_args();root=a.root.resolve()
    census=discover(root);entries=[e for e in census['entries'] if not a.target or e['id'] in a.target]
    report=dict(schema=1,root=str(root),registry_sha256=census['registry_sha256'],entries=[],
        policy='Two fresh compilations per flag with the same source/output path; acceptance discovery and byte determinism only. Diagnostic durations are not speed evidence.',
        no_translation_result_cache=True,mode_semantics_complete=False,full_speed_goal_complete=False)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='sovren-mode-audit-') as name:
        d=Path(name);src=d/'input.sov';out=d/'output.image'
        for entry in entries:
            cc=root/entry['executable'];flags=['default',*entry['discovered_parser_flags']]
            row=dict(id=entry['id'],compiler_sha256=sha(cc),source_pins=entry['source_pins'],flags=[],retired_flags=[])
            for flag in flags:
                if flag in ['--run','--exec'] and entry['id']!='linux':
                    row['flags'].append(dict(flag=flag,status='execution-context-qualification-required',reason='The output target must have a supported execution environment; native-host workflow separately required.'));continue
                if flag=='--linker=':
                    row['flags'].append(dict(flag=flag,status='model-or-native-linker-qualification-required'));continue
                args=[] if flag=='default' else [flag]
                builds=[];hashes=[];formats=[]
                for _ in range(2):
                    src.write_text('main:\n    return 7\n');out.unlink(missing_ok=True)
                    for related in d.glob('output.image.*'):related.unlink()
                    p=run([cc,src,*args,'-o',out],root);p['artifact_created']=out.is_file();p['source_after_sha256']=sha(src)
                    if out.is_file():p.update(output_sha256=sha(out),bytes=out.stat().st_size,layout=kind(out));hashes.append(p['output_sha256']);formats.append(p['layout'])
                    builds.append(p)
                expected_rc=7 if flag in ['--run','--exec'] else 0
                okay=all(b['rc']==expected_rc for b in builds)
                deterministic=len(hashes)==2 and len(set(hashes))==1
                if flag=='--fmt':okay=okay and not hashes;deterministic=builds[0]['source_after_sha256']==builds[1]['source_after_sha256']
                else:okay=okay and deterministic
                status='accepted-deterministic-needs-semantic-fixture' if okay else 'discovered-flag-build-or-determinism-gap'
                if flag in ['--run','--exec'] and okay:status='tiny-native-workflow-qualified; broader-mode-coverage-required'
                row['flags'].append(dict(flag=flag,status=status,diagnostic_build_check_passed=okay,byte_deterministic=deterministic,builds=builds))
            for flag in RETIRED:
                src.write_text('main:\n    return 7\n');out.unlink(missing_ok=True)
                p=run([cc,src,flag,'-o',out],root)
                okay=isinstance(p['rc'],int) and p['rc']!=0 and not out.exists() and 'unknown flag' in p['stdout']+p['stderr']
                row['retired_flags'].append(dict(flag=flag,explicitly_refused=okay,artifact_created=out.exists(),**p))
            assert sha(cc)==row['compiler_sha256'],'compiler changed during audit'
            report['entries'].append(row);a.output.write_text(json.dumps(report,indent=2)+'\n')
            gaps=[r['flag'] for r in row['flags'] if r.get('diagnostic_build_check_passed') is False]
            print(entry['id'],len(row['flags']),'flags;',len(gaps),'build/determinism gaps;',sum(r['explicitly_refused'] for r in row['retired_flags']),'/',len(RETIRED),'retired refusals',gaps,flush=True)
    report['discovered_rows']=sum(len(r['flags']) for r in report['entries']);report['build_check_gaps']=sum(r.get('diagnostic_build_check_passed') is False for e in report['entries'] for r in e['flags']);report['retired_refusal_gaps']=sum(not r['explicitly_refused'] for e in report['entries'] for r in e['retired_flags'])
    a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['discovered_rows','build_check_gaps','retired_refusal_gaps','mode_semantics_complete']},indent=2),flush=True)
if __name__=='__main__':main()
