#!/usr/bin/env python3
"""Cold private-storage integration and filesystem attack boundaries."""
import argparse, os, tempfile
from pathlib import Path
import crypto_tls_gate as base
from crypto_tls_gate import PRE, sov

def boundaries():
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-storage-') as temp:
        td=Path(temp);victim=td/'victim';victim.write_bytes(b'original');victim.chmod(0o600)
        symlink_victim=td/'symlink-victim';symlink_victim.write_bytes(b'original');symlink_victim.chmod(0o600)
        alias=td/'alias';alias.symlink_to(symlink_victim)
        hard=td/'hard';os.link(victim,hard)
        public=td/'public';public.write_bytes(b'public');public.chmod(0o644)
        target=td/'private'
        other=td/'other';other.mkdir();(other/'file').write_bytes(b'original');(other/'file').chmod(0o600)
        dirlink=td/'dirlink';dirlink.symlink_to(other,target_is_directory=True)
        text='use crypto/secret_file\n'+PRE+f'''main:
    print sf_read("{dirlink}/file", 100)
    print sf_append("{dirlink}/file", "x", 1)
    print sf_replace("{dirlink}/file", "x", 1)
    print sf_read("{alias}", 100)
    print sf_append("{alias}", "x", 1)
    print sf_read("{hard}", 100)
    print sf_append("{hard}", "x", 1)
    print sf_read("{public}", 100)
    print sf_append("{public}", "x", 1)
    print sf_replace("{alias}", "replacement", 11)
    print sf_replace("{target}", "first", 5)
    print sf_replace("{target}", "second", 6)
    print sf_read("{target}", 5)
    data: sf_read("{target}", 6)
    print peek_i64(data, 0)
    send(data + 8, 6)
    _sov_free(data)
    print sf_append("{target}", "last", 4)
    return 0
'''
        assert sov(text,filesystem=True)==b'0\n'*9+b'1\n'*3+b'0\n6\nsecond1\n'
        assert symlink_victim.read_bytes()==b'original' and (other/'file').read_bytes()==b'original'
        assert victim.read_bytes()==b'original' and hard.read_bytes()==b'original'
        assert public.read_bytes()==b'public' and not alias.is_symlink() and alias.read_bytes()==b'replacement'
        assert target.read_bytes()==b'secondlast' and target.stat().st_mode&0o777==0o600
        assert {p.name for p in td.iterdir()}=={'victim','symlink-victim','alias','hard','public','private','other','dirlink'}
    print('Private storage: symlink/hardlink/public-mode refusal, atomic replacement, exact read caps, append and temporary cleanup passed')

def authentication(which):
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-storage-auth-') as temp:
        path=Path(temp)/'secrets'
        if which=='vault':
            text='use crypto/vault\n'+PRE+f'''main:
    print vault_save("{path}", "private payload", "password", 100000)
    print vault_load("{path}", "wrong password")
    plain: vault_load("{path}", "password")
    send(plain, 15)
    return 0
'''
            want=b'1\n0\nprivate payload'
        else:
            text='use crypto/auth\n'+PRE+f'''main:
    print auth_add("{path}", "user", "password")
    print auth_check("{path}", "user", "wrong password")
    print auth_check("{path}", "other", "password")
    print auth_check("{path}", "user", "password")
    print auth_add("{path}", "user|injection", "password")
    print auth_add("{path}", "user\\ninjection", "password")
    return 0
'''
            want=b'1\n0\n0\n1\n0\n0\n'
        assert sov(text,filesystem=True)==want
        assert path.stat().st_mode&0o777==0o600
        if which=='vault':
            data=bytearray(path.read_bytes());data[-1]^=1;path.write_bytes(data)
            assert sov(f'use crypto/vault\nmain:\n    print vault_load("{path}", "password")\n    return 0\n',filesystem=True)==b'0\n'
    print(which,'private persisted roundtrip, wrong credentials and tamper/input negatives passed')
def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['boundaries','vault','auth']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    boundaries() if a.profile=='boundaries' else authentication(a.profile)
if __name__=='__main__':main()
