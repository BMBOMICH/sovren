"""Keep the standalone installer payload identical to the reviewed Python helper."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
source=(ROOT/'tools/release/install.py').read_text()
(ROOT/'install.sh').write_text('''#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ -f "$ROOT/tools/release/install.py" ]; then
    exec python3 -B "$ROOT/tools/release/install.py" "$@"
fi
python3 -B - "$@" <<'SOVREN_INSTALL_PY'
'''+source+'\nSOVREN_INSTALL_PY\n')
(ROOT/'install.ps1').write_text('''[CmdletBinding()]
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
    & $Python -B $LocalInstaller @InstallArguments\n    $InstallExitCode = $LASTEXITCODE
} else {
    $Bootstrap = @'
'''+source+"""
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
""")
