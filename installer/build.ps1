# Build dist\Fita-Setup-<version>.exe from the portable zip: installer\build.ps1 -Version 1.2.0
# Uses the C# compiler built into Windows (no SDK, no third-party installer tool). The setup carries the zip as a resource.
param([string]$Version = '1.2.0')
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..')
$dist = Join-Path $root 'dist'
$zip = Join-Path $dist "Fita-v$Version-win64.zip"
if (-not (Test-Path $zip)) { throw "Build the zip first: $zip" }
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$icon = Join-Path $root 'Fita.ico'
$source = Join-Path $PSScriptRoot 'Setup.cs'
$common = @('/nologo', '/codepage:65001', '/target:winexe', '/optimize+', '/platform:x64', "/win32icon:$icon",
    '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll', '/reference:Microsoft.CSharp.dll',
    '/reference:System.IO.Compression.dll', '/reference:System.IO.Compression.FileSystem.dll', '/reference:Microsoft.VisualBasic.dll')
$work = Join-Path $dist 'installer-work'
New-Item -ItemType Directory -Force $work | Out-Null
$uninstall = Join-Path $work 'uninstall.exe'
& $csc @common '/define:UNINSTALL' "/out:$uninstall" $source
if ($LASTEXITCODE) { throw 'csc (uninstaller) failed' }
$setup = Join-Path $dist "Fita-Setup-$Version.exe"
& $csc @common "/out:$setup" "/resource:$zip,payload.zip" "/resource:$uninstall,uninstall.exe" $source
if ($LASTEXITCODE) { throw 'csc (setup) failed' }
Write-Host ("Built {0} ({1:N1} MB)" -f $setup, ((Get-Item $setup).Length / 1MB))
