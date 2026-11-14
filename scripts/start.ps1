$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$exe=Join-Path $root 'apps/desktop/src-tauri/target/release/orvyn-studio.exe'
if (-not (Test-Path -LiteralPath $exe)) {throw 'Build ORVYN first using scripts/install.ps1'}
Start-Process -FilePath $exe -WorkingDirectory $root -WindowStyle Hidden
