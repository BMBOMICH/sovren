#!/usr/bin/env python3
"""Validate generated Mach-O, with separate QEMU instruction and Apple OS scopes."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import tempfile
import build_macho
ROOT=Path(__file__).resolve().parents[2]

def run(args):
    p=subprocess.run(["timeout","-k","2s","15s",*map(str,args)],cwd=ROOT,capture_output=True,timeout=18)
    if p.returncode: raise ValueError((args,p.returncode,p.stdout[-1000:],p.stderr[-1000:]))
    return p.stdout

def inspect(blob,spec):
    short=spec[3]=="arm64_32"
    h=28 if short else 32
    magic,cpu,sub,filetype,ncmd,size,flags=struct.unpack_from("<7I",blob)
    assert magic==(0xfeedface if short else 0xfeedfacf)
    assert cpu==(0x0200000c if short else 0x01000007 if spec[3]=="x64" else 0x0100000c)
    assert sub==(3 if spec[3]=="x64" else spec[1])
    assert filetype==2 and flags&0x01200085==0x01200085
    assert flags&0x20000==0
    at=h;segments=[];commands={};entry=None
    for i in range(ncmd):
        kind,length=struct.unpack_from("<II",blob,at)
        assert length>=8 and length%4==0 and at+length<=h+size
        assert kind not in commands or kind in (1,25)
        commands[kind]=at
        if kind in (1,25):
            name=blob[at+8:at+24].split(b"\0")[0].decode()
            vm,mem,off,fsz=struct.unpack_from("<4I" if short else "<4Q",blob,at+24)
            mx,pr=struct.unpack_from("<II",blob,at+(40 if short else 56))
            assert mx==pr and pr&6!=6 and off+fsz<=len(blob)
            segments.append(dict(name=name,vm=vm,memory_bytes=mem,offset=off,file_bytes=fsz,protection=pr))
        if kind==0x80000028:entry=struct.unpack_from("<Q",blob,at+8)[0]
        at+=length
    assert at==h+size and all(k in commands for k in (14,12,0x80000028,0x80000022,2,11,50,29))
    platform,minimum,sdk,tools=struct.unpack_from("<4I",blob,commands[50]+8)
    assert (platform,minimum)==(spec[0],spec[2])
    assert sdk>=minimum and tools==0
    zero=segments[0];assert zero["name"]=="__PAGEZERO" and zero["protection"]==0
    page=4096 if spec[3]=="x64" else 16384
    mapped=[s for s in segments if s["name"]!="__PAGEZERO"]
    pages={}
    for s in mapped:
        assert s["vm"]%page==0 and s["offset"]%page==0
        for p in range(s["vm"]//page,(s["vm"]+s["memory_bytes"]+page-1)//page):
            pages[p]=pages.get(p,0)|s["protection"]
    assert all(p&6!=6 for p in pages.values())
    text=next(s for s in mapped if s["name"]=="__TEXT")
    assert entry is not None and entry<text["file_bytes"] and text["protection"]==5
    bindoff,bindlen=struct.unpack_from("<II",blob,commands[0x80000022]+16)
    bindings=[]
    if bindlen:
        assert bindoff+bindlen<=len(blob)
        cursor=bindoff;end=bindoff+bindlen;segment=offset=symbol=None
        ordinal=kind=None
        def uleb():
            nonlocal cursor
            value=shift=0
            while cursor<end:
                byte=blob[cursor];cursor+=1
                assert shift<64
                value|=(byte&127)<<shift
                if not byte&128:return value
                shift+=7
            raise AssertionError("truncated bind ULEB")
        while cursor<end:
            byte=blob[cursor];cursor+=1;op=byte&240;imm=byte&15
            if op==0:
                assert byte==0 and cursor==end
            elif op==16:ordinal=imm
            elif op==64:
                assert imm==0
                stop=blob.index(0,cursor,end);symbol=blob[cursor:stop].decode();cursor=stop+1
            elif op==80:kind=imm
            elif op==112:segment=imm;offset=uleb()
            elif op==128:offset+=uleb()
            elif op==144:
                assert byte==144 and ordinal==1 and kind==1 and segment==2 and symbol
                data=segments[segment]
                assert data["name"]=="__DATA" and data["protection"]==3
                assert offset%8==0 and offset+8<=data["file_bytes"]
                assert blob[data["offset"]+offset:data["offset"]+offset+8]==bytes(8)
                bindings.append(dict(symbol=symbol,data_offset=offset))
                offset+=4 if short else 8
            else:raise AssertionError(("unexpected bind opcode",byte))
        assert [row["symbol"] for row in bindings]==build_macho.macho_threads.IMPORTS
        assert all(row["data_offset"]==bindings[0]["data_offset"]+i*8 for i,row in enumerate(bindings))
    sigoff,siglen=struct.unpack_from("<II",blob,commands[29]+8)
    assert sigoff+siglen==len(blob)
    magic,total,count,kind,cdoff=struct.unpack_from(">5I",blob,sigoff)
    assert (magic,total,count,kind,cdoff)==(0xfade0cc0,siglen,1,0,20)
    cd=sigoff+cdoff
    magic,length,version,cdflags,hashoff,ident,special,count,limit=struct.unpack_from(">9I",blob,cd)
    assert magic==0xfade0c02 and length+cdoff==siglen and version>=0x20400
    assert cdflags&0x10002==0x10002 and special==0 and limit==sigoff
    assert blob[cd+36:cd+40]==bytes((32,2,0,12))
    assert blob[cd+ident:cd+ident+7]==b"sovren\0"
    assert count==(limit+4095)//4096 and hashoff+count*32==length
    for i in range(count):
        digest=hashlib.sha256(blob[i*4096:min(limit,(i+1)*4096)]).digest()
        assert blob[cd+hashoff+i*32:cd+hashoff+(i+1)*32]==digest,("code-signature hash",i)
    end=text["offset"]+text["file_bytes"]
    while end>entry and blob[end-1]==0:end-=1
    return dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),entry_offset=entry,
                material_text_end=end,signature_offset=sigoff,signature_bytes=siglen,
                sha256_pages_checked=count,pie=True,wx=True,nx_stack=True,
                no_heap_execution=True,ad_hoc_runtime_signature=True,
                platform=platform,cpu=cpu,subtype=sub,segments=segments,bindings=bindings)

def posix_payload(blob,info,out,arch):
    data=bytearray(blob)
    count=0
    # Only this differential harness changes Darwin write/exit traps to Linux.
    # The promoted Mach-O bytes and their signature remain untouched.
    if arch=="x64":
        for darwin,linux in ((0x2000004,1),(0x2000001,60),(0x20001f4,318)):
            before=b"\xb8"+struct.pack("<I",darwin)
            after=b"\xb8"+struct.pack("<I",linux)
            count+=data.count(before)
            data=data.replace(before,after)
    else:
        entropy_sites=[]
        for at in range(info["entry_offset"],next(s["file_bytes"] for s in info["segments"] if s["name"]=="__TEXT")-4,4):
            word,nextword=struct.unpack_from("<II",data,at)
            if nextword==0xd4001001 and word&0xffe0001f==0xd2800010:
                number=(word>>5)&65535
                if number==500:
                    entropy_sites.append(at)
                    count+=1
                    continue
                mapped={1:93,4:64}.get(number)
                if mapped is None:raise ValueError(("unexpected inline Darwin trap",number))
                struct.pack_into("<II",data,at,0xd2800008+(mapped<<5),0xd4000001)
                count+=1
    assert count>=1
    data[:64]=bytes(64)
    data[:16]=b"\x7fELF\x02\x01\x01"+bytes(9)
    mapped=[s for s in info["segments"] if s["name"] not in ("__PAGEZERO","__LINKEDIT")]
    stub=(info["material_text_end"]+31)//16*16
    if arch!="x64":
        for site in entropy_sites:
            # Branch without link: a syscall must preserve the seed's x30.
            # Linux returns a byte count/negative errno; Darwin getentropy
            # returns zero/positive errno and reports errors in carry.
            struct.pack_into("<II",data,site,0x14000000|(((stub-site)//4)&0x3ffffff),0xd503201f)
            words=[0xd2800008+(278<<5),0xd2800002,0xd4000001,0xf100001f,
                   0x5400008b,0xd2800000,0xb100001f,
                   0x14000000|(((site+8-(stub+28))//4)&0x3ffffff),
                   0xcb0003e0,0xeb1f03ff,
                   0x14000000|(((site+8-(stub+40))//4)&0x3ffffff)]
            struct.pack_into("<"+"I"*len(words),data,stub,*words)
            stub=(stub+len(words)*4+15)//16*16
    lowbase=65536 if arch=="arm64_32" else 0
    extra=None
    if arch=="x64":
        code=bytes.fromhex("488b3c24488d7424084883ec08e9")
        code+=struct.pack("<i",info["entry_offset"]-stub-len(code)-4)
    elif arch=="arm64_32":
        # Model dyld's actual four-byte argv entries, using a low-address
        # writable stack so every C/ILP32 pointer is representable. No Apple
        # kernel or loader behavior is inferred from this separate ELF.
        offset=(len(data)+16383)//16384*16384
        data.extend(bytes(offset+16384-len(data)))
        vector=lowbase+offset
        strings=b"sovren\0alpha\0"
        struct.pack_into("<III",data,offset,vector+32,vector+39,0)
        data[offset+32:offset+32+len(strings)]=strings
        def mov(reg,value):
            return [0xd2800000|((value&65535)<<5)|reg,
                    0xf2a00000|(((value>>16)&65535)<<5)|reg]
        words=[*mov(17,vector+16384-16),0x9100023f,
               0xd2800040,*mov(1,vector)]
        words.append(0x14000000|(((info["entry_offset"]-stub-len(words)*4)//4)&0x3ffffff))
        code=struct.pack("<"+"I"*len(words),*words)
        extra=dict(offset=offset,vm=offset,file_bytes=16384,memory_bytes=16384,protection=3)
    else:
        code=struct.pack("<III",0xf94003e0,0x910023e1,0x14000000|(((info["entry_offset"]-stub-8)//4)&0x3ffffff))
    assert stub+len(code)<min(s["offset"]+s["file_bytes"] for s in mapped if s["name"]=="__TEXT")
    data[stub:stub+len(code)]=code
    if extra:mapped.append(extra)
    struct.pack_into("<HHIQQQIHHHHHH",data,16,2 if lowbase else 3,62 if arch=="x64" else 183,1,stub+lowbase,64,0,0,64,56,len(mapped)+1,0,0,0)
    for i,s in enumerate(mapped):
        flags=(4 if s["protection"]&1 else 0)|(2 if s["protection"]&2 else 0)|(1 if s["protection"]&4 else 0)
        struct.pack_into("<IIQQQQQQ",data,64+i*56,1,flags,s["offset"],s["offset"]+lowbase,0,s["file_bytes"],s["memory_bytes"],16384)
    struct.pack_into("<IIQQQQQQ",data,64+len(mapped)*56,0x6474e551,6,0,0,0,0,0,16)
    out.write_bytes(data);out.chmod(0o755)
    return count

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target",choices=build_macho.TARGETS)
    ap.add_argument("--output",required=True,type=Path)
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    with tempfile.TemporaryDirectory(prefix="sov8-macho-gate-") as td:
        d=Path(td);driver=d/"compiler"
        for label in ("library","tools","compilers"):
            (d/label).symlink_to(ROOT/label,target_is_directory=True)
        receipt=build_macho.build(a.target,driver)
        rows=[]
        for name,source,expected in (
            ("empty","main:\n    return 0\n",b""),
            ("hello",(ROOT/"tools/fast/fixtures/rollout_hello.sov").read_text(),b"42\n"),
            ("mutable","g: 0\nmain:\n    g: 42\n    print g\n    return 0\n",b"42\n"),
            ("argv","main argc argv:\n    print argc\n    unsafe:\n        print as text peek_ptr(argv,1)\n    return 0\n",b"2\nalpha\n")):
            src=d/(name+".sov");src.write_text(source);image=d/name
            run([driver,src,"-o",image])
            first=image.read_bytes()
            run([driver,src,"-o",image]);assert image.read_bytes()==first
            info=inspect(first,build_macho.TARGETS[a.target])
            info["fixture"]=name
            info["native_verified"]=False
            arch=build_macho.TARGETS[a.target][3]
            payload=d/(name+"-linux")
            info["linux_harness_traps_replaced"]=posix_payload(first,info,payload,arch)
            command=[payload] if arch=="x64" else ["qemu-aarch64",payload]
            if name=="argv":command+=["alpha"]
            assert run(command)==expected,(a.target,name)
            info["argv_slot_bytes"]=4 if arch=="arm64_32" else 8
            info["instruction_execution"]="Linux differential harness only"+("" if arch=="x64" else " under QEMU")
            rows.append(info)
        dest=ROOT/"compilers/apple"/a.target/"compiler"
        assert driver.read_bytes()==dest.read_bytes(), "installed Apple driver differs from repeated construction"
    receipt.update(rows=rows,scope="Structural Mach-O + real code-signature hashes; QEMU instruction harness is not an Apple loader or kernel",date="2026-11-27")
    a.output.write_text(json.dumps(receipt,indent=2)+"\n")
    print(a.target+": Mach-O/signature gates passed")
if __name__=="__main__":main()
