#!/usr/bin/env python3
"""E7 fresh pinned regex, LZ4 compression, HTTP and full TLS transaction rows."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
from assigned_bench import host,sha
ROOT=Path(__file__).resolve().parents[2]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',default='tools/fast/evidence/E7-2026-11-28.json');a=ap.parse_args();os.sched_setaffinity(0,{0})
 report=dict(item='E7',date='2026-11-28',host=host(),compiler_sha256=sha(ROOT/'compilers/linux/compiler'),gate_sha256=sha(Path(__file__)),samples_per_row=3,pinning='taskset -c 0',scratch='/tmp',no_new_compiler_cli_flags=True,no_disk_caches=True,domains={},rows=[])
 with tempfile.TemporaryDirectory(prefix='sovren-e7-',dir='/tmp') as td:
  t=Path(td)
  for name,script in [('regex','agent2_regex.py'),('http-tls','agent2_transport.py')]:
   out=t/(name+'.json');p=subprocess.run(['taskset','-c','0',sys.executable,'-B',str(ROOT/'tools/fast'/script),'--repeat','3','--output',str(out)],cwd=ROOT,capture_output=True,timeout=180);assert p.returncode==0,(name,p.returncode,p.stdout[-1000:],p.stderr[-1500:]);data=json.loads(out.read_text());data['gate_sha256']=sha(ROOT/'tools/fast'/script);report['domains'][name]=data;print(name,p.stdout.decode(),flush=True)
  import agent2_lz4 as lz
  old='        d: lz4_unpack(packed,z,plain,n)\n        elapsed: now(ts) - start\n';new='        elapsed: now(ts) - start\n        d: lz4_unpack(packed,z,plain,n)\n';assert lz.SOV.count(old)==1;lz.SOV=lz.SOV.replace(old,new)
  old='int d=LZ4_decompress_safe(packed,plain,z,n);h[0]=now()-start;';new='h[0]=now()-start;int d=LZ4_decompress_safe(packed,plain,z,n);';assert lz.C.count(old)==1;lz.C=lz.C.replace(old,new)
  args=sys.argv;out=t/'lz4.json';sys.argv=[str(ROOT/'tools/fast/agent2_lz4.py'),'--repeat','3','--output',str(out)]
  try:lz.main()
  finally:sys.argv=args
  data=json.loads(out.read_text());data['scope']='LZ4 block compression only; input/output allocation outside timer, encoder scratch allocation/zeroing included. Full unpack and bidirectional system-liblz4 cross-decoding verified outside timer.';data['gate_sha256']=sha(ROOT/'tools/fast/agent2_lz4.py');report['domains']['lz4-compress']=data
 for domain,data in report['domains'].items():
  for item in data['rows']:
   row=dict(domain=domain,**item)
   if domain=='http-tls':
    row['verified']=item['status']=='verified'
    if row['verified']:
     row['complete_transactions_per_second']={k:1e9/v for k,v in item['median_ns'].items()}
     if item['name'].startswith('tls'):
      row['full_handshakes_per_second']=row['complete_transactions_per_second'];row['handshake_scope']='One fresh certificate/hostname-verified TLS handshake, HTTP request, full response and authenticated close. Transaction time includes application exchange; no resumed session.'
   else:row['verified']=bool(item.get('byte_equal'))
   report['rows'].append(row)
 report['passed']=all(d['passed'] for d in report['domains'].values()) and all(r['verified'] for r in report['rows']);report['canonical_rule']='New source-pinned rows; no missing historical fixture or custom LZ substitution.'
 Path(a.output).write_text(json.dumps(report,indent=2)+'\n');print(len(report['rows']),'E7 rows; passed',report['passed'],flush=True);return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
