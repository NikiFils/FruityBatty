<#
    build_exe.ps1 - PowerShell wrapper for build_exe.py (Starter Kit _exe).

    ASCII only on purpose: Windows PowerShell 5.1 reads a .ps1 without a BOM
    as ANSI, so Cyrillic text in this file would become mojibake. All Russian
    messages come from Python.

    Usage:
        .\build_exe.ps1                      build everything (auto-detection)
        .\build_exe.ps1 -DryRun              show the plan only
        .\build_exe.ps1 -Only app            app only, without the launcher
        .\build_exe.ps1 -CleanAll            drop build\temp and build\spec
        .\build_exe.ps1 -Script main.pyw -Name MyApp
        .\build_exe.ps1 --dry-run            classic flags work too

    If the execution policy blocks this file:
        powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
#>
[CmdletBinding()]
param(
    [ValidateSet('app', 'launcher', 'both')]
    [string]$Only = 'both',
    [switch]$DryRun,
    [switch]$CleanAll,
    [string]$Root,
    [string]$Name,
    [string]$Script,
    [switch]$NoPause,
    [switch]$Onedir,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ExtraArgs
)

$ErrorActionPreference = 'Stop'

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$buildScript = Join-Path $here 'build_exe.py'

if (-not (Test-Path -LiteralPath $buildScript)) {
    Write-Host "[ERROR] build_exe.py not found next to this .ps1: $buildScript"
    exit 1
}

# Python 3.15 via the py launcher is what the builder itself requires.
$python = $null
foreach ($candidate in @('py -3.15', 'py -3', 'python')) {
    $parts = $candidate.Split(' ')
    $command = Get-Command $parts[0] -ErrorAction SilentlyContinue
    if (-not $command) { continue }

    $probeArgs = @()
    if ($parts.Length -gt 1) { $probeArgs += $parts[1] }
    & $command.Source @probeArgs -c "import sys" 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $python = $candidate; break }
}

if (-not $python) {
    Write-Host '[ERROR] Python not found. Install Python 3.15 (with the py launcher) and run this file again.'
    exit 1
}

$buildArgs = @()
if ($Only -ne 'both') { $buildArgs += @('--only', $Only) }
if ($Root) { $buildArgs += @('--root', $Root) }
if ($DryRun) { $buildArgs += '--dry-run' }
if ($CleanAll) { $buildArgs += '--clean-all' }
if ($Onedir) { $buildArgs += '--onedir' }
if ($NoPause) { $buildArgs += '--no-pause' }
if ($Name) { $buildArgs += @('--name', $Name) }
if ($Script) { $buildArgs += @('--script', $Script) }
if ($ExtraArgs) { $buildArgs += $ExtraArgs }

Write-Host "Python : $python"
Write-Host "Script : $buildScript"
Write-Host ''

$parts = $python.Split(' ')
$exeName = $parts[0]
$launcherArgs = @()
if ($parts.Length -gt 1) { $launcherArgs += $parts[1] }

& $exeName @launcherArgs $buildScript @buildArgs
exit $LASTEXITCODE
