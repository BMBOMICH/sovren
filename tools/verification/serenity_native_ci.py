#!/usr/bin/env python3
"""Qualify the fresh Serenity payload against a digest-pinned real kernel."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,tarfile,tempfile,time,urllib.request,zipfile
from foreign_guest import serenity,assess,digest,checked
ROOT=Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0,str(ROOT/'tests/gates'))
from driver_repair_gate import FIXTURES
COMMIT='e5bc1dff234304b7e67f68ba6fdd373ad17ba1c3'
ZIP_SHA='eb505cfea864ba283de8dc5a3b8f9b1f1f4446fa1340d5fa890713294b5db036'
RAW_SHA='6ee15c34edf86e94d09cd2fa806a468bb2c3432064c67dcc69252cb6f218cae4'
URL='https://github.com/vaibhavpandeyvpz/serenity-prebuilt/releases/download/e5bc1dff/serenity-grub-e5bc1dff.zip'

def partition(image,part,write=False):
    with Path(image).open('r+b' if write else 'rb') as disk,Path(part).open('rb' if write else 'wb') as fs:
        disk.seek(1048576)
        shutil.copyfileobj(fs,disk) if write else shutil.copyfileobj(disk,fs)

def main():
    folder=ROOT/'guest-ci';started=time.time()
    with tempfile.TemporaryDirectory(prefix='r18-serenity-ci-') as td:
        work=Path(td);archive=work/'image.zip'
        with urllib.request.urlopen(URL,timeout=60) as response,archive.open('wb') as out:shutil.copyfileobj(response,out)
        if digest(archive)!=ZIP_SHA:raise ValueError('pinned Serenity archive digest mismatch')
        with zipfile.ZipFile(archive) as z:
            matches=[n for n in z.namelist() if n.endswith('.img')]
            if len(matches)!=1:raise ValueError('ambiguous disk archive')
            base=work/'base.img'
            with z.open(matches[0]) as source,base.open('wb') as out:shutil.copyfileobj(source,out)
        if digest(base)!=RAW_SHA:raise ValueError('pinned Serenity raw disk digest mismatch')
        image=work/'run.img';shutil.copyfile(base,image);part=work/'root.ext2';partition(image,part)
        ini=checked(['debugfs','-R','cat /etc/SystemServer.ini',part]).stdout.decode()
        ini+='\n[R18]\nExecutable=/bin/Shell\nArguments=/root/r18-run.sh\nStdIO=/dev/ttyS0\nUser=root\nWorkingDirectory=/root\nSystemModes=text\n'
        server=work/'SystemServer.ini';server.write_text(ini)
        grub=work/'grub.cfg';grub.write_text('timeout=1\ndefault=0\nmenuentry SerenityOS {\n root=hd0,1\n multiboot /boot/Kernel graphics_subsystem_mode=off serial_debug system_mode=text root="lun0:0:0;part0"\n}\n')
        for local,dest in ((server,'/etc/SystemServer.ini'),(grub,'/boot/grub/grub.cfg')):
            checked(['debugfs','-w','-R','rm '+dest,part]);checked(['debugfs','-w','-R','write '+str(local)+' '+dest,part])
        partition(image,part,True)
        console=work/'console.log';monitor=work/'qemu.monitor';accel='kvm' if os.access('/dev/kvm',os.R_OK|os.W_OK) else 'tcg'
        qemu=['qemu-system-x86_64','-accel',accel,'-cpu','max','-m','1024','-smp','1','-device','ahci,id=ahci','-device','ide-hd,drive=disk,bus=ahci.0','-drive','format=raw,id=disk,file='+str(image)+',if=none','-display','none','-serial','file:'+str(console),'-monitor','unix:'+str(monitor)+',server,nowait','-daemonize']
        config={'image':str(image),'base_image':str(base),'base_sha256':RAW_SHA,'monitor':str(monitor),'console':str(console),'qemu':qemu,'kernel_contains':'SerenityOS','provenance':{'source_commit':COMMIT,'url':URL,'archive_sha256':ZIP_SHA,'raw_sha256':RAW_SHA,'cpu':'max','acceleration':accel,'ci_run_id':os.environ.get('GITHUB_RUN_ID','local')}}
        # Replace only the explicit guest-root placeholder in the fresh payload.
        results=serenity(config,folder/'payload.tar',folder,'/root/r18-ci')
        report=assess(ROOT,'serenityos',folder/'driver-a',ROOT/'compilers/operating-systems/serenityos/compiler.sov',folder,FIXTURES,results,config,started)
        (folder/'qualification.json').write_text(json.dumps(report,indent=2)+'\n')
        shutil.copyfile(console,folder/'serenity-console.txt')
        if not(report['output_correct'] and report['self_correct']):raise ValueError('Serenity native qualification failed')
if __name__=='__main__':main()
