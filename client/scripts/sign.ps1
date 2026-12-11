# Signs Windows binaries with a code-signing certificate from CI secrets.
# Usage: powershell -File sign.ps1 <file1.exe> [<file2.exe> ...]
#
# Environment:
#   WINDOWS_CERT_PFX       base64-encoded PKCS#12 (PFX) with the private key
#   WINDOWS_CERT_PASSWORD  the PFX password
#
# When the secrets are absent the script exits 0 and signs nothing, so the
# same CI workflow works before the certificate is provisioned.
param(
  [Parameter(ValueFromRemainingArguments = $true)][string[]]$Files
)
$ErrorActionPreference = "Stop"
$pfxB64 = $env:WINDOWS_CERT_PFX
$pass = $env:WINDOWS_CERT_PASSWORD
if (-not $pfxB64 -or -not $Files) {
  Write-Host "No signing secret or files; skipping signature."
  exit 0
}
$pfxPath = Join-Path $env:TEMP "cyberdefency-cert.pfx"
[IO.File]::WriteAllBytes($pfxPath, [Convert]::FromBase64String($pfxB64))
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2(
  $pfxPath, $pass, "Exportable"
)
$signtool = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" `
  -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match "\\x64\\" } |
  Sort-Object FullName -Descending |
  Select-Object -First 1
if (-not $signtool) {
  Write-Host "signtool.exe not found; skipping signature."
  exit 0
}
foreach ($file in $Files) {
  Write-Host "Signing $file with thumbprint $($cert.Thumbprint)"
  & $signtool.FullName sign /sha1 $cert.Thumbprint /fd sha256 `
    /tr "http://timestamp.digicert.com" /td sha256 $file
  if ($LASTEXITCODE -ne 0) { throw "Signature failed for $file" }
}
Remove-Item $pfxPath -Force -ErrorAction SilentlyContinue
Write-Host "Signed: $($Files -join ', ')"
