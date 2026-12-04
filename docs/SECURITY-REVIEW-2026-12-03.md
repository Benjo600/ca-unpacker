# Security Review — Trust Boundaries of the Offline Desktop App (2026-12-03)

## Scope

The app parses client financial documents locally. It touches the internet only for
licence/auth (Supabase) and self-updates. Reviewed: credential/token storage and session
handling, licence validation, archive expansion, the update/install chain, the pywebview
JS bridge and `caunpacker://` protocol handler, and any path where client data could
leave the machine.

## Method

Read-only code review (no changes made). Files read in full or in relevant part:
`apps/engine/{auth,auth_config,license,archives,safety,updates,settings,pdf_passwords,pipeline}.py`,
`apps/engine/library.py`, `apps/desktop/{app,protocol,updater}.py`,
`apps/config.json`, `installer/ca-unpacker.iss`, plus targeted searches for network
use across `apps/` and the relevant test suites (`test_archives.py`, `test_updates.py`,
`test_auth.py`, stage-gate tests). No dynamic testing was run (loaded machine, read-only
task); every claim below is from reading code, and unverified items are listed at the end.

## Findings

### HIGH

**H-1. Dev licence keys and the sign-in gate are controlled by a user-settable environment variable.**
Evidence: `apps/engine/license.py:57-58` (`_dev_mode()` = `CA_UNPACKER_DEV == "1"`),
`:147-148` (`PRO-TEST`/`STARTER-TEST` accepted when dev), `:170-171`
(`assert_can_ingest` skips the cloud-auth requirement when dev).
Impact: on any normal (frozen) install, a user can run `setx CA_UNPACKER_DEV 1`,
activate `PRO-TEST`, and get Pro (unlimited files) with no payment and no sign-in.
The `sys.frozen` check exists (`:64`) but the dev-mode bypass is evaluated first.
Fix: dev/test keys and the sign-in bypass must require *not frozen* (or a build-time
flag compiled into the dev binary only), e.g. `return not getattr(sys, "frozen", False)
and os.environ.get(...) == "1"`; also log/warn when dev mode is active.

### MEDIUM

