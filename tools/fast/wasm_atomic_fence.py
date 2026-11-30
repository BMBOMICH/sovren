#!/usr/bin/env python3
"""Check current Wasm backend fence decoding/lowering without changing packs.

This is an isolated source regression gate, not a published-driver, contention,
full-language or native-target certificate. It validates and executes the exact
emitted fence bytes in a shared-memory Wasm module.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "wasm_backend.c"
static U allocate(U n) { void *p=calloc(1,n); if(!p)exit(90); return (U)(uintptr_t)p; }
static void little(B *p,U value,int n) { for(int i=0;i<n;i++)p[i]=(B)(value>>(8*i)); }
int main(void) {
 const B instructions[4][3]={{0x0f,0xae,0xe8},{0x0f,0xae,0xf0},{0x0f,0xae,0xf8},{0x90,0,0}};
 const char *names[]={"lfence","mfence","sfence","nop-control"};
 for(int kind=0;kind<4;kind++)for(int variant=0;variant<10;variant++) {
  if(kind==3&&variant!=3)continue;
  B image[256]={0};little(image+32,64,8);little(image+54,56,2);little(image+56,1,2);
  little(image+64,1,4);little(image+80,4096,8);little(image+96,256,8);
  memcpy(image+128,instructions[kind],3);
  State state={.alloc=allocate,.variant=(U)variant};
  Compiler compiler={.s=&state,.image=image,.length=256,.base=4096,.end=4352};
  Ins instruction=decode(&compiler,4096+128);
  Buf output={.s=&state,.execution=1};lower(&compiler,&instruction,&output);
  printf("{\"case\":\"%s\",\"variant\":%d,\"decoded_bytes\":%llu,\"bytes\":\"",names[kind],variant,instruction.next-instruction.pc);
  for(U i=0;i<output.n;i++)printf("%02x",output.data[i]);
  printf("\"}\n");free(output.data);
 }
 return 0;
}
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(command):
    result = subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=30)
    return dict(command=list(map(str, command)), exit=result.returncode,
                stdout=result.stdout.decode(errors='replace'), stderr=result.stderr.decode(errors='replace'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-source', type=Path, default=ROOT / 'tools/wasm/wasm_backend.c')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = args.backend_source.resolve()
    report = dict(schema=1, backend_source_sha256=digest(source.read_bytes()),
                  gate_sha256=digest(Path(__file__).read_bytes()),
                  harness_sha256=digest(HARNESS.encode()), scope=__doc__.strip(), passed=False)
    with tempfile.TemporaryDirectory(prefix='sov-wasm-fence-') as directory:
        tmp = Path(directory)
        harness, helper = tmp / 'gate.c', tmp / 'gate'
        harness.write_text(HARNESS)
        # An explicit include path keeps private source mutants out of the repo.
        local = tmp / 'wasm_backend.c'
        local.write_bytes(source.read_bytes())
        report['build'] = run(['gcc', '-O2', '-I', ROOT / 'tools/wasm', harness, '-o', helper])
        if report['build']['exit'] == 0:
            report['helper_sha256'] = digest(helper.read_bytes())
            report['execute'] = run([helper])
            rows = [json.loads(line) for line in report['execute']['stdout'].splitlines()]
            for row in rows:
                row['expected_bytes'] = 'fe0300' if row['variant'] == 3 and row['case'] != 'nop-control' else ''
                row['passed'] = row['bytes'] == row['expected_bytes'] and row['decoded_bytes'] == (1 if row['case'] == 'nop-control' else 3)
            report['rows'] = rows
            # Use the bytes emitted by the actual C backend, not a second fence encoder.
            fence = next(row for row in rows if row['variant'] == 3 and row['case'] == 'mfence')
            emitted = bytes.fromhex(fence['bytes'])
            if emitted == bytes.fromhex('fe0300'):
                # () -> (), shared one-page memory, exported f(), one code body.
                module = bytes.fromhex('0061736d0100000001040160000003020100050401030101070501016600000a07010500') + emitted + b'\x0b'
                image = tmp / 'fence.wasm'
                image.write_bytes(module)
                report['module_sha256'] = digest(module)
                report['validation'] = run(['wasm-validate', '--enable-all', image])
                report['engine'] = run(['node', '--no-warnings', '-e',
                    "const fs=require('node:fs');const m=new WebAssembly.Module(fs.readFileSync(process.argv[1]));new WebAssembly.Instance(m).exports.f();process.stdout.write('fence executed\\n');", image])
            report['passed'] = (len(rows) == 31 and report['execute']['exit'] == 0 and
                                all(row['passed'] for row in rows) and
                                report.get('validation', {}).get('exit') == 0 and
                                (report.get('engine', {}).get('exit'), report.get('engine', {}).get('stdout')) == (0, 'fence executed\n'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    rows = report.get('rows', [])
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} fence lowering controls; module executed={report['passed']}", flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
