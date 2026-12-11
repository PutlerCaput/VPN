# Downloads the sing-box Windows release and names it for Tauri externalBin.
# Usage: powershell -File fetch_singbox.ps1 [-OutDir src-tauri/binaries] [-Triple x86_64-pc-windows-msvc]
param(
  [string]$OutDir = "src-tauri/binaries",
  [string]$Triple = "x86_64-pc-windows-msvc"
)
$ErrorActionPreference = "Stop"
$release = Invoke-RestMethod -Uri "https://api.github.com/repos/SagerNet/sing-box/releases/latest" -TimeoutSec 60
$asset = $release.assets | Where-Object { $_.name -match "windows-amd64\.zip$" } | Select-Object -First 1
if (-not $asset) { throw "sing-box windows-amd64.zip asset not found" }
Write-Host "Downloading $($asset.name)..."
$zip = Join-Path $env:TEMP $asset.name
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -TimeoutSec 300
$dir = Join-Path $env:TEMP ("singbox-" + [guid]::NewGuid().ToString("N"))
Expand-Archive -Path $zip -DestinationPath $dir -Force
$exe = Get-ChildItem $dir -Recurse -Filter "sing-box.exe" | Select-Object -First 1
if (-not $exe) { throw "sing-box.exe not found in archive" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Copy-Item $exe.FullName (Join-Path $OutDir "sing-box-$Triple.exe") -Force
Write-Host "Placed $(Join-Path $OutDir "sing-box-$Triple.exe")"
