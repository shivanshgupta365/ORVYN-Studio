param([switch]$SkipModels,[switch]$SkipBuild,[switch]$OptionalModels)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
function Checked([string]$Program,[string[]]$Arguments) {
  & $Program @Arguments
  if ($LASTEXITCODE -ne 0) {throw "$Program failed with exit code $LASTEXITCODE. Preserve logs and retry."}
}
& "$root/scripts/diagnostics.ps1"
$free=(Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).Substring(0,1))).Free
if ($free -lt 100GB -and -not (Test-Path models/cache/wan22/verified.json)) {throw 'Initial setup requires 100 GiB free.'}
foreach ($name in @('.venv','.venv-comfy','.venv-audio','.venv-qwen')) {
  if (-not (Test-Path "$name/Scripts/python.exe")) {Checked 'py' @('-3.11','-m','venv',$name)}
}
Checked '.venv/Scripts/python.exe' @('-m','pip','install','-r','requirements-backend.lock')
if (-not (Test-Path runtime/ComfyUI/main.py)) {
  Checked 'git' @('clone','https://github.com/comfyanonymous/ComfyUI.git','runtime/ComfyUI')
  Checked 'git' @('-C','runtime/ComfyUI','checkout','eee59185ff4f43ae2d9ad122b245619d27d9daad')
}
foreach ($entry in @(@('.venv-comfy','requirements-comfy.lock'),@('.venv-audio','requirements-audio.lock'),@('.venv-qwen','requirements-qwen.lock'))) {
  if (-not (Test-Path $entry[1])) {throw "Lockfile $($entry[1]) is not ready; this installation is incomplete."}
  $torchIndex=if ($entry[0] -eq '.venv-audio') {'https://download.pytorch.org/whl/cpu'} else {'https://download.pytorch.org/whl/cu128'}
  Checked "$($entry[0])/Scripts/python.exe" @('-m','pip','install','--extra-index-url',$torchIndex,'-r',$entry[1])
}
if (-not (Get-ChildItem runtime/ffmpeg -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue)) {
  $url='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
  New-Item -ItemType Directory -Force runtime | Out-Null
  Invoke-WebRequest $url -OutFile runtime/ffmpeg.zip
  $expected=((Invoke-WebRequest ($url+'.sha256')).Content -split '\s+')[0]
  if ((Get-FileHash runtime/ffmpeg.zip -Algorithm SHA256).Hash -ne $expected) {throw 'FFmpeg integrity failed'}
  Expand-Archive runtime/ffmpeg.zip -DestinationPath runtime/ffmpeg -Force
}
if (-not $SkipModels) {
  $env:ORVYN_RANGE_DOWNLOAD='1';$env:HF_HUB_DISABLE_XET='1'
  Checked '.venv/Scripts/python.exe' @('scripts/download_models.py','sdxl','kokoro','whisper','qwen','wan22')
  Checked '.venv/Scripts/python.exe' @('scripts/install_upscaler.py')
  if ($OptionalModels) {Checked '.venv/Scripts/python.exe' @('scripts/download_models.py','ltx','ace')}
}
Checked '.venv/Scripts/python.exe' @('-m','pytest','-q','tests')
if (-not $SkipBuild) {
  $env:PATH="$env:USERPROFILE/.cargo/bin;$env:PATH"
  Push-Location apps/desktop
  try {
    @{workspace=$root;kind='personal-workspace-installer'} | ConvertTo-Json | Set-Content src-tauri/runtime-location.json
    Checked 'npm.cmd' @('ci');Checked 'npm.cmd' @('run','tauri','build')
  } finally {Pop-Location}
}
Write-Output 'Installation commands completed. Model inference and GUI acceptance are separate; inspect reports.'
