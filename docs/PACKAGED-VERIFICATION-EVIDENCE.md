# Packaged Windows end-to-end verification — 15 December 2026

Scope: **unsigned candidate** built on this Windows machine from the security
changes on `darshan-branch` (initial run: commits `30322db`, `8d7bf74`,
`7bb235e`, on base `a3fd2d4`; the current final-HEAD re-verification at
`4eb982c` is recorded below). This is candidate verification, not a
signed-release or production approval. Authenticode signing, trusted publisher
pinning and a clean-VM upgrade/rollback remain outstanding.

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

## Final-HEAD candidate re-verification — 15 December 2026

A second unsigned candidate was built from the current public branch HEAD
`4eb982cef6d4a67e31e35fafea130f4d5c403f2d` (which includes the security
commits, the merged roadmap commits and the reproducible-build inputs). Build
environment: Python 3.13.17, PyInstaller 6.22.3, Inno Setup 6.7.4,
`PYTHONHASHSEED=0`, and `SOURCE_DATE_EPOCH` taken from the commit time. Every
recipe hash in `dist/CAUnpacker-Build-Receipt.json` matched the repository.

| Measure | Value |
|---|---|
| Installer | `dist/CAUnpacker-Setup.exe` |
| Installer bytes | `192,681,834` |
| Installer SHA-256 | `00e3f3f29b3d6a98af44c6e0939326af08acd21b1af215f693d1efc2fb9f2154` |
| Bundle `CAUnpacker.exe` bytes / SHA-256 | `20,069,060` / `50851877e30bfe160430f54c8d56b262c9b05304132dcfacdfc097b95788e704` |
| Integrity manifest | 2,830 mandatory files, unsigned/unprovisioned (`manifest_ok_unsigned`), `key_id=unprovisioned` |
| Authenticode | `NotSigned` for installer, desktop exe and updater helper; trust lists empty |
| Disposable install | exit `0` (54.73 s) |
| Packaged smoke | frozen build, 13 rows through packaged `--parse-worker`, encrypted import/catalogue, pack, reconciliation, preview, encrypted snapshot, 37-file backup/restore, rotated-key recovery, uninstall exit `0`; smoke 31.83 s; total verification 145.5 s |

Reproducibility note: the earlier reproducible-build note in
`docs/WINDOWS-RELEASE-READINESS.md` recorded a byte-identical installer from a
different checkout path (`3eb8…`); the candidate here is from this checkout and
was verified by the security harness. This closes the earlier "candidate
predates the merge" gap for the current HEAD, but it is still **unsigned** and
must not be distributed. A signed candidate must be rebuilt/signed from the
final reviewed commit using Ben's identities.

## Hardening build re-verification — commit `6fdf42a` (15 December 2026)

The final hardening commit (`6fdf42a`: runtime integrity re-checks, secure wipe,
DPAPI-only secret persistence, missing-keyring recovery guard and log privacy)
was rebuilt from the reviewed source and re-verified end to end. This
supersedes the `4eb982c` candidate above.

| Measure | Value |
|---|---|
| Source commit | `6fdf42adbbbaccef6eadd90d722aced76cb1a775` |
| Build environment | Python 3.13.17, PyInstaller 6.22.3, Inno Setup 6.7.4, `PYTHONHASHSEED=0`, commit `SOURCE_DATE_EPOCH=1797318820` |
| Installer bytes | `192,688,812` |
| Installer SHA-256 | `9b78e2140ebaeb8bb9fb556640445457a809674c8e3542ed537e21639adca19d` |
| Bundle `CAUnpacker.exe` bytes / SHA-256 | `20,071,873` / `31044a200ea158cf63c5dc21b788c16d50d82ee1a10f890e6caf0ba4dba3bd94` |
| Integrity manifest | 2,830 mandatory files, unsigned/unprovisioned (`manifest_ok_unsigned`, key id `unprovisioned`) |
| Build receipt | every recipe hash matched the repository; Python 3.13.17; Inno compiler fingerprint `f02fa0e5…` matched |
| Authenticode | `NotSigned` for installer, desktop exe and updater helper; both trust maps empty |
| Disposable install / reinstall | install exit `0` (54.2 s); reinstall over existing installation exit `0` |
| Packaged smoke | exit `0`; 13 rows via packaged parser worker; encrypted import + SQLCipher catalogue; pack/reconciliation/preview; encrypted snapshot; 37-file backup/restore; recovery-key restore; no staging leftovers (31.86 s; total harness 144.78 s) |
| Normal launch | installed executable launched with a disposable profile; process stayed alive with a visible window titled `CA Unpacker`; no crash diagnostics file written |
| Uninstall | exit `0`; installed test copy removed |

Signed **version upgrade** and **rollback** still cannot be exercised here:
there is no previous signed release or trusted publisher certificate. The
reinstall-over-existing check above verifies the installer replacement path,
not a signed-version upgrade or publisher withdrawal test.

## Final independent audit candidate — commit `fc92a9b` (15 December 2026)

The final independent audit fixes (`fc92a9b`: parse staging stale cleanup,
validate-first backup restore, snapshot-only recovery detection, secure
unlink/tree helpers for deletions and removal log privacy) were built and
verified end to end. This supersedes the `6fdf42a` candidate above.

| Measure | Value |
|---|---|
| Source commit | `fc92a9be972bf773fcaa96dd8389b8fe9ad078fc` |
| Build environment | Python 3.13.17, PyInstaller 6.22.3, Inno Setup 6.7.4, `PYTHONHASHSEED=0`, commit `SOURCE_DATE_EPOCH=1797321105` |
| Installer bytes | `192,722,772` |
| Installer SHA-256 | `81e45dd9f458048839765f31fbf18f59f686b2cf5486471d0fa20d8742123a1c` |
| Bundle `CAUnpacker.exe` bytes / SHA-256 | `20,073,111` / `bab188f5bb15ae17234b165f8be0e48cdc715b5309e199e4fa356fde504044c6` |
| Integrity manifest | 2,830 mandatory files, unsigned/unprovisioned (`manifest_ok_unsigned`, key id `unprovisioned`) |
| Build receipt | every recipe hash matched the repository; Python 3.13.17; Inno compiler fingerprint `f02fa0e5…` matched |
| Authenticode | `NotSigned` for installer, desktop exe and updater helper; both trust maps empty |
| Disposable install | exit `0` (46.06 s) |
| Packaged smoke | exit `0`; 13 rows via packaged parser worker; encrypted import + SQLCipher catalogue; pack/reconciliation/preview; encrypted snapshot; 37-file backup/restore; rotated-key recovery and re-parse; no staging leftovers (28.72 s harness verification; total 124.7 s) |
| Normal launch | installed executable launched with a disposable profile; process stayed alive with a visible window titled `CA Unpacker`; no diagnostics or native-crash log written |
| Uninstall | exit `0`; installed test copy removed |

Signed **version upgrade** and **rollback** remain untestable without a
previous signed release and trusted publisher certificate, exactly as above.

## Limits and follow-up

1. The verified candidate now matches final audited code commit `fc92a9b`
   (the `6fdf42a` and `4eb982c` candidates are superseded). Any further code
   commit invalidates the artifact bytes and requires a fresh candidate;
   signing and clean-VM acceptance remain outstanding.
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
