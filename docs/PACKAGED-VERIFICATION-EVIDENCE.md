# Packaged Windows end-to-end verification — 15 December 2026

Scope: **unsigned candidate** built on this Windows machine from the security
changes on `darshan-branch` (commits `30322db`, `8d7bf74`, `7bb235e`, on base
`a3fd2d4`). This is candidate verification, not a signed-release or production
approval. Authenticode signing, trusted publisher pinning, a clean-VM
upgrade/rollback and a fresh build from the final merged commit remain
outstanding.

## Artifact

| Measure | Value |
|---|---|
| App version | `0.11.0` |
| Build entry | `CAUnpacker.spec`, PyInstaller `6.22.3` |
| Build Python (local candidate) | `3.11.1` (CI/release workflow targets `3.13`; not run here) |
| Installer | `dist/CAUnpacker-Setup.exe` |
| Installer bytes | `372,917,753` |
| Installer SHA-256 | `d1bcf06d8daae3f3c324b5fc71d702be6f1c50d7e64d82f834f493b1c4d17bbd` |
| Inno Setup compiler | `6.7.3`, official installer downloaded and verified against SHA-256 `9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732`, installed into a temporary dev folder |
| Bundle `CAUnpacker.exe` bytes / SHA-256 | `92,943,675` / `34558efaa6c908a6fdcca6ee045f8876888d2cbcc2759f698aa8351e1b02a291` |
| Build receipt | `dist/CAUnpacker-Build-Receipt.json` (local artifact, not committed) |
| Signature state | **UNSIGNED**; integrity manifest is present but no trust anchor is pinned (`manifest_ok_unsigned`) |

## What ran

`scripts/verify_packaged_app.py --installer dist/CAUnpacker-Setup.exe` performed
a silent install into a disposable temporary folder, verified the installed
program files, ran the packaged executable's hidden `--packaged-smoke-test`
mode against synthetic documents in a disposable library, then uninstalled:

| Check | Result |
|---|---|
| Silent install into disposable folder (`/CURRENTUSER /NOICONS`) | exit `0` (111.47 s) |
| Installed manifest inventory | **8,943 files checked**, unsigned/unprovisioned (`manifest_ok_unsigned`), not a release approval |
| Packaged executable identity | frozen build; `sys.frozen` true; self re-executed `--parse-worker` command |
| Encrypted import | 4 synthetic documents imported, stored encrypted, sources unchanged |
| Encrypted catalogue | `app.db` created as SQLCipher, no plaintext SQLite header |
| Parsing through packaged worker | 13 rows parsed in the child process `CAUnpacker.exe --parse-worker` |
| Pack generation | `bank`, `books`, `gstr_2b`, `master`, `preflight`, `purchase` workbooks |
| Reconciliation | available, 1 matched pair |
| Preview | encrypted PDF preview rendered |
| Encrypted snapshot | encrypted snapshot created and restored; no staging leftovers |
| Backup and restore | 37-file encrypted backup verified and restored; restored catalogue stayed encrypted and opened with the keyring |
| Key rotation + recovery | rotated `k1`/`k2`; recovery file exported; simulated unreadable keyring restored; encrypted document re-parsed through the packaged worker |
| Uninstall | exit `0`; installed test copy removed |
| Smoke run duration | 30.77 s; total verification 322.94 s; exit `0` |

## Limits and follow-up

1. The candidate was built before merging concurrent roadmap commits `b41a6c1`
   into `b761c01`. The merge preserved both workstreams and the merged tree is
   covered by the final test suite, but a **new candidate must be built from the
   final reviewed commit** before release.
2. No release signing key or Authenticode certificate was provisioned; the
   installer is unsigned and the manifest is unprovisioned. Signed install,
   wrong-publisher refusal, clean Windows VM and upgrade/rollback checks remain
   human/release gates.
3. No real customer library was opened, migrated or included. All fixtures and
   libraries were synthetic/disposable.
4. The smoke mode skips only the cloud sign-in/quota check inside its disposable
   offline process; the normal desktop entry points keep the gate.
5. The hidden smoke mode is a verification aid, not a substitute for the
   Windows UI click-through by Ben (Recovery key screen and export notice).
