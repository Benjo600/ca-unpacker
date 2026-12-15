# Windows release evidence (no production access needed)

## Repeatable local fixture gate

Use the pinned dependencies and run the dedicated fixtures and the existing
bank, balance and image tests on Windows:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest apps/engine/tests/test_windows_release_readiness.py apps/engine/tests/test_image_quality.py apps/engine/tests/test_stage3_bank.py apps/engine/tests/test_bank_trust.py -q
python -m pytest apps -q
```

The inputs are generated. The fixtures include a known native amount, an
encrypted native PDF, an encrypted scanned PDF, a local folder junction, and
standalone images with good and deliberately poor recognition. The PDFium
scan test verifies the password and in-memory rendering path with a stubbed OCR
engine; it does not measure real-world recognition. The Tesseract check runs
the installed engine when available. The bank tests check amounts, missing
rows, and evidence-backed totals on known statements. Do not commit a real
client's files or export the workstation's live library as evidence.

For a packaged Windows smoke test, generate the
[synthetic import kit](WINDOWS-IMPORT-SMOKE-KIT.md): a native bank statement,
password-protected native PDF and scan, a clear photo, and a deliberately
unreadable scan. Record per file: known row count, wrong
amounts, missed rows, source evidence that opens, whether poor images were held
out, and whether opening + credits - debits agrees with stated closing. No known
wrong figures or skipped rows may pass silently. Verify warning text is visible
and that the flagged values can be traced back to the source page. Record the
Windows version, artifact version/hash, and OCR engine alongside the result.

## No-publish criteria

- On a clean Windows VM verify the installer Authenticode status is `Valid`
  and the signer's thumbprint matches the explicitly configured trusted signer.
  Repeat on the exact bytes intended for release. An unsigned build or checksum
  match alone is not a pass.
- Use a separate staging project and only synthetic firms. On staging, exercise
  installing over the previous version, signing in, reopening existing packs,
  and exporting a fixture. Ensure signature validation stays enabled.
- Take a VM snapshot before testing the update. Verify that withdrawing the
  release stops new offers. Withdrawal does **not** downgrade installed copies;
  exercise recovery with a signed, higher-version corrective build that keeps
  the test library intact. A VM revert is for the test, not a customer rollback.
- Pilot using designated test machines (or staging accounts/installations) before
  broad publication. The current release service has one published version and
  does not implement production pilot cohorts. Do not use production publication
  as a pilot switch.
- Record results for all the above before promoting. Local fixture success is
  not a clean-Windows installer, update, or rollback result.

## Compare two unsigned builds

The local batch script writes `dist/CAUnpacker-Build-Receipt.json`. The CI build
job puts the same receipt format in its run summary without uploading an EXE.
Compare the source commit separately, then compare the app version, Python and
platform, resolved package versions, Inno compiler fingerprint, and recipe-file
fingerprints before comparing candidate bytes. CI computes an app version from
its run number, so a local build with a different version is not a byte-for-byte
reproduction test. The receipt covers selected inputs, not the full Windows
image or installed compiler files. It is neither a signature nor proof of a
reproducible build; keep signing and clean-machine verification separate.

## Windows reproducibility verified locally (2026-12-15)

On Microsoft Windows 11 Home Single Language build 26300 (AMD64) with Python
3.13.17, PyInstaller 6.22.3 and Inno Setup 6.7.4, two clean runs of
`build_installer.bat` from the same commit and application version 0.11.0
produced **byte-identical** `dist/CAUnpacker-Setup.exe`:

- Size: `192,670,660` bytes
- SHA-256: `3eb8b6455d861ee6ed63d302345a48b2df58f3f8a2969e98b1b5c6228d4b5d64`

The build script and Windows CI now pin `PYTHONHASHSEED=0` and derive
`SOURCE_DATE_EPOCH` from the source commit time; the Inno Setup script sets
`TimeStampsInUTC=yes` and uses the `notimestamp` flag on bundled files; the
integrity manifest's `generated_at` uses `SOURCE_DATE_EPOCH` when supplied; and
the build receipt fingerprints `build_installer.bat` and the workflow in
addition to the previous recipe files. This is an **unsigned local candidate**
verification only: publishing still requires the trusted signing key,
Authenticode publisher signature, clean-machine launch/upgrade evidence and
hosted staging checks listed above. Do not distribute this local candidate.
