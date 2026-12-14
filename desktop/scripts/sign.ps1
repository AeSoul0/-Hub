# @file desktop/scripts/sign.ps1
# @description Authenticode signature of one file (M15, ADR-021, ADR-095).
# Tauri runs it as the bundle's signCommand for the app and for the installer.
#
# Two ways, whichever the owner chose (the decision is open, ADR-095):
#
# - a certificate file: AEHUB_SIGNING_PFX (a .pfx path, written by CI from the
#   WINDOWS_CERTIFICATE secret) and WINDOWS_CERTIFICATE_PASSWORD;
# - Azure Artifact Signing (the service once called Trusted Signing), a
#   monthly subscription with no file to keep: AEHUB_AZURE_SIGNING_METADATA (a
#   JSON with Endpoint, CodeSigningAccountName, CertificateProfileName) and
#   AEHUB_AZURE_SIGNING_DLIB (Azure.CodeSigning.Dlib.dll); signtool signs
#   through the service with the AZURE_CLIENT_ID, AZURE_CLIENT_SECRET and
#   AZURE_TENANT_ID of the environment.
#
# Secrets never appear in the Tauri configuration or on a command line that
# a log could print. Every signature is timestamped and then checked.

param([Parameter(Mandatory = $true)][string]$File)

$ErrorActionPreference = "Stop"

$signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" |
    Sort-Object FullName |
    Select-Object -Last 1

if (-not $signtool) {
    throw "signtool.exe not found (Windows SDK)."
}

if ($env:AEHUB_AZURE_SIGNING_METADATA) {
    if (-not (Test-Path $env:AEHUB_AZURE_SIGNING_METADATA)) { throw "AEHUB_AZURE_SIGNING_METADATA does not point to the metadata file." }
    if (-not $env:AEHUB_AZURE_SIGNING_DLIB -or -not (Test-Path $env:AEHUB_AZURE_SIGNING_DLIB)) { throw "AEHUB_AZURE_SIGNING_DLIB does not point to Azure.CodeSigning.Dlib.dll." }
    & $signtool.FullName sign `
        /fd sha256 `
        /tr http://timestamp.acs.microsoft.com `
        /td sha256 `
        /dlib $env:AEHUB_AZURE_SIGNING_DLIB `
        /dmdf $env:AEHUB_AZURE_SIGNING_METADATA `
        $File
}
elseif ($env:AEHUB_SIGNING_PFX -and (Test-Path $env:AEHUB_SIGNING_PFX)) {
    & $signtool.FullName sign `
        /f $env:AEHUB_SIGNING_PFX `
        /p $env:WINDOWS_CERTIFICATE_PASSWORD `
        /fd sha256 `
        /tr http://timestamp.digicert.com `
        /td sha256 `
        $File
}
else {
    throw "No signing method: set AEHUB_SIGNING_PFX or AEHUB_AZURE_SIGNING_METADATA."
}

if ($LASTEXITCODE -ne 0) {
    throw "signtool failed on $File"
}

# The signature as Windows will read it: valid, and timestamped so it
# outlives the certificate.
& $signtool.FullName verify /pa /tw $File
if ($LASTEXITCODE -ne 0) {
    throw "The signature of $File does not verify"
}
