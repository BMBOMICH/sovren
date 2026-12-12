[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string] $IdentityName,

    [Parameter(Mandatory = $true)]
    [string] $Publisher,

    [Parameter(Mandatory = $true)]
    [string] $PublisherDisplayName,

    [Parameter(Mandatory = $true)]
    [string] $Version,

    [string] $SourceExe,
    [string] $OutputDirectory,
    [string] $EvidencePath
)

$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -ge 7) {
    $PSNativeCommandUseErrorActionPreference = $true
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).ProviderPath
if ([string]::IsNullOrWhiteSpace($SourceExe)) {
    $SourceExe = Join-Path $root 'sovren.exe'
}
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $OutputDirectory = Join-Path $root 'artifacts\store'
}

if (-not (Test-Path -LiteralPath $SourceExe -PathType Leaf)) {
    throw "Sovren executable not found: $SourceExe"
}
if ([IO.Path]::GetExtension($SourceExe) -ne '.exe') {
    throw 'SourceExe must name a Windows .exe file.'
}
if ($Version -notmatch '^(\d+)\.(\d+)\.(\d+)\.(\d+)$') {
    throw "MSIX version must contain four numbers, for example 1.2.3.0; got '$Version'."
}
$versionParts = $Version.Split('.') | ForEach-Object { [int] $_ }
if ($versionParts[0] -lt 1) {
    throw 'The major package version must be at least 1.'
}
foreach ($part in $versionParts) {
    if ($part -lt 0 -or $part -gt 65535) {
        throw "Every MSIX version component must be between 0 and 65535; got '$Version'."
    }
}
if ([string]::IsNullOrWhiteSpace($IdentityName) -or
    [string]::IsNullOrWhiteSpace($Publisher) -or
    [string]::IsNullOrWhiteSpace($PublisherDisplayName)) {
    throw 'Partner Center identity values must not be empty.'
}
if ($IdentityName.Contains('@@') -or $Publisher.Contains('@@')) {
    throw 'Replace all placeholder Partner Center identity values before packaging.'
}

# Require the native x64 PE security contract before packaging any payload.
$sourceBytes = [IO.File]::ReadAllBytes((Get-Item -LiteralPath $SourceExe).FullName)
if ($sourceBytes.Length -lt 256 -or $sourceBytes[0] -ne 0x4d -or $sourceBytes[1] -ne 0x5a) {
    throw 'SourceExe must be a native PE executable.'
}
$peOffset = [BitConverter]::ToInt32($sourceBytes, 60)
if ($peOffset -lt 64 -or $peOffset + 96 -gt $sourceBytes.Length -or
    [BitConverter]::ToUInt32($sourceBytes, $peOffset) -ne 0x4550 -or
    [BitConverter]::ToUInt16($sourceBytes, $peOffset + 4) -ne 0x8664 -or
    [BitConverter]::ToUInt16($sourceBytes, $peOffset + 24) -ne 0x20b -or
    ([BitConverter]::ToUInt16($sourceBytes, $peOffset + 94) -band 0x160) -ne 0x160) {
    throw 'SourceExe must be x64 PE32+ with the DllCharacteristics 0x160 baseline (DEP, ASLR, HighEntropyVA).'
}

$dllCharacteristics = [BitConverter]::ToUInt16($sourceBytes, $peOffset + 94)

$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
$layout = [IO.Path]::GetFullPath((Join-Path $OutputDirectory 'layout'))
if (-not $layout.StartsWith($OutputDirectory.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Package layout must remain inside OutputDirectory.'
}
$packagePath = Join-Path $OutputDirectory ("Sovren-{0}-x64.msix" -f $Version)
if (Test-Path -LiteralPath $layout) {
    Remove-Item -LiteralPath $layout -Recurse -Force
}
New-Item -ItemType Directory -Path (Join-Path $layout 'Assets') -Force | Out-Null
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null

Copy-Item -LiteralPath $SourceExe -Destination (Join-Path $layout 'sovren.exe')
# The standalone compiler resolves maintained runtime/library sources relative
# to its installation. Keep their repository paths in the package layout.
$fastLayout = Join-Path $layout 'tools\fast'
New-Item -ItemType Directory -Path $fastLayout -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'tools\fast\rt.sov') -Destination $fastLayout
$driverLayout = Join-Path $layout 'compilers\drivers'
New-Item -ItemType Directory -Path $driverLayout -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'compilers\drivers\index.json') -Destination $driverLayout
$windowsLayout = Join-Path $layout 'compilers\windows'
New-Item -ItemType Directory -Path $windowsLayout -Force | Out-Null
foreach ($runtimeName in @('rt.sov', 'runtime.sov', 'windows_runtime_native.sov')) {
    Copy-Item -LiteralPath (Join-Path $root "compilers\windows\$runtimeName") -Destination $windowsLayout
}
Copy-Item -LiteralPath (Join-Path $root 'LICENSE') -Destination $layout
Copy-Item -LiteralPath (Join-Path $root 'library') -Destination (Join-Path $layout 'library') -Recurse
Copy-Item -LiteralPath (Join-Path $root 'store\Assets\StoreLogo.png') -Destination (Join-Path $layout 'Assets\StoreLogo.png')
Copy-Item -LiteralPath (Join-Path $root 'store\Assets\Square150x150Logo.png') -Destination (Join-Path $layout 'Assets\Square150x150Logo.png')
Copy-Item -LiteralPath (Join-Path $root 'store\Assets\Square44x44Logo.png') -Destination (Join-Path $layout 'Assets\Square44x44Logo.png')

