[CmdletBinding()]
param(
    [string] $Prefix,
    [string] $Python = "python"
)
$ErrorActionPreference = "Stop"
$Installer = Join-Path $PSScriptRoot "tools/install_local.py"
if ($Prefix) {
    & $Python $Installer --prefix $Prefix
} else {
    & $Python $Installer
}
exit $LASTEXITCODE
