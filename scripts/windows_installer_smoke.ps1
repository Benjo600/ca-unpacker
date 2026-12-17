[CmdletBinding()]
param(
    [string]$InstallerPath = "dist\CAUnpacker-Setup.exe",
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\CA Unpacker"),
    [string]$ExpectedVersion = "",
    [ValidatePattern('\A[0-9a-fA-F]{64}\z')][string]$ExpectedInstallerSha256,
    [int]$UninstallTimeoutSeconds = 90
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Invoke-InstallerProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$What
    )
    $process = Start-Process -FilePath $FilePath -ArgumentList $Arguments -PassThru -Wait
    if ($null -eq $process) {
        throw "$What did not start"
    }
    $process.Refresh()
    if ($null -eq $process.ExitCode) {
        $process.WaitForExit()
        $process.Refresh()
    }
    if ($process.ExitCode -ne 0) {
        throw "$What failed with exit code $($process.ExitCode)"
    }
}

if (-not (Test-Path -LiteralPath $InstallerPath -PathType Leaf)) {
    throw "Installer not found: $InstallerPath"
}
$installer = (Resolve-Path -LiteralPath $InstallerPath).Path
$installerSha256 = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
if ($ExpectedInstallerSha256 -and $installerSha256 -ne $ExpectedInstallerSha256) {
    throw "Installer SHA-256 does not match the expected candidate. No installer was started."
}
Write-Host "Installer SHA-256: $installerSha256"
$InstallDir = [System.IO.Path]::GetFullPath($InstallDir)

# Inno Setup identifies an installed copy by AppId, even if it lives in a
# different folder. Never change its registration or uninstall it from a smoke run.
$uninstallKey = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{8F3C2E11-9B4A-4D6E-A1C8-CA00UNPACK01}_is1'
foreach ($hive in @([Microsoft.Win32.RegistryHive]::CurrentUser, [Microsoft.Win32.RegistryHive]::LocalMachine)) {
    foreach ($view in @([Microsoft.Win32.RegistryView]::Registry32, [Microsoft.Win32.RegistryView]::Registry64)) {
        $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($hive, $view)
        try {
            $registered = $base.OpenSubKey($uninstallKey)
            if ($null -ne $registered) {
                $registered.Dispose()
                throw "Refusing to run on a Windows profile with an existing CA Unpacker registration ($hive, $view). Use an isolated Windows VM."
            }
        }
        finally {
            $base.Dispose()
        }
    }
}

if (Test-Path -LiteralPath $InstallDir) {
    throw "Refusing to test over an existing install folder: $InstallDir"
}

Write-Host "Installing unsigned candidate silently: $installer"
Invoke-InstallerProcess -FilePath $installer -Arguments @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/CURRENTUSER",
    "/NOICONS",
    ('/DIR="' + $InstallDir + '"')
) -What "Silent install"

foreach ($relative in @("CAUnpacker.exe", "CAUnpackerUpdater.exe", "integrity\manifest.json")) {
    $path = Join-Path $InstallDir $relative
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Installed file missing: $relative"
    }
    $item = Get-Item -LiteralPath $path
    if ($item.Length -le 0) {
        throw "Installed file is empty: $relative"
    }
    Write-Host "Installed $relative : $($item.Length) bytes"
}

$appExe = Get-Item -LiteralPath (Join-Path $InstallDir "CAUnpacker.exe")
$versionInfo = $appExe.VersionInfo
$fileVersion = if ($versionInfo.FileVersion) { $versionInfo.FileVersion } else { "(none)" }
Write-Host "Installed CAUnpacker.exe version: $fileVersion; size: $($appExe.Length) bytes"

$manifestPath = Join-Path $InstallDir "integrity\manifest.json"
$manifest = [System.IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
if (-not $manifest.app_version) {
    throw "Integrity manifest has no app_version"
}
if ($ExpectedVersion -and $manifest.app_version -ne $ExpectedVersion) {
    throw "Integrity manifest version '$($manifest.app_version)' does not match expected '$ExpectedVersion'"
}
Write-Host "Integrity manifest version: $($manifest.app_version)"

$workDir = Join-Path ([System.IO.Path]::GetTempPath()) ("ca-unpacker-smoke-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $workDir | Out-Null
try {
    $requestPath = Join-Path $workDir "request.json"
    $resultPath = Join-Path $workDir "result.json"
    $samplePath = Join-Path $workDir "sample.txt"
    [System.IO.File]::WriteAllText($samplePath, "smoke", (New-Object System.Text.UTF8Encoding($false)))
    $request = @{
        workdir = (Join-Path $workDir "work")
        path = $samplePath
        kind = "unknown"
        filename = "sample.txt"
        client_id = $null
    } | ConvertTo-Json -Depth 4
    [System.IO.File]::WriteAllText($requestPath, $request, (New-Object System.Text.UTF8Encoding($false)))

    $installedExe = Join-Path $InstallDir "CAUnpacker.exe"
    Invoke-InstallerProcess -FilePath $installedExe -Arguments @(
        "--parse-worker",
        ('"' + $requestPath + '"'),
        ('"' + $resultPath + '"')
    ) -What "Packaged parser worker"

    if (-not (Test-Path -LiteralPath $resultPath -PathType Leaf)) {
        throw "Packaged parser worker did not write a result file"
    }
    $result = [System.IO.File]::ReadAllText($resultPath) | ConvertFrom-Json
    if (-not $result.ok) {
        $detail = if ($result.error) { $result.error } else { "unknown error" }
        throw "Packaged parser worker reported failure: $detail"
    }
    Write-Host "Packaged parser worker ran successfully from the installed build"
}
finally {
    Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
}

$uninstaller = Join-Path $InstallDir "unins000.exe"
if (-not (Test-Path -LiteralPath $uninstaller -PathType Leaf)) {
    throw "Uninstaller missing: $uninstaller"
}
Write-Host "Uninstalling silently: $uninstaller"
Invoke-InstallerProcess -FilePath $uninstaller -Arguments @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART"
) -What "Silent uninstall"

$deadline = (Get-Date).AddSeconds($UninstallTimeoutSeconds)
while ($true) {
    if (-not (Test-Path -LiteralPath $InstallDir)) {
        break
    }
    $remaining = @(Get-ChildItem -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue |
        Where-Object { -not $_.PSIsContainer })
    if ($remaining.Count -eq 0) {
        break
    }
    if ((Get-Date) -ge $deadline) {
        break
    }
    Start-Sleep -Milliseconds 500
}

if (Test-Path -LiteralPath $InstallDir) {
    $remaining = @(Get-ChildItem -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue |
        Where-Object { -not $_.PSIsContainer })
    if ($remaining.Count -gt 0) {
        $names = ($remaining | ForEach-Object { $_.FullName }) -join ", "
        throw "Install folder still contains files after uninstall: $names"
    }
}

if (Test-Path -LiteralPath $InstallDir) {
    Write-Host "Install folder is empty after uninstall: $InstallDir"
} else {
    Write-Host "Install folder removed after uninstall: $InstallDir"
}
Write-Host "Windows installer smoke test passed."
