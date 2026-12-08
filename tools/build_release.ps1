# Build the portable release zip: dist\Fita-v<version>-win64.zip
# Contents: launcher (compiled from launcher\Fita.cs), the embedded Python runtime, the app code and the few
# small packages the window needs (pywebview + pythonnet, Pillow, truststore). FFmpeg, yt-dlp, ExifTool, the
# transcription packages, the Whisper model and the NVIDIA libraries are NOT included: the app downloads
# them from their official sources the first time they are needed (app\components.py).
param([string]$Version = '1.0.0')
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..')
$dist = Join-Path $root 'dist'
$stage = Join-Path $dist 'Fita'
if (Test-Path $stage) { throw "Move or remove $stage first (nothing is deleted automatically)." }
$python = Join-Path $root 'runtime\python.exe'
& $python -I -X utf8 (Join-Path $root 'tools\i18n_check.py')
if ($LASTEXITCODE) { throw 'Translations are incomplete (tools\i18n_check.py).' }
New-Item -ItemType Directory -Force (Join-Path $stage 'app\lib') | Out-Null

& (Join-Path $root 'launcher\build.ps1') -Output (Join-Path $stage 'Fita.exe')
Copy-Item (Join-Path $root 'Fita.ico'), (Join-Path $root 'LICENSE'), (Join-Path $root 'THIRD_PARTY.md') $stage
Copy-Item (Join-Path $root 'runtime') (Join-Path $stage 'runtime') -Recurse
Get-ChildItem (Join-Path $stage 'runtime') -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
& $python -I (Join-Path $root 'tools\slim_runtime.py') (Join-Path $stage 'runtime')
if ($LASTEXITCODE) { throw 'slim_runtime.py failed' }

$app = Join-Path $root 'app'
Copy-Item (Join-Path $app '*.py'), (Join-Path $app 'components_lock.json'), (Join-Path $app 'logo.png') (Join-Path $stage 'app')
Copy-Item (Join-Path $app 'locales') (Join-Path $stage 'app\locales') -Recurse
Copy-Item (Join-Path $app 'web') (Join-Path $stage 'app\web') -Recurse
foreach ($name in 'PIL', 'pillow-*.dist-info', 'truststore', 'truststore-*.dist-info', 'webview', 'pywebview-*.dist-info', 'pythonnet', 'pythonnet-*.dist-info', 'clr_loader', 'clr_loader-*.dist-info', 'cffi', 'cffi-*.dist-info', '_cffi_backend*', 'clr.py', 'pycparser', 'pycparser-*.dist-info', 'bottle.py', 'bottle-*.dist-info', 'proxy_tools.py', 'typing_extensions.py', 'typing_extensions-*.dist-info') {
    $found = Get-ChildItem (Join-Path $app 'lib') -Filter $name
    if (-not $found) { throw "Missing app\lib\$name (install it with pip --target app\lib)" }
    $found | Copy-Item -Destination (Join-Path $stage 'app\lib') -Recurse
}
Get-ChildItem $stage -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

$zip = Join-Path $dist "Fita-v$Version-win64.zip"
if (Test-Path $zip) { throw "$zip already exists" }
# Forward-slash entry names (Compress-Archive in Windows PowerShell writes backslashes)
& $python -I -c "import sys, zipfile, pathlib; s = pathlib.Path(sys.argv[1]); z = zipfile.ZipFile(sys.argv[2], 'w', zipfile.ZIP_DEFLATED, compresslevel=9); [z.write(f, f.relative_to(s.parent).as_posix()) for f in sorted(s.rglob('*')) if f.is_file()]; z.close()" $stage $zip
if ($LASTEXITCODE) { throw 'zip failed' }
$size = (Get-Item $zip).Length / 1MB
Write-Host ("Built {0} ({1:N1} MB)" -f $zip, $size)