$template = Get-Content -LiteralPath (Join-Path $root 'store\Package.appxmanifest.in') -Raw
$xmlEscape = {
    param([string] $value)
    return [Security.SecurityElement]::Escape($value)
}
$manifest = $template.Replace('@@IDENTITY_NAME@@', (& $xmlEscape $IdentityName))
$manifest = $manifest.Replace('@@PUBLISHER@@', (& $xmlEscape $Publisher))
$manifest = $manifest.Replace('@@PUBLISHER_DISPLAY_NAME@@', (& $xmlEscape $PublisherDisplayName))
$manifest = $manifest.Replace('@@VERSION@@', $Version)
if ($manifest.Contains('@@')) {
    throw 'The generated manifest still contains an unresolved placeholder.'
}
$manifestPath = Join-Path $layout 'AppxManifest.xml'
[IO.File]::WriteAllText($manifestPath, $manifest, [Text.UTF8Encoding]::new($false))
$null = [xml] (Get-Content -LiteralPath $manifestPath -Raw)

$makeAppx = Get-Command MakeAppx.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -ne $makeAppx) {
    $makeAppx = $makeAppx.Source
} else {
    $kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
    $makeAppx = Get-ChildItem -LiteralPath $kits -Filter MakeAppx.exe -File -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.DirectoryName -match '\\x64$' } |
        Sort-Object FullName -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if ([string]::IsNullOrWhiteSpace($makeAppx) -or -not (Test-Path -LiteralPath $makeAppx)) {
    throw 'MakeAppx.exe was not found. Install the Windows 10/11 SDK.'
}

if (Test-Path -LiteralPath $packagePath) {
    Remove-Item -LiteralPath $packagePath -Force
}
& $makeAppx pack /d $layout /p $packagePath /o
if ($LASTEXITCODE -ne 0) {
    throw "MakeAppx failed with exit code $LASTEXITCODE."
}
if (-not (Test-Path -LiteralPath $packagePath -PathType Leaf)) {
    throw 'MakeAppx reported success but produced no MSIX package.'
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($packagePath)
try {
    if (@($archive.Entries | Where-Object { $_.FullName.EndsWith('.pack', [StringComparison]::OrdinalIgnoreCase) }).Count -ne 0) {
        throw 'Standalone package contains an obsolete backend sidecar.'
    }
    $entryNames = @($archive.Entries | ForEach-Object { $_.FullName.Replace('\', '/') })
    foreach ($required in @('AppxManifest.xml', 'sovren.exe', 'tools/fast/rt.sov', 'compilers/drivers/index.json', 'library/file.sov', 'compilers/windows/rt.sov', 'compilers/windows/runtime.sov', 'compilers/windows/windows_runtime_native.sov', 'Assets/StoreLogo.png', 'Assets/Square150x150Logo.png', 'Assets/Square44x44Logo.png')) {
        if ($entryNames -notcontains $required) {
            throw "Generated package is missing required entry '$required'."
        }
    }
} finally {
    $archive.Dispose()
}

$hash = (Get-FileHash -LiteralPath $packagePath -Algorithm SHA256).Hash.ToLowerInvariant()
$hashPath = "$packagePath.sha256"
[IO.File]::WriteAllText($hashPath, "$hash  $([IO.Path]::GetFileName($packagePath))`n", [Text.UTF8Encoding]::new($false))

if (-not [string]::IsNullOrWhiteSpace($EvidencePath)) {
    $evidence = [ordered]@{
        schema = 1
        kind = 'native-windows-store-package'
        packaging_verified = $true
        store_certification_verified = $false
        identity_name = $IdentityName
        publisher = $Publisher
        version = $Version
        package_bytes = (Get-Item -LiteralPath $packagePath).Length
        package_sha256 = $hash
        source_exe_sha256 = (Get-FileHash -LiteralPath $SourceExe -Algorithm SHA256).Hash.ToLowerInvariant()
        dll_characteristics = ('0x{0:x}' -f $dllCharacteristics)
        makeappx_path = $makeAppx
        makeappx_version = (Get-Item -LiteralPath $makeAppx).VersionInfo.FileVersion
        required_entries_verified = $true
        archive_entry_count = $entryNames.Count
        signing = 'unsigned package for Partner Center signing; CI test identity is not a Store reservation'
    }
    [IO.File]::WriteAllText($EvidencePath, ($evidence | ConvertTo-Json -Depth 5) + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
}

Write-Host "MSIX package: $packagePath"
Write-Host "SHA-256:      $hash"
Write-Host 'This package is intentionally unsigned. Microsoft signs it during Store certification.'
if ($env:GITHUB_OUTPUT) {
    "package=$packagePath" | Out-File -FilePath $env:GITHUB_OUTPUT -Encoding utf8 -Append
    "hash=$hash" | Out-File -FilePath $env:GITHUB_OUTPUT -Encoding utf8 -Append
}
