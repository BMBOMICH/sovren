#!/usr/bin/env python3
"""Boot an independently supplied MenuetOS floppy in system QEMU, without networking."""
import argparse,hashlib,json,platform,re,socket,struct,subprocess,tempfile,time,zlib
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def png(ppm):
    head=ppm.split(b"\n",3)
    assert head[0]==b"P6" and head[2]==b"255"
    w,h=map(int,head[1].split());pixels=head[3]
    assert len(pixels)==w*h*3
    def chunk(k,b):return struct.pack(">I",len(b))+k+b+struct.pack(">I",zlib.crc32(k+b)&0xffffffff)
    image=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",w,h,8,2,0,0,0))
    image+=chunk(b"IDAT",zlib.compress(b"".join(b"\0"+pixels[y*w*3:(y+1)*w*3] for y in range(h))))+chunk(b"IEND",b"")
    colors=len(set(pixels[i:i+3] for i in range(0,len(pixels),3)))
    return image,w,h,colors
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image",type=Path,required=True);p.add_argument("--sha256",required=True)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--screenshot",type=Path,required=True)
    a=p.parse_args()
    assert sha(a.image)==a.sha256,"external disk image hash differs"
    image=a.image.read_bytes();assert len(image)==1474560 and image[510:512]==b"\x55\xaa"
    with tempfile.TemporaryDirectory(prefix="sov-z5-qemu-") as td:
        d=Path(td)
        cmd=["qemu-system-x86_64","-machine","pc,accel=tcg","-cpu","qemu64,+nx","-m","768M",
             "-drive",f"file={a.image.resolve()},format=raw,if=floppy,readonly=on","-boot","a",
             "-nic","none","-display","none","-vga","std","-qmp",f"unix:{d}/qmp,server=on,wait=off",
             "-serial",f"file:{d}/serial.log","-no-reboot","-no-shutdown"]
        start=time.monotonic();log=(d/"qemu.log").open("wb")
        q=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
        sock=socket.socket(socket.AF_UNIX);sock.settimeout(5)
        try:
            while not (d/"qmp").exists():
                assert q.poll() is None,(d/"qemu.log").read_text()
                assert time.monotonic()-start<10,"QMP startup timeout"
                time.sleep(.05)
            sock.connect(str(d/"qmp"));io=sock.makefile("rwb",buffering=0);greeting=json.loads(io.readline())
            def call(name,args=None):
                io.write((json.dumps(dict(execute=name,**({"arguments":args} if args else {})))+"\n").encode())
                while True:
                    result=json.loads(io.readline())
                    if "return" in result:return result["return"]
                    if "error" in result:raise RuntimeError(result)
            call("qmp_capabilities")
            # Floppy boot takes several seconds before the published 1-3 menu.
            time.sleep(6)
            call("human-monitor-command",{"command-line":"sendkey 3-ret"})
            ok=False
            while time.monotonic()-start<55:
                time.sleep(2)
                regs=call("human-monitor-command",{"command-line":"info registers"})
                call("screendump",{"filename":str(d/"screen.ppm")})
                screen,w,h,colors=png((d/"screen.ppm").read_bytes())
                efer=re.search(r"EFER=([0-9a-fA-F]+)",regs)
                long_mode=bool(efer and int(efer[1],16)&0x500==0x500)
                # A BIOS menu or a nearly monochrome splash cannot qualify.
                if long_mode and w>=1024 and h>=768 and colors>=1024:
                    ok=True;break
            a.screenshot.parent.mkdir(parents=True,exist_ok=True);a.screenshot.write_bytes(screen)
            report=dict(schema=1,item="Z5-menuetos",date="2026-11-28",passed=ok,
                host=platform.platform(),qemu=greeting["QMP"]["version"],command=cmd,
                external_image_name="M6416400.IMG",external_image_sha256=a.sha256,
                external_image_source="https://www.menuetos.net/download.htm",
                image_redistributed=False,network_devices=0,disk_read_only=True,
                elapsed_seconds=time.monotonic()-start,status=call("query-status"),
                framebuffer=dict(width=w,height=h,distinct_rgb_colors=colors,sha256=sha(a.screenshot)),
                screenshot_path=str(a.screenshot),long_mode_active=long_mode,registers=regs,
                scope="Actual MenuetOS boot in qemu-system-x86_64; not an INT 0x60 model and not compiler execution or target hardening certification.")
            a.output.write_text(json.dumps(report,indent=2)+"\n")
            print(json.dumps({k:report[k] for k in ("passed","elapsed_seconds","framebuffer","long_mode_active")}),flush=True)
        finally:
            try:q.terminate();q.wait(timeout=3)
            except subprocess.TimeoutExpired:q.kill();q.wait()
            sock.close();log.close()
    return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
