# Builds the Xray-core Android library (Gomobile) used by the app.
# Requires: Go, JDK 17, Android SDK with NDK, gomobile.
$ErrorActionPreference = "Stop"

$env:GOPATH = "$PSScriptRoot\..\..\..\..\.tools\gopath"
$env:PATH = "go;$env:GOPATH\bin;$env:JAVA_HOME\bin;$env:PATH"

Push-Location $PSScriptRoot
try {
    go install golang.org/x/mobile/cmd/gomobile@latest
    go install golang.org/x/mobile/cmd/gobind@latest
    gomobile init
    gomobile bind -target=android/arm64 -androidapi 26 `
        -o "$PSScriptRoot\..\app\android\app\libs\libxray.aar" .
    Write-Host "libxray.aar built"
} finally {
    Pop-Location
}