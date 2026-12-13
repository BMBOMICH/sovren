#!/usr/bin/env python3
"""Complete Agent-5 acceptance, with a separate shared lock per bounded gate.

Every gate builds and executes fresh. Lock expiration retries and never counts
as a test result. Nothing is cached or written outside gate-owned temporary
directories. Native ARM64 timing must be run on native hardware separately;
QEMU correctness and emitted assembly are included here.
"""
import argparse, os, shlex, subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def jobs():
    lanes=[[],['--arm64']]
    out={'source':[['native_crypto_gate.py'],['pkix_unicode_gate.py'],['crypto_tls_gate.py','state'],['../../tools/no_cache_policy.py']]}
    out['source'] += [['crypto_native_memory_gate.py']+lane for lane in lanes]
    out['vectors']=[['crypto_tls_gate.py',p]+lane for lane in lanes
                    for p in ['aes','gcm','chacha','sha','rsa']]
    out['vectors'] += [['crypto_tls_gate.py','x25519','--count','518']+lane for lane in lanes]
    out['vectors'] += [['crypto_tls_gate.py','ed25519','--count','150']+lane for lane in lanes]
    out['vectors'] += [['crypto_tls_gate.py','p256vectors','--start',str(i),'--count',str(min(8,474-i))]+lane
                       for lane in lanes for i in range(0,474,8)]
    out['vectors'] += [['crypto_aead_atomic_gate.py',p]+lane for lane in lanes for p in ['gcm','chacha']]
    out['portable']=[['crypto_aes_fallback_gate.py']+lane for lane in lanes]
    out['portable'] += [['crypto_differential_gate.py','ghash']]
    # The ARM/QEMU GHASH implementation passes the complete pinned corpus,
    # but its 197-case single process exceeds the gate's 15-second child
    # budget. Split the unchanged corpus into bounded jobs so each lane keeps
    # the strict timeout without dropping vectors.
    out['portable'] += [['crypto_differential_gate.py','ghash','--arm64','--start','0','--count','100'],
                        ['crypto_differential_gate.py','ghash','--arm64','--start','100','--count','97']]
    out['portable'] += [['crypto_differential_gate.py','xportable','--count','518']]
    out['portable'] += [['crypto_differential_gate.py','xportable','--arm64','--start',str(i),'--count',str(min(64,518-i))]
                        for i in range(0,518,64)]
    out['portable'] += [['crypto_differential_gate.py','p256','--start',str(i),'--count','1']+lane for lane in lanes for i in range(16)]
    out['storage']=[['crypto_kdf_gate.py']+lane+soft for lane in lanes for soft in [[],['--portable']]]
    out['storage'] += [['crypto_storage_gate.py',p]+lane for lane in lanes for p in ['boundaries','vault','auth']]
    out['storage'] += [['crypto_tls_gate.py',p]+lane for lane in lanes for p in ['integration','vaultfile','authfile']]
    out['pkix']=[['pkix_gate.py',p]+lane for lane in lanes
                 for p in ['unicode','core','names','constraints','constraint_types','policies','mapping']]
    out['pkix'] += [['pkix_limbo_gate.py','--start',str(i),'--count','2'] for i in range(0,64,2)]
    out['pkix'] += [['pkix_limbo_gate.py','--arm64','--start',str(i),'--count','1'] for i in range(64)]
    out['tls']=[['crypto_tls_gate.py',p]+lane for lane in lanes for p in ['tls','tls12','handshake']]
    out['tls'] += [['tls_identity_gate.py',p]+lane for lane in lanes for p in ['ip','tls12','tls13']]
    out['tls'] += [['tls_record_gate.py',p]+lane for lane in lanes for p in ['tls12','tls13','updates','web','limits']]
    out['tls'] += [['crypto_closeout_gate.py',p]+lane for lane in lanes for p in ['stream','tls12live','tls13fragment']]
    out['constant-time']=[['crypto_tls_gate.py','assembly']+lane for lane in lanes]
    out['constant-time'] += [['crypto_taint_gate.py',p] for p in
                             ['aes','aesdecrypt','x25519','xportable','ed25519','p256','pportable','ppow','gcm','chacha','pbkdf2','pbportable']]
    out['constant-time'] += [['crypto_tls_gate.py',p] for p in ['timing','aeadtiming','dudect','dudectfull']]
    out['performance']=[['crypto_performance_gate.py',p] for p in ['sha256','aes128ecb','chacha20','x25519','gcm']]
    return out

def locked(job):
    command='cd '+shlex.quote(str(ROOT))+'; ulimit -v 1048576; ulimit -c 0; '
    command+='export PYTHONDONTWRITEBYTECODE=1; '+shlex.join(['timeout','-k','2s','15s','python3','-B',str(ROOT/'tests/gates'/job[0]),*job[1:]])
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    while True:
        result=subprocess.run(['flock','-E','75','-w','300','/tmp/sovren_wsl.lock','bash','-lc',command],env=env)
        if result.returncode != 75:return result.returncode
        print('Shared lock expired; retrying. No test ran and no result was recorded.',flush=True)

def main():
    groups=jobs();p=argparse.ArgumentParser()
    p.add_argument('--group',action='append',choices=groups)
    a=p.parse_args();selected=[job for group in a.group or groups for job in groups[group]]
    failures=[]
    for i,job in enumerate(selected,1):
        print(f'RUN {i}/{len(selected)} '+shlex.join(job),flush=True)
        code=locked(job)
        print('RESULT',code,flush=True)
        if code:failures.append((job,code))
    print('Acceptance:',len(selected)-len(failures),'passed /',len(selected),'executed gates',flush=True)
    for job,code in failures:print('FAILED',code,shlex.join(job),flush=True)
    raise SystemExit(bool(failures))
if __name__=='__main__':main()
