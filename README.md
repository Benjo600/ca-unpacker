# CA Unpacker

CA Unpacker is a Windows desktop app that turns a client's bank statements, invoices, GST returns and books exports into Excel packs. Document processing stays on the PC. Sign-in, device details and usage counts can sync with the service.

## Install on Windows (accountants and bookkeepers)

The public landing page in this source tree currently marks the verified Windows installer as pending. Don't use an unsigned candidate, a source ZIP or an older release as a substitute for an approved installer.

When a verified version is published:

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

## Capability and release evidence (reviewed 2026-12-10)

**Reference:** `main` at [`4e2141ae72e518a939add1bb2c145a93d9fc8701`](https://github.com/Benjo600/ca-unpacker/commit/4e2141ae72e518a939add1bb2c145a93d9fc8701). Every source claim below is scoped to that revision. **Build: none verified for this revision.** The [exact-commit Windows run](https://github.com/Benjo600/ca-unpacker/actions/runs/48077288754) failed at checkout. Dependency installation, Python and UI tests, and the installer build were skipped. This is not evidence of an app crash or a passing Windows build.

### Confirmed in source, not in a packaged Windows app

| Area | What the reviewed source provides | Evidence |
|---|---|---|
| Bank and document processing | Local bank statement, invoice, GST and books workflows; scan/OCR and source-review paths are part of the workflow. A supported path is not proof of accuracy on every statement layout or scan. | [Stage gates](STAGES.md), [Windows fixture and real-machine checks](docs/WINDOWS-RELEASE-READINESS.md) |
| Client file review | A default-profession selector and a per-period checklist for profiled clients; distinguishes verified, attached and missing evidence. File presence alone is not a completed review. | [Settings selector](apps/ui/default-profession.js), [file review](docs/FILE-REVIEW.md) |
| Reconciliation | One client period at a time: GSTR-2B vs invoices or register, invoices vs register, and bank vs Tally vouchers with the required inputs. Does not write to source records. | [Supported comparisons](docs/RECONCILIATION.md) |
| Account, plans and usage | Direct desktop sign-in and account usage reporting; admin-set paid-through date drives expiry notices in the portal and desktop. Expiry notices do not renew, charge or suspend accounts. | [Customer dashboard](apps/web/src/pages/Dashboard.tsx), [expiry behavior](docs/admin-plan-expiry-notices.md) |
| Missing-document email | A CA approves a checklist email; a conditional follow-up needs the signed-in desktop to be open and online and a configured firm SMTP relay. | [Reminder workflow and setup](docs/client-email-reminders.md) |
| Admin and release connection | Admin manages firm plans and one current approved release; older desktop copies and the signed-in portal use the approved release feed. Portal downloads are off by default; no silent installation or automatic publication on push. | [Admin controls](docs/ADMIN-FIRM-OPERATIONS.md), [release connection](docs/PUBLISHED-RELEASE-CONNECTION.md) |

### Reported results, not release proof

- [Stage gates](STAGES.md) record fixture completion for the ten development stages. That is a historical report, not a test execution on this revision.
- The [synthetic factory checkpoint](ANTARDOC_TESTING_CHECKPOINT.json) reports the `darshan-branch` grading programme; its named source commit and the later low-resolution fix are recorded separately there. Those generated/graded figures are not independent field-verification counts or signed-installer results. Do not transfer those results to `main` or a packaged build.

### Remaining gaps and owners

| Owner | What still needs a recorded result |
|---|---|
| Darshan | Prove exact-commit Windows checkout, tests and installer build. Record the artifact version, SHA-256 **after signing**, signer validation and clean Windows first launch, sign-in, import/export and upgrade with the existing test library. Use the [release gate](docs/verified-installer-release.md) and [Windows checks](docs/WINDOWS-RELEASE-READINESS.md). |
| Darshan | Measure large-folder and resume behavior on Windows and field-level accuracy for independent noisy/mixed documents. Retain separate generated, graded and field-verified counts. |
| Benny | Verify hosted staging with synthetic firms: desktop/portal usage agreement after reconnect and rollover, changes to paid-through dates, reminder approval, relay acceptance vs delivery and cancellation when files arrive. |
| Benny and Darshan | Verify staging offers the same signed update on the portal and an older desktop; test withdrawal and recovery before approving any release. Freeze legal publication and customer installer downloads until their separate reviews are complete. |

For the next review, update the reference, the exact run/artifact evidence and the open gaps together. A green build, fixture count or GitHub branch alone must not be described as signed-Windows or hosted-staging validation.
