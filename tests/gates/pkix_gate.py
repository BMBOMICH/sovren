#!/usr/bin/env python3
"""Fresh RFC 5280/9525 positive/negative path, constraint and policy cases."""
import argparse, datetime, ipaddress
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ObjectIdentifier, ExtendedKeyUsageOID
import crypto_tls_gate as base
from crypto_tls_gate import PRE, val, sov
NOW=datetime.datetime.now(datetime.timezone.utc)
P1=ObjectIdentifier('1.2.3.4.1');P2=ObjectIdentifier('1.2.3.4.2')
def name(text):return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,text)])
def policy(oid):return x509.CertificatePolicies([x509.PolicyInformation(oid,None)])
def cert(subject,issuer,key,signer,ca=False,pathlen=None,extras=(),start=-1,end=1,ku=True,serial=10):
    b=x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key()).serial_number(serial).not_valid_before(NOW+datetime.timedelta(days=start)).not_valid_after(NOW+datetime.timedelta(days=end))
    b=b.add_extension(x509.BasicConstraints(ca,pathlen),critical=True)
    if ku:b=b.add_extension(x509.KeyUsage(True,False,False,False,False,ca,ca,False,False),critical=True)
    for ext,critical in extras:b=b.add_extension(ext,critical)
    return b.sign(signer,hashes.SHA256()).public_bytes(serialization.Encoding.DER)
