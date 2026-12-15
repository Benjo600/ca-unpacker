<#
.SYNOPSIS
Sign CA Unpacker Windows build artifacts with the provisioned publisher certificate.

.DESCRIPTION
Signs one or more unsigned Windows PE files with an already-installed code-signing
certificate, using SHA-256 and an RFC 3161 timestamp. The certificate's SHA-256
fingerprint (over its DER bytes) must match -CertificateSha256 exactly. The script
refuses to run without an approved certificate, refuses already-signed files, and
verifies Windows reports a Valid signature from that exact certificate after signing.

Release order matters because the integrity manifest hashes installed files:
  1. Build the unsigned bundle and updater.
  2. Sign the installed program files (dist\CAUnpacker\CAUnpacker.exe and
     dist\CAUnpacker\CAUnpackerUpdater.exe) plus the standalone updater copy.
  3. Run scripts/build_manifest.py over dist\CAUnpacker.
  4. Build the installer.
  5. Sign dist\CAUnpacker-Setup.exe.
  6. Record the resulting SHA-256 and byte count from the JSON receipt.

The private key stays in the certificate store or hardware token; this script
never reads, exports or prints it. Keep the certificate fingerprint in the
release record and pin the same fingerprint in the app's publisher allowlist.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string[]]$Paths,

    [Parameter(Mandatory = $true)]
    [string]$CertificateSha256,

    [string]$TimestampServer = 'http://timestamp.digicert.com',

    [string]$OutputReceipt = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-CertificateSha256 {
    param([Parameter(Mandatory = $true)][System.Security.Cryptography.X509Certificates.X509Certificate2]$Certificate)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([System.BitConverter]::ToString($sha.ComputeHash($Certificate.RawData))).Replace('-', '')
    } finally {
        $sha.Dispose()
    }
}

function Get-FileSha256 {
    param([Parameter(Mandatory = $true)][string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            return ([System.BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant()
        } finally {
            $stream.Dispose()
        }
    } finally {
        $sha.Dispose()
    }
}

$expected = ($CertificateSha256 -replace '[^0-9A-Fa-f]', '').ToUpperInvariant()
if ($expected -notmatch '^[0-9A-F]{64}$') {
    throw 'CertificateSha256 must be the 64-character SHA-256 fingerprint of the signer certificate.'
}
if ([string]::IsNullOrWhiteSpace($TimestampServer)) {
    throw 'A timestamp server is required; unsigned or untimestamped release binaries are refused.'
}

$certificate = $null
foreach ($storeName in @('CurrentUser', 'LocalMachine')) {
    $storePath = "Cert:\${storeName}\My"
    if (-not (Test-Path -LiteralPath $storePath)) { continue }
    foreach ($candidate in @(Get-ChildItem -LiteralPath $storePath)) {
        if ((Get-CertificateSha256 -Certificate $candidate) -eq $expected) {
            $certificate = $candidate
            break
        }
    }
    if ($certificate) { break }
}
if (-not $certificate) {
    throw "No code-signing certificate with SHA-256 fingerprint $expected is installed for this user or machine."
}
if (-not $certificate.HasPrivateKey) {
    throw 'The matching certificate has no accessible private key on this machine. Connect the approved hardware token or install the certificate in the signing account.'
}
$usage = @($certificate.EnhancedKeyUsageList | ForEach-Object { $_.ObjectId })
if ($usage -notcontains '1.3.6.1.5.5.7.3.3') {
    throw 'The matching certificate is not valid for code signing (missing the Code Signing EKU).'
}

$resolvedPaths = @()
foreach ($rawPath in $Paths) {
    if ([string]::IsNullOrWhiteSpace($rawPath)) { throw 'An empty artifact path was supplied.' }
    $resolved = (Resolve-Path -LiteralPath $rawPath -ErrorAction Stop).Path
    if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) {
        throw "Artifact is not a file: $rawPath"
    }
    if ([System.IO.Path]::GetExtension($resolved).ToLowerInvariant() -ne '.exe') {
        throw "Only Windows .exe artifacts can be signed: $resolved"
    }
    if ($resolvedPaths -contains $resolved) {
        throw "The same artifact was supplied twice: $resolved"
    }
    $existing = Get-AuthenticodeSignature -LiteralPath $resolved
    if ($existing.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned) {
        throw "Refusing to overwrite an existing signature on $resolved (status: $($existing.Status))."
    }
    $resolvedPaths += $resolved
}

$receiptFiles = @()
foreach ($resolved in $resolvedPaths) {
    $signature = Set-AuthenticodeSignature -LiteralPath $resolved -Certificate $certificate `
        -HashAlgorithm SHA256 -TimestampServer $TimestampServer
    if ($signature.Status -ne [System.Management.Automation.SignatureStatus]::Valid) {
        throw "Windows did not accept the signature on $resolved ($($signature.Status): $($signature.StatusMessage))."
    }
    $verified = Get-AuthenticodeSignature -LiteralPath $resolved
    if ($verified.Status -ne [System.Management.Automation.SignatureStatus]::Valid -or -not $verified.SignerCertificate) {
        throw "Signature verification failed for $resolved ($($verified.Status))."
    }
    $observed = Get-CertificateSha256 -Certificate $verified.SignerCertificate
    if ($observed -ne $expected) {
        throw "The signer on $resolved has SHA-256 fingerprint $observed, expected $expected."
    }
    if (-not $verified.TimeStamperCertificate) {
        throw "The signature on $resolved has no timestamp; release artifacts must be timestamped."
    }
    $item = Get-Item -LiteralPath $resolved
    $receiptFiles += [ordered]@{
        path = $resolved
        bytes = [int64]$item.Length
        sha256 = Get-FileSha256 -Path $resolved
        signature_status = 'Valid'
        signer_certificate_sha256 = $observed
        timestamped = $true
    }
}

$receipt = [ordered]@{
    schema = 1
    signed_at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    certificate_sha256 = $expected
    timestamp_server = $TimestampServer
    files = $receiptFiles
}
$json = $receipt | ConvertTo-Json -Depth 6
if (-not [string]::IsNullOrWhiteSpace($OutputReceipt)) {
    $receiptPath = [System.IO.Path]::GetFullPath($OutputReceipt)
    $parent = Split-Path -Parent $receiptPath
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        throw "Receipt folder does not exist: $parent"
    }
    [System.IO.File]::WriteAllText($receiptPath, $json + [Environment]::NewLine, (New-Object System.Text.UTF8Encoding($false)))
}
$json