**M-1. Archive cache: expansion trusts a `.complete` marker and is keyed only by a truncated hash.**
Evidence: `apps/engine/archives.py:100-108` (directory = `sha256(archive)[:16]`, i.e. 64-bit,
under `%TEMP%\ca-unpacker-archives`), `:280-297` (if `<dir>\.complete` exists, the files
already present are returned as the archive's contents with no verification),
`:335-350` (import-time `_cleanup_cache()` `shutil.rmtree`s old child dirs).
Impact: (a) a directory pre-created by other software under the same user's TEMP — with
the right hash name and a `.complete` marker — supplies arbitrary files that are treated
as the archive's documents and ingested; `iterdir()`/`is_file()` follow symlinks, so
even a symlink can pull in an arbitrary file outside the cache. (b) If the cache base
is a junction, `mkdir(exist_ok=True)` and the import-time `rmtree` operate on the
junction target (older Pythons' `shutil.rmtree` follows directory junctions — data
destruction outside TEMP). Cross-user poisoning is normally blocked because
`tempfile.gettempdir()` is per-user (`%LOCALAPPDATA%\Temp` ACLs), so the practical
threat is same-user malware and elevated/shared-temp setups — but the design should
not rely on that.
Fix: expand into a per-process staging dir and atomically rename it to the hash name;
store a manifest (member names + sizes + SHA-256s) in `.complete` and verify on reuse;
refuse to expand if the target or base is a symlink/junction; check `is_symlink()`/
`isjunction()` on each cached path before returning it; do not rmtree at import.

**M-2. Update chain has no independent signature; trust rests on TLS to Supabase.**
Evidence: `apps/engine/updates.py:37-41` (approved-host allowlist), `:170-235`
(manifest parsed and validated), `apps/desktop/app.py:357-365` + `updates.py:256-279`
(manifest cached in `update_cache.json` inside the per-user library).
Impact: the manifest and its checksum come from the same party that serves the binary
(Supabase edge function); there is no pinned signing key and no Authenticode check.
A compromised Supabase project/edge function — or same-user tampering with
`update_cache.json` (the cache is re-validated but self-consistent: attacker sets
their own GitHub-repo release URL, which passes the `github.com` /
`*.githubusercontent.com` allowlist, plus a matching hash) — yields silent install of
an arbitrary EXE with the helper re-verifying only the attacker-chosen hash
(`apps/desktop/updater.py:67-81`).
Fix: sign release manifests with a pinned ed25519/minisign key and verify before use;
additionally verify the installer's Authenticode publisher certificate before running it;
consider pinning the release repo in the allowlist.

**M-3. Token "encryption" at rest is obfuscation, not protection.** —
**Status (4 Dec 2026): closed on Windows.** Access and refresh tokens (and any
secret through `encrypt_for_storage`) are now protected with
`CryptProtectData`/`CryptUnprotectData` in user scope and marked `dpapi:`;
the fingerprint+salt Fernet key remains as the fallback on non-Windows machines
and for reading ciphertext written by older builds, so an existing library
keeps working and is upgraded as it is read. A copied `settings.json` alone no
longer recovers a session.
Evidence: `apps/engine/auth.py:84-93` — Fernet key = SHA-256(device fingerprint + salt),
and the salt is stored in the same `settings.json` next to the ciphertext
(`apps/engine/settings.py:17-18`; fingerprint inputs are machine properties).
Impact: anyone who can read `%LOCALAPPDATA%\CAUnpacker\settings.json` (disk image,
cloud-sync misconfiguration, same-user malware) can recompute the key and recover the
Supabase access/refresh tokens.
Fix: protect tokens with Windows DPAPI (`CryptProtectData`, user scope) — or at minimum
bind the key to something not stored beside the ciphertext. Low practical urgency
because it already requires the attacker to have the user's file access, but the
in-code claim "encrypted at rest" overstates it.

**M-4. The JS bridge accepts arbitrary filesystem paths from the web layer.** —
**Status (4 Dec 2026): closed for reading paths.** The shell now records every
path it hands out itself (dialog results in `pick_files`/`pick_folder`,
`take_drop_paths` for native drops, and the output-folder dialog) and
`start_dump`/`analyse_folder` accept only those paths or their contents;
anything else is refused with a plain reason and nothing is imported. The gate
is pinned by `test_path_provenance.py` (7 tests). `set_output_folder` still
accepts a typed path by design — the setup screen lets the user type an output
folder, and the value is a write destination guarded by `set_output_root`
validation; it is not a file-read primitive. The residual risk is therefore
write-placement, not arbitrary read.
Evidence: `apps/desktop/app.py:1516` (`analyse_folder(path)` reads any directory),
`:1601-1615` (`start_dump(period_id, paths)` ingests any path list),
`:1474` (`set_output_folder(path)` writes packs under any writable folder).
Paths normally come from native dialogs or drag-drop, but the bridge does not check
provenance. Impact: this is the pivot for any future XSS or injection in the local UI
(`apps/ui/index.html` loads only local scripts — verified, no remote content): chosen
files would be parsed into the library and read back through `get_file_preview` /
`get_extracted_record`, giving an injected page arbitrary file read of the machine.
No execution path found (`os.startfile` at `:1897-1901` is used only on internally
derived pack/stored-file paths).
Fix: have the shell record dialog/drop results server-side (Python side) and let
`start_dump`/`analyse_folder` accept only IDs referencing them; or validate paths
against the last user-picked roots.

### LOW

**L-1. Plaintext token file for deep-link handoff.**
Evidence: `apps/desktop/app.py:2268-2289` — the full callback URL (access + refresh
tokens in the fragment) is written unencrypted to
`<library>\pending_auth_callback.url` and deleted only when consumed; a crashed or
killed primary instance leaves the tokens on disk in the clear.
Fix: delete aggressively (write consumed flag first), or store only the essential
params encrypted, and clear the file at startup before polling.

**L-2. Deep-link login CSRF / token injection.** — **Status (4 Dec 2026):
closed.** `handle_auth_callback` now accepts only the exact shape the web app
builds (`caunpacker://auth/callback`, trailing slash tolerated); any other
scheme, host or path is refused before a token is read, and the session state
is unchanged. Pinned by tests in `test_auth_api_contract.py`. The display email
decoded from the token payload is documented as an unverified display hint —
nothing is authorised by it, and a forged token dies at the first server call.
Evidence: `apps/desktop/app.py:910-935` — `handle_auth_callback` accepts any URL's
fragment/query tokens with no scheme-host validation (any `caunpacker://…` works);
any website can invoke the registered protocol handler (Windows shows a confirm).
`_email_from_jwt` (`apps/engine/auth.py:139-147`) trusts the unverified JWT payload
for display. Impact: a malicious page could sign the victim into the attacker's
account (quota usage, plan display); documents still never leave the machine because
all parsing is local. Fix: validate the URL shape (expected host/component), and treat
the display email as unverified.

**L-3. Windows reserved device names and trailing dots/spaces are not filtered in member names.**
Evidence: `apps/engine/archives.py:111-132` (`_safe_name` takes the base name but never
rejects `CON`, `NUL`, `AUX`, `COM1-9`, `LPT1-9` (with or without extension) and never
strips trailing dots/spaces). Impact: a member named `CON`/`CON.txt` makes Python open a
Win32 device (hang/garbage/error instead of a file); trailing dots/spaces are silently
stripped by Win32, so two distinct member names can collapse onto the same physical file
while the in-memory `used` set thinks they differ, and a `.gz` inner name like `CON`
reaches the same code (`:239-263`). Fix: reject reserved device names (also with any
extension) and strip trailing dots/spaces before the collision loop.

**L-4. Non-constant-time secret comparisons (informational in practice).** —
**Status (4 Dec 2026): done.** The digest comparisons in
`apps/desktop/updater.py` and `apps/engine/updates.py` now use
`hmac.compare_digest`, which costs nothing and removes the "informational"
asterisk.
Evidence: `apps/desktop/updater.py:78` and `apps/engine/updates.py:560` compare SHA-256
digests with `!=`; licence keys use dict membership (`apps/engine/license.py:147`).
No comparison pits a real secret against attacker-chosen input where timing is
observable, so no concrete exploit; noted for completeness. Optional: use
`hmac.compare_digest` for the checksums anyway.

### INFORMATIONAL

- **Heartbeat sends machine metadata**: `device_label` = computer hostname and a
  device-fingerprint hash go to Supabase on sign-in (`apps/engine/auth.py:507-524`).
  Not document data; make sure the privacy notice mentions it.
- **Client-side quota enforcement is spoofable** by editing `settings.json`
  (offline counters, `license_files_used`, 7-day offline grace in
  `auth.py:527-547`, `license.py:164-201`). Inherent to offline licensing;
  accepted risk, but keep server-side `record-usage` as the source of truth.
- **Legacy plaintext access tokens are re-encrypted on first read**
  (`auth.py:119-136`) — good upgrade behaviour.
- **HKCU protocol registration** (`protocol.py:44-91`, mirrored in
  `installer/ca-unpacker.iss:46-48`) can be pre-empted by other per-user software
  until the app next runs; the app re-registers at every startup, which self-heals.

## Checked and found sound

- **No HTTP, ever**: every network endpoint is HTTPS (`apps/config.json`,
  `auth_config.py` enforces nothing about scheme, but shipped values and tests
  assert `https://` — `test_auth_config.py:108,144`). Dev defaults point at
  localhost only.
- **Document data does not leave the machine**: network calls exist only in
  `auth.py` (auth/quota/heartbeat) and `updates.py` (update check/download).
  `_reject_document_keys` (`auth.py:42-58, 690-696`) rejects any request body
  containing document-like keys as a guardrail. OCR is local (Tesseract/RapidOCR,
  `ocr.py:606` "Never uploads"); Firecrawl AnyDoc is in-process; parsers contain no
  network imports, enforced by gate tests (`test_stage6_parser.py:168-169`,
  `test_stage9_stage10_gate.py:19`, `recon_engine.py:155`).
- **Updates**: HTTPS-only, port 443, no embedded credentials, host allowlist
  re-applied on every redirect hop, 5-hop cap (`updates.py:139-161, 564-593`);
  size + SHA-256 verified during download (`:531-561`) and again by the helper
  immediately before running (`updater.py:67-81`); helper refuses installers outside
  `%LOCALAPPDATA%\CAUnpacker\updates` (`:44-56`); install is frozen-only
  (`app.py:557-558`); `subprocess` calls are argument lists, no shell.
- **Archives**: flat single-directory naming from the member's base name — `../`,
  absolute paths and directories cannot escape; tar symlinks/hardlinks/devices skipped
  (`member.isfile()`), zip entries read as plain content (symlink metadata never
  honoured); entry cap (200), per-member cap (100 MB) and total cap (400 MB)
  enforced while streaming, so declared sizes cannot lie; password-protected and
  nested-archive members refused; document ZIPs (OOXML/ODF) never shredded; corrupt
  archives fail loudly and stay in the import list. Tests cover zip-slip, bombs,
  duplicate names and tar links (`test_archives.py:97-215`).
- **Session handling**: logout clears the local session even if server revocation
  fails (`auth.py:352-366`); refresh clears the session only on an explicit 400/401,
  never on transient errors (`:369-422`); password reset never reveals whether an
  address is registered (`:267-278`); error messages avoid user enumeration.
- **safety.py**: snapshot/trash IDs validated against traversal (`:56-60`), sources
  guarded against copying the safety area into itself (`:104-121`), restore is
  transactional with rollback (`:364-459`).
- **Bridge surface**: `open_*` browser methods are stubbed out (`app.py:829-835`);
  update payloads expose no paths/tokens (`:342-354`); `os.startfile` is only ever
  given internally derived pack/stored-file paths.

## Could not verify

- Whether Inno Setup installs any elevation/ACL behaviour beyond the HKCU protocol
  keys (only `ca-unpacker.iss` reviewed; nothing suspicious found in it).
- Python version pinned in `.venv`, which determines whether `shutil.rmtree` follows
  junctions (relevant to M-1b); the hazard is real on 3.11 and earlier at minimum.
- That no other installed software re-registers `caunpacker://` — out of scope.
- No dynamic/pentest testing was performed; findings are from code reading only.

## Status (4 Dec 2026)

- **H-1 — fixed** (`16869c8`). Dev keys and the sign-in bypass now require an unfrozen build.
- **M-1 — fixed**. Expansion happens in a private staging folder and is published with one
  rename; `.complete` is a JSON manifest of names, sizes and SHA-256s (verified by streaming
  hash on every reuse), so a pre-created or tampered cache folder is discarded and rebuilt
  instead of being believed. Cache entries are keyed by the full digest, a symlink or
  junction is detected on the base, the entry and every returned file
  (`st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT`), and deletion walks the tree itself,
  removing a link as a link so a planted junction cannot redirect it. The import-time
  cleanup is gone; `cleanup_cache()` is explicit, narrow (only cache-key and staging names
  directly under the base) and rate-limited inside `expand_paths` (once per 6 hours).
  Tests: `test_archives.py` — prepared cache folder, planted manifest, tampered file, extra
  file, junction inside an entry, cleanup through a junction.
- **L-3 — fixed**. `_sanitise` rejects `CON`/`PRN`/`AUX`/`NUL`/`COM1-9`/`LPT1-9` with or
  without an extension and strips trailing dots and spaces before the duplicate-name loop,
  so `statement.csv`, `statement.csv ` and `statement.csv.` stay three separate files; the
  `.gz` inner name goes through the same rule. Rejected members are reported in `skipped`.
- Open: M-2 (updater signing — needs a key decision), M-3, M-4, L-1, L-2, L-4.