def cases(profile):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048);ik=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    rn=name('WT5 root');inn=name('WT5 intermediate');ln=name('service.example.test')
    san=x509.SubjectAlternativeName([x509.DNSName('service.example.test')]);eku=x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH])
    leafextras=[(san,False),(eku,False)]
    def path(rootext=(),intext=(),leafext=None,rootlen=None,intca=True,rootname=rn,issuername=inn,**leafkw):
        root=cert(rootname,rootname,key,key,True,rootlen,rootext)
        inter=cert(inn,rootname,ik,key,intca,None,intext)
        leaf=cert(ln,issuername,ik,ik,False,None,leafextras if leafext is None else leafext,**leafkw)
        return root,[leaf,inter]
    def entry(label,want=True,**kw):return label,*path(**kw),want
    if profile=='core':
        yield entry('valid chain')
        yield entry('valid pre-epoch notBefore',start=-25000)
        yield entry('expired leaf',False,start=-4,end=-2)
        yield entry('future leaf',False,start=1,end=2)
        yield entry('intermediate not CA',False,intca=False)
        yield entry('anchor pathLen zero',False,rootlen=0)
        yield entry('anchor pathLen one',True,rootlen=1)
        yield entry('unknown critical extension',False,leafext=leafextras+[(x509.UnrecognizedExtension(ObjectIdentifier('1.2.3.999'),b'\x05\0'),True)])
        yield entry('unknown noncritical extension',True,leafext=leafextras+[(x509.UnrecognizedExtension(ObjectIdentifier('1.2.3.999'),b'\x05\0'),False)])
        yield entry('clientAuth only',False,leafext=[(san,False),(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]),False)])
    if profile=='names':
        # The issuer encoded in a certificate may differ in case, string type,
        # insignificant whitespace and canonical Unicode from the CA subject.
        yield entry('normalized issuer spaces/case',issuername=name('  wt5   INTERMEDIATE  '))
        yield entry('wrong issuer name',False,issuername=name('other intermediate'))
        special=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Caf\u00e9 Root')])
        root=cert(special,special,key,key,True)
        leaf=cert(ln,name('CAFE\u0301 ROOT'),ik,key,extras=leafextras)
        yield 'normalized Unicode issuer',root,[leaf],True
        root,chain=path(leafext=[(x509.SubjectAlternativeName([x509.DNSName('*.example.test')]),False),(eku,False)])
        yield 'complete-label wildcard',root,chain,True
        root,chain=path(leafext=[(x509.SubjectAlternativeName([x509.DNSName('*ervice.example.test')]),False),(eku,False)])
        yield 'partial wildcard rejected',root,chain,False
        yield entry('SAN mismatch',False,leafext=[(x509.SubjectAlternativeName([x509.DNSName('other.example.test')]),False),(eku,False)])
    if profile=='constraints':
        def nc(permitted=None,excluded=None):return x509.NameConstraints(permitted,excluded)
        yield entry('permitted DNS',intext=[(nc([x509.DNSName('example.test')]),True)])
        yield entry('leading-dot DNS constraint rejected',False,intext=[(nc([x509.DNSName('.service.example.test')]),True)])
        yield entry('permitted DNS mismatch',False,intext=[(nc([x509.DNSName('other.test')]),True)])
        yield entry('excluded DNS wins',False,intext=[(nc([x509.DNSName('example.test')],[x509.DNSName('service.example.test')]),True)])
        yield entry('anchor DNS propagated',False,rootext=[(nc([x509.DNSName('invalid.test')]),True)])
        yield entry('all DNS SANs constrained',False,intext=[(nc([x509.DNSName('example.test')]),True)],leafext=[(x509.SubjectAlternativeName([x509.DNSName('service.example.test'),x509.DNSName('outside.test')]),False),(eku,False)])
        yield entry('unknown noncritical constraint forbidden',False,intext=[(nc([x509.DNSName('example.test')]),False)])
    if profile=='constraint_types':
        def nc(permitted=None,excluded=None):return x509.NameConstraints(permitted,excluded)
        for label,gn,allowed,blocked in [
            ('IP',x509.IPAddress(ipaddress.ip_address('192.0.2.10')),x509.IPAddress(ipaddress.ip_network('192.0.2.0/24')),x509.IPAddress(ipaddress.ip_network('192.0.3.0/24'))),
            ('email',x509.RFC822Name('alice@example.test'),x509.RFC822Name('example.test'),x509.RFC822Name('other.test')),
            ('URI',x509.UniformResourceIdentifier('https://service.example.test:443/path'),x509.UniformResourceIdentifier('.example.test'),x509.UniformResourceIdentifier('.other.test')),
            ('directoryName',x509.DirectoryName(name('service.example.test')),x509.DirectoryName(name('SERVICE.EXAMPLE.TEST')),x509.DirectoryName(name('outside.test'))),
        ]:
            ex=[(x509.SubjectAlternativeName([x509.DNSName('service.example.test'),gn]),False),(eku,False)]
            yield entry('permitted '+label,intext=[(nc([allowed]),True)],leafext=ex)
            yield entry('mismatching '+label,False,intext=[(nc([blocked]),True)],leafext=ex)
    if profile=='policies':
        explicit=x509.PolicyConstraints(0,None)
        yield entry('explicit policy missing',False,intext=[(explicit,True)])
        yield entry('policy intersection',intext=[(policy(P1),True),(explicit,True)],leafext=leafextras+[(policy(P1),True)])
        yield entry('policy intersection empty',False,intext=[(policy(P1),True),(explicit,True)],leafext=leafextras+[(policy(P2),True)])
        yield entry('optional policy may be absent',intext=[(policy(P1),True)])
        anypolicy=ObjectIdentifier('2.5.29.32.0')
        yield entry('anyPolicy expansion',intext=[(policy(P1),True),(explicit,True)],leafext=leafextras+[(policy(anypolicy),True)])
        yield entry('inhibitAnyPolicy',False,intext=[(policy(P1),True),(explicit,True),(x509.InhibitAnyPolicy(0),True)],leafext=leafextras+[(policy(anypolicy),True)])
        yield entry('anchor explicit policy propagated',False,rootext=[(explicit,True)])
    if profile=='mapping':
        explicit=x509.PolicyConstraints(0,None)
        # SEQUENCE { SEQUENCE { issuerDomainPolicy, subjectDomainPolicy } }
        encoded=bytes.fromhex('3010300e06052a0304010106052a03040102')
        # Encode directly from dotted arcs to avoid accidental test aliases.
        encoded=bytes.fromhex('300e300c06042a03040106042a030402')
        mapping=x509.UnrecognizedExtension(ObjectIdentifier('2.5.29.33'),encoded)
        ex=[(policy(P1),True),(explicit,True),(mapping,True)]
        yield entry('policy mapping',intext=ex,leafext=leafextras+[(policy(P2),True)])
        yield entry('mapped policy excludes old policy',False,intext=ex,leafext=leafextras+[(policy(P1),True)])
        yield entry('mapping inhibited by anchor',False,rootext=[(x509.PolicyConstraints(None,0),True)],intext=ex,leafext=leafextras+[(policy(P2),True)])
        invalid=x509.UnrecognizedExtension(ObjectIdentifier('2.5.29.33'),bytes.fromhex('300e300c0604551d200006042a030402'))
        yield entry('anyPolicy mapping forbidden',False,intext=[(policy(P1),True),(invalid,True)])
        yield entry('duplicate certificate policy',False,intext=[(x509.UnrecognizedExtension(ObjectIdentifier('2.5.29.32'),bytes.fromhex('3010300606042a030401300606042a030401')),True)])
