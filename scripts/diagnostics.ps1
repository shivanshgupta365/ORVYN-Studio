$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$os = Get-CimInstance Win32_OperatingSystem
$report = [ordered]@{
  timestamp = (Get-Date).ToUniversalTime().ToString('o')
  os = $os.Caption
  version = $os.Version
  ram_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
  available_ram_gb = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
  gpu = @(& nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv,noheader)
  disks = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,@{n='free_gb';e={[math]::Round($_.FreeSpace/1GB,2)}},@{n='total_gb';e={[math]::Round($_.Size/1GB,2)}})
  tools = @('python','py','git','node','npm','rustc','cargo','ffmpeg','ffprobe' | ForEach-Object {Get-Command $_ -ErrorAction SilentlyContinue | Select-Object Name,Source})
  python_versions = @(& py -0p 2>&1 | ForEach-Object {"$_"})
  pagefile = @(Get-CimInstance Win32_PageFileUsage | Select-Object Name,AllocatedBaseSize,CurrentUsage)
  administrator = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  capabilities = @{terminal=$true; filesystem=$true; network=$true; computer_use='Verified sky.list_apps'; web_research=$true; huggingface_connector='Connection failed; using official HTTP API'; admin_approval='Not available'; cloud_inference='Not authorized'; publishing='Not authorized'}
}
New-Item -ItemType Directory -Force "$root/reports" | Out-Null
$report | ConvertTo-Json -Depth 8 | Set-Content "$root/reports/hardware.json" -Encoding UTF8
$report | ConvertTo-Json -Depth 8
