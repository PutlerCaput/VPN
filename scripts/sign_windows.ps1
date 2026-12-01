# Sign a Windows installer with an Authenticode certificate.
#
# Usage (PFX):
#   .\scripts\sign_windows.ps1 -Installer .\VPN_0.1.0_x64-setup.exe `
#       -PfxPath C:\secure\codesign.pfx -PfxPassword (Read-Host -AsSecureString)
#
# Usage (certificate already in the store):
#   .\scripts\sign_windows.ps1 -Installer .\VPN_0.1.0_x64-setup.exe `
#       -Thumbprint 37222208D5A4CC2920CC05E07501F840B1AAE341
#
# SignPath Foundation issues its certificate to SignPath, so their GitHub Action
# signs the artifact in CI instead of this script; see docs/CODE_SIGNING.md.

param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [string]$PfxPath,
    [System.Security.SecureString]$PfxPassword,
    [string]$Thumbprint,
    [string]$TimestampServer = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $Installer)) {
    throw "Installer not found: $Installer"
}

if ($PfxPath) {
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($PfxPassword))
    $cert = Get-PfxCertificate -FilePath $PfxPath -Password (ConvertTo-SecureString $plain -AsPlainText -Force)
} elseif ($Thumbprint) {
    $cert = Get-ChildItem "Cert:\CurrentUser\My\$Thumbprint"
    if (-not $cert) { throw "Certificate $Thumbprint not found in Cert:\CurrentUser\My" }
} else {
    throw "Pass -PfxPath or -Thumbprint"
}

$result = Set-AuthenticodeSignature `
    -FilePath $Installer `
    -Certificate $cert `
    -TimestampServer $TimestampServer
$status = (Get-AuthenticodeSignature -FilePath $Installer).Status
Write-Host "Signature status: $status"
if ($status -ne "Valid") {
    Write-Warning "Status is not 'Valid'. A test certificate shows 'UnknownError' until its root is trusted."
}
