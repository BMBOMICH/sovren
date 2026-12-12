#!/usr/bin/env python3
"""Rebuild both immutable instruction images; compare source and embedded bytes.

No compiler output survives TemporaryDirectory. The production instruction
data are source distribution assets, not a translation/result cache.
"""
from pathlib import Path
import tempfile, subprocess, hashlib, re
R=Path(__file__).resolve().parents[2]
def run(args):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=12)
    assert p.returncode==0,(args,p.stderr.decode());return p.stdout
def audit(elf,prefix):
    # One bounded binutils process supplies both symbols and instructions.
    # CI previously stalled in a second nm invocation before comparing bytes.
    dis=run([prefix+'objdump','-t','-d',elf]).decode()
    # Decode each disassembly row once. Retain every symbol/instruction check
    # without rescanning and reparsing the complete dump for each function.
    decoded=[]
    for row in dis.splitlines():
        m=re.match(r'\s*([0-9a-f]+):\s+(?:[0-9a-f]{2,8}\s+)+(.+)',row)
        if m:decoded.append((int(m[1],16),m[2]))
    audited=0
    for line in dis.splitlines():
        fields=line.split()
        if '.text' not in fields or not re.fullmatch(r'[0-9a-f]+', fields[0]):continue
        section=fields.index('.text')
        if len(fields)<section+3:continue
        start,size=int(fields[0],16),int(fields[section+1],16);name=fields[-1]
        if not size:continue
        audited+=1
        inst=[text for address,text in decoded if start<=address<start+size]
        branches=[x for x in inst if re.match(r'(?:j(?!mp)\w+|b\.\w+|cbn?z|tbn?z)\b',x)]
        divides=[x for x in inst if re.match(r'(?:i?div|[su]div)\b',x)]
        assert not divides,(name,'native crypto division',divides)
        print(('ARM64' if prefix else 'x86-64'),name,len(inst),'instructions;',len(branches),'conditional branches; no divides')
        for branch in branches:print('  ',branch)
    assert audited, 'missing native crypto text symbols'

def build(arm=False,decode=False,xonly=False,report=False):
    with tempfile.TemporaryDirectory(prefix='sovren-wt5-kernel-') as temp:
        td=Path(temp);obj=td/'kernel.o';elf=td/'kernel';raw=td/'kernel.bin';script=td/'layout.ld'
        entry='cn_decode' if decode else ('cn_x_entry' if xonly else 'cn_entry')
        script.write_text('ENTRY('+entry+')\nSECTIONS { . = 0; .text : { KEEP(*(.text.'+entry+')) *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.note*) *(.comment*) } }\n')
        cc='aarch64-linux-gnu-gcc' if arm else 'cc';prefix='aarch64-linux-gnu-' if arm else ''
        flags=['-march=armv8-a+crypto','-mbranch-protection=standard'] if arm else ['-mpclmul','-mssse3','-fcf-protection=branch']
        if xonly:
            flags+=['-fno-tree-vectorize']
            if not arm:flags+=['-mbmi2']
        run([cc,'-O3','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fPIC','-fvisibility=hidden','-ffunction-sections','-fdata-sections',*flags,'-c',R/'library/crypto/native_kernel.c','-o',obj])
        run([prefix+'ld','--gc-sections','-T',script,'-Bsymbolic','--no-undefined','-o',elf,obj])
        if report and not decode:audit(elf,prefix)
        rel=run([prefix+'readelf','-r',elf]);assert b'There are no relocations' in rel,rel
        run([prefix+'objcopy','-O','binary','--only-section=.text',elf,raw]);blob=raw.read_bytes()
        assert len(blob)<(4096 if decode else 32768)
        return blob
