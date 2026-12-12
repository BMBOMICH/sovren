"""Source-layout and dependency-edit checks; scratch files stay in /tmp."""
from pathlib import Path
import hashlib, json, os, subprocess

ROOT = Path(__file__).resolve().parents[2]
D = Path('/tmp/m7/ingestion')
D.mkdir(exist_ok=True)
FAST = os.environ.get('FAST_ENGINE', os.environ.get('FAST_EXE', '/tmp/fsp-m7'))
CONTROL = '/tmp/control_compiler'

def call(args, env=None):
    p = subprocess.run(list(map(str, args)), cwd=ROOT, env=env,
                       capture_output=True, timeout=30)
    return dict(rc=p.returncode, stdout=p.stdout.decode(errors='replace'),
                stderr=p.stderr.decode(errors='replace'))

def main():
    report = []
    helper = D / 'helper.sov'
    nested = D / 'nested-dependency.sov'
    helper.write_text('answer:\n    return 41\n')
    nested.write_text(f'include {helper}\n')
    base = f'include {helper}\nmain:\n    print answer() + 1\n'
    variants = {
        'lf': base,
        'crlf': base.replace('\n', '\r\n'),
        'no_final_newline': base.rstrip('\n'),
        'blank_lines': '\n\n' + base.replace('\n', '\n\n'),
        'comments': '# before\n' + base.replace('main:', '# entry\nmain:'),
        'nested': base.replace(str(helper), str(nested)),
        'use_block': 'use:\n    bit64\nmain:\n    print 42\n',
        'duplicate_use': 'use bit64\nuse bit64\nmain:\n    print 42\n',
        'trailing_spaces': base.replace('\n', '   \n'),
        'root_entry': base.replace('main:', 'entry:'),
        'forward_call': 'main:\n    print answer() + 1\nanswer:\n    return 41\n',
        'crlf_nested': base.replace(str(helper), str(nested)).replace('\n', '\r\n'),
    }
    for name, text in variants.items():
        src = D / f'{name}.sov'
        src.write_bytes(text.encode())
        outputs = []
        images = []
        for lane, exe, env in [
            ('oracle', CONTROL, None), ('fused', FAST, None),
            ('legacy', FAST, {**os.environ, 'FAST_LEGACY_INGEST': '1'}),
        ]:
            out = D / f'{lane}-image'
            result = call([exe, src, '-o', out], env)
            assert result['rc'] == 0, (name, lane, result)
            outputs.append(call([out]))
            images.append(hashlib.sha256(out.read_bytes()).hexdigest())
        assert outputs[0] == outputs[1] == outputs[2], (name, outputs)
        assert images[1] == images[2], (name, images)
        report.append(dict(name=name, match=True, execution=outputs[1],
                           fast_image=images[1]))
        print('INGESTION VERIFIED', name, flush=True)
    # Read a changed dependency afresh in each compile. No translated or
    # parsed module state may survive into a later process.
    src = D / 'edit.sov'
    src.write_text(base)
    edits = []
    for value in (41, 42, 41):
        helper.write_text(f'answer:\n    return {value}\n')
        out = D / 'edited-image'
        assert call([FAST, src, '-o', out])['rc'] == 0
        result = call([out])
        assert result == dict(rc=0, stdout=f'{value + 1}\n', stderr=''), result
        edits.append(result)
    report.append(dict(name='dependency_edit', match=True, executions=edits))
    for name, text in {
        'duplicate_include_refusal': f'include {helper}\n' + base,
        'tab_indent_refusal': base.replace('    print', '\tprint'),
        'header_comment_refusal': base.replace('main:', 'main: # entry'),
        'semicolon_member_refusal': 'use:\n    bit64;\nmain:\n    print 42\n',
    }.items():
        src = D / f'{name}.sov'
        src.write_text(text)
        oracle = call([CONTROL, src, '-o', D / 'refused-oracle'])
        fast = call([FAST, src, '-o', D / 'refused-fast'])
        assert oracle['rc'] == 1 and (fast['rc'] == 3 or fast == oracle), (name, oracle, fast)
        report.append(dict(name=name, match=True, oracle=oracle, fast=fast))
    (D / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('INGESTION RESULT', len(report), '/', len(report), flush=True)

if __name__ == '__main__':
    main()
