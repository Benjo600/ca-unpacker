"""Application file-integrity verification.

See ``docs/INTEGRITY-PROTECTION-DESIGN.md``. The installed program is described
by a signed JSON manifest of relative path, size and SHA-256. Verification
fails closed: an absent manifest, an unverifiable signature, a version that does
not match, or any missing/altered mandatory file is reported as a failure, never
as "nothing to check".

Runtime data (logs, caches, the library, generated packs) is deliberately *not*
part of the inventory: the manifest is built from the shipped bundle, so files
created after installation can never become mandatory.

Limitation, stated plainly: this detects accidental corruption and unsophisticated
tampering. Someone with administrator rights on the machine can patch this module
itself. It is tamper-*evident*, not tamper-proof.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping

MANIFEST_SCHEMA = 1
MANIFEST_DIR = "integrity"
MANIFEST_NAME = "manifest.json"
SIGNATURE_NAME = "manifest.sig"

CATEGORY_MANDATORY = "mandatory"
CATEGORY_OPTIONAL = "optional"
_CATEGORIES = frozenset({CATEGORY_MANDATORY, CATEGORY_OPTIONAL})

# Runtime locations (design categories 3 and 4). They may live beside the
# program on a misconfigured machine, and must never be inventoried as program
# code: hashing customer documents would both slow startup and make client data
# the target of an integrity failure.
RUNTIME_EXCLUDED_DIRS = frozenset(
    {"library", "packs", "exports", "logs", "updates", "test-dump"}
)
RUNTIME_EXCLUDED_SUFFIXES = (".log", ".tmp", ".pdb")

# A signed manifest from a real build lists far more. This guards against a
# build mistake publishing an almost-empty inventory. Tests may lower it.
MIN_MANDATORY_ENTRIES = 25

# Reviewed trust anchors, ``key_id -> 64 hex characters`` of an Ed25519 public
# key. Deliberately empty until the release owner provisions a signing identity;
# while it is empty verification reports "unconfigured" and the desktop records
# that instead of blocking (no customer lockout on an unsigned build).
TRUSTED_MANIFEST_KEYS: Mapping[str, str] = {}

_CHUNK = 1024 * 1024
_MAX_PROBLEMS = 50

# status values
OK = "ok"
UNCONFIGURED = "unconfigured"
DEVELOPMENT = "development"
MANIFEST_MISSING = "manifest_missing"
SIGNATURE_MISSING = "signature_missing"
SIGNATURE_INVALID = "signature_invalid"
MANIFEST_INVALID = "manifest_invalid"
VERSION_MISMATCH = "version_mismatch"
FILE_MISSING = "file_missing"
FILE_MODIFIED = "file_modified"
TIMEOUT = "timeout"

_PROBLEM_STATUSES = (FILE_MISSING, FILE_MODIFIED)


@dataclass(frozen=True)
class IntegrityProblem:
    path: str
    category: str
    status: str
    expected_sha256: str = ""
    actual_sha256: str = ""


@dataclass
class IntegrityResult:
    ok: bool
    status: str
    checked_files: int = 0
    problems: list[IntegrityProblem] = field(default_factory=list)
    duration_seconds: float = 0.0
    detail: str = ""

    @property
    def blocked(self) -> bool:
        """Whether normal processing must not continue."""
        return self.status not in (OK, UNCONFIGURED, DEVELOPMENT)


def default_manifest_path(root: Path) -> Path:
    return Path(root) / MANIFEST_DIR / MANIFEST_NAME


def default_signature_path(root: Path) -> Path:
    return Path(root) / MANIFEST_DIR / SIGNATURE_NAME


def sha256_file(path: Path, *, deadline: float | None = None) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError("integrity check exceeded its time budget")
    return digest.hexdigest()


def canonical_manifest_bytes(manifest: Mapping) -> bytes:
    """The exact bytes that are signed and written to disk."""
    return json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sign_manifest(manifest: Mapping, private_key_hex: str) -> bytes:
    """Return a detached Ed25519 signature over the canonical manifest bytes."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    raw = bytes.fromhex(private_key_hex.strip())
    if len(raw) != 32:
        raise ValueError("the signing key must be 32 bytes of hex (an Ed25519 seed)")
    key = Ed25519PrivateKey.from_private_bytes(raw)
    signature = key.sign(canonical_manifest_bytes(manifest))
    # Proves the seed is usable and the public half is well formed.
    key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return signature


