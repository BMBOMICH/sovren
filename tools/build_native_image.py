"""Resolve local read-only constants into a position-independent native image."""
from pathlib import Path
import struct,subprocess

def pack_native_image(obj,entry,folder):
    obj=Path(obj);folder=Path(folder);raw=obj.read_bytes()
    assert raw[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',raw,18)[0]==62
    off=struct.unpack_from('<Q',raw,40)[0];stride,count,names=struct.unpack_from('<HHH',raw,58)
    sections=[struct.unpack_from('<IIQQQQIIQQ',raw,off+i*stride) for i in range(count)]
    table=sections[names];strings=raw[table[4]:table[4]+table[5]]
    def name(i):
        a=sections[i][0];return strings[a:strings.index(0,a)].decode()
    included=set()
    for i,sh in enumerate(sections):
        if not sh[5] or not sh[2]&2:continue
        assert sh[1]==1 and not sh[2]&1 and (name(i)=='.text' or name(i).startswith('.rodata')),(name(i),sh)
        included.add(i)
    relocations=0
    for i,sh in enumerate(sections):
        if sh[1]!=4:continue
        assert sh[7] in included,(name(i),'relocation outside image')
        symtab=sections[sh[6]]
        for a in range(sh[4],sh[4]+sh[5],sh[9]):
            place,info,addend=struct.unpack_from('<QQq',raw,a)
            assert info&0xffffffff==2,'Only local RIP-relative references are supported'
            sym=struct.unpack_from('<IBBHQQ',raw,symtab[4]+(info>>32)*symtab[9])
            assert sym[3] in included,'Reference outside immutable native image'
            assert place+4<=sections[sh[7]][5]
            relocations+=1
    assert not subprocess.check_output(['nm','-u',obj]).strip()
    script=folder/'native-image.ld';linked=folder/'native-image.elf';binary=folder/'native-image.bin'
    script.write_text('SECTIONS { .image 0 : { *(.text) . = ALIGN(16); *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) } }\n')
    subprocess.run(['ld','-T',script,'-o',linked,obj],check=True,capture_output=True)
    assert 'There are no relocations' in subprocess.check_output(['readelf','-r',linked],text=True)
    assert not subprocess.check_output(['nm','-u',linked]).strip()
    subprocess.run(['objcopy','-O','binary','-j','.image',linked,binary],check=True)
    data=binary.read_bytes()
    symbols=subprocess.check_output(['nm','-n',linked],text=True).splitlines()
    offset=int(next(line.split()[0] for line in symbols if line.split()[-1]==entry),16)
    assert 0<=offset<len(data)
    return data,offset,relocations
