$ErrorActionPreference='Stop'
$orvynKit=Split-Path -Parent $PSCommandPath
$orvynInstaller=Join-Path $orvynKit 'Install ORVYN.exe'
if (-not (Test-Path -LiteralPath (Join-Path $orvynKit 'engine/python/python.exe'))) {throw 'Copy the complete offline kit, including its engine folder.'}
$orvynInstall=Start-Process -FilePath $orvynInstaller -ArgumentList '/S' -WindowStyle Hidden -PassThru -Wait
if ($orvynInstall.ExitCode -ne 0) {throw "ORVYN installation stopped (code $($orvynInstall.ExitCode)). Keep the complete kit and rerun the installer."}
Write-Output 'ORVYN and its local engine are installed. Launch ORVYN Studio from the Start menu. Optional cloud connections require your own login or API key.'
