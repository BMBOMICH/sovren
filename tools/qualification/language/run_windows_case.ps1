param([string]$Executable,[string]$ArgumentsJson)
$caseArgs = @($ArgumentsJson | ConvertFrom-Json)
& $Executable @caseArgs
exit $LASTEXITCODE
