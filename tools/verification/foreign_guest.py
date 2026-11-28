#!/usr/bin/env python3
"""Fresh foreign-kernel qualification. No interpreter or saved-pass fallback.

SOVREN_GUEST_CONFIG names a trusted local JSON mapping target names to SSH,
Redox telnet/HTTP, or an offline Serenity disk adapter. Guest configuration is
external because credentials and mutable VM disks must never enter Git.
"""
from pathlib import Path
import hashlib, io, json, os, shlex, socket, subprocess, tarfile, tempfile
import threading, time, uuid, http.server, base64

TARGETS = ('freebsd','openbsd','netbsd','dragonfly','haiku','redox','illumos','serenityos')

def digest(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()

def checked(args, **kwargs):
    return subprocess.run(list(map(str,args)),check=True,capture_output=True,timeout=kwargs.pop('timeout',600),**kwargs)

def payload(root, target, driver, source, folder, fixtures, remote):
    script=['#!/bin/sh','mkdir -p results','uname -a > results/kernel.txt']
    for name,(text,out,rc) in fixtures.items():
        (folder/(name+'.sov')).write_text(text)
        checked([driver,folder/(name+'.sov'),'-o',folder/('a-'+name)],cwd=root)
        script += ['chmod +x a-'+name,'./a-'+name+' > results/a-'+name+'.out 2> results/a-'+name+'.err','echo $? > results/a-'+name+'.rc','cp a-'+name+' results/a-'+name+'.image']
    checked([driver,source,'-o',folder/'self'],cwd=root)
    checked([driver,source,'-o',folder/'self-repeat'],cwd=root)
    for image in [folder/('a-'+name) for name in fixtures]+[folder/'self']:
        elf=checked(['readelf','-l','-W',image])
        if elf.stderr:raise ValueError(elf.stderr.decode())
    if digest(folder/'self')!=digest(folder/'self-repeat'):raise ValueError('native image is not reproducible')
    relative=source.relative_to(root).as_posix()
    script += ['chmod +x self','./self '+relative+' -o generation-b > results/b.out 2> results/b.err','echo $? > results/b.rc','chmod +x generation-b','./generation-b '+relative+' -o generation-c > results/c.out 2> results/c.err','echo $? > results/c.rc','chmod +x generation-c']
    for name in fixtures:
        script += ['./generation-c '+name+'.sov -o c-'+name+' > results/build-'+name+'.out 2> results/build-'+name+'.err','echo $? > results/build-'+name+'.rc','chmod +x c-'+name,'./c-'+name+' > results/c-'+name+'.out 2> results/c-'+name+'.err','echo $? > results/c-'+name+'.rc']
    script += ['cp self results/self','cp generation-b results/generation-b','cp generation-c results/generation-c','echo R18_COMPLETE > results/done.txt',('true' if target=='redox' else 'sync')]
    # Redox exposes absolute kernel paths; libc's relative-path resolution
    # is not part of a raw syscall. Use explicit paths in native compiler jobs.
    script=[line.replace('./self '+relative+' -o generation-b',remote+'/self '+remote+'/'+relative+' -o '+remote+'/generation-b').replace('./generation-b '+relative+' -o generation-c',remote+'/generation-b '+remote+'/'+relative+' -o '+remote+'/generation-c') for line in script]
    for name in fixtures:
        script=[line.replace('./generation-c '+name+'.sov -o c-'+name,remote+'/generation-c '+remote+'/'+name+'.sov -o '+remote+'/c-'+name) for line in script]
    (folder/'run.sh').write_text('\n'.join(script)+'\n')
    bundle=folder/'payload.tar'
    with tarfile.open(bundle,'w',format=tarfile.USTAR_FORMAT) as tar:
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.name not in ('payload.tar','self-repeat'):tar.add(p,arcname=p.name)
        tar.add(source,arcname=relative)
        tar.add(source.with_name('rt.sov'),arcname=source.with_name('rt.sov').relative_to(root).as_posix())
        for p in sorted((root/'library').rglob('*.sov')):tar.add(p,arcname=p.relative_to(root).as_posix())
    return bundle

def shell(config,command,data=None):
    return checked([*config['ssh'],'/bin/sh -c '+shlex.quote(command)],input=data)

def extract_results(data,folder):
    # Extract only regular receipt files under results; reject path traversal.
    dest=folder/'received';dest.mkdir(exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for m in tar:
            parts=Path(m.name).parts
            if m.isfile() and len(parts)==2 and parts[0]=='results':
                (dest/parts[1]).write_bytes(tar.extractfile(m).read())
    return dest

def telnet(config,command,timeout=600):
    marker='R18_'+uuid.uuid4().hex
    with socket.create_connection(('127.0.0.1',config['port']),timeout=10) as sock:
        sock.settimeout(1)
        # anyvmd accepts one shell command line and executes it synchronously.
        sock.sendall((command+' && echo '+marker+'=0 || echo '+marker+'=1\r\n').encode())
        out=b'';deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try:b=sock.recv(65536)
            except socket.timeout:continue
            except ConnectionResetError as error:
                if config.get("transcript_path"):Path(config["transcript_path"]).write_bytes(out)
                raise RuntimeError("Redox peer reset before completion: "+out.decode(errors="replace")[-4000:]) from error
            if not b:break
            out+=b
            if (marker+'=0').encode() in out:return out.decode(errors='replace').replace('\x00','')
            if (marker+'=1').encode() in out:raise RuntimeError(out.decode(errors='replace')[-4000:])
        raise TimeoutError('Redox command did not complete: '+out.decode(errors='replace')[-1000:])

def redox(config,bundle,folder,remote):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version="HTTP/1.0"
        def log_message(self,*args):pass
        def do_GET(self):
            data=bundle.read_bytes();self.send_response(200);self.send_header('Content-Length',str(len(data)));self.send_header('Connection','close');self.close_connection=True;self.end_headers();self.wfile.write(data)
    server=http.server.ThreadingHTTPServer(('0.0.0.0',config.get('http_port',18931)),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        url='http://'+config.get('host_ip','192.168.122.1')+':'+str(server.server_port)
        telnet(config,'mkdir -p '+remote+' && curl -fsS --http1.0 -o '+remote+'/payload.tar '+url+'/payload')
        time.sleep(config.get('command_settle_seconds',0))
        # The pinned network stack truncates HTTP PUT uploads. ASCII base64
        # avoids both that upload bug and telnet's binary IAC/NVT conversion.
        # Decode strictly; the assessor checks the complete returned ELF hashes.
        transcript=telnet(config,'cd '+remote+' && tar xf payload.tar && bash run.sh && tar cf receipt.tar results && echo R18_BASE64_BEGIN && base64 receipt.tar && echo R18_BASE64_END')
        if transcript.count('R18_BASE64_BEGIN')!=1 or transcript.count('R18_BASE64_END')!=1:
            raise ValueError('incomplete Redox receipt framing')
        encoded=transcript.split('R18_BASE64_BEGIN',1)[1].split('R18_BASE64_END',1)[0]
        data=base64.b64decode(''.join(encoded.split()),validate=True)
        (folder/'receipt.tar').write_bytes(data)
        return extract_results(data,folder)
    finally:server.shutdown();server.server_close()

def monitor(path,command):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(.25);sock.connect(path)
        def response(quit=False):
            out=b'';deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                try:data=sock.recv(8192)
                except socket.timeout:continue
                if not data:return
                out+=data
                if not quit and b'(qemu)' in out:return
            raise TimeoutError('QEMU monitor did not acknowledge command')
        response()
        sock.sendall((command+'\n').encode())
        response(command=='quit')

def serenity(config,bundle,folder,remote):
    # The input is a dedicated mutable copy of the pinned raw boot image.
    # Never edit the immutable, digest-checked original image.
    image=Path(config['image']);base=Path(config['base_image'])
    if digest(base)!=config['base_sha256']:raise ValueError('Serenity base image digest mismatch')
    sock=config['monitor']
    if Path(sock).exists():
        try:monitor(sock,'quit')
        except (ConnectionRefusedError,FileNotFoundError):pass
    time.sleep(.3)
    part=folder/'root.ext2';offset=config.get('partition_offset',1048576)
    with image.open('rb') as f,part.open('wb') as out:f.seek(offset);__import__('shutil').copyfileobj(f,out)
    commands=[];directories=set()
    def put(local,dest):
        parent=Path(dest).parent
        for d in reversed([parent,*parent.parents]):
            text=str(d)
            if text!='/' and text not in directories:commands.append('mkdir '+text);directories.add(text)
        commands.extend(['rm '+dest,'write '+str(local)+' '+dest])
    with tarfile.open(bundle) as tar:
        unpack=folder/'unpack';unpack.mkdir()
        for member in tar:
            if member.isfile():
                p=unpack/member.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(tar.extractfile(member).read());
                if member.name=='run.sh':p.write_text(p.read_text().replace('@ROOT@',remote))
                put(p,remote+'/'+member.name)
    wrapper=folder/'service.sh';wrapper.write_text('#!/bin/Shell\ncd '+remote+'\n/bin/Shell run.sh\n')
    put(wrapper,'/root/r18-run.sh')
    batch=folder/'debugfs.commands';batch.write_text('\n'.join(commands)+'\n')
    checked(['debugfs','-w','-f',batch,part])
    with image.open('r+b') as out,part.open('rb') as f:out.seek(offset);__import__('shutil').copyfileobj(f,out)
    Path(config['console']).write_text('')
    checked(config['qemu'])
    deadline=time.monotonic()+600
    while time.monotonic()<deadline:
        text=Path(config['console']).read_text(errors='replace')
        if 'Service R18 has exited' in text:break
        time.sleep(1)
    else:raise TimeoutError('Serenity guest service did not finish')
    monitor(sock,'quit');time.sleep(.3)
    with image.open('rb') as f,part.open('wb') as out:f.seek(offset);__import__('shutil').copyfileobj(f,out)
    received=folder/'received';received.mkdir()
    checked(['debugfs','-R','rdump '+remote+'/results '+str(received),part])
    return received/'results'

def qualify(root,target,driver,source,folder,fixtures):
    started=time.time();config_path=os.environ.get('SOVREN_GUEST_CONFIG')
    if not config_path:raise ValueError('SOVREN_GUEST_CONFIG is required: a real target kernel must execute this gate')
    config=json.loads(Path(config_path).read_text())[target]
    remote=('/root' if target=='serenityos' else '/tmp' if target!='redox' else '')+'/r18-'+uuid.uuid4().hex[:12]
    bundle=payload(root,target,driver,source,folder,fixtures,remote)
    if config['transport']=='ssh':
        shell(config,'mkdir -p '+remote+' && tar -xf - -C '+remote,bundle.read_bytes())
        shell(config,'cd '+remote+'; /bin/sh run.sh')
        results=extract_results(shell(config,'cd '+remote+'; tar -cf - results').stdout,folder)
    elif config['transport']=='redox':results=redox(config,bundle,folder,remote)
    elif config['transport']=='serenity':results=serenity(config,bundle,folder,remote)
    else:raise ValueError('unknown guest transport')
    return assess(root,target,driver,source,folder,fixtures,results,config,started)

def assess(root,target,driver,source,folder,fixtures,results,config,started):
    def read(name):return (results/name).read_text()
    def outcome(prefix,out,rc):
        actual={'stdout':read(prefix+'.out'),'stderr':read(prefix+'.err'),'exit_code':int(read(prefix+'.rc').strip())}
        actual['matched']=actual['stdout']==out and actual['stderr']=='' and actual['exit_code']==rc
        return actual
    kernel=read('kernel.txt').strip()
    if config['kernel_contains'] not in kernel:raise ValueError('wrong guest kernel: '+kernel)
    if read('done.txt').strip()!='R18_COMPLETE':raise ValueError('incomplete guest receipt')
    rows=[]
    for name,(text,out,rc) in fixtures.items():
        a=outcome('a-'+name,out,rc);a['sha256']=digest(folder/('a-'+name))
        a['guest_input_sha256']=digest(results/('a-'+name+'.image'))
        a['matched'] &= a['sha256']==a['guest_input_sha256']
        c=outcome('c-'+name,out,rc);build=outcome('build-'+name,'',0)
        rows.append({'case':name,'a':a,'c_build':build,'c':c})
    gens={n:digest(results/file) for n,file in [('a','self'),('b','generation-b'),('c','generation-c')]}
    fixed_point=len(set(gens.values()))==1 and gens['a']==digest(folder/'self')
    b=outcome('b','',0);c=outcome('c','',0)
    return {'schema':1,'target':target,'execution':'fresh QEMU full-system guest kernel',
            'kernel':kernel,'provenance':config['provenance'],'started_unix':started,'finished_unix':time.time(),
            'source_sha256':digest(source),'runtime_sha256':digest(source.with_name('rt.sov')),
            'driver_sha256':digest(driver),'payload_sha256':digest(folder/'payload.tar'),'fixtures':rows,
            'generations':gens,'b_build':b,'c_build':c,'fixed_point':fixed_point,
            'output_correct':all(r['a']['matched'] for r in rows),
            'self_correct':fixed_point and b['matched'] and c['matched'] and all(r['c_build']['matched'] and r['c']['matched'] for r in rows)}
