# Compile launcher\Fita.cs into Fita.exe (with Fita.ico) using the .NET Framework compiler built into Windows.
param([string]$Output = (Join-Path $PSScriptRoot '..\Fita.exe'))
$ErrorActionPreference = 'Stop'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw "C# compiler not found: $csc" }
$icon = Join-Path $PSScriptRoot '..\Fita.ico'
& $csc /nologo /codepage:65001 /target:winexe /optimize+ /platform:x64 "/win32icon:$icon" "/out:$Output" `
    /reference:System.Windows.Forms.dll (Join-Path $PSScriptRoot 'Fita.cs')
if ($LASTEXITCODE) { throw "csc failed ($LASTEXITCODE)" }
Write-Host "Built $Output"
