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

The script produces **`dist\CAUnpacker-Setup.exe`**, an unsigned test candidate, and **`dist\CAUnpacker-Windows.zip`**, a convenience archive containing that same installer. Neither is approved for customer distribution.

## Development and release status

- The [development stage-gate guide](STAGES.md) records all ten stages as complete on fixtures, including reconciliation, licensing and firm-ready workflows. Passing fixtures is not Windows release sign-off.
- The [Windows installer workflow](.github/workflows/build-installer.yml) tests and builds unsigned candidates. It does not upload installers or publish releases. At the reviewed source baseline (`c5cc31b`), GitHub showed no Windows workflow run for that exact commit. Check the exact revision being shipped; don't assume another commit's result applies.
- Before distributing an installer, follow the [Windows signing and release gate](docs/verified-installer-release.md): verify the signed candidate and install/update behavior on clean Windows, and record the exact approved version, commit and post-signing checksum. The [customer download and desktop update workflow](docs/PUBLISHED-RELEASE-CONNECTION.md) uses that approved release.
