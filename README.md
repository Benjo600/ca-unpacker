# CA Unpacker

CA Unpacker is a Windows desktop app that turns a client's bank statements, invoices, GST returns and books exports into Excel packs. Document parsing and pack creation run locally. Sign-in, device details, usage, and explicitly configured online features can use the network; see the scoped checks below.

## Install on Windows (accountants and bookkeepers)

The [public landing page in this source tree](designs/ca-unpacker-landing/index.html) marks the verified Windows installer as pending. This README does not certify the live download state. Don't use an unsigned candidate, a source ZIP or an older release as a substitute for an approved installer.

When a verified version is published, use the download location shared by the firm. The signed-in portal can show the approved installer only when customer downloads are enabled:

1. Download the approved, publisher-signed **CAUnpacker-Setup.exe** from the official download location. No unzip, Python or Docker is needed.
2. Run the installer and open **CA Unpacker** from the Start menu.
3. Sign in with email and password inside the app before setting up the firm and choosing an export folder.

The local workspace defaults to `%LOCALAPPDATA%\CAUnpacker\`. Excel exports go to the folder you choose.

## Run from source (developers)

From a Windows checkout with Python 3.13 on PATH, run:

```bat
start.bat
```

On first run, the script creates the local `.venv`, installs `requirements.txt` and opens the app. This is a development path, not the customer install flow.

## Build a local test installer (developers)

Install Python 3.13 with the Windows `py` launcher, and [Inno Setup 6](https://jrsoftware.org/isinfo.php). From the Windows checkout, create the Python 3.13 virtual environment if it doesn't already exist, then build:

```bat
py -3.13 -m venv .venv
build_installer.bat
```

The script produces **`dist\CAUnpacker-Setup.exe`**, an unsigned test candidate, and **`dist\CAUnpacker-Windows.zip`**, a convenience archive containing that same installer. Neither is approved for customer distribution. The local and CI build commands use the same PyInstaller and hook versions from `requirements-build.txt`. These pins do not make installers byte-for-byte reproducible: Python patch versions, transitive dependencies, the Windows image, Inno Setup, and build metadata may still differ.

## Capability and release evidence (reviewed 2026-12-13)

**Source reference:** `main` at [`f3866f55060abb16c76c822810661eab2fd433dc`](https://github.com/Benjo600/ca-unpacker/commit/f3866f55060abb16c76c822810661eab2fd433dc). **Windows CI:** [run 48949422715](https://github.com/Benjo600/ca-unpacker/actions/runs/48949422715) succeeded on this exact commit: checkout passed, **1,802 Python tests and 252 subtests passed** (14 skipped), and **22 desktop UI suites passed**. The desktop and updater executables, the **unsigned** Inno Setup installer and the unsigned checksum step also built or completed successfully. No installer was uploaded, signed or released by this workflow. A verified publisher signature, signed SHA-256, clean Windows launch/upgrade and hosted-staging verification are still outstanding.

### Confirmed in source, not in a packaged Windows app

| Area | What the reviewed source provides | Evidence |
|---|---|---|
| Bank and document processing | Local bank statement, invoice, GST and books workflows, with OCR and source review. A supported input family does not prove accuracy on every layout or scan. The ordinary folder importer is bounded to 400 files; this is not a production resume or high-volume guarantee. | [Coverage matrix](docs/COVERAGE-MATRIX.md), [stage gates](STAGES.md), [folder cap](apps/engine/dump.py), [Windows checks](docs/WINDOWS-RELEASE-READINESS.md) |
| Client file review and exports | A default-profession setting and per-period checks distinguish verified, attached and missing evidence. Several exports carry local evidence references and IDs; these do not establish complete original-source navigation or portal acceptance. | [Settings selector](apps/ui/default-profession.js), [file review](docs/FILE-REVIEW.md), [export IDs](docs/CLIENT-WORKBOOK-EXPORT-IDS.md) |
| Reconciliation | One client period at a time: GSTR-2B vs invoices or register, invoices vs register, and bank vs Tally vouchers with the required inputs. It does not write to source records. | [Supported comparisons](docs/RECONCILIATION.md) |
| Account, plans and usage | Direct desktop sign-in and account usage reporting. The admin-set paid-through date drives expiry notices on the portal and desktop; a notice does not renew, charge or suspend an account. | [Customer dashboard](apps/web/src/pages/Dashboard.tsx), [expiry behavior](docs/admin-plan-expiry-notices.md) |
| Missing-document email and support | A CA approves a checklist email; follow-up requires the signed-in desktop to be online with the firm's SMTP relay configured. The in-app assistant has offline help and separately opt-in online help; this is not a claim that every app feature is offline. | [Reminder workflow](docs/client-email-reminders.md), [support consent and limits](docs/SUPPORT-BOT.md) |
| Admin and release connection | The portal and desktop use the same approved-release endpoint. The portal download is off by default; drafts are not offered to customers, and neither a Git push nor a GitHub prerelease publishes a release to customers. The desktop offers an update rather than silently installing it. | [Admin controls](docs/ADMIN-FIRM-OPERATIONS.md), [release connection](docs/PUBLISHED-RELEASE-CONNECTION.md), [release endpoint](supabase/functions/latest-release/index.ts) |

### Reported results, not release proof

- [Stage gates](STAGES.md) record historical fixture completion, not an exact-commit Windows test.
- The [synthetic factory checkpoint](ANTARDOC_TESTING_CHECKPOINT.json) records its own branch and source commit. Generated or graded counts are not an independent accuracy result, and are not attributable to the reference above.
- The [December 11 review handoff](docs/2026-12-11-review-handoff.md) records synthetic Linux evidence for the 400/401 file boundary, repeated imports, and several export evidence paths. Its individual results belong to the branch and environment cited there.
- The [Windows workflow](.github/workflows/build-installer.yml) can run tests on a manually selected review branch; its packaging job requires `main` and passing tests. It records an **unsigned** candidate checksum and does not upload, sign, or publish the candidate.

### Remaining gaps and owners

| Owner | What still needs a recorded result |
|---|---|
| Darshan | Carry the exact-commit CI evidence above forward only for that commit. For the candidate selected for release, record the signed artifact version, SHA-256 **after signing**, signer validation and clean Windows first launch, sign-in, import/export and upgrade with the existing test library. Use the [release gate](docs/verified-installer-release.md) and [Windows checks](docs/WINDOWS-RELEASE-READINESS.md). |
| Darshan | Measure large-folder and resume behavior on Windows and field-level accuracy for independent noisy/mixed documents. Retain separate generated, graded and field-verified counts. |
| Benny | Verify hosted staging with synthetic firms: desktop/portal usage agreement after reconnect and rollover, changes to paid-through dates, reminder approval, relay acceptance vs delivery and cancellation when files arrive. |
| Benny and Darshan | Verify staging offers the same signed update on the portal and an older desktop; test withdrawal and recovery before approving any release. Freeze legal publication and customer installer downloads until their separate reviews are complete. |

For the next review, update the reference, the exact run/artifact evidence and the open gaps together. A green build, fixture count or GitHub branch alone must not be described as signed-Windows or hosted-staging validation.
