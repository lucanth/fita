# Build the portable release zip: dist\Fita-v<version>-win64.zip
# Contents: launcher (compiled from launcher\Fita.cs), the embedded Python runtime, the app code and the few
# small packages the window needs (Pillow, tkinterdnd2, truststore). FFmpeg, yt-dlp, ExifTool, the
# transcription packages, the Whisper model and the NVIDIA libraries are NOT included: the app downloads
# them from their official sources the first time they are needed (app\components.py).
param([string]$Version = '1.0.0')
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..')
$dist = Join-Path $root 'dist'
$stage = Join-Path $dist 'Fita'
if (Test-Path $stage) { throw "Move or remove $stage first (nothing is deleted automatically)." }
New-Item -ItemType Directory -Force (Join-Path $stage 'app\lib') | Out-Null

& (Join-Path $root 'launcher\build.ps1') -Output (Join-Path $stage 'Fita.exe')
Copy-Item (Join-Path $root 'Fita.ico'), (Join-Path $root 'LICENSE'), (Join-Path $root 'THIRD_PARTY.md') $stage
Copy-Item (Join-Path $root 'runtime') (Join-Path $stage 'runtime') -Recurse
Get-ChildItem (Join-Path $stage 'runtime') -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

$app = Join-Path $root 'app'
Copy-Item (Join-Path $app '*.py'), (Join-Path $app 'components_lock.json'), (Join-Path $app 'logo.png') (Join-Path $stage 'app')
foreach ($name in 'PIL', 'pillow-*.dist-info', 'tkinterdnd2', 'tkinterdnd2-*.dist-info', 'truststore', 'truststore-*.dist-info') {
    $found = Get-ChildItem (Join-Path $app 'lib') -Filter $name
    if (-not $found) { throw "Missing app\lib\$name (install it with pip --target app\lib)" }
    $found | Copy-Item -Destination (Join-Path $stage 'app\lib') -Recurse
}
Get-ChildItem $stage -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

$zip = Join-Path $dist "Fita-v$Version-win64.zip"
if (Test-Path $zip) { throw "$zip already exists" }
Compress-Archive -Path $stage -DestinationPath $zip -CompressionLevel Optimal
$size = (Get-Item $zip).Length / 1MB
Write-Host ("Built {0} ({1:N1} MB)" -f $zip, $size)
