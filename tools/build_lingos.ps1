# Build the LingOS images that carry LingModeler (needs ../LingOS and ../ling):
#   powershell -File tools\build_lingos.ps1            (x86-64 + Raspberry Pi 5)
#   powershell -File tools\build_lingos.ps1 -Only x86  (or -Only rpi)
param([string]$Only = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
python (Join-Path $root "tools\make_os_entry.py")
$os = Join-Path $root "..\LingOS"
$ling = Join-Path $root "..\ling\target\release\ling.exe"
if (-not (Test-Path $ling)) { $ling = "ling" }
Set-Location $os
if ($Only -ne "rpi") { & $ling build kernel/x86_64-lingmodeler --platform kernel --out dist; if ($LASTEXITCODE -ne 0) { throw "x86-64 build failed" } }
if ($Only -ne "x86") { & $ling build kernel/rpi-lingmodeler --platform rpi --out dist; if ($LASTEXITCODE -ne 0) { throw "rpi build failed" } }
Write-Host "LingOS images are in $os\dist"
