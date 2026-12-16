# Windows candidate acceptance record

Copy this record for each candidate. Use a clean Windows VM, a synthetic firm,
and a separate snapshot for the upgrade. Record **Pass**, **Fail**, or
**Not run** in each row. Don't publish if any required row is missing or failed.
A change to the installer bytes invalidates this record.

| Candidate identity | Record |
| --- | --- |
| App version and full Git commit | |
| Windows build and test run URL for that commit | |
| Signed installer file name, exact byte count and SHA-256 | |
| Expected signer certificate SHA-256 (independent approved release record) | |
| Observed signer certificate SHA-256, Authenticode status and timestamp presence | |
| Clean Windows build, architecture, tester and time in UTC | |
| Previous installed version and isolated staging project | |
| Synthetic fixture set revision | |

## Before launching anything

In PowerShell, point at the exact installer intended for release:

```powershell
$file = 'dist\CAUnpacker-Setup.exe'
(Get-Item -LiteralPath $file).Length
(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
$sig = Get-AuthenticodeSignature -LiteralPath $file
if ($sig.Status -ne 'Valid' -or -not $sig.SignerCertificate) {
    throw "Windows could not verify the installer signature: $($sig.Status)"
}
if (-not $sig.TimeStamperCertificate) {
    throw 'The installer signature has no timestamp.'
}
$sha = [System.Security.Cryptography.SHA256]::Create()
try {
    $signerSha256 = [System.BitConverter]::ToString(
        $sha.ComputeHash($sig.SignerCertificate.RawData)
    ).Replace('-', '')
    $signerSha256
} finally {
    $sha.Dispose()
}
```

Require a valid timestamped signature, an exact match to the independently
approved 64-character signer certificate SHA-256 (ignoring case) and an exact
match to the signed installer's byte count and SHA-256. The signer fingerprint
and the installer checksum are two different values. Do not use the
certificate's Windows `Thumbprint` property or a checksum from the unsigned CI
build. Stop here if any check fails or the approved values aren't available.

| Check | Expected evidence | Result / notes |
| --- | --- | --- |
| Clean install and first launch | Installer exits successfully; app opens without a crash; version matches; sign in with a staging account and reopen the app. | Not run |
| Known input and export | Import the dummy bank statement and the low-quality scan; compare row count and totals with the known answer; inspect source evidence. The scan is held for review. | Not run |
| Dashboard / desktop agreement | Draft never appears; after staging approval both show the same version and release metadata. | Not run |
| Interrupt and retry | Cancel a download; existing sign-in and packs still work; retry requires a fresh install decision. | Not run |
| Upgrade over the previous signed release | Existing fixture pack reopens; its retained original opens; a fresh export works; the app stays signed in and stops offering the same version. | Not run |
| Withdraw in staging | The old offer stops appearing; an installed copy is not downgraded. Confirm the signed higher-version recovery path on a separate VM snapshot. | Not run |

Attach the completed record to the release decision with the installer digest
and reviewer. Use synthetic recordings only; omit credentials, access tokens,
real client names and private paths. A branch, an unsigned CI run, or an empty
copy of this checklist is not release approval.

Decision: **Hold** (default) / Approve this exact artifact.
Reviewer, date and unresolved issues:
