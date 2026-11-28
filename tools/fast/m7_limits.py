"""Executed large-local oracle comparisons. Scratch stays under /tmp/m7."""
from pathlib import Path
import json, os, subprocess

ROOT = Path(__file__).resolve().parents[2]
D = Path('/tmp/m7/limits')
D.mkdir(exist_ok=True)

def main():
    report = []
    for count in (4095, 4096, 131073):
        src = D / 'locals.sov'
        with src.open('w') as f:
            f.write('main:\n')
            for i in range(count):
                f.write(f'    v{i}: {7 if i == count - 1 else 0}\n')
            f.write(f'    print v{count-1}\n    return v{count-1}\n')
        row = dict(locals=count, source_bytes=src.stat().st_size)
        for lane, exe in [('control','/tmp/control_compiler'),('fast',os.environ.get('FAST_ENGINE','/tmp/fsp-m7'))]:
            out = D / f'{lane}-image'
            out.unlink(missing_ok=True)
            p = subprocess.run([exe,str(src),'-o',str(out)],cwd=ROOT,capture_output=True,timeout=180)
            assert p.returncode == 0, (count,lane,p.returncode,p.stdout,p.stderr)
            p = subprocess.run([str(out)],capture_output=True,timeout=30)
            row[lane] = dict(rc=p.returncode,stdout=p.stdout.decode(),stderr=p.stderr.decode())
        assert row['control']==row['fast']==dict(rc=7,stdout='7\n',stderr=''), row
        report.append(row)
        (D/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print('LOCALS VERIFIED',count,flush=True)

if __name__=='__main__': main()
