"""Integrity gate for the installed desktop application.

Verification of a real bundle takes tens of seconds (8,923 files / 1.17 GB
measured at ~25 s on a Windows laptop), so hashing runs on a background thread
while the window opens. Document processing is what waits: the import, pack,
reconciliation and restore entry points refuse to run until the check has
finished and passed.

Response (see ``docs/INTEGRITY-PROTECTION-DESIGN.md``):

* ``ok``            - processing allowed.
* ``unconfigured``  - release signing is not provisioned yet; allowed and logged.
* ``development``   - not a frozen build; allowed.
* anything else     - processing refused with a clear message; the event is logged.

Recovery is to run the approved installer again; no customer data lives in the
program folder, so a reinstall never touches the library, packs or exports.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from apps.engine import integrity

_log = logging.getLogger(__name__)

BLOCKED_HEADLINE = (
    "CA Unpacker could not verify its own program files, so it will not open "
    "or process any documents."
)
BLOCKED_ADVICE = (
    "Close the app and install the approved CA Unpacker installer again over the "
    "existing installation. Your client files, packs and exports are not stored "
    "with the program and will not be changed by that reinstall.\n\n"
    "If this keeps happening, send the copyable details below to support."
)
STILL_CHECKING = (
    "CA Unpacker is still checking its own program files. Try again in a moment."
)

_result: integrity.IntegrityResult | None = None
_ready = threading.Event()
_started = False
_runtime_rechecked = False
_lock = threading.Lock()


def check_startup_integrity(
    *,
    frozen: bool | None = None,
    app_version: str | None = None,
    root: Path | None = None,
    trusted_keys=None,
    deadline_seconds: float = 240.0,
    min_mandatory: int = integrity.MIN_MANDATORY_ENTRIES,
) -> integrity.IntegrityResult:
    """Verify the installed program once. Safe to call directly in tests."""
    if frozen is None:
        frozen = integrity.running_in_frozen_build()
    if not frozen:
        return integrity.IntegrityResult(
            ok=True, status=integrity.DEVELOPMENT,
            detail="development run is not verified",
        )
    if app_version is None:
        from apps.version import APP_VERSION

        app_version = APP_VERSION
    root_path = Path(root) if root else integrity.install_root()
    result = integrity.verify_installation(
        root_path,
        trusted_keys=trusted_keys,
        app_version=app_version,
        deadline_seconds=deadline_seconds,
        min_mandatory=min_mandatory,
    )
    if result.status == integrity.UNCONFIGURED:
        _log.warning(
            "Application integrity signing is not provisioned; this build is unverified."
        )
    elif not result.ok:
        _log.error(
            "Application integrity verification failed (%s): %s",
            result.status,
            integrity.describe_result(result),
        )
    return result


def start_background_check(**kwargs) -> None:
    """Begin verification without blocking the window from opening."""
    global _started

    def work() -> None:
        global _result
        try:
            outcome = check_startup_integrity(**kwargs)
        except Exception as exc:  # an unexpected failure must fail closed
            _log.exception("Integrity check raised an unexpected error")
            outcome = integrity.IntegrityResult(
                ok=False, status="error", detail=f"integrity check error: {exc}"
            )
        with _lock:
            _result = outcome
        _ready.set()

    with _lock:
        _started = True
    threading.Thread(target=work, name="integrity-check", daemon=True).start()


def wait_ready(timeout_seconds: float = 120.0) -> integrity.IntegrityResult | None:
    """Wait for the background check. ``None`` means it has not finished."""
    _ready.wait(max(0.0, float(timeout_seconds)))
    with _lock:
        return _result


def verification_refusal(timeout_seconds: float = 120.0) -> str:
    """A message when processing must not start, otherwise an empty string."""
    if _ready.is_set():
        result = wait_ready(0)
    elif not _started and not integrity.running_in_frozen_build():
        # Development runs and tests have no installed bundle to verify. A
        # started (or failed) check in this process is still respected.
        return ""
    else:
        result = wait_ready(timeout_seconds)
    if result is None:
        return STILL_CHECKING
    if result.blocked:
        return blocking_message(result)
    return ""


def recheck_runtime(*, force: bool = False, **kwargs) -> str:
    """Re-hash the installed program before high-value actions.

    Startup verification alone cannot catch a file replaced while the app is
    open. This runs once per session before the first document action (which
    includes the first pack export) and with ``force=True`` before every update
    install. Development and unsigned/unprovisioned builds keep their existing
    non-blocking behaviour.
    """
    global _runtime_rechecked, _result
    frozen = kwargs.get("frozen")
    if frozen is None:
        frozen = integrity.running_in_frozen_build()
    if not frozen:
        return ""
    with _lock:
        if _runtime_rechecked and not force:
            return ""
    try:
        outcome = check_startup_integrity(**kwargs)
    except Exception as exc:  # fail closed, never trust a failed re-check
        _log.exception("Runtime integrity re-check raised an unexpected error")
        outcome = integrity.IntegrityResult(
            ok=False, status="error", detail=f"integrity check error: {exc}"
        )
    with _lock:
        _result = outcome
        _runtime_rechecked = True
        _ready.set()
    if outcome.blocked:
        return blocking_message(outcome)
    return ""


def blocking_message(result: integrity.IntegrityResult) -> str:
    """The dialog text for a failed check. Never includes absolute paths."""
    summary = integrity.describe_result(result, limit=3)
    return f"{BLOCKED_HEADLINE}\n\n{summary}\n\n{BLOCKED_ADVICE}"


def reset_for_tests() -> None:
    global _result, _started, _runtime_rechecked
    with _lock:
        _result = None
        _started = False
        _runtime_rechecked = False
    _ready.clear()
