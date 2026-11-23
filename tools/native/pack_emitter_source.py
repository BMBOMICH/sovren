"""Compact generated numeric byte groups without storing translation results.

Native helper builders call pack_emitter_source after extracting their newly
compiled .text. emit retains its first-byte fold; emit4/emit8 preserve the
push_live state. Hex tails retain the corresponding raw-write behavior.
"""
import re

def pack_emitter_source(text):
    lines = text.splitlines(keepends=True)
    output = []
    index = 0
    while index < len(lines):
        match = re.fullmatch(r'( +)(emit|emit4|emit8):\s*\n', lines[index])
        if not match:
            output.append(lines[index])
            index += 1
            continue
        indent, operation = match.groups()
        width = {'emit': 1, 'emit4': 4, 'emit8': 8}[operation]
        end = index + 1
        values = []
        while end < len(lines):
            line = lines[end]
            if not re.fullmatch(r' +[0-9]+(?: +[0-9]+)*\s*\n', line):
                break
            if len(line) - len(line.lstrip()) <= len(indent):
                break
            values.extend(map(int, line.split()))
            end += 1
        if not values or any(value >= 1 << (width * 8) for value in values):
            output.append(lines[index])
            index += 1
            continue
        raw = b''.join(value.to_bytes(width, 'little') for value in values)
        if width == 1:
            output.append(indent + f'emit({raw[0]})\n')
            raw = raw[1:]
        for offset in range(0, len(raw), 256):
            output.append(indent + 'emit_hex_tail("' + raw[offset:offset+256].hex() + '")\n')
        index = end
    return binary_pack_source(''.join(output))

def emitter_bytes(text):
    """Decode pure generated emitters for representation-independent checks."""
    chunks = []
    group_width = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in ('emit:', 'emit4:', 'emit8:'):
            group_width = {'emit:': 1, 'emit4:': 4, 'emit8:': 8}[stripped]
            continue
        if group_width is not None and re.fullmatch(r'[0-9]+(?: +[0-9]+)*', stripped):
            chunks.extend(int(value).to_bytes(group_width, 'little') for value in stripped.split())
            continue
        group_width = None
        match = re.fullmatch(r'emit_hex_tail\("([0-9a-f]*)"\)', stripped)
        if match:
            chunks.append(bytes.fromhex(match[1]))
            continue
        match = re.fullmatch(r'(emit|emit4|emit8)\(([0-9]+)\)', stripped)
        if match:
            operation, value = match.groups()
            chunks.append(int(value).to_bytes({'emit': 1, 'emit4': 4, 'emit8': 8}[operation], 'little'))
    return b''.join(chunks)

# Native .text components are deterministic build inputs, never saved outputs
# of user translations. The compiler reads them afresh. Hashes identify source
# assets; no hash is consulted to reuse a translation.
def binary_pack_source(text):
    from pathlib import Path
    import hashlib,sys
    root=Path(__file__).resolve().parents[2]
    output=[];segment=[];task_name=None;segment_n=0
    def flush():
        nonlocal segment_n
        if not segment:return
        data=b''.join(segment);segment.clear()
        digest=hashlib.sha256(data).hexdigest()[:16]
        relative='compilers/linux/native-blobs/'+task_name+'-'+str(segment_n)+'-'+digest+'.bin'
        path=root/relative
        if '--check' in sys.argv:
            assert path.exists() and path.read_bytes()==data,('native binary source is stale',relative)
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        output.append('    emit_blob_tail("'+relative+'", '+str(len(data))+')\n')
        segment_n+=1
    for line in text.splitlines(keepends=True):
        match=re.fullmatch(r'(emit_nt_\w+):\s*\n',line)
        if match:
            flush();task_name=match[1];segment_n=0
        match=re.fullmatch(r' +emit_hex_tail\("([0-9a-f]*)"\)\s*\n',line)
        if task_name and match:
            segment.append(bytes.fromhex(match[1]));continue
        flush();output.append(line)
        if line and not line[0].isspace() and not line.startswith('#') and not line.rstrip().endswith(':'):
            task_name=None
    flush()
    return ''.join(output)

