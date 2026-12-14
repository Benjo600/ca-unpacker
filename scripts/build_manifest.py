"""Generate and sign the installed-bundle integrity manifest.

Run after PyInstaller has produced ``dist\\CAUnpacker`` (``build_installer.bat``
does this). The manifest is written into ``dist\\CAUnpacker\\integrity`` and the
installer copies it last, so an interrupted upgrade fails closed.

Signing key: 32 bytes of hex (an Ed25519 seed) supplied at build time through
``CAUNPACKER_MANIFEST_KEY_HEX`` or ``--key-file``. The key is never written to
the bundle, the repository or any customer machine. Without it the manifest is
written unsigned, which is only acceptable while no trust anchor is pinned:
once ``apps/engine/integrity.py`` lists a trusted key, this script refuses.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from apps.engine import integrity  # noqa: E402
from apps.version import APP_VERSION  # noqa: E402

EXCLUDED_SUFFIXES = (".pdb", ".log", ".tmp")
EXCLUDED_PREFIXES = ("unins",)


def _read_key(key_file: str | None) -> str:
    if key_file:
        return Path(key_file).read_text(encoding="utf-8").strip()
    return os.environ.get("CAUNPACKER_MANIFEST_KEY_HEX", "").strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="dist/CAUnpacker", help="built bundle root")
    parser.add_argument("--version", default=APP_VERSION)
    parser.add_argument(
        "--key-id",
        default=os.environ.get("CAUNPACKER_MANIFEST_KEY_ID", "").strip(),
        help="identifier the app maps to its pinned public key",
    )
    parser.add_argument("--key-file", default=None, help="file holding 32 hex bytes")
    args = parser.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"Bundle root not found: {root}", file=sys.stderr)
        return 1

    key_hex = _read_key(args.key_file)
    if not key_hex and integrity.TRUSTED_MANIFEST_KEYS:
        print(
            "Refusing to build an unsigned manifest: this source pins a trusted "
            "signing key, so an unsigned bundle would be refused at startup.",
            file=sys.stderr,
        )
        return 1
    if not key_hex:
        print(
            "No signing key supplied (CAUNPACKER_MANIFEST_KEY_HEX or --key-file).\n"
            "Writing an UNSIGNED manifest. This bundle must never be released "
            "once a trust anchor is pinned.",
            file=sys.stderr,
        )

    exclude = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name.endswith(EXCLUDED_SUFFIXES) or name.startswith(EXCLUDED_PREFIXES):
            exclude.append(path.relative_to(root).as_posix())

    manifest = integrity.build_manifest(
        root, app_version=args.version, key_id=args.key_id or "unprovisioned",
        exclude=exclude,
    )
    if not manifest["files"]:
        print("Refusing to write an empty manifest.", file=sys.stderr)
        return 1

    if key_hex:
        integrity.write_manifest(root, manifest, private_key_hex=key_hex)
        signed = "signed"
    else:
        directory = root / integrity.MANIFEST_DIR
        directory.mkdir(parents=True, exist_ok=True)
        (directory / integrity.MANIFEST_NAME).write_bytes(
            integrity.canonical_manifest_bytes(manifest)
        )
        stale = directory / integrity.SIGNATURE_NAME
        if stale.exists():
            stale.unlink()
        signed = "UNSIGNED"

    mandatory = sum(1 for f in manifest["files"] if f["category"] == "mandatory")
    print(
        f"Integrity manifest: {len(manifest['files'])} files "
        f"({mandatory} mandatory), version {args.version}, {signed}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
