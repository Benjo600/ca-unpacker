# Antar Doc overnight recap | December 16–17, 2026 (IST)

## What changed

- Duplicate-only imports now reuse a valid existing export instead of rebuilding it. Retrying ten duplicates dropped from 26.47 seconds to 0.17 seconds without increasing usage.
- Supported bank-statement CSV and single-sheet XLSX files now import alongside PDFs. The importer checks running balances and preserves source-row references.
- Damaged PDFs are marked **Needs Review** with re-add guidance and kept out of exports.
- Also merged fixes for Windows worker detection, restore status, first sign-in on a new workspace, and mismatched React versions in the portal.

## What passed

- Before merging: 2,149 Windows Python tests passed; 12 skipped. The web build and 80 web tests passed.
- After merging to [`661cb4e`](https://github.com/Benjo600/ca-unpacker/commit/661cb4e8e0eb8c524a0a8f940a93ac0b676511d1): the same 95-input stress run took 43.37 seconds, down from 59.76 seconds. It processed 80 valid inputs, flagged 5 damaged PDFs and 5 missing inputs, and skipped 5 duplicates. All 38 focused regression tests passed.
- The [Windows CI build and installer smoke test](https://github.com/Benjo600/ca-unpacker/actions/runs/49897395634) and [security workflow](https://github.com/Benjo600/ca-unpacker/actions/runs/49897396021) passed on main.

## Release status

A separate unsigned internal Windows installer (0.11.0) was built from the same commit. Its packaged app passed synthetic reconciliation, backup, and recovery checks. The exact installer was not run over an existing installation. No production deployment, public installer, or automatic update was published.
