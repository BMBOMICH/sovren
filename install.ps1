[CmdletBinding()]
param(
    [string] $Prefix,
    [string] $Python = "python",
    [string] $Url,
    [string] $Sha256,
    [string] $Archive
)
$ErrorActionPreference = "Stop"
$InstallArguments = @()
if ($Prefix) { $InstallArguments += @("--prefix", $Prefix) }
if ($Url) { $InstallArguments += @("--url", $Url) }
if ($Sha256) { $InstallArguments += @("--sha256", $Sha256) }
if ($Archive) { $InstallArguments += @("--archive", $Archive) }
$LocalInstaller = Join-Path $PSScriptRoot "tools/release/install.py"
if (Test-Path -LiteralPath $LocalInstaller) {
    & $Python -B $LocalInstaller @InstallArguments
    $InstallExitCode = $LASTEXITCODE
} else {
    $Bootstrap = @'
"""Pinned local or HTTPS release installation; no mutable release tag trust."""
import argparse,hashlib,os,re,shutil,stat,subprocess,sys,tempfile,urllib.parse,urllib.request,zipfile
from pathlib import Path,PurePosixPath
MAX_ARCHIVE=256*1024*1024
MAX_EXPANDED=512*1024*1024
class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urllib.parse.urlsplit(newurl).scheme!="https":
            raise ValueError("release redirect must remain HTTPS")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def extract(archive,dest):
    total=0
    with zipfile.ZipFile(archive) as package:
        entries=package.infolist()
        if len(entries)>10000:raise ValueError("too many archive members")
        seen=set()
        for member in entries:
            path=PurePosixPath(member.filename)
            if (not path.parts or path.parts[0]!="sovren" or path.is_absolute()
                or ".." in path.parts or "\\" in member.filename or ":" in member.filename):
                raise ValueError("unsafe archive path")
            mode=member.external_attr>>16
            if stat.S_ISLNK(mode) or stat.S_IFMT(mode) not in (0,stat.S_IFREG,stat.S_IFDIR):
                raise ValueError("archive links and device files are forbidden")
            total+=member.file_size
            if total>MAX_EXPANDED:raise ValueError("archive expansion limit exceeded")
            key="/".join(path.parts).casefold()
            if key in seen:raise ValueError("duplicate archive member")
            seen.add(key);target=dest.joinpath(*path.parts)
            if member.is_dir():target.mkdir(parents=True,exist_ok=True);continue
            target.parent.mkdir(parents=True,exist_ok=True)
            with package.open(member) as src,target.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
            if mode & 0o111:target.chmod(0o755)
    return dest/"sovren"
def main():
    ap=argparse.ArgumentParser(description=__doc__);src=ap.add_mutually_exclusive_group()
    src.add_argument("--url");src.add_argument("--archive",type=Path)
    ap.add_argument("--sha256",default=os.environ.get("SOVREN_RELEASE_SHA256"));ap.add_argument("--prefix",type=Path);a=ap.parse_args()
    if not a.url and not a.archive:
        a.url=os.environ.get("SOVREN_RELEASE_URL")
    if not a.url and not a.archive:
        script=globals().get("__file__")
        path=Path(script).resolve() if script not in (None,"-","<stdin>") else None
        local=path.parents[2] if path is not None and len(path.parents)>2 else None
        if not local or not (local/"tools/install_local.py").is_file():
            ap.error("supply --url HTTPS_URL --sha256 TRUSTED_ARCHIVE_SHA256")
        command=[sys.executable,"-B",str(local/"tools/install_local.py")]
        if a.prefix:command.extend(["--prefix",str(a.prefix)])
        return subprocess.call(command)
    if not a.sha256 or not re.fullmatch("[0-9a-fA-F]{64}",a.sha256):ap.error("a trusted full SHA-256 is required")
    with tempfile.TemporaryDirectory(prefix="sovren-release-") as td:
        root=Path(td);archive=a.archive
        if a.url:
            u=urllib.parse.urlsplit(a.url)
            if u.scheme!="https" or not u.hostname or u.username or u.password:
                raise ValueError("release URL must use HTTPS without user information")
            archive=root/"release.zip";count=0;opener=urllib.request.build_opener(HTTPSOnly())
            with opener.open(a.url,timeout=15) as response,archive.open("xb") as out:
                while True:
                    chunk=response.read(1024*1024)
                    if not chunk:break
                    count+=len(chunk)
                    if count>MAX_ARCHIVE:raise ValueError("release archive too large")
                    out.write(chunk)
        if not archive or archive.stat().st_size>MAX_ARCHIVE:raise ValueError("invalid release archive size")
        digest=hashlib.sha256()
        with archive.open("rb") as src:
            for chunk in iter(lambda:src.read(1024*1024),b""):digest.update(chunk)
        if digest.hexdigest()!=a.sha256.lower():raise ValueError("release archive SHA-256 mismatch")
        extracted=extract(archive,root/"unpacked");installer=extracted/"tools/install_local.py"
        if not installer.is_file():raise ValueError("release has no installer")
        command=[sys.executable,"-B",str(installer)]
        if a.prefix:command.extend(["--prefix",str(a.prefix)])
        return subprocess.call(command)
if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,zipfile.BadZipFile) as exc:
        print(f"install: {exc}",file=sys.stderr);raise SystemExit(2)

'@
    $BootstrapPath = [System.IO.Path]::GetTempFileName()
    try {
        $Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($BootstrapPath, $Bootstrap, $Utf8NoBom)
        & $Python -B $BootstrapPath @InstallArguments
        $InstallExitCode = $LASTEXITCODE
    } finally {
        Remove-Item -LiteralPath $BootstrapPath -ErrorAction SilentlyContinue
    }
}
exit $InstallExitCode
