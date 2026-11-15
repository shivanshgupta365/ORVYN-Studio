$ErrorActionPreference = 'Stop'
$folder = $PSScriptRoot
$manifest = Get-Content -Raw -LiteralPath (Join-Path $folder 'ORVYN-offline-kit-parts.json') | ConvertFrom-Json
if ($manifest.name -notmatch '^ORVYN-Offline-Kit-[0-9]+\.[0-9]+\.[0-9]+-Windows-x64\.zip$') {
    throw 'The transfer manifest contains an unexpected ZIP filename.'
}
$destination = Join-Path $folder $manifest.name
$partial = "$destination.partial"
foreach ($part in $manifest.parts) {
    if ($part.name -notmatch ('^' + [regex]::Escape($manifest.name) + '\.part[0-9]{3}$')) {
        throw 'The transfer manifest contains an unexpected part name.'
    }
    $source = Join-Path $folder $part.name
    if ((Get-Item -LiteralPath $source).Length -ne $part.bytes -or
        (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $part.sha256) {
        throw "Transfer part did not pass verification: $($part.name)"
    }
}
if (Test-Path -LiteralPath $destination) { throw "The completed ZIP already exists: $destination" }
$output = [IO.File]::Open($partial, [IO.FileMode]::Create, [IO.FileAccess]::Write)
try {
    foreach ($part in $manifest.parts) {
        $inputFile = [IO.File]::OpenRead((Join-Path $folder $part.name))
        try { $inputFile.CopyTo($output, 4MB) } finally { $inputFile.Dispose() }
    }
} finally { $output.Dispose() }
if ((Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash -ne $manifest.sha256) {
    throw 'The joined archive did not match the expected SHA-256.'
}
Move-Item -LiteralPath $partial -Destination $destination
Write-Output "Verified offline kit: $destination"