def public_key_hex(private_key_hex: str) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex.strip()))
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def verify_manifest_signature(
    manifest_bytes: bytes, signature: bytes, trusted_keys: Mapping[str, str]
) -> str:
    """Return the matching key id, or an empty string when nothing matches."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        payload = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return ""
    key_id = payload.get("key_id") if isinstance(payload, dict) else None
    if not isinstance(key_id, str):
        return ""
    pinned = trusted_keys.get(key_id, "")
    try:
        pinned_bytes = bytes.fromhex(pinned)
    except (TypeError, ValueError):
        return ""
    if len(pinned_bytes) != 32:
        return ""
    try:
        Ed25519PublicKey.from_public_bytes(pinned_bytes).verify(signature, manifest_bytes)
    except (InvalidSignature, ValueError):
        return ""
    return key_id


def _safe_relative(raw: object) -> str | None:
    """Accept only a plain relative POSIX-style path inside the install."""
    if not isinstance(raw, str) or not raw or len(raw) > 512:
        return None
    if raw.startswith("/") or raw.startswith("\\") or "\\" in raw:
        return None
    if ":" in raw:  # drive letters and stream names
        return None
    parts = raw.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return raw


def _inside(root: Path, relative: str) -> Path | None:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT) or stat.S_ISLNK(info.st_mode)


def _validate_manifest(
    payload: object, *, min_mandatory: int
) -> tuple[dict, list[dict], str]:
    """Return (manifest, entries, error). ``error`` is empty when valid."""
    if not isinstance(payload, dict):
        return {}, [], "the manifest is not an object"
    if payload.get("schema") != MANIFEST_SCHEMA:
        return {}, [], "unsupported manifest schema"
    app_version = payload.get("app_version")
    if not isinstance(app_version, str) or not app_version:
        return {}, [], "the manifest has no application version"
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        return {}, [], "the manifest lists no files"

    entries: list[dict] = []
    seen: set[str] = set()
    mandatory = 0
    for raw in files:
        if not isinstance(raw, dict):
            return {}, [], "a manifest entry is not an object"
        relative = _safe_relative(raw.get("path"))
        if relative is None:
            return {}, [], "a manifest entry has an unsafe path"
        folded = relative.casefold()
        if folded in seen:
            return {}, [], "the manifest lists a path twice"
        seen.add(folded)
        digest = raw.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            return {}, [], "a manifest entry has no SHA-256"
        try:
            int(digest, 16)
        except ValueError:
            return {}, [], "a manifest entry has an invalid SHA-256"
        size = raw.get("size")
        if not isinstance(size, int) or size < 0:
            return {}, [], "a manifest entry has no size"
        category = raw.get("category", CATEGORY_MANDATORY)
        if category not in _CATEGORIES:
            return {}, [], "a manifest entry has an unknown category"
        if category == CATEGORY_MANDATORY:
            mandatory += 1
        entries.append(
            {
                "path": relative,
                "sha256": digest.lower(),
                "size": size,
                "category": category,
            }
        )
    if mandatory < min_mandatory:
        return {}, [], "the manifest protects too few mandatory files"
    return payload, entries, ""


def verify_installation(
    root: Path,
    *,
    trusted_keys: Mapping[str, str] | None = None,
    app_version: str | None = None,
    manifest_path: Path | None = None,
    signature_path: Path | None = None,
    deadline_seconds: float = 120.0,
    min_mandatory: int = MIN_MANDATORY_ENTRIES,
) -> IntegrityResult:
    """Verify the installed program against its signed manifest.

    ``app_version`` is the running version. When supplied, a manifest written
    for another version is refused: a half-upgraded tree must not be trusted.
    """
    started = time.monotonic()
    deadline = started + float(deadline_seconds)
    keys = TRUSTED_MANIFEST_KEYS if trusted_keys is None else trusted_keys
    root = Path(root).resolve()
    manifest_file = Path(manifest_path) if manifest_path else default_manifest_path(root)
    signature_file = (
        Path(signature_path) if signature_path else default_signature_path(root)
    )

    def done(status: str, *, problems=None, checked: int = 0, detail: str = ""):
        return IntegrityResult(
            ok=status == OK,
            status=status,
            checked_files=checked,
            problems=list(problems or [])[:_MAX_PROBLEMS],
            duration_seconds=round(time.monotonic() - started, 3),
            detail=detail,
        )

    if not keys:
        return done(UNCONFIGURED, detail="no signing trust anchor is configured")
    if not manifest_file.is_file():
        return done(MANIFEST_MISSING, detail="integrity manifest is absent")
    if not signature_file.is_file():
        return done(SIGNATURE_MISSING, detail="integrity signature is absent")

    manifest_bytes = manifest_file.read_bytes()
    signature = signature_file.read_bytes()
    if not verify_manifest_signature(manifest_bytes, signature, keys):
        return done(SIGNATURE_INVALID, detail="manifest signature did not verify")

    try:
        payload = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return done(MANIFEST_INVALID, detail="manifest is not valid JSON")
    manifest, entries, error = _validate_manifest(payload, min_mandatory=min_mandatory)
    if error:
        return done(MANIFEST_INVALID, detail=error)
    if app_version and manifest.get("app_version") != app_version:
        return done(
            VERSION_MISMATCH,
            detail="manifest version differs from the running application",
        )

    problems: list[IntegrityProblem] = []
    checked = 0
    for entry in entries:
        if time.monotonic() >= deadline:
            return done(TIMEOUT, problems=problems, checked=checked,
                        detail="integrity check exceeded its time budget")
        relative = entry["path"]
        path = _inside(root, relative)
        if path is None or _is_reparse_point(path):
            problems.append(
                IntegrityProblem(relative, entry["category"], FILE_MISSING,
                                 expected_sha256=entry["sha256"])
            )
            continue
        try:
            info = path.stat()
        except OSError:
            info = None
        if info is None or not stat.S_ISREG(info.st_mode):
            if entry["category"] == CATEGORY_MANDATORY:
                problems.append(
                    IntegrityProblem(relative, entry["category"], FILE_MISSING,
                                     expected_sha256=entry["sha256"])
                )
            continue
        checked += 1
        if info.st_size != entry["size"]:
            problems.append(
                IntegrityProblem(relative, entry["category"], FILE_MODIFIED,
                                 expected_sha256=entry["sha256"])
            )
            continue
        try:
            actual = sha256_file(path, deadline=deadline)
        except TimeoutError:
            return done(TIMEOUT, problems=problems, checked=checked,
                        detail="integrity check exceeded its time budget")
        except OSError:
            if entry["category"] == CATEGORY_MANDATORY:
                problems.append(
                    IntegrityProblem(relative, entry["category"], FILE_MISSING,
                                     expected_sha256=entry["sha256"])
                )
            continue
        if actual != entry["sha256"]:
            problems.append(
                IntegrityProblem(relative, entry["category"], FILE_MODIFIED,
                                 expected_sha256=entry["sha256"], actual_sha256=actual)
            )

    if problems:
        first = problems[0]
        return done(first.status, problems=problems, checked=checked,
                    detail=f"{len(problems)} protected file(s) failed verification")
    return done(OK, checked=checked)


def describe_result(result: IntegrityResult, limit: int = 3) -> str:
    """Short, safe text for a dialog or log line. Never includes full paths."""
    if result.status == OK:
        return f"Verified {result.checked_files} program files."
    if result.status == UNCONFIGURED:
        return "Integrity signing is not configured for this build."
    names = [problem.path for problem in result.problems[:limit]]
    listed = ", ".join(names)
    if result.problems:
        return f"{result.detail}: {listed}"
    return result.detail or result.status


def build_manifest(
    root: Path,
    *,
    app_version: str,
    key_id: str,
    optional: Iterable[str] = (),
    exclude: Iterable[str] = (),
) -> dict:
    """Inventory a built bundle. Used by ``scripts/build_manifest.py``."""
    root = Path(root).resolve()
    optional_set = {str(item).replace("\\", "/") for item in optional}
    exclude_set = {str(item).replace("\\", "/") for item in exclude}
    entries: list[dict] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or _is_reparse_point(path):
            continue
        relative = path.relative_to(root).as_posix()
        first = relative.split("/")[0]
        if first == MANIFEST_DIR or first in RUNTIME_EXCLUDED_DIRS:
            continue
        if relative.lower().endswith(RUNTIME_EXCLUDED_SUFFIXES):
            continue
        if relative in exclude_set:
            continue
        category = CATEGORY_OPTIONAL if relative in optional_set else CATEGORY_MANDATORY
        entries.append(
            {
                "path": relative,
                "sha256": sha256_file(path),
                "size": path.stat().st_size,
                "category": category,
            }
        )
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    try:
        moment = int(epoch) if epoch else time.time()
    except ValueError:
        moment = time.time()
    return {
        "schema": MANIFEST_SCHEMA,
        "app_version": app_version,
        "key_id": key_id,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment)),
        "files": entries,
    }


def write_manifest(
    root: Path,
    manifest: Mapping,
    *,
    private_key_hex: str | None = None,
) -> Path:
    """Write manifest and signature. Refuses to write an unsigned manifest."""
    if not private_key_hex:
        raise ValueError("refusing to write a manifest without a signing key")
    directory = Path(root) / MANIFEST_DIR
    directory.mkdir(parents=True, exist_ok=True)
    payload = canonical_manifest_bytes(manifest)
    signature = sign_manifest(manifest, private_key_hex)
    (directory / MANIFEST_NAME).write_bytes(payload)
    (directory / SIGNATURE_NAME).write_bytes(signature)
    return directory / MANIFEST_NAME


def file_sha256(path: Path) -> str:
    return sha256_file(path, deadline=None)


def running_in_frozen_build() -> bool:
    import sys

    return bool(getattr(sys, "frozen", False))


def install_root() -> Path:
    import sys

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


__all__ = [
    "OK",
    "UNCONFIGURED",
    "MANIFEST_MISSING",
    "SIGNATURE_MISSING",
    "SIGNATURE_INVALID",
    "MANIFEST_INVALID",
    "VERSION_MISMATCH",
    "FILE_MISSING",
    "FILE_MODIFIED",
    "TIMEOUT",
    "MIN_MANDATORY_ENTRIES",
    "TRUSTED_MANIFEST_KEYS",
    "IntegrityProblem",
    "IntegrityResult",
    "build_manifest",
    "canonical_manifest_bytes",
    "default_manifest_path",
    "default_signature_path",
    "describe_result",
    "install_root",
    "public_key_hex",
    "running_in_frozen_build",
    "sha256_file",
    "sign_manifest",
    "verify_installation",
    "verify_manifest_signature",
    "write_manifest",
]