HEADER="""# Immutable native crypto instruction data, generated from native_kernel.c.
# native_crypto_gate.py rebuilds both targets and compares every source byte.
# Every operation owns one mapping with separate decoder and kernel pages.
# Pages are RW while copied and RX while executing. The public decoder never
# writes an executable page. No page survives the operation; no flags, files,
# caches or shared state.
use mem
cn_map n:
    sn: 9
    if arch_arm64() is 1
        sn: 222
    p: syscall(sn, 0, n, 3, 34, 0 - 1, 0)
    if p < 0
        return 0
    return p
cn_seal p n:
    sn: 10
    if arch_arm64() is 1
        sn: 226
    return syscall(sn, p, n, 5, 0, 0, 0) is 0
cn_unmap p n:
    if p is not 0
        sn: 11
        if arch_arm64() is 1
            sn: 215
        syscall(sn, p, n, 0, 0, 0, 0)
    return 0
cn_close code:
    if code is 0
        return 0
    return cn_unmap(code - 4096, 36864)
cn_open:
    return cn_open_for(0)
cn_open_x:
    return cn_open_for(1)
cn_open_for xonly:
    decoder: cn_map(36864)
    if decoder is 0
        return 0
    code: decoder + 4096
    if arch_arm64() is 1
        cn_arm_decoder(decoder)
    if not
        cn_x86_decoder(decoder)
    if cn_seal(decoder, 4096) is 0
        cn_close(code)
        return 0
    if xonly is 1
        if arch_arm64() is 1
            cn_arm_x(code, decoder)
        if not
            cn_x86_x(code, decoder)
    if not
        if arch_arm64() is 1
            cn_arm(code, decoder)
        if not
            cn_x86(code, decoder)
    if cn_seal(code, 32768) is 0
        cn_close(code)
        return 0
    return code
"""
def raw_library_source(text):
    """Reproduce the explicit raw-ABI task scopes of these library assets.

    The general fixture author inserts narrow unsafe scopes for checked test
    code. These generated mapping/FFI wrappers already have authored task-wide
    raw scopes; a change to fixture authoring must not change their spelling.
    This only emits source and never reads the expected library file.
    """
    out=[];inside=False
    for line in text.splitlines(True):
        if re.fullmatch(r'\w+(?: \w+)*:\s*',line):
            inside=True;out.extend([line,'    unsafe:\n'])
        else:out.append('    '+line if inside and line.strip() else line)
    return ''.join(out)

def generate(report=False):
    text=HEADER
    for arm in [False,True]:
        blob=build(arm,report=report);decoder=build(arm,True);name='arm' if arm else 'x86'
        text+=f'# {name}: {len(blob)} bytes, SHA-256 {hashlib.sha256(blob).hexdigest()}\ncn_{name} code decoder:\n'
        text+=f'    return cfunc(decoder, code, "{blob.hex()}", {len(blob)})\n'
        xblob=build(arm,xonly=True,report=report)
        text+=f'# {name} X25519: {len(xblob)} bytes, SHA-256 {hashlib.sha256(xblob).hexdigest()}\ncn_{name}_x code decoder:\n'
        text+=f'    return cfunc(decoder, code, "{xblob.hex()}", {len(xblob)})\n'
        print(name,'X25519',len(xblob),hashlib.sha256(xblob).hexdigest())
        text+=f'cn_{name}_decoder code:\n'
        for i in range(0,len(decoder),8):
            part=decoder[i:i+8]
            if len(part)==8:text+=f'    poke_i64(code, {i}, {int.from_bytes(part,"little")})\n'
            else:
                for j,b in enumerate(part):text+=f'    poke_byte(code, {i+j}, {b})\n'
        text+='    return 0\n'
        print(name,len(blob),len(decoder),hashlib.sha256(blob).hexdigest())
    return raw_library_source(text)
def main():
    assert (R/'library/crypto/native.sov').read_text()==generate(True), 'embedded native instructions differ from fresh source build'
    print('native kernels: fresh x86-64/ARM64 source builds match every embedded instruction byte')
if __name__=='__main__':main()