def check_all(selected):
    # One fresh compiler output per profile. Each vector still owns a new
    # context/path; no certificate registration or parser state is reused.
    selected=list(selected);assert selected
    text='use x509\n'+PRE
    for index,(label,root,chain,want) in enumerate(selected):
        text+=f'case_{index}:\n    tc: tl_context_new()\n'+val('root',root.hex())+f'    print tl_trust_add(tc, root, {len(root)})\n    path: _sov_heap_alloc(64)\n'
        for i,der in enumerate(chain):
            text+=val('der',der.hex())+f'    print tl_cert_register(tc, der, {len(der)})\n    poke_i64(path, {i*8}, der)\n'
        text+=f'    print tl_chain_check(tc, path, {len(chain)}, "service.example.test")\n    print peek_i64(tc, 232)\n    tl_context_free(tc)\n    _sov_free(path)\n    return 0\n'
    text+='main:\n'
    for index in range(len(selected)):text+=f'    case_{index}()\n'
    lines=sov(text+'    return 0\n').splitlines();offset=0
    for label,root,chain,want in selected:
        count=len(chain)+3;out=lines[offset:offset+count];offset+=count
        assert out[:len(chain)+1]==[b'1']*(len(chain)+1),(label,'registration',out)
        assert out[-2]==(b'1' if want else b'0'),(label,out,want)
        if want:assert out[-1]==b'0',(label,'sticky parser error',out)
        print(label,'PASS',flush=True)
    assert offset==len(lines),('unexpected validator output',lines[offset:])
def unicode():
    tests=[('Caf\u00e9','CAFE\u0301',True),('Stra\u00dfe','STRASSE',True),('\uff21\uff22\uff23','abc',True),('A\u00adB','ab',True),('\ud55c\uae00','\u1112\u1161\u11ab\u1100\u1173\u11af',True),('  a\t b  ','A B',True),('a b','ab',False),('a\u200db','ab',True),('a\ufffdb','ab',False),('a\ue000b','a\ue000b',False),('a\u0378','a\u0378',False),('abc','abd',False)]
    text='use crypto/pkix_unicode\n'+PRE+'main:\n';want=b''
    for a,b,ok in tests:
        aa=a.encode();bb=b.encode();text+=val('a',aa.hex())+val('b',bb.hex())+f'    print pk_directory_eq(a, {len(aa)}, 12, b, {len(bb)}, 12)\n';want+=b'1\n' if ok else b'0\n'
    text+='    return 0\n';assert sov(text)==want
    print('RFC4518: Unicode decomposition/composition, folding, Hangul, spaces, mapping and prohibited code points passed')
def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['core','names','constraints','constraint_types','policies','mapping','unicode']);p.add_argument('--arm64',action='store_true');a=p.parse_args();base.ARM=a.arm64
    if a.profile=='unicode':unicode()
    else:
        check_all(cases(a.profile))
if __name__=='__main__':main()
