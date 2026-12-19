from __future__ import annotations

import json
import hashlib
import logging
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import secrets
import webbrowser
from uuid import uuid4
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse

import webview
from sqlalchemy import func

from apps.desktop import updater
from apps.desktop.integrity_gate import (
    recheck_runtime,
    start_background_check,
    verification_refusal,
)
from apps.desktop.protocol import ensure_registered
from apps.engine import export_notice, updates
from apps.engine.clients import (
    create_client,
    delete_client,
    get_client,
    list_clients,
    set_client_tolerances,
    update_client_identity,
    update_client_profile,
)
from apps.engine.currency import currency_options
from apps.engine.dashboard import get_dashboard as dashboard_state
from apps.engine.db import (
    Client,
    ExtractedRow,
    Period,
    ReconException,
    ReconMatch,
    ReconRun,
    StoredFile,
    get_engine,
    get_session,
    reset_engine,
)
from apps.engine.firm import get_firm, save_firm
from apps.engine.kinds import KIND_LABELS, KINDS
from apps.engine import auth
from apps.engine.support import assistant as support_assistant
from apps.engine.support import remote as support_remote
from apps.engine.support import store as support_store
from apps.engine.auth_config import CA_UNPACKER_AUTH_URL
from apps.engine.license import activate_key, assert_can_ingest, get_license_status, _require_cloud_auth
from apps.desktop.workspace_access import (
    OWNER_KEY, VERIFY_KEY, enforce_workspace_on_bridge, status_fields,
    workspace_access as local_workspace_access,
)
from apps.engine.library import (
    get_library_path,
    init_library,
    resolve_storage_key,
)
from apps.engine.recon_datasets import reconciliation_workspace
from apps.engine.recon_service import (
    accept_match as recon_accept_match,
    add_exception_note as recon_add_exception_note,
    add_match_note as recon_add_match_note,
    cancel_run as recon_cancel_run,
    compare_runs as recon_compare_runs,
    control_centre as recon_control_centre,
    get_exception_detail as recon_exception_detail,
    get_exceptions as recon_exceptions,
    get_match_detail as recon_match_detail,
    get_run as recon_get_run,
    get_run_rows as recon_run_rows,
    list_rule_sets as recon_rule_sets,
    list_runs as recon_list_runs,
    manual_match as recon_manual_match,
    recon_filter_options as recon_filter_options_service,
    record_pack_marker as recon_record_pack_marker,
    reject_match as recon_reject_match,
    rerun as recon_rerun,
    run_audit as recon_run_audit,
    save_rule_set as recon_save_rule_set,
    start_reconciliation as recon_start,
    unmatch as recon_unmatch,
    update_exception as recon_update_exception,
)
from apps.engine.recon_workflows import (
    run_reconciliation as run_recon_workflow,
)
from apps.engine.reports import list_reports as report_packs
from apps.engine import decisions
from apps.engine.settings import (
    EXPORT_SHARING_GUIDANCE,
    get_default_profession,
    get_last_import_folder,
    get_output_root,
    is_export_warning_acknowledged,
    load_settings,
    output_writes_outside_library,
    pack_export_warning_required,
    save_settings,
    get_snapshot_retention_days,
    get_ui_location,
    is_guide_dismissed,
    path_sync_warnings,
    save_ui_location,
    set_default_profession,
    set_guide_dismissed,
    set_last_import_folder,
    set_output_root,
    set_snapshot_retention_days,
)
from apps.engine.periods import (
    create_period,
    delete_period,
    get_period,
    list_periods,
    set_period_tolerances,
    suggested_period_label,
)
from apps.engine.pdf_passwords import (
    get_file_password,
    set_file_password as store_file_password,
)
from apps.engine.private_staging import cleanup_stale
from apps.engine.privacy_logs import diagnostic
from apps.engine.profiles import profession_options, profile_options
from apps.engine.preview import preview_file as build_preview, source_file_path
from apps.engine import recovery_key
from apps.engine.wipe import wipe_all
from apps.version import APP_VERSION

if TYPE_CHECKING:  # annotations only; the dataclass stays behind its function
    from apps.engine.dump import IntakePreflight

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Deferred engine entry points
#
# Creating the window and answering the first ``get_state`` need the database
# and nothing else. Everything below reaches the parse pipeline, an Excel
# writer or the reconciliation exporters — and behind them openpyxl, numpy and a
# PDF engine, which together cost about five seconds of import time on a cold
# machine. A CA who has not dropped a file yet should not pay for any of it.
#
# The names stay in this module (rather than being imported inside each method)
# because the window's tests and the update gate use them as seams: patching
# ``apps.desktop.app.start_job`` must still stop the work from starting.
# ---------------------------------------------------------------------------


def fail_job(job_id: int, message: str) -> None:
    from apps.engine.dump import fail_job as run

    run(job_id, message)


def get_job(job_id: int) -> dict | None:
    from apps.engine.dump import get_job as read

    return read(job_id)


def ingest_paths(job_id: int, paths: list[str], *, zip_selections=None) -> dict:
    from apps.engine.dump import ingest_paths as run

    return run(job_id, paths, zip_selections=zip_selections) if zip_selections else run(job_id, paths)


def list_period_files(period_id: int) -> list[dict]:
    from apps.engine.dump import list_period_files as read

    return read(period_id)


def override_kind(file_id: int, kind: str) -> dict:
    from apps.engine.dump import override_kind as run

    return run(file_id, kind)


def preflight_paths(raw_paths: list[str]) -> IntakePreflight:
    from apps.engine.dump import preflight_paths as run

    return run(raw_paths)


def reconcile_interrupted_work(grace_minutes: int = 0) -> int:
    from apps.engine.dump import reconcile_interrupted_work as run

    return run(grace_minutes)


_resume_thread_lock = threading.Lock()
_resume_thread_running = False


def resume_interrupted_imports() -> list[int]:
    from apps.engine.dump import resume_interrupted_imports as run

    return run()


def _resume_interrupted_in_background() -> bool:
    """Schedule interrupted imports; return False if scheduling can be retried."""
    global _resume_thread_running
    try:
        from apps.engine.dump import pending_resume_job_ids

        if not pending_resume_job_ids():
            return True
    except Exception as exc:
        _log.warning("Could not inspect interrupted imports (%s)", type(exc).__name__)
        return False
    with _resume_thread_lock:
        if _resume_thread_running:
            return True
        _resume_thread_running = True

    def work() -> None:
        global _resume_thread_running
        try:
            resume_interrupted_imports()
        except Exception as exc:  # noqa: BLE001 - startup recovery must not crash the app
            _log.warning("Could not resume interrupted imports (%s)", type(exc).__name__)
        finally:
            with _resume_thread_lock:
                _resume_thread_running = False

    try:
        threading.Thread(target=work, daemon=True).start()
    except Exception as exc:
        # A system under resource pressure may briefly refuse a new thread.
        # Leave the durable plan untouched and let the next workspace read retry.
        with _resume_thread_lock:
            _resume_thread_running = False
        _log.warning("Could not start interrupted-import recovery (%s)", type(exc).__name__)
        return False
    return True


def reparse_period(period_id: int, job_id: int | None = None) -> dict:
    from apps.engine.dump import reparse_period as run

    return run(period_id, job_id)


def set_file_currency(file_id: int, code: str | None) -> dict:
    from apps.engine.dump import set_file_currency as run

    return run(file_id, code)


def start_job(period_id: int) -> dict:
    from apps.engine.dump import start_job as run

    return run(period_id)


def get_period_pack(period_id: int) -> dict | None:
    from apps.engine.pipeline import get_period_pack as read

    return read(period_id)


def get_period_preview(period_id: int, limit: int = 8) -> dict:
    from apps.engine.pipeline import get_period_preview as read

    return read(period_id, limit)


def get_source_crop(file_id: int, page: int, bbox: str | None) -> dict:
    from apps.engine.pipeline import get_source_crop as read

    return read(file_id, page, bbox)


def list_pack_versions(period_id: int) -> list[dict]:
    from apps.engine.pipeline import list_pack_versions as read

    return read(period_id)


def open_pack_folder(period_id: int) -> str:
    from apps.engine.pipeline import open_pack_folder as run

    return run(period_id)


def open_pack_path(period_id: int, key: str | None = None) -> str:
    from apps.engine.pipeline import open_pack_path as run

    return run(period_id, key)


def restore_pack_version(period_id: int, snapshot_id: str) -> dict:
    from apps.engine.pipeline import restore_pack_version as run

    return run(period_id, snapshot_id)


def remove_period_file(file_id: int) -> dict:
    from apps.engine.removal import remove_period_file as run

    return run(file_id)


def remove_duplicate_files(period_id: int) -> dict:
    from apps.engine.removal import remove_duplicate_files as run

    return run(period_id)


def export_reconciliation(run_id: int) -> dict:
    from apps.engine.recon_report import export_reconciliation as run

    return run(run_id)


def write_exceptions_workbook(
    path: Path,
    *,
    client_name: str,
    period_label: str,
    recon: dict,
    firm: str = "",
    export_id: str | None = None,
) -> Path:
    from apps.engine.recon_exports import write_exceptions_workbook as run

    return run(
        path,
        client_name=client_name,
        period_label=period_label,
        recon=recon,
        firm=firm,
        export_id=export_id,
    )


def write_audit_summary(
    path: Path,
    *,
    client_name: str,
    period_label: str,
    recon: dict,
    firm: str = "",
    export_id: str | None = None,
) -> Path:
    from apps.engine.recon_exports import write_audit_summary as run

    return run(
        path,
        client_name=client_name,
        period_label=period_label,
        recon=recon,
        firm=firm,
        export_id=export_id,
    )


_WINDOW: webview.Window | None = None
_SINGLE_INSTANCE_MUTEX_NAME = "Global\\CAUnpackerSingleInstance"
_mutex_handle: int | None = None

# Job admission and library reset share a gate. Register workers before
# releasing it so a reset cannot observe a job midway through admission.
_job_threads: set[threading.Thread] = set()
_job_threads_lock = threading.RLock()

_UPDATE_HELPER_NAME = "CAUnpackerUpdater.exe"
_UPDATE_MANIFEST_FIELDS = (
    "version",
    "title",
    "release_notes",
    "installer_url",
    "installer_sha256",
    "installer_size",
    "mandatory",
    "published_at",
    "minimum_supported_version",
)

_CHECK_FAILED_MESSAGE = (
    "Could not check for updates. Check your internet connection and try again."
)
_DOWNLOAD_FAILED_MESSAGE = (
    "Could not download the update. Check your internet connection and try again."
)
_CANCELLED_NOTE = "Update download cancelled."
_NOTHING_TO_DOWNLOAD = "There is no update ready to download."
_NO_DOWNLOAD_RUNNING = "No update download is running."
_NOT_DOWNLOADED = "The update has not been downloaded yet."
_UPDATE_BUSY = "An update task is already running. Wait for it to finish."
_DEV_MODE_MESSAGE = (
    "Updates install only in the packaged CA Unpacker app, not in a development copy."
)
_HELPER_MISSING = (
    "The update helper is missing from this installation. Reinstall CA Unpacker."
)
_DAMAGED_INSTALLER = "The downloaded update is damaged. Download it again."
_LAUNCH_FAILED = "Could not start the update helper. CA Unpacker is still open."
_UPDATE_READ_FAILED = "Could not read the update status."


class UpdateRefused(Exception):
    """A user-facing refusal that leaves the stored update state unchanged."""


def _copy_update_state(state: updates.UpdateState) -> updates.UpdateState:
    return updates.UpdateState(
        status=state.status,
        version=state.version,
        title=state.title,
        notes=state.notes,
        mandatory=bool(state.mandatory),
        progress=float(state.progress),
        error=state.error,
        downloaded_path=state.downloaded_path,
        installer_sha256=state.installer_sha256,
        installer_size=int(state.installer_size),
        checked_at=state.checked_at,
    )


def _present_check_state(state: updates.UpdateState) -> updates.UpdateState:
    """A check that failed must not reach the panel looking like "up to date".

    The engine reports a transient network failure as ``idle`` carrying a
    reason, because its other callers only read ``available``. The panel has no
    such field: an idle update state hides the card, so the only honest thing
    to show is a failure the person can retry. Only the reason and the attempt
    time survive: an older cached release title would read as this check's
    answer.
    """
    if state.status != "idle" or not state.error:
        return state
    return updates.UpdateState(
        status="error",
        title="Could not check for updates",
        error=state.error,
        checked_at=state.checked_at,
    )


def _update_payload(state: updates.UpdateState) -> dict:
    """The only update shape the web view ever sees: no paths, tokens or cache."""

    return {
        "status": state.status,
        "version": state.version,
        "title": state.title,
        "notes": state.notes,
        "mandatory": bool(state.mandatory),
        "progress": float(state.progress),
        "error": state.error,
        "available": bool(state.available),
    }


def _manifest_from_cache(cache: dict) -> updates.ReleaseManifest | None:
    entry = cache.get("manifest") if isinstance(cache, dict) else None
    if not isinstance(entry, dict):
        return None
    values = {key: entry[key] for key in _UPDATE_MANIFEST_FIELDS if key in entry}
    try:
        return updates.ReleaseManifest(**values)
    except TypeError:
        return None


class UpdateController:
    """One process-wide update state machine driven by a single worker thread.

    Every state change happens under ``self._lock``; long work (network check,
    download, helper launch) runs outside it. Repeated calls while a worker is
    busy return the current state instead of starting a second worker.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = updates.UpdateState()
        self._manifest: updates.ReleaseManifest | None = None
        self._installer: Path | None = None
        self._worker: threading.Thread | None = None
        self._cancel: threading.Event | None = None
        self._busy = False

    # -- reading ---------------------------------------------------------

    def snapshot(self) -> updates.UpdateState:
        with self._lock:
            return _copy_update_state(self._state)

    def wait_idle(self, timeout: float = 10.0) -> bool:
        worker = self._worker
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout)
        with self._lock:
            return not self._busy

    # -- checking --------------------------------------------------------

    def check(self, force: bool = False) -> updates.UpdateState:
        with self._lock:
            if self._busy:
                return _copy_update_state(self._state)
            previous = self._state
            self._state = updates.UpdateState(
                status="checking",
                version=previous.version,
                title=previous.title,
                notes=previous.notes,
                mandatory=bool(previous.mandatory),
            )
            self._busy = True
            self._worker = threading.Thread(
                target=self._run_check,
                args=(bool(force),),
                name="update-check",
                daemon=True,
            )
            self._worker.start()
            return _copy_update_state(self._state)

    def _run_check(self, force: bool) -> None:
        try:
            state = updates.check_for_update(force=force)
            manifest = None
            if state.status == "available":
                manifest = _manifest_from_cache(updates.load_update_cache())
        except ValueError as exc:
            state = updates.UpdateState(status="error", error=str(exc))
            manifest = None
        except Exception:
            state = updates.UpdateState(status="error", error=_CHECK_FAILED_MESSAGE)
            manifest = None
        state = _present_check_state(state)
        with self._lock:
            self._state = _copy_update_state(state)
            self._manifest = manifest
            self._installer = None
            self._cancel = None
            self._busy = False

    # -- downloading -----------------------------------------------------

    def download(self) -> updates.UpdateState:
        with self._lock:
            if self._busy:
                return _copy_update_state(self._state)
            if self._state.status != "available" or self._manifest is None:
                raise UpdateRefused(_NOTHING_TO_DOWNLOAD)
            self._busy = True
            self._cancel = threading.Event()
            self._state = _copy_update_state(self._state)
            self._state.status = "downloading"
            self._state.progress = 0.0
            self._state.error = ""
            self._state.downloaded_path = None
            manifest = self._manifest
            cancel = self._cancel
            self._worker = threading.Thread(
                target=self._run_download,
                args=(manifest, cancel),
                name="update-download",
                daemon=True,
            )
            self._worker.start()
            return _copy_update_state(self._state)

    def _report_progress(self, fraction: float) -> None:
        try:
            value = max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            return
        with self._lock:
            if self._state.status == "downloading":
                self._state.progress = value

    def _run_download(
        self, manifest: updates.ReleaseManifest, cancel: threading.Event
    ) -> None:
        try:
            path = updates.download_update(
                manifest,
                progress_callback=self._report_progress,
                cancel_event=cancel,
            )
        except updates.UpdateCancelled:
            with self._lock:
                self._state = updates.UpdateState(
                    status="available",
                    version=manifest.version,
                    title=manifest.title,
                    notes=manifest.release_notes,
                    mandatory=bool(self._state.mandatory),
                    error=_CANCELLED_NOTE,
                    installer_sha256=manifest.installer_sha256,
                    installer_size=manifest.installer_size,
                )
                self._installer = None
        except ValueError as exc:
            with self._lock:
                self._state = updates.UpdateState(status="error", error=str(exc))
                self._installer = None
        except Exception:
            with self._lock:
                self._state = updates.UpdateState(
                    status="error", error=_DOWNLOAD_FAILED_MESSAGE
                )
                self._installer = None
        else:
            with self._lock:
                self._state = updates.UpdateState(
                    status="ready",
                    version=manifest.version,
                    title=manifest.title,
                    notes=manifest.release_notes,
                    mandatory=bool(self._state.mandatory),
                    progress=1.0,
                    installer_sha256=manifest.installer_sha256,
                    installer_size=manifest.installer_size,
                )
                self._installer = Path(path)
        finally:
            with self._lock:
                self._cancel = None
                self._busy = False

    def cancel_download(self) -> updates.UpdateState:
        with self._lock:
            if self._state.status != "downloading" or self._cancel is None:
                raise UpdateRefused(_NO_DOWNLOAD_RUNNING)
            self._cancel.set()
            return _copy_update_state(self._state)

    # -- installing ------------------------------------------------------

    def install(self, window=None) -> updates.UpdateState:
        with self._lock:
            if self._busy:
                raise UpdateRefused(_UPDATE_BUSY)
            state = _copy_update_state(self._state)
            manifest = self._manifest
            installer = self._installer
            if state.status != "ready" or manifest is None or installer is None:
                raise UpdateRefused(_NOT_DOWNLOADED)
            self._busy = True
        try:
            return self._run_install(manifest, installer, window)
        finally:
            with self._lock:
                self._busy = False

    def _run_install(
        self,
        manifest: updates.ReleaseManifest,
        installer: Path,
        window,
    ) -> updates.UpdateState:
        if not getattr(sys, "frozen", False):
            raise UpdateRefused(_DEV_MODE_MESSAGE)

        # Re-check the running install immediately before an update is handed
        # to the helper, not only once at startup.
        if recheck_runtime(force=True):
            raise UpdateRefused(
                "CA Unpacker could not verify its own program files, so the update "
                "was not installed. Reinstall the approved installer."
            )

        try:
            updater.verify_installer(
                installer, manifest.installer_size, manifest.installer_sha256
            )
        except (updater.UpdaterError, OSError):
            with self._lock:
                self._state = updates.UpdateState(
                    status="available",
                    version=manifest.version,
                    title=manifest.title,
                    notes=manifest.release_notes,
                    mandatory=bool(self._state.mandatory),
                    error=_DAMAGED_INSTALLER,
                    installer_sha256=manifest.installer_sha256,
                    installer_size=manifest.installer_size,
                )
                self._installer = None
            raise UpdateRefused(_DAMAGED_INSTALLER)

        try:
            updater.verify_publisher(installer)
        except updater.UpdaterError as exc:
            raise UpdateRefused(str(exc)) from exc

        helper_source = Path(sys.executable).resolve().parent / _UPDATE_HELPER_NAME
        if not helper_source.is_file():
            raise UpdateRefused(_HELPER_MISSING)
        from tempfile import mkdtemp

        helper_dir = None
        try:
            updater.verify_publisher(helper_source)
            helper_dir = Path(mkdtemp(prefix="verified-helper-", dir=installer.parent))
            helper_target = helper_dir / _UPDATE_HELPER_NAME
            shutil.copyfile(helper_source, helper_target)
            updater.verify_publisher(helper_target)
        except (OSError, updater.UpdaterError) as exc:
            if helper_dir is not None:
                shutil.rmtree(helper_dir, ignore_errors=True)
            raise UpdateRefused("Could not verify the update helper. Reinstall from a signed release.") from exc

        command = [
            str(helper_target),
            "--installer",
            str(installer),
            "--parent-pid",
            str(os.getpid()),
            "--app-exe",
            str(Path(sys.executable)),
            "--expected-version",
            manifest.version,
            "--expected-size",
            str(manifest.installer_size),
            "--expected-sha256",
            manifest.installer_sha256,
        ]
        try:
            process = subprocess.Popen(command, cwd=str(helper_target.parent))
        except OSError:
            shutil.rmtree(helper_target.parent, ignore_errors=True)
            raise UpdateRefused(_LAUNCH_FAILED)
        if process is None:
            shutil.rmtree(helper_target.parent, ignore_errors=True)
            raise UpdateRefused(_LAUNCH_FAILED)

        with self._lock:
            self._state = updates.UpdateState(
                status="installing",
                version=manifest.version,
                title=manifest.title,
                notes=manifest.release_notes,
                mandatory=bool(self._state.mandatory),
                progress=1.0,
                installer_sha256=manifest.installer_sha256,
                installer_size=manifest.installer_size,
            )
            result = _copy_update_state(self._state)

        # Only close the app once the helper is really running.
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass
        return result


_UPDATE_CONTROLLER: UpdateController | None = None
_UPDATE_CONTROLLER_LOCK = threading.Lock()


def update_controller() -> UpdateController:
    global _UPDATE_CONTROLLER
    if _UPDATE_CONTROLLER is None:
        with _UPDATE_CONTROLLER_LOCK:
            if _UPDATE_CONTROLLER is None:
                _UPDATE_CONTROLLER = UpdateController()
    return _UPDATE_CONTROLLER


def _update_response(state: updates.UpdateState) -> dict:
    payload = _update_payload(state)
    if state.status == "error" and state.error:
        return {"ok": False, "error": state.error, "update": payload}
    return {"ok": True, "update": payload}


def _update_refusal_response(message: str, state: updates.UpdateState) -> dict:
    return {"ok": False, "error": message, "update": _update_payload(state)}


def _schedule_startup_update_check() -> None:
    """One silent, non-blocking check once the window exists and the user is in."""

    def work() -> None:
        try:
            if not auth.get_auth_state().get("signed_in"):
                return
            update_controller().check()
        except Exception as exc:
            # Silent by design (nobody asked for this check), but an update
            # path that never runs must still leave a trace in the log.
            _log.warning("Startup update check failed: %s", exc)

    try:
        threading.Thread(
            target=work, name="update-startup-check", daemon=True
        ).start()
    except Exception as exc:
        _log.warning("Could not start the startup update check: %s", exc)


# The sign-in deep link has exactly one shape, the one the web app builds
# (apps/web/src/lib/admin.ts): the scheme plus the host "auth" and the path
# "/callback".  Windows hands the app any URL from any website once the
# protocol handler is registered, so a callback in any other shape is not ours
# and must not be turned into a session.
_AUTH_CALLBACK_SCHEME = "caunpacker"
_AUTH_CALLBACK_HOST = "auth"
_AUTH_CALLBACK_PATH = "/callback"
# Where a second launch parks a sign-in link for the running instance.
_PENDING_AUTH_CALLBACK_FILE = "pending_auth_callback.url"


def is_auth_callback_url(url: str) -> bool:
    parsed = urlparse(str(url or ""))
    if parsed.scheme != _AUTH_CALLBACK_SCHEME:
        return False
    if (parsed.netloc or "").lower() != _AUTH_CALLBACK_HOST:
        return False
    path = (parsed.path or "").rstrip("/")
    return path == _AUTH_CALLBACK_PATH


def extract_deep_link_url(argv: list[str] | None = None) -> str | None:
    args = argv if argv is not None else sys.argv
    for arg in args[1:]:
        text = str(arg)
        if text.startswith("caunpacker://"):
            return text
    return None


def _dialog_open():
    return getattr(webview, "FileDialog", None).OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG


def _dialog_folder():
    return getattr(webview, "FileDialog", None).FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG


def _dialog_save():
    return getattr(webview, "FileDialog", None).SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG


def _picker_start_dir() -> str:
    """Where a file or folder picker should open.

    Windows remembers the last folder per dialog, which was a test fixture
    directory on the build machine and can be anywhere on a CA's PC. Start at
    the output root (where the packs land), else the folder the last import
    came from, else the user's home.
    """
    output = get_output_root()
    if output is not None and output.exists():
        return str(output)
    last = get_last_import_folder()
    if last is not None:
        return str(last)
    return str(Path.home())


def _pick_paths(dialog_type, start: str, **options) -> list[str]:
    """Open one picker at *start*, tolerating older pywebview builds.

    ``directory`` only exists in newer pywebview releases; dropping it (and
    then ``allow_multiple``) keeps the dialog opening instead of raising
    TypeError on an older install.
    """
    last_error: Exception | None = None
    for attempt in ({"directory": start, **options}, dict(options), {}):
        try:
            return list(_WINDOW.create_file_dialog(dialog_type, **attempt) or [])
        except TypeError as exc:
            last_error = exc
            continue
    raise last_error if last_error is not None else TypeError("The picker could not open.")


def _first_picked(picked) -> str:
    """The first path a save dialog returned, across pywebview versions."""
    if not picked:
        return ""
    if isinstance(picked, str):
        return picked.strip()
    try:
        return str(picked[0]).strip()
    except (IndexError, TypeError):
        return ""


def _remember_import_folder(paths: list[str]) -> None:
    """Remember where an import came from, so the next picker starts there."""
    for raw in paths:
        path = Path(str(raw or "").strip())
        if not path.exists():
            continue
        folder = path if path.is_dir() else path.parent
        if not folder.exists():
            continue
        try:
            set_last_import_folder(folder)
        except OSError:
            # A read-only settings file must never stop the import itself.
            pass
        return


_MONTH_NUMBERS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _period_month_sort_key(period: Period) -> tuple:
    """Order months by the month they name, not by when the row was created."""
    parts = str(period.label or "").replace(",", " ").split()
    month = _MONTH_NUMBERS.get(parts[0][:3].lower()) if len(parts) == 2 else None
    year = parts[1] if len(parts) == 2 else ""
    try:
        stamp = period.created_at.timestamp() if period.created_at else 0.0
    except (AttributeError, OSError, ValueError):
        stamp = 0.0
    if month and year.isdigit() and len(year) == 4:
        return (1, int(year), month, stamp)
    return (0, 0, 0, stamp)


def _client_document_summary() -> dict[int, dict]:
    """Documents per client and the newest month, in two queries total.

    The client list shows a document count and a latest month for every row.
    Counting per row would be one query per client, which is what a practice
    with a hundred clients cannot afford.
    """
    session = get_session()
    try:
        counts = dict(
            session.query(Period.client_id, func.count(StoredFile.id))
            .outerjoin(StoredFile, StoredFile.period_id == Period.id)
            .group_by(Period.client_id)
            .all()
        )
        periods = session.query(Period).all()
    finally:
        session.close()

    summary: dict[int, dict] = {}
    newest: dict[int, tuple] = {}
    for period in periods:
        key = _period_month_sort_key(period)
        if period.client_id not in newest or key > newest[period.client_id]:
            newest[period.client_id] = key
            bucket = summary.setdefault(
                period.client_id, {"document_count": 0, "latest_period": ""}
            )
            bucket["latest_period"] = str(period.label or "")
    for client_id, count in counts.items():
        bucket = summary.setdefault(
            client_id, {"document_count": 0, "latest_period": ""}
        )
        bucket["document_count"] = int(count or 0)
    return summary


def _clients_payload() -> list[dict]:
    """list_clients() plus the two numbers the client table shows."""
    clients = list_clients()
    summary = _client_document_summary()
    for client in clients:
        info = summary.get(client["id"]) or {}
        client["document_count"] = int(info.get("document_count") or 0)
        client["latest_period"] = info.get("latest_period") or ""
    return clients


def _remembered_ids(entry: dict) -> tuple[int, int] | None:
    """The client and period a saved screen points at, or None if it is junk."""
    if not isinstance(entry, dict):
        return None
    ids: list[int] = []
    for key in ("clientId", "periodId"):
        raw = entry.get(key)
        if isinstance(raw, bool):
            return None
        if raw in (None, ""):
            ids.append(0)
            continue
        if not isinstance(raw, (int, float, str)):
            return None
        try:
            value = int(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        if value < 0 or value > 2**63 - 1:
            return None
        ids.append(value)
    return (ids[0], ids[1])


def _clear_remembered_screen() -> None:
    try:
        save_ui_location(None)
    except Exception:  # noqa: BLE001 - a bad remembered screen must not crash startup
        pass


def _live_ui_location(entry: dict | None) -> dict | None:
    """The remembered screen, only while the rows it names still exist.

    The pointer is saved on the way out, so deleting that client (or month)
    left it naming a row that was gone. Restoring it produced a red "Client was
    not found." on every launch, and a page reload could not clear it because
    the pointer was still saved. A pointer with nothing behind it is forgotten
    silently here instead of surfaced as an error. A legacy or hand-edited
    pointer with an out-of-range id is cleared instead of breaking the desk.
    """
    if not isinstance(entry, dict):
        return None
    ids = _remembered_ids(entry)
    if ids is None:
        _clear_remembered_screen()
        return None
    client_id, period_id = ids
    try:
        session = get_session()
        try:
            if client_id and session.get(Client, client_id) is None:
                stale = True
            elif period_id:
                period = session.get(Period, period_id)
                stale = period is None or bool(client_id and period.client_id != client_id)
            else:
                stale = False
        finally:
            session.close()
    except Exception:  # noqa: BLE001 - an unusable pointer must be forgotten, not crash
        _clear_remembered_screen()
        return None
    if not stale:
        return entry
    _clear_remembered_screen()
    return None


def _profile_extras(profile_json: str | None) -> dict:
    """The free-form extras in a client's profile_json.

    The column also carries ``books``, ``banks``, ``broker`` and ``notes``; the
    pack answers are stored beside them and must not remove any of them.
    """
    try:
        parsed = json.loads(profile_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _output_writes_outside_library() -> bool:
    """True when a chosen output folder sends packs outside the app library."""
    root = get_output_root()
    if root is None:
        return False
    try:
        return not export_notice._inside_library(root)
    except OSError:
        return True


def _pack_export_warning_required() -> bool:
    """The first external pack write shows the notice until it is acknowledged."""
    return _output_writes_outside_library() and not is_export_warning_acknowledged()


_RECON_META_KEYS = frozenset(
    {"workflow_id", "name", "client_id", "is_default", "notes", "config"}
)


def _strict_json_value(value) -> None:
    """Refuse values standard JSON cannot store (NaN, infinity, odd objects)."""
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise ValueError(
            "Reconciliation rules must use plain text, true/false and finite numbers."
        ) from None


def _reject_unknown_keys(mapping: dict, allowed: set[str]) -> None:
    if any(not isinstance(key, str) or key not in allowed for key in mapping):
        raise ValueError("That reconciliation rule setting is not recognised.")


_RECON_NUMERIC_KEYS = (
    "amount_tolerance",
    "date_tolerance_days",
    "reference_date_tolerance_days",
    "bank_date_tolerance_days",
    "fuzzy_date_tolerance_days",
    "review_threshold",
    "auto_accept_threshold",
    "max_allocation_items",
)


def _reject_non_finite_rule_strings(config: dict) -> None:
    """Numeric strings such as 'NaN'/'Infinity' must not become floats later."""
    values = [config.get(key) for key in _RECON_NUMERIC_KEYS if key in config]
    weights = config.get("weights")
    if isinstance(weights, dict):
        values.extend(weights.values())
    for value in values:
        if not isinstance(value, str):
            continue
        try:
            number = float(value.strip())
        except (TypeError, ValueError):
            continue
        if not math.isfinite(number):
            raise ValueError(
                "Reconciliation rules must use plain text, true/false and finite numbers."
            )


def _clean_recon_payload(payload) -> dict:
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError("Choose valid reconciliation rules.")
    from apps.engine.recon_engine import DEFAULT_RULES, normalise_rules

    rule_keys = set(DEFAULT_RULES)
    weight_keys = set(DEFAULT_RULES.get("weights") or {})
    clean: dict = {}
    if "config" in payload:
        _reject_unknown_keys(payload, set(_RECON_META_KEYS))
        config = payload.get("config")
        if config is None:
            config = {}
        if not isinstance(config, dict):
            raise ValueError("Choose valid reconciliation rules.")
        _reject_unknown_keys(config, rule_keys)
        if config.get("weights") is not None:
            weights = config.get("weights")
            if not isinstance(weights, dict):
                raise ValueError("Choose valid reconciliation weights.")
            _reject_unknown_keys(weights, weight_keys)
        _reject_non_finite_rule_strings(config)
        copied = {
            key: value
            for key, value in payload.items()
            if key not in ("config",) and key in _RECON_META_KEYS
        }
        copied["config"] = dict(config) if config else normalise_rules(DEFAULT_RULES)
        clean = copied
    else:
        _reject_unknown_keys(payload, set(_RECON_META_KEYS) | rule_keys)
        config = {key: value for key, value in payload.items() if key in rule_keys}
        if config.get("weights") is not None:
            weights = config.get("weights")
            if not isinstance(weights, dict):
                raise ValueError("Choose valid reconciliation weights.")
            _reject_unknown_keys(weights, weight_keys)
        _reject_non_finite_rule_strings(config)
        clean = {key: value for key, value in payload.items() if key in _RECON_META_KEYS}
        clean.pop("config", None)
        clean["config"] = dict(config) if config else normalise_rules(DEFAULT_RULES)
    _strict_json_value(clean)
    return clean


def _json_safe(value):
    """Return a strict-JSON-safe copy (legacy rows may still hold NaN)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)


def _support_payload(payload: dict | None, allowed: tuple[str, ...]) -> dict:
    """Reject anything the chat did not ask for, so the bridge stays narrow."""
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ValueError("Invalid request.")
    extra = set(payload) - set(allowed)
    if extra:
        raise ValueError("Invalid request.")
    return payload


_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
_UNSET = object()
_UI_LOCATION_KEYS = frozenset({"pane", "clientId", "periodId", "reconPeriodId"})
_UI_LOCATION_MAX_BYTES = 512
_ANSWER_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_PACK_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _clean_bridge_id(value) -> int | None:
    """A positive database id from a bridge argument, or None (never raises)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        key = value
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        try:
            key = int(value)
        except (OverflowError, ValueError):
            return None
    elif isinstance(value, str):
        text = value.strip()
        if not text or len(text) > 19 or not re.fullmatch(r"[+-]?\d+", text):
            return None
        try:
            key = int(text)
        except ValueError:
            return None
    else:
        return None
    if key <= 0 or key > 2**63 - 1:
        return None
    return key


def _clean_ui_location(entry: dict) -> dict:
    """Keep only a small, known screen pointer so settings.json cannot bloat."""
    if any(not isinstance(key, str) or key not in _UI_LOCATION_KEYS for key in entry):
        raise ValueError("That screen location was not understood.")
    cleaned: dict = {}
    for key, value in entry.items():
        if key == "pane":
            if not isinstance(value, str) or len(value) > 64:
                raise ValueError("That screen location was not understood.")
            cleaned[key] = value
        else:
            if isinstance(value, bool) or not isinstance(value, (int, str)):
                raise ValueError("That screen location was not understood.")
            if isinstance(value, str):
                text = value.strip()
                if len(text) > 19 or not re.fullmatch(r"\d+", text or "0"):
                    raise ValueError("That screen location was not understood.")
                parsed = int(text) if text else 0
                if parsed < 0 or parsed > 2**63 - 1:
                    raise ValueError("That screen location was not understood.")
                cleaned[key] = parsed
            else:
                if value < 0 or value > 2**63 - 1:
                    raise ValueError("That screen location was not understood.")
                cleaned[key] = value
    if len(json.dumps(cleaned, allow_nan=False).encode("utf-8")) > _UI_LOCATION_MAX_BYTES:
        raise ValueError("That screen location was too large to save.")
    return cleaned


def _clean_folder_answers(answers: object) -> dict:
    """Validate remembered folder-health answers so strict JSON always holds."""
    if not isinstance(answers, dict):
        raise ValueError("Those answers were not understood.")
    if len(answers) > 16:
        raise ValueError("Too many answers were sent. Answer the questions on this screen again.")
    cleaned: dict = {}
    for key, value in answers.items():
        if not isinstance(key, str) or not _ANSWER_KEY_RE.fullmatch(key):
            raise ValueError("Those answers were not understood.")
        if isinstance(value, bool) or value is None:
            cleaned[key] = value
        elif isinstance(value, str):
            if len(value) > 200:
                raise ValueError("Those answers were not understood.")
            cleaned[key] = value
        elif isinstance(value, int):
            if abs(value) > 10**12:
                raise ValueError("Those answers were not understood.")
            cleaned[key] = value
        elif isinstance(value, float):
            if not math.isfinite(value) or abs(value) > 10**15:
                raise ValueError("Those answers were not understood.")
            cleaned[key] = value
        else:
            raise ValueError("Those answers were not understood.")
    try:
        encoded = json.dumps(cleaned, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError):
        raise ValueError("Those answers were not understood.") from None
    if len(encoded) > 4096:
        raise ValueError("Those answers were too large to save.")
    # Only the three known folder-health answers can affect a rule pack; drop
    # unknown keys and out-of-choice values so saved profiles stay honest.
    try:
        from apps.engine.folder_health import sanitize_answers

        return sanitize_answers(cleaned)
    except Exception:  # noqa: BLE001 - conservative fallback keeps strict JSON
        fallback: dict = {}
        for key, allowed in (("scheme", ("regular", "composition")), ("entity", ("proprietor", "company"))):
            value = cleaned.get(key)
            if isinstance(value, str) and value.strip().lower() in allowed:
                fallback[key] = value.strip().lower()
        if isinstance(cleaned.get("cash"), bool):
            fallback["cash"] = cleaned["cash"]
        return fallback


def _remove_empty_dir(path: Path) -> None:
    """Remove a folder only when it is an empty, ordinary directory."""
    try:
        info = Path(path).lstat()
    except OSError:
        return
    if not stat.S_ISDIR(info.st_mode):
        return
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return
    try:
        next(Path(path).iterdir())
        return
    except StopIteration:
        pass
    except OSError:
        return
    try:
        Path(path).rmdir()
    except OSError:
        pass


_OPEN_RECON_EXCEPTION_STATUSES = {"open", "investigating", "assigned", "reopened"}
_RESOLVED_RECON_EXCEPTION_STATUSES = {
    "resolved",
    "approved",
    "timing_difference",
    "approved_adjustment",
    "closed",
}


def _recon_pack_target(period_id: int, row_key: str) -> dict | None:
    """Latest completed Recon Centre match behind a monthly-pack row, if any.

    Returns ``None`` when the period has no completed Recon Centre run (the
    legacy monthly-pack store keeps its old behaviour). Returns a dict with
    ``missing: True`` when the row key belongs to no current adapter row.
    """
    from apps.engine.recon_service import latest_pack_recon

    latest = latest_pack_recon(period_id)
    if latest is None:
        return None
    rows = latest.get("rows") or []
    index = next(
        (
            position
            for position, row in enumerate(rows)
            if isinstance(row, dict) and row.get("row_key") == row_key
        ),
        None,
    )
    if index is None:
        return {"missing": True, "latest": latest}
    run_id = _clean_bridge_id(latest.get("run_id"))
    if run_id is None:
        return {"missing": True, "latest": latest}
    session = get_session()
    try:
        run = session.get(ReconRun, run_id)
        if run is None or int(run.period_id) != int(period_id) or str(run.status or "") != "completed":
            return {"missing": True, "latest": latest}
        matches = (
            session.query(ReconMatch)
            .filter(ReconMatch.run_id == run.id, ReconMatch.is_superseded == 0)
            .order_by(ReconMatch.ordinal.asc(), ReconMatch.id.asc())
            .all()
        )
        if index >= len(matches):
            return {"missing": True, "latest": latest}
        match = matches[index]
        exceptions = (
            session.query(ReconException)
            .filter(ReconException.match_id == match.id)
            .order_by(ReconException.id.asc())
            .all()
        )
        try:
            left = json.loads(match.left_records_json or "[]")
        except (TypeError, ValueError):
            left = []
        try:
            right = json.loads(match.right_records_json or "[]")
        except (TypeError, ValueError):
            right = []
        return {
            "missing": False,
            "latest": latest,
            "run_id": run.id,
            "match_id": match.id,
            "match_status": str(match.status or "").strip().lower(),
            "match_type": str(match.match_type or ""),
            "classification": str(match.classification or "").strip().lower(),
            "left_count": len(left) if isinstance(left, list) else 0,
            "right_count": len(right) if isinstance(right, list) else 0,
            "exceptions": [
                {
                    "id": exception.id,
                    "status": str(exception.status or "").strip().lower(),
                    "category": str(exception.category or ""),
                }
                for exception in exceptions
            ],
            "row": rows[index],
        }
    finally:
        session.close()


def _legacy_reason_text(reason_code: str, note: str, fallback: str, minimum: int = 3) -> str:
    label = decisions.reason_label(reason_code)
    text = " ".join(part for part in (label, note) if part).strip()
    if len(text) < minimum:
        return fallback
    return text[:1000]


def _apply_pack_recon_decision(
    target: dict,
    decision: str,
    reason_code: str,
    note: str,
    actor: str,
) -> None:
    """Apply a monthly-pack decision to the matching Recon Centre row."""
    status = target["match_status"]
    both_sides = target["left_count"] > 0 and target["right_count"] > 0
    exceptions = target.get("exceptions") or []
    open_exceptions = [
        item for item in exceptions if item.get("status") in _OPEN_RECON_EXCEPTION_STATUSES
    ]
    reversal = status == "reversal_candidate" or target.get("classification") == "reversal_candidate"
    match_id = target["match_id"]

    if decision == decisions.DECISION_ACCEPTED:
        reason = _legacy_reason_text(
            reason_code, note, "Accepted in the monthly pack.", minimum=3
        )
        if reversal:
            if not exceptions:
                raise ValueError(
                    "A reversal candidate needs an exception decision in Reconciliation Centre."
                )
            for item in exceptions:
                recon_update_exception(
                    {"exception_id": item["id"], "status": "approved_adjustment", "reason": reason},
                    actor,
                )
        elif both_sides:
            recon_accept_match(match_id, reason, actor)
        elif exceptions:
            if open_exceptions:
                for item in open_exceptions:
                    recon_update_exception(
                        {"exception_id": item["id"], "status": "resolved", "reason": reason},
                        actor,
                    )
            else:
                recon_record_pack_marker(
                    {"match_id": match_id, "action": "pack_decision_accepted", "reason": reason},
                    actor,
                )
        else:
            # One-sided rows with no exception cannot use accept_match; record
            # the explicit pack marker so the adapter shows accepted, not noted.
            recon_record_pack_marker(
                {"match_id": match_id, "action": "pack_decision_accepted", "reason": reason},
                actor,
            )
        return

    if decision == decisions.DECISION_REJECTED:
        reason = _legacy_reason_text(
            reason_code, note, "Rejected in the monthly pack.", minimum=3
        )
        if both_sides and status not in {"unmatched", "duplicate"}:
            recon_reject_match(match_id, reason, actor)
        elif exceptions:
            for item in exceptions:
                next_status = (
                    "reopened"
                    if item.get("status") in _RESOLVED_RECON_EXCEPTION_STATUSES
                    else "open"
                )
                recon_update_exception(
                    {"exception_id": item["id"], "status": next_status, "reason": reason},
                    actor,
                )
            if not both_sides:
                # Reject-after-accepted/one-sided open rows share the same
                # exception state with a manual reopen; the marker makes the
                # refusal visible in the pack, summary and exports.
                recon_record_pack_marker(
                    {"match_id": match_id, "action": "pack_decision_rejected", "reason": reason},
                    actor,
                )
        elif not both_sides:
            # A one-sided row with no linked exception still records its
            # rejection through the explicit pack marker.
            recon_record_pack_marker(
                {"match_id": match_id, "action": "pack_decision_rejected", "reason": reason},
                actor,
            )
        else:
            # Let Recon Centre produce its canonical refusal for rows that need
            # the exception workflow instead of pretending a decision was saved.
            recon_reject_match(match_id, reason, actor)
        return

    if decision == decisions.DECISION_NOTED:
        text = _legacy_reason_text(
            reason_code, note, "Noted in the monthly pack.", minimum=2
        )
        recon_add_match_note({"match_id": match_id, "note": text}, actor)
        if not both_sides and exceptions:
            first = (open_exceptions or exceptions)[0]
            try:
                recon_add_exception_note(
                    {"exception_id": first["id"], "note": text}, actor
                )
            except ValueError:
                pass
        return

    # Empty decision: undo an acceptance recorded in the Recon Centre run, or
    # clear a one-sided/matched note or rejection via an explicit marker.
    cleared_reason = "Decision cleared in the monthly pack."
    row_decision = str((target.get("row") or {}).get("decision") or "").strip().lower()

    def record_cleared() -> None:
        recon_record_pack_marker(
            {"match_id": match_id, "action": "pack_decision_cleared", "reason": cleared_reason},
            actor,
        )

    if row_decision == "accepted":
        if exceptions:
            for item in exceptions:
                recon_update_exception(
                    {
                        "exception_id": item["id"],
                        "status": "reopened",
                        "reason": cleared_reason,
                    },
                    actor,
                )
            record_cleared()
        elif both_sides:
            recon_unmatch(match_id, cleared_reason, actor)
        else:
            # A one-sided marker-accepted row has no pair to unmatch.
            record_cleared()
        return

    if not both_sides and exceptions and any(
        item.get("status") in _RESOLVED_RECON_EXCEPTION_STATUSES for item in exceptions
    ):
        for item in exceptions:
            if item.get("status") in _RESOLVED_RECON_EXCEPTION_STATUSES:
                recon_update_exception(
                    {
                        "exception_id": item["id"],
                        "status": "reopened",
                        "reason": cleared_reason,
                    },
                    actor,
                )
        record_cleared()
        return

    # Noted/rejected one-sided rows, noted matched rows, and any otherwise
    # undecided row still receive a clear marker so Undo always has an effect.
    record_cleared()


@enforce_workspace_on_bridge
class DesktopApi:
    def __init__(self) -> None:
        self._current_period_id: int | None = None
        self._workspace_lock = threading.RLock()
        self._workspace_prepared = False
        self._email_reminder_preview = None
        # Paths the shell itself has handed to the web layer (security review
        # M-4): dialog results and native drops only.  Everything else is
        # refused by the bridge - see _check_provenance.
        self._granted_paths: list[str] = []

    def sync_usage(self) -> dict:
        try:
            auth.fetch_quota()
        except ValueError:
            pass
        return self.get_auth_state()

    def get_auth_state(self) -> dict:
        return auth.get_auth_state() | status_fields(local_workspace_access())

    def support_summary(self) -> dict:
        """Generate only allowlisted status fields, with no file or network access."""
        state = update_controller().snapshot().status
        return {
            "schema": 1,
            "app_version": APP_VERSION,
            "platform": "Windows" if sys.platform == "win32" else "Other",
            "build": "installed" if getattr(sys, "frozen", False) else "development",
            "update_state": state if state in updates.STATUSES else "unknown",
        }

    # -- support assistant ------------------------------------------------
    #
    # The chat is answered on this PC from a verified knowledge base. Only a
    # question the base cannot answer, and only after the customer switched the
    # online helper on, leaves the machine — and never a document, a file path
    # or an extracted row. Support requests are reported as saved only when the
    # server returns a reference.

    def support_bot_open(self, conversation_id: str = "") -> dict:
        try:
            conversation = str(conversation_id or "").strip()
            if conversation:
                messages = support_store.recent_messages(conversation)
            else:
                conversation = support_store.new_conversation_id()
                messages = []
            return {
                "ok": True,
                "conversation_id": conversation,
                "messages": messages,
                "welcome": support_assistant.welcome(),
                "suggestions": support_assistant.suggestions(),
                "ai_consent": support_remote.consent_enabled(),
                "ai_available": support_remote.available(),
                "signed_in": bool(auth.get_auth_state().get("signed_in")),
            }
        except ValueError:
            return {"ok": False, "error": "That conversation is no longer valid."}
        except Exception:
            return {"ok": False, "error": "Could not open the support chat."}

    def support_bot_ask(self, payload: dict | None = None) -> dict:
        try:
            body = _support_payload(payload, ("conversation_id", "text"))
            text = body.get("text")
            if not isinstance(text, str):
                return {"ok": False, "error": "Type a question as text."}
            if not text.strip():
                return {"ok": False, "error": "Type a question first."}
            conversation = body.get("conversation_id")
            if not isinstance(conversation, str):
                return {"ok": False, "error": "Refresh the chat and try again."}
            conversation = conversation.strip()
            if (
                not conversation
                or len(conversation) > 64
                or not re.fullmatch(r"[A-Za-z0-9_-]+", conversation)
            ):
                return {
                    "ok": False,
                    "error": "That conversation is no longer valid. Refresh the chat and try again.",
                }
            history = support_store.history_for_model(conversation, limit=10)
            reply = support_assistant.answer(
                text,
                history=history,
                allow_remote=support_remote.available(),
                remote_ask=support_remote.ask,
            )
            if reply.get("ok") is False:
                return {"ok": False, "error": reply.get("text") or "That message was too long."}
            support_store.save_message(conversation, "user", text)
            support_store.save_message(
                conversation,
                "assistant",
                reply.get("text") or "",
                topic=reply.get("topic"),
                source=reply.get("source"),
            )
            return {
                "ok": True,
                "conversation_id": conversation,
                "reply": reply,
                "ai_used": reply.get("source") == "ai",
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {
                "ok": False,
                "error": "The support chat hit a problem. Try again, or use Contact support.",
            }

    def support_bot_history(self, conversation_id: str, limit: int = 40) -> dict:
        try:
            messages = support_store.recent_messages(conversation_id, limit=limit)
        except ValueError:
            return {"ok": False, "error": "That conversation is no longer valid.", "messages": []}
        except Exception:
            return {"ok": False, "error": "Could not load the chat history.", "messages": []}
        return {"ok": True, "messages": messages}

    def support_bot_new_conversation(self) -> dict:
        return {
            "ok": True,
            "conversation_id": support_store.new_conversation_id(),
            "welcome": support_assistant.welcome(),
        }

    def support_bot_clear(self, conversation_id: str = "") -> dict:
        try:
            removed = support_store.clear_conversation(conversation_id)
        except ValueError:
            return {"ok": False, "error": "That conversation is no longer valid."}
        except Exception:
            return {"ok": False, "error": "Could not clear the chat."}
        return {"ok": True, "removed": removed, "conversation_id": support_store.new_conversation_id()}

    def support_bot_set_consent(self, enabled: bool = False) -> dict:
        if not isinstance(enabled, bool):
            return {
                "ok": False,
                "error": "Choose whether to turn the online helper on or off.",
            }
        try:
            allowed = support_remote.set_consent(enabled)
        except Exception:
            return {"ok": False, "error": "Could not save that preference."}
        return {
            "ok": True,
            "ai_consent": allowed,
            "ai_available": support_remote.available(),
        }

    def support_bot_escalate(self, payload: dict | None = None) -> dict:
        try:
            body = _support_payload(
                payload, ("conversation_id", "summary", "email", "consent")
            )
        except ValueError as exc:
            return {"ok": False, "reference": "", "error": str(exc)}
        email = str(body.get("email") or "").strip()
        if email and not _EMAIL_RE.match(email):
            return {
                "ok": False,
                "reference": "",
                "error": "That email address does not look right.",
            }
        conversation = str(body.get("conversation_id") or "").strip()
        transcript: list[dict] = []
        if conversation:
            try:
                transcript = support_store.recent_messages(conversation, limit=10)
            except ValueError:
                transcript = []
        summary = str(body.get("summary") or "").strip() or support_assistant.escalation_summary(
            transcript
        )
        summary = summary[:1500]
        if body.get("consent") is not True:
            return {
                "ok": False,
                "submitted": False,
                "reference": "",
                "error": "Consent is required to send this request.",
                "summary": summary,
            }
        result = support_remote.submit_support_request(
            summary=summary,
            transcript=transcript,
            email=email,
            consent=True,
        )
        return {
            "ok": bool(result.get("ok")),
            "submitted": bool(result.get("ok")),
            "reference": result.get("reference") or "",
            "error": result.get("error") or "",
            "summary": summary,
        }


    # -- updates ---------------------------------------------------------

    def get_update_state(self, force_check: bool = False) -> dict:
        controller = update_controller()
        try:
            if force_check:
                state = controller.check(force=True)
            else:
                state = controller.snapshot()
        except Exception:
            return {"ok": False, "error": _UPDATE_READ_FAILED}
        return _update_response(state)

    def download_update(self) -> dict:
        controller = update_controller()
        try:
            state = controller.download()
        except UpdateRefused as exc:
            return _update_refusal_response(str(exc), controller.snapshot())
        except Exception:
            return _update_refusal_response(
                _DOWNLOAD_FAILED_MESSAGE, controller.snapshot()
            )
        return _update_response(state)

    def cancel_update_download(self) -> dict:
        controller = update_controller()
        try:
            state = controller.cancel_download()
        except UpdateRefused as exc:
            return _update_refusal_response(str(exc), controller.snapshot())
        except Exception:
            return _update_refusal_response(
                _NO_DOWNLOAD_RUNNING, controller.snapshot()
            )
        return _update_response(state)

    def install_update(self) -> dict:
        controller = update_controller()
        try:
            state = controller.install(window=_WINDOW)
        except UpdateRefused as exc:
            return _update_refusal_response(str(exc), controller.snapshot())
        except Exception:
            return _update_refusal_response(_LAUNCH_FAILED, controller.snapshot())
        return _update_response(state)

    def open_signup(self) -> dict:
        # Browser signup flow removed. Use in-app signup_with_password.
        return {"ok": False, "error": "Use the in-app sign up form."}

    def open_login(self) -> dict:
        # Browser login flow removed. Use in-app login_with_password.
        return {"ok": False, "error": "Use the in-app login form."}

    def check_protocol_registered(self) -> dict:
        return {"ok": True, "registered": False}

    def login_with_password(
        self, email: str, password: str, remember: bool = True
    ) -> dict:
        address = str(email or "").strip()
        secret = str(password or "")
        if not address:
            return {"ok": False, "error": "Enter your email address."}
        if not secret:
            return {"ok": False, "error": "Enter your password."}
        try:
            result = auth.sign_in_with_password(address, secret, bool(remember))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not reach the sign-in service. Try again."}
        # A second factor is enrolled: the password alone is not a sign-in, so
        # there is no session to check quota or report usage against yet.
        if isinstance(result, dict) and result.get("mfa_required"):
            return {
                "ok": True,
                "mfa_required": True,
                "signed_in": False,
                "email": result.get("email") or address,
                "factors": result.get("factors") or [],
            }
        try:
            auth.fetch_quota()
        except Exception:
            pass
        return {"ok": True, "mfa_required": False, **auth.get_auth_state()}

    def auth_mfa_verify(self, code: str) -> dict:
        try:
            auth.verify_mfa_code(str(code or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not check the code. Try again."}
        try:
            auth.fetch_quota()
        except Exception:
            pass
        return {"ok": True, "mfa_required": False, **auth.get_auth_state()}

    def auth_mfa_status(self) -> dict:
        try:
            status = auth.mfa_status()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not check your account right now."}
        return {"ok": True, "recovery_note": auth.recovery_note(), **status}

    def auth_mfa_enroll(self, name: str = "Authenticator app") -> dict:
        try:
            started = auth.mfa_enroll(str(name or "Authenticator app"))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not start two-factor setup. Try again."}
        return {"ok": True, **started}

    def auth_mfa_enroll_confirm(self, factor_id: str, code: str) -> dict:
        try:
            auth.mfa_enroll_confirm(str(factor_id or ""), str(code or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not confirm the code. Try again."}
        return {"ok": True, **auth.get_auth_state()}

    def auth_mfa_disable(self, factor_id: str) -> dict:
        try:
            status = auth.mfa_disable(str(factor_id or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not turn off two-factor. Try again."}
        return {"ok": True, **(status or {})}

    def signup_with_password(self, email: str, password: str) -> dict:
        address = str(email or "").strip()
        secret = str(password or "")
        if not address:
            return {"ok": False, "error": "Enter your email address."}
        if not secret:
            return {"ok": False, "error": "Choose a password."}
        try:
            created = auth.sign_up_with_password(address, secret)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not reach the sign-up service. Try again."}
        if isinstance(created, dict) and created.get("confirmation_required"):
            return {
                "ok": True,
                "confirmation_required": True,
                "signed_in": False,
                "email": created.get("email") or address,
            }
        try:
            auth.fetch_quota()
        except Exception:
            pass
        return {"ok": True, "confirmation_required": False, **auth.get_auth_state()}

    def request_password_reset(self, email: str) -> dict:
        address = str(email or "").strip()
        if not address:
            return {"ok": False, "error": "Enter your email address first."}
        try:
            auth.send_password_reset(address)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not send the reset email. Try again."}
        return {"ok": True}

    def open_account(self) -> dict:
        webbrowser.open(f"{CA_UNPACKER_AUTH_URL}/app")
        return {"ok": True}

    def logout(self) -> dict:
        self._email_reminder_preview = None
        auth.logout()
        return {"ok": True, **auth.get_auth_state()}

    def handle_auth_callback(self, url: str) -> dict:
        if not is_auth_callback_url(url):
            return {"ok": False, "error": "That sign-in link was not recognised. Sign in again from the app."}
        parsed = urlparse(str(url or ""))
        frag_or_q = (parsed.fragment or parsed.query or "").lstrip("?#")
        params = parse_qs(frag_or_q)
        access = (params.get("access_token") or [None])[0]
        refresh = (params.get("refresh_token") or [None])[0]
        try:
            if access and refresh:
                auth.login_via_tokens(str(access), str(refresh))
            else:
                # tolerate callbacks without tokens (e.g. some confirmation redirects); refresh any session
                try:
                    auth.refresh_session()
                except Exception:
                    pass
            try:
                auth.fetch_quota()
                auth.send_heartbeat()
            except Exception:
                pass
            state = auth.get_auth_state()
            if not state.get("signed_in"):
                return {"ok": False, "error": "Sign-in callback did not include tokens and no active session."}
            return {"ok": True, **state}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def check_pending_auth_callback(self) -> dict:
        return self.handle_auth_callback("")

    def drain_ui_events(self) -> list:
        """Background work waiting for the UI thread (auth refresh, errors).

        The page polls this instead of letting worker threads touch the window.
        """
        return _drain_ui_events()

    def get_state(self) -> dict:
        access = local_workspace_access()
        auth_state = auth.get_auth_state() | status_fields(access)
        if access != "allowed":
            return {"app_version": APP_VERSION, "firm": None, "clients": [], "output_path": "",
                    "ui_react_recon": _has_react_recon_flag(),
                    "auth": auth_state, **status_fields(access)}
        init_library()
        if _require_cloud_auth() and not self._workspace_prepared:
            get_engine()
            reconcile_interrupted_work()
            self._workspace_prepared = _resume_interrupted_in_background()
        output = get_output_root()
        library = get_library_path()
        return {
            "app_version": APP_VERSION,
            "firm": get_firm(),
            "clients": _clients_payload(),
            "library_path": str(library),
            "output_path": str(output) if output else "",
            "snapshot_retention_days": get_snapshot_retention_days(),
            "guide_dismissed": is_guide_dismissed(),
            "ui_react_recon": _has_react_recon_flag(),
            "license": get_license_status(),
            "auth": auth_state,
            "profile_options": profile_options(),
            "path_warnings": path_sync_warnings(
                str(library), str(output) if output else ""
            ),
            "ui_last_nav": _live_ui_location(get_ui_location()),
        }

    def get_dashboard(self) -> dict:
        try:
            return {"ok": True, **dashboard_state()}
        except Exception:
            return {"ok": False, "error": "Could not load the dashboard."}

    def get_reconciliation_workspace(self) -> dict:
        try:
            return {"ok": True, **reconciliation_workspace()}
        except Exception:
            return {
                "ok": False,
                "error": "Could not load reconciliation data.",
            }

    def run_reconciliation(self, period_id: int, workflow_id: str) -> dict:
        blocked = self._integrity_refusal()
        if blocked:
            return blocked
        period_key = _clean_bridge_id(period_id)
        if period_key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            result = run_recon_workflow(period_key, str(workflow_id or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {
                "ok": False,
                "error": "Could not calculate this reconciliation.",
            }
        return {"ok": True, **result}

    # ------------------------------------------------------------------
    # Reconciliation Control Centre / Workbench / Exceptions / Rules
    # ------------------------------------------------------------------

    def get_recon_workspace(self) -> dict:
        try:
            return {"ok": True, **reconciliation_workspace()}
        except Exception:
            return {"ok": False, "error": "Could not load the reconciliation workspace."}

    def get_recon_filter_options(self) -> dict:
        try:
            return {"ok": True, **recon_filter_options_service()}
        except Exception:
            return {"ok": False, "error": "Could not load reconciliation filters."}

    def get_recon_control_centre(self, filters: dict | None = None) -> dict:
        try:
            return {"ok": True, **recon_control_centre(filters or {})}
        except Exception:
            return {"ok": False, "error": "Could not load the reconciliation control centre."}

    def get_recon_rules(self, workflow_id: str = "") -> dict:
        try:
            return _json_safe(
                {"ok": True, **recon_rule_sets(str(workflow_id or "") or None)}
            )
        except (ValueError, TypeError, OverflowError):
            return {"ok": False, "error": "Could not load reconciliation rules."}
        except Exception:
            return {"ok": False, "error": "Could not load reconciliation rules."}

    def save_recon_rules(self, payload: dict | None = None) -> dict:
        try:
            clean_payload = _clean_recon_payload(payload)
            result = recon_save_rule_set(clean_payload, self._actor())
            return _json_safe({"ok": True, "ruleset": result})
        except (ValueError, TypeError, OverflowError) as exc:
            return {
                "ok": False,
                "error": str(exc) or "Could not save the reconciliation rule set.",
            }
        except Exception:
            return {"ok": False, "error": "Could not save the reconciliation rule set."}

    def start_recon_run(
        self,
        period_id: int,
        workflow_id: str,
        ruleset_id: int | None = None,
    ) -> dict:
        blocked = self._integrity_refusal()
        if blocked:
            return blocked
        period_key = _clean_bridge_id(period_id)
        if period_key is None:
            return {"ok": False, "error": "Period was not found."}
        ruleset_key = None
        if ruleset_id not in (None, ""):
            ruleset_key = _clean_bridge_id(ruleset_id)
            if ruleset_key is None:
                return {"ok": False, "error": "Choose a reconciliation rule set from the list."}
        try:
            result = recon_start(
                period_key,
                str(workflow_id or ""),
                ruleset_id=ruleset_key,
                actor=self._actor(),
                background=True,
            )
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not start this reconciliation."}
        if not result.get("available"):
            return {
                "ok": False,
                "available": False,
                "error": result.get("message") or "Required source data is missing.",
                **result,
            }
        return {"ok": True, **result}

    def get_recon_run(self, run_id: int) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        try:
            return {"ok": True, **recon_get_run(key)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not load this reconciliation run."}

    def cancel_recon_run(self, run_id: int) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        try:
            return {"ok": True, **recon_cancel_run(key, self._actor())}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not cancel this reconciliation."}

    def get_recon_run_rows(self, run_id: int, filters: dict | None = None) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        try:
            return {"ok": True, **recon_run_rows(key, filters or {})}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not load these reconciliation rows."}

    def get_recon_match(self, match_id: int) -> dict:
        key = _clean_bridge_id(match_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation row was not found."}
        try:
            return {"ok": True, **recon_match_detail(key)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not load this reconciliation row."}

    def get_recon_exceptions(self, filters: dict | None = None) -> dict:
        try:
            return {"ok": True, **recon_exceptions(filters or {})}
        except Exception:
            return {"ok": False, "error": "Could not load the exception queue."}

    def get_recon_exception(self, exception_id: int) -> dict:
        key = _clean_bridge_id(exception_id)
        if key is None:
            return {"ok": False, "error": "That exception was not found."}
        try:
            return {"ok": True, **recon_exception_detail(key)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not load this exception."}

    def recon_decide(self, payload: dict | None = None) -> dict:
        data = payload if isinstance(payload, dict) else {}
        action = str(data.get("action") or "").strip()
        reason = str(data.get("reason") or "").strip()
        match_key = None
        if action in {"accept", "reject", "unmatch"}:
            match_key = _clean_bridge_id(data.get("match_id"))
            if match_key is None:
                return {"ok": False, "error": "That reconciliation row was not found."}
        try:
            if action == "accept":
                result = recon_accept_match(match_key, reason, self._actor())
            elif action == "reject":
                result = recon_reject_match(match_key, reason, self._actor())
            elif action == "unmatch":
                result = recon_unmatch(match_key, reason, self._actor())
            elif action == "manual_match":
                result = recon_manual_match(data, self._actor())
            else:
                return {"ok": False, "error": "That reconciliation action is not available."}
            return {"ok": True, "result": result}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not save this reconciliation decision."}

    def recon_update_exception(self, payload: dict | None = None) -> dict:
        try:
            return {
                "ok": True,
                "exception": recon_update_exception(payload or {}, self._actor()),
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not update this exception."}

    def recon_add_note(self, payload: dict | None = None) -> dict:
        data = payload or {}
        try:
            if data.get("match_id"):
                result = recon_add_match_note(data, self._actor())
            else:
                result = recon_add_exception_note(data, self._actor())
            return {"ok": True, **result}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not save this note."}

    def list_recon_runs(self, filters: dict | None = None) -> dict:
        try:
            data = filters or {}
            return {
                "ok": True,
                **recon_list_runs(
                    data,
                    page=int(data.get("page") or 1),
                    page_size=int(data.get("page_size") or 50),
                ),
            }
        except Exception:
            return {"ok": False, "error": "Could not load reconciliation history."}

    def compare_recon_runs(self, run_a: int, run_b: int) -> dict:
        first = _clean_bridge_id(run_a)
        second = _clean_bridge_id(run_b)
        if first is None or second is None:
            return {"ok": False, "error": "Choose two reconciliation runs to compare."}
        try:
            return {"ok": True, **recon_compare_runs(first, second)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not compare these reconciliation runs."}

    def rerun_reconciliation(self, run_id: int) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        try:
            result = recon_rerun(key, self._actor(), background=True)
            if not result.get("available"):
                return {
                    "ok": False,
                    "available": False,
                    "error": result.get("message") or "Required source data is missing.",
                    **result,
                }
            return {"ok": True, **result}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not re-run this reconciliation."}

    def get_recon_audit(self, run_id: int) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        try:
            return {"ok": True, **recon_run_audit(key)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not load the audit trail."}

    def export_recon_run(self, run_id: int) -> dict:
        key = _clean_bridge_id(run_id)
        if key is None:
            return {"ok": False, "error": "That reconciliation run was not found."}
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        try:
            result = export_reconciliation(key)
            return {"ok": True, "export": result}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not export this reconciliation."}

    def open_recon_export(self, run_id: int) -> dict:
        result = self.export_recon_run(run_id)
        if not result.get("ok"):
            return result
        path = (result.get("export") or {}).get("xlsx") or ""
        try:
            _open_path(str(path))
        except OSError:
            return {"ok": False, "error": "The export was created but could not be opened."}
        return result

    def _actor(self) -> str:
        try:
            state = auth.get_auth_state()
            email = str(state.get("email") or "").strip()
            if email:
                return email
        except Exception:
            pass
        return "local user"

    def get_reports(self) -> dict:
        try:
            return {"ok": True, **report_packs()}
        except Exception:
            return {"ok": False, "error": "Could not load generated packs."}

    # -- export notice -----------------------------------------------------
    #
    # Packs and reports are plaintext files. The first one written outside the
    # library sets a pending flag; the window shows the notice until the user
    # acknowledges it once on this profile. No file names or client data are
    # returned or stored by these methods.

    def get_export_notice(self) -> dict:
        try:
            from apps.engine import export_notice

            return {"ok": True, **export_notice.status()}
        except Exception:
            return {"ok": False, "error": "Could not check the export notice."}

    def acknowledge_export_notice(self) -> dict:
        try:
            from apps.engine import export_notice

            return {"ok": True, **export_notice.acknowledge()}
        except Exception:
            return {"ok": False, "error": "Could not save that acknowledgement."}

    def approve_bank_row(self, row_id: int, decision: str = "approved", note: str = "") -> dict:
        """Approve or reject one inferred bank row.

        Inferred rows are not printed in the statement, so a person has to
        accept them before they can leave the approval sheet.
        """
        key = _clean_bridge_id(row_id)
        if key is None:
            return {"ok": False, "error": "That row is no longer in the library."}
        if not isinstance(decision, str) or not decision.strip():
            return {"ok": False, "error": "Choose approved or rejected."}
        normalized = decision.strip().lower()
        if normalized not in {"approved", "rejected"}:
            return {"ok": False, "error": "Choose approved or rejected."}
        if note is not None and not isinstance(note, str):
            return {"ok": False, "error": "That note was not understood."}
        try:
            from apps.engine.row_approvals import decide_row

            result = decide_row(key, normalized, note or None)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not save that decision. Try again."}
        if not result.get("ok"):
            return result
        return result

    def get_extracted_record(self, row_id: int) -> dict:
        row_pk = _clean_bridge_id(row_id)
        if row_pk is None:
            return {"ok": False, "error": "That extracted record was not found."}
        session = get_session()
        try:
            extracted = session.get(ExtractedRow, row_pk)
            if extracted is None:
                return {"ok": False, "error": "That extracted record was not found."}
            stored = session.get(StoredFile, extracted.file_id)
            try:
                payload = json.loads(extracted.payload_json)
            except (TypeError, ValueError, json.JSONDecodeError):
                payload = {"raw": extracted.payload_json}
            return {
                "ok": True,
                "record": payload,
                "file": {
                    "id": stored.id if stored else None,
                    "name": stored.original_name if stored else "",
                    "kind": extracted.kind,
                },
                "source_page": extracted.source_page,
                "source_bbox": extracted.source_bbox,
            }
        finally:
            session.close()

    def save_ui_location(self, entry: dict | None) -> dict:
        if not isinstance(entry, dict):
            try:
                save_ui_location(None)
                return {"ok": True}
            except Exception:
                return {"ok": False}
        try:
            save_ui_location(_clean_ui_location(entry))
            return {"ok": True}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False}

    def save_firm(self, name: str) -> dict:
        if not isinstance(name, str):
            return {"ok": False, "error": "Firm name is required."}
        try:
            firm = save_firm(name)
            return {
                "ok": True,
                "firm": firm,
                "clients": _clients_payload(),
                "license": get_license_status(),
            }
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def set_guide_dismissed(self, dismissed: bool = True) -> dict:
        set_guide_dismissed(bool(dismissed))
        return {"ok": True, "guide_dismissed": is_guide_dismissed()}

    def create_client(self, name: str, gstin: str = "", profile: dict | None = None) -> dict:
        try:
            client = create_client(name, gstin, profile)
            return {"ok": True, "client": client, "clients": _clients_payload()}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def update_client_profile(self, client_id: int, profile: dict | None = None) -> dict:
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        if not isinstance(profile, dict):
            return {"ok": False, "error": "Choose a client profile before saving."}
        try:
            client = update_client_profile(key, profile)
            return {"ok": True, "client": client, "clients": _clients_payload()}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def update_client_identity(
        self, client_id: int, name: str, gstin=_UNSET
    ) -> dict:
        """Correct a client's legal name or GSTIN in place.

        Deleting and recreating the client was the only way to fix a typo,
        which also threw away its months and packs. Omitting ``gstin`` keeps
        the saved GSTIN; pass an empty string to clear it.
        """
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        try:
            if gstin is _UNSET:
                client = update_client_identity(key, name)
            else:
                client = update_client_identity(key, name, gstin)
            return {"ok": True, "client": client, "clients": _clients_payload()}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not save this client. Nothing was changed."}

    def get_profile_options(self) -> dict:
        return {"ok": True, **profile_options()}

    def delete_client_desk(self, client_id: int) -> dict:
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        try:
            delete_client(key)
            return {"ok": True, "clients": _clients_payload()}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def activate_license(self, key: str) -> dict:
        try:
            license_state = activate_key(str(key or ""))
            return {"ok": True, "license": license_state}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def get_client_desk(self, client_id: int) -> dict:
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        client = get_client(key)
        if client is None:
            return {"ok": False, "error": "Client was not found."}
        return {
            "ok": True,
            "client": client,
            "periods": list_periods(client["id"]),
            "suggested_period": suggested_period_label(),
        }

    def create_period(self, client_id: int, label: str) -> dict:
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        try:
            period = create_period(key, label)
            return {
                "ok": True,
                "period": period,
                "periods": list_periods(key),
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def delete_period_desk(self, period_id: int) -> dict:
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        pack_parent = None
        try:
            from apps.engine.settings import safe_folder_name

            period = get_period(key)
            client = get_client(period["client_id"]) if period else None
            if client:
                root = get_output_root() or (get_library_path() / "packs")
                pack_parent = root / safe_folder_name(client["name"])
        except Exception:
            pack_parent = None
        try:
            removed = delete_period(key)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        try:
            from apps.engine.preflight import report_path

            report_path(int(removed["period_id"])).unlink(missing_ok=True)
        except Exception:
            pass
        if pack_parent is not None:
            _remove_empty_dir(pack_parent)
        return {
            "ok": True,
            "removed": removed,
            "periods": list_periods(removed["client_id"]),
        }

    def set_client_tolerances(self, client_id: int, days, amount) -> dict:
        key = _clean_bridge_id(client_id)
        if key is None:
            return {"ok": False, "error": "Client was not found."}
        try:
            client = set_client_tolerances(key, days, amount)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "client": client}

    def set_period_tolerances(self, period_id: int, days=None, amount=None) -> dict:
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            from apps.engine.clients import (
                _clean_amount as clean_tolerance_amount,
                _clean_days as clean_tolerance_days,
            )

            period_row = get_period(key)
            if period_row is None:
                raise ValueError("Period was not found.")
            days_blank = days is None or (isinstance(days, str) and not days.strip())
            amount_blank = amount is None or (isinstance(amount, str) and not amount.strip())
            if days_blank and amount_blank:
                days_value = None
                amount_value = None
            else:
                client_row = get_client(period_row["client_id"]) or {}
                if not days_blank:
                    days_value = clean_tolerance_days(days)
                elif period_row.get("tolerance_days_override") is not None:
                    days_value = int(period_row["tolerance_days_override"])
                else:
                    days_value = int(client_row.get("tolerance_days") or 0)
                if not amount_blank:
                    amount_value = clean_tolerance_amount(amount)
                elif period_row.get("tolerance_amount_override") is not None:
                    amount_value = float(period_row["tolerance_amount_override"])
                else:
                    amount_value = float(
                        client_row.get("tolerance_amount")
                        if client_row.get("tolerance_amount") is not None
                        else 1.0
                    )
            period = set_period_tolerances(key, days_value, amount_value)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "period": period,
            "periods": list_periods(period["client_id"]),
        }

    def get_period_desk(self, period_id: int) -> dict:
        from apps.engine.dump import latest_interrupted_copy_job

        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        period = get_period(key)
        if period is None:
            return {"ok": False, "error": "Period was not found."}
        self._current_period_id = period["id"]
        client = get_client(period["client_id"])
        try:
            versions = list_pack_versions(period["id"])
        except Exception:
            versions = []
        return {
            "ok": True,
            "client": client,
            "period": period,
            "files": list_period_files(period["id"]),
            "kinds": [{"id": key, "label": KIND_LABELS[key]} for key in KINDS],
            "currencies": currency_options(),
            "pack": get_period_pack(period["id"]),
            "pack_versions": versions,
            "preview": get_period_preview(period["id"], 10),
            "interrupted_copy_check_available": latest_interrupted_copy_job(period["id"]) is not None,
        }

    def check_interrupted_import(self, period_id: int) -> dict:
        """Return a status only, never an artifact location or a file handle."""
        from apps.engine.dump import latest_interrupted_copy_job, verified_interrupted_copy_candidates

        opened = _clean_bridge_id(period_id)
        if opened is None or opened != self._current_period_id:
            return {"ok": False, "error": "Open the period before checking its interrupted import."}
        try:
            job_id = latest_interrupted_copy_job(opened)
            found = bool(job_id is not None and verified_interrupted_copy_candidates(job_id, newest_only=True))
        except Exception:
            return {"ok": False, "error": "The local copy could not be checked. Nothing was changed."}
        return {"ok": True, "verified_local_copy": found}

    def client_reminder_view(self, period_id: int) -> dict:
        from apps.engine import client_reminders
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            return {"ok": True, **client_reminders.view(key)}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def client_reminder_preview(self, period_id: int, recipient, items) -> dict:
        from apps.engine import client_reminders
        try:
            period = _clean_bridge_id(period_id)
            if period is None or period != self._current_period_id:
                raise ValueError("Open the client period before preparing an email.")
            draft = client_reminders.preview(period, recipient, items)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        token = secrets.token_urlsafe(24)
        self._email_reminder_preview = (token, time.monotonic() + 300, period, draft)
        return {"ok": True, "token": token, **draft}

    def client_reminder_send(self, token: str, confirmed: bool = False) -> dict:
        from apps.engine import client_reminders
        previous, self._email_reminder_preview = self._email_reminder_preview, None
        if (confirmed is not True or not previous or not isinstance(token, str) or not token.isascii()
                or not secrets.compare_digest(previous[0], token) or time.monotonic() > previous[1]
                or previous[2] != self._current_period_id):
            return {"ok": False, "error": "Preview and approve the email again before sending."}
        _, _, period, draft = previous
        try:
            result = client_reminders.start(period, draft["to"], draft["items"], True,
                                            expected_sender=draft["from"])
            return {"ok": True, **result}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def client_reminder_resolve(self, period_id: int, items=None, close: bool = False) -> dict:
        from apps.engine import client_reminders
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            return {"ok": True, **client_reminders.resolve(key, items, close=close is True)}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def client_reminder_tick(self) -> dict:
        from apps.engine import client_reminders
        state = auth.get_auth_state()
        if not state.get("signed_in") or state.get("offline") or state.get("plan") == "suspended":
            return {"ok": True, "sent_check": False}
        return {"ok": True, "sent_check": client_reminders.tick()}

    # -- path provenance (security review M-4) -----------------------------
    #
    # The bridge must not let the web layer name any file on the PC for the
    # engine to read: a chosen file is parsed into the library and can be read
    # back through the previews.  So the shell remembers every path it hands
    # out itself — a dialog result or the native drop list — and the ingest
    # and folder-health calls accept only paths that are (or sit inside) one
    # of those.  Nothing else in the bridge grants paths.

    @staticmethod
    def _normalise_path(path: str) -> str:
        """Return the real, resolved path used for provenance comparisons.

        Text-only normalisation would let a junction or symlink inside a
        granted folder point at an outside file while still looking like a
        child of the grant.  Resolve every existing component (including
        reparse points) and refuse a broken link instead of guessing.
        """
        text = export_notice.strip_extended_prefix(str(path))
        if not text or "\x00" in text:
            raise ValueError("Invalid path.")
        absolute = os.path.abspath(text)
        try:
            resolved = os.path.realpath(absolute, strict=True)
        except OSError:
            # The path may simply not exist yet (for example a missing folder
            # the picker remembers).  Walk up to the first existing component;
            # if that is a reparse point or symlink, the link is broken.
            probe = absolute
            while True:
                if os.path.lexists(probe):
                    info = os.lstat(probe)
                    attributes = getattr(info, "st_file_attributes", 0)
                    if os.path.islink(probe) or (
                        attributes
                        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                    ):
                        raise
                    break
                parent = os.path.dirname(probe)
                if parent == probe:
                    break
                probe = parent
            resolved = os.path.realpath(absolute, strict=False)
        return os.path.normcase(os.path.abspath(resolved))

    def _grant_paths(self, paths) -> None:
        for path in paths or []:
            try:
                normalised = self._normalise_path(path)
            except (OSError, TypeError, ValueError):
                continue
            if normalised not in self._granted_paths:
                self._granted_paths.append(normalised)

    def _check_provenance(self, paths) -> list[str]:
        """Paths that were never chosen in this session, first to last."""

        def allowed(normalised: str) -> bool:
            for grant in self._granted_paths:
                if normalised == grant:
                    return True
                if os.path.isdir(grant) and normalised.startswith(
                    grant.rstrip(os.sep) + os.sep
                ):
                    return True
            return False

        refused: list[str] = []
        for path in paths or []:
            try:
                normalised = self._normalise_path(path)
            except (OSError, TypeError, ValueError):
                refused.append(str(path))
                continue
            if not allowed(normalised):
                refused.append(str(path))
        return refused

    def _integrity_refusal(self) -> dict | None:
        """Refuse document work unless startup and first-use verification pass."""
        message = verification_refusal()
        if message:
            return {"ok": False, "error": message}
        message = recheck_runtime()
        if not message:
            return None
        return {"ok": False, "error": message}

    def _export_warning_refusal(self) -> dict | None:
        """Stop the first external pack write until the sharing notice is accepted."""
        if not _pack_export_warning_required():
            return None
        return {
            "ok": False,
            "export_warning_required": True,
            "error": (
                "Client packs saved outside the app library are not encrypted. "
                "Review the sharing notice before writing this pack."
            ),
        }

    def _refuse_unpicked(self, paths, noun: str) -> dict | None:
        if not isinstance(paths, (list, tuple)):
            return {"ok": False, "error": f"No {noun} were given."}
        if not paths:
            return {"ok": False, "error": f"No {noun} were chosen."}
        refused = self._check_provenance(list(paths))
        if not refused:
            return None
        names = ", ".join(Path(item).name or item for item in refused[:3])
        more = f" (+{len(refused) - 3} more)" if len(refused) > 3 else ""
        return {
            "ok": False,
            "error": (
                f"{noun.capitalize()} were named that were not chosen in this app, "
                f"so nothing was imported: {names}{more}. "
                "Pick the folder again from the app, or drop it into the window."
            ),
        }

    def pick_files(self) -> dict:
        if _WINDOW is None:
            return {"ok": False, "paths": [], "error": "Window is not ready."}
        try:
            picked = _pick_paths(
                _dialog_open(),
                _picker_start_dir(),
                allow_multiple=True,
                file_types=(
                    "All files (*.*)",
                    "Client documents (*.pdf;*.json;*.xml;*.zip;*.txt;*.csv;*.xlsx;*.xls;*.xlsm;*.xlsb;*.doc;*.docx;*.docm;*.rtf;*.odt;*.ods;*.odp;*.ppt;*.pptx;*.pptm;*.pps;*.ppsx;*.ppsm;*.pot;*.epub;*.jpg;*.jpeg;*.png;*.webp;*.tif;*.tiff)",
                ),
            )
        except Exception as exc:
            return {"ok": False, "paths": [], "error": str(exc)}
        self._grant_paths(picked or [])
        return {"ok": True, "paths": list(picked or [])}

    def pick_output_folder(self) -> dict:
        if _WINDOW is None:
            return {"ok": False, "error": "Window is not ready."}
        try:
            picked = _WINDOW.create_file_dialog(_dialog_folder())
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        if not picked:
            return {"ok": False, "error": "No folder was chosen."}
        try:
            path = set_output_root(picked[0])
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        self._grant_paths(picked[:1])
        return {
            "ok": True,
            "output_path": str(path),
            "path_warnings": path_sync_warnings(str(path)),
        }

    def set_output_folder(self, path: str) -> dict:
        try:
            dest = set_output_root(path)
            return {
                "ok": True,
                "output_path": str(dest),
                "path_warnings": path_sync_warnings(str(dest)),
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def get_export_warning_status(self) -> dict:
        try:
            return {
                "ok": True,
                "required": _pack_export_warning_required(),
                "acknowledged": is_export_warning_acknowledged(),
                "outside_library": _output_writes_outside_library(),
                "guidance": list(EXPORT_SHARING_GUIDANCE),
            }
        except Exception:
            return {"ok": False, "error": "Could not check the export notice."}

    def acknowledge_export_warning(self) -> dict:
        try:
            from apps.engine import export_notice

            export_notice.acknowledge(include_external_pack_warning=True)
            return {"ok": True, "required": _pack_export_warning_required()}
        except Exception:
            return {"ok": False, "error": "Could not save the export notice acknowledgement."}

    def pick_folder(self) -> dict:
        if _WINDOW is None:
            return {"ok": False, "paths": [], "error": "Window is not ready."}
        try:
            picked = _pick_paths(
                _dialog_folder(), _picker_start_dir(), allow_multiple=True
            )
        except Exception as exc:
            return {"ok": False, "paths": [], "error": str(exc)}
        self._grant_paths(picked or [])
        return {"ok": True, "paths": list(picked or [])}

    def take_drop_paths(self) -> dict:
        try:
            from webview.dom import _dnd_state
        except Exception:
            return {"ok": True, "paths": []}
        leftover = list(_dnd_state.get("paths") or [])
        _dnd_state["paths"] = []
        paths: list[str] = []
        for item in leftover:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                paths.append(str(item[1]))
            elif isinstance(item, str) and item:
                paths.append(item)
        self._grant_paths(paths)
        return {"ok": True, "paths": paths}

    # -- folder health ---------------------------------------------------

    def analyse_folder(self, path: str, answers: dict | None = None) -> dict:
        """Read a folder and explain how its documents fit together.

        The bridge runs a call off the window thread (the preview pane relies on
        the same), so the folder is analysed inline and the finished report goes
        back in one answer rather than a job the window has to poll.
        """
        folder = Path(str(path or "").strip())
        refused = self._check_provenance([str(folder)])
        if refused:
            return {
                "ok": False,
                "error": (
                    "That folder was not chosen in this app, so it was not read. "
                    "Pick the folder again from the app, or drop it into the window."
                ),
            }
        if not folder.exists():
            return {"ok": False, "error": "That folder was not found. Choose it again."}
        if not folder.is_dir():
            return {
                "ok": False,
                "error": "That is a file, not a folder. Choose the folder that holds the documents.",
            }
        if not answers or not isinstance(answers, dict):
            answers = None
        try:
            from apps.engine.folder_health import analyse, format_report

            report = analyse(folder, answers)
            text = format_report(report)
        except PermissionError:
            return {
                "ok": False,
                "error": "That folder cannot be opened. Check that you are allowed to read it.",
            }
        except OSError as exc:
            return {"ok": False, "error": f"Could not read that folder. {exc}"}
        except Exception:  # noqa: BLE001 - the pane needs a message, not a traceback
            return {"ok": False, "error": "Could not read that folder. Nothing was changed."}
        return {"ok": True, "report": report, "text": text}

    def get_folder_answers(self, client_id: int) -> dict:
        """The answers this client gave last time, so the questions are asked once."""
        client_pk = _clean_bridge_id(client_id)
        if client_pk is None:
            return {"ok": False, "error": "Client was not found."}
        session = get_session()
        try:
            row = session.get(Client, client_pk)
            if row is None:
                return {"ok": False, "error": "Client was not found."}
            extras = _profile_extras(row.profile_json)
            try:
                from apps.engine.folder_health import sanitize_answers

                answers = sanitize_answers(extras.get("pack_answers"))
            except Exception:  # noqa: BLE001 - strict JSON must survive legacy rows
                raw = extras.get("pack_answers")
                answers = {}
                if isinstance(raw, dict):
                    choices = {"scheme": ("regular", "composition"), "entity": ("proprietor", "company")}
                    for key, allowed in choices.items():
                        value = raw.get(key)
                        if isinstance(value, str) and value.strip().lower() in allowed:
                            answers[key] = value.strip().lower()
                    if isinstance(raw.get("cash"), bool):
                        answers["cash"] = raw["cash"]
            pack_key = extras.get("pack_key")
            if not isinstance(pack_key, str) or not _PACK_KEY_RE.fullmatch(pack_key):
                pack_key = ""
            return {
                "ok": True,
                "pack_key": pack_key,
                "answers": answers,
            }
        finally:
            session.close()

    def save_folder_answers(
        self,
        client_id: int,
        answers: dict,
        pack_key: str | None = None,
    ) -> dict:
        """Remember this client's answers without touching the rest of the profile."""
        client_pk = _clean_bridge_id(client_id)
        if client_pk is None:
            return {"ok": False, "error": "Client was not found."}
        try:
            cleaned_answers = _clean_folder_answers(answers)
            if pack_key not in (None, ""):
                if not isinstance(pack_key, str) or not _PACK_KEY_RE.fullmatch(pack_key):
                    raise ValueError("That rule pack name was not understood.")
            else:
                pack_key = ""
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        session = get_session()
        try:
            row = session.get(Client, client_pk)
            if row is None:
                return {"ok": False, "error": "Client was not found."}
            extras = _profile_extras(row.profile_json)
            extras["pack_answers"] = cleaned_answers
            if pack_key:
                extras["pack_key"] = pack_key
            row.profile_json = json.dumps(extras, allow_nan=False)
            session.commit()
        except Exception:  # noqa: BLE001 - a failed save must not reach the window
            session.rollback()
            return {"ok": False, "error": "Could not save those answers. Nothing was changed."}
        finally:
            session.close()
        return {"ok": True}

    def list_zip_import_members(self, path: str) -> dict:
        from apps.engine.archives import zip_members

        if not isinstance(path, str) or Path(path).suffix.lower() != ".zip":
            return {"ok": False, "error": "Choose a ZIP file."}
        refusal = self._refuse_unpicked([path], "ZIP files")
        if refusal:
            return refusal
        try:
            return {"ok": True, **zip_members(Path(self._normalise_path(path)))}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def start_dump(self, period_id: int, paths: list[str], zip_selections=None) -> dict:
        blocked = self._integrity_refusal()
        if blocked:
            return blocked
        try:
            updates.assert_update_allows_ingest()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        refusal = self._refuse_unpicked(paths, "files or folders")
        if refusal:
            return refusal
        if not paths:
            return {"ok": False, "error": "No files or folders were chosen."}
        selections = {}
        if zip_selections is not None:
            from apps.engine.archives import MAX_ARCHIVE_ENTRIES, MAX_ARCHIVE_HEADERS

            supplied = {self._normalise_path(path) for path in paths}
            if not isinstance(zip_selections, list) or len(zip_selections) > len(supplied):
                return {"ok": False, "error": "Choose the ZIP files again."}
            for choice in zip_selections:
                if not isinstance(choice, dict):
                    return {"ok": False, "error": "Choose the ZIP files again."}
                path, snapshot, members = choice.get("path"), choice.get("snapshot"), choice.get("members")
                if (not isinstance(path, str) or Path(path).suffix.lower() != ".zip"
                        or not isinstance(snapshot, str) or not 1 <= len(snapshot) <= 150
                        or not isinstance(members, list) or not 1 <= len(members) <= MAX_ARCHIVE_ENTRIES
                        or any(type(i) is not int or not 0 <= i < MAX_ARCHIVE_HEADERS for i in members)
                        or len(members) != len(set(members))):
                    return {"ok": False, "error": "Choose the ZIP files again."}
                key = self._normalise_path(path)
                if key not in supplied or key in selections:
                    return {"ok": False, "error": "Choose the ZIP files again."}
                selections[key] = {"snapshot": snapshot, "members": members}
        period_key = _clean_bridge_id(period_id)
        if period_key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            # The worker walks folders, expands archives, and charges quota
            # against the actual count. Never run those disk operations twice.
            assert_can_ingest(0)
            refusal = self._export_warning_refusal()
            if refusal:
                return refusal
            def run(job_id):
                if selections:
                    return ingest_paths(job_id, paths, zip_selections=selections)
                return ingest_paths(job_id, paths)

            job = _admit_job(period_key, run)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        # Remembered here (not in the worker) so the folder is offered again
        # even if the import is stopped straight after it starts. _admit_job
        # already runs the worker; running it again would import twice.
        _remember_import_folder(list(paths))
        return {"ok": True, "job_id": job["id"]}

    def get_job(self, job_id: int) -> dict:
        key = _clean_bridge_id(job_id)
        if key is None:
            return {"ok": False, "error": "Job was not found."}
        job = get_job(key)
        if job is None:
            return {"ok": False, "error": "Job was not found."}
        return {"ok": True, "job": job}

    def override_kind(self, file_id: int, kind: str) -> dict:
        key = _clean_bridge_id(file_id)
        if key is None:
            return {"ok": False, "error": "That file was not found."}
        try:
            row = override_kind(key, kind)
            return {"ok": True, "file": row}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def set_file_currency(self, file_id: int, code: str = "") -> dict:
        key = _clean_bridge_id(file_id)
        if key is None:
            return {"ok": False, "error": "That file was not found."}
        if code is not None and not isinstance(code, str):
            return {"ok": False, "error": "Choose a currency code from the list."}
        try:
            row = set_file_currency(key, code or None)
            return {"ok": True, "file": row}
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def remove_period_file(self, file_id: int) -> dict:
        key = _clean_bridge_id(file_id)
        if key is None:
            return {"ok": False, "error": "That file was not found."}
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        try:
            removed = remove_period_file(key)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not remove this file. Nothing was changed."}
        desk = self.get_period_desk(removed["period_id"])
        if not desk.get("ok"):
            # The file is gone; let the caller refresh rather than claim failure.
            return {"ok": True, "removed_file_id": removed["file_id"], "refresh": True}
        return {**desk, "removed_file_id": removed["file_id"]}

    def remove_duplicate_files(self, period_id: int) -> dict:
        """Remove the extra copies of documents stored twice in this month.

        Everything after the earliest copy is removed and the pack is rebuilt
        once per removal, so the month stops counting each record twice.
        """
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "removed": 0, "names": [], "error": "Period was not found."}
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        try:
            return remove_duplicate_files(key)
        except (TypeError, ValueError) as exc:
            return {"ok": False, "removed": 0, "names": [], "error": str(exc)}
        except Exception:
            return {
                "ok": False,
                "removed": 0,
                "names": [],
                "error": "Could not remove the duplicate files. Nothing was changed.",
            }

    def reparse_period(self, period_id: int) -> dict:
        try:
            updates.assert_update_allows_ingest()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        try:
            job = _admit_job(key, lambda job_id: reparse_period(key, job_id))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "job_id": job["id"]}

    def cancel_job(self, job_id: int) -> dict:
        """Ask the running import to stop after the file it is on."""
        key = _clean_bridge_id(job_id)
        if key is None:
            return {"ok": False, "error": "Job was not found."}
        try:
            from apps.engine.dump import cancel_job

            result = cancel_job(key)
            return {"ok": True, **result}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            return {"ok": False, "error": "Could not cancel this job."}

    def open_bank_pack(self, period_id: int, key: str = "") -> dict:
        period_key = _clean_bridge_id(period_id)
        if period_key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            path = open_pack_path(period_key, key or None)
            _open_path(path)
            return {"ok": True, "path": path}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError as exc:
            return {"ok": False, "error": f"Could not open Excel. {exc}"}

    def open_pack_folder(self, period_id: int) -> dict:
        period_key = _clean_bridge_id(period_id)
        if period_key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            path = open_pack_folder(period_key)
            _open_path(path)
            return {"ok": True, "path": path}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def set_recon_decision(
        self,
        period_id: int,
        row_key: str,
        decision: str,
        reason_code: str = "",
        note: str = "",
    ) -> dict:
        pid = _clean_bridge_id(period_id)
        if pid is None or get_period(pid) is None:
            return {"ok": False, "error": "Period was not found."}
        if not isinstance(row_key, str) or not row_key.strip() or len(row_key) > 320:
            return {
                "ok": False,
                "error": "That reconciliation row was not found. Refresh the pack and try again.",
            }
        if decision is None:
            decision_value = ""
        elif not isinstance(decision, str):
            return {"ok": False, "error": "Choose accept, reject or note."}
        else:
            decision_value = decision.strip().lower()
        if decision_value not in {
            "",
            decisions.DECISION_ACCEPTED,
            decisions.DECISION_REJECTED,
            decisions.DECISION_NOTED,
        }:
            return {"ok": False, "error": "Choose accept, reject or note."}
        if note is not None and not isinstance(note, str):
            return {"ok": False, "error": "That note was not understood."}
        note_value = (note or "").strip()
        reason_value = str(reason_code or "").strip().lower()
        if reason_value and reason_value not in decisions.REASON_LABELS:
            return {
                "ok": False,
                "error": "That reason is not one of the ready-made choices.",
            }
        key_text = row_key.strip()

        # If the monthly pack block is served from the latest completed Recon
        # Centre run, route the decision there so it survives a reload and
        # reaches the run rows, audit trail and exports.
        target = _recon_pack_target(pid, key_text)
        if target is not None:
            if target.get("missing"):
                return {
                    "ok": False,
                    "error": "That reconciliation row is no longer in the latest run. Refresh the pack and try again.",
                }
            actor = self._actor()
            try:
                _apply_pack_recon_decision(
                    target, decision_value, reason_value, note_value, actor
                )
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            except Exception:
                return {
                    "ok": False,
                    "error": "Could not save that decision to the reconciliation run. Nothing was changed.",
                }
            try:
                pack = get_period_pack(pid)
            except Exception:
                pack = None
            decided_at = ""
            if isinstance(pack, dict):
                for row in (pack.get("recon") or {}).get("rows") or []:
                    if isinstance(row, dict) and row.get("row_key") == key_text:
                        decided_at = str(row.get("decision_at") or "")
                        break
            record = {
                "row_key": key_text,
                "decision": decision_value,
                "reason_code": reason_value,
                "reason_label": decisions.reason_label(reason_value),
                "note": note_value[:1000],
                "decided_by": actor if decision_value else "",
                "decided_at": decided_at if decision_value else "",
                "first_seen_at": "",
            }
            return {"ok": True, "pack": pack, "decision": record}

        # Legacy monthly-pack store, unchanged for periods with no completed
        # Recon Centre run.
        record: dict | None = None
        saved: dict[str, dict] = {}
        session = get_session()
        try:
            record = decisions.save(
                session,
                pid,
                row_key,
                decision,
                reason_code=reason_code,
                note=note,
                decided_by=_firm_name(),
            )
            session.commit()
            # The pack summary on disk was written at parse time, so re-attach
            # the saved decisions here; otherwise the tray would not show the
            # decision until the month was run again.
            saved = decisions.load(session, pid)
        except ValueError as exc:
            session.rollback()
            return {"ok": False, "error": str(exc)}
        except Exception:
            session.rollback()
            return {"ok": False, "error": "Could not save that decision."}
        finally:
            session.close()
        try:
            pack = decisions.refresh_pack(get_period_pack(pid), saved)
        except Exception:
            pack = None
        return {"ok": True, "pack": pack, "decision": record}

    def clear_recon_decision(self, period_id: int, row_key: str) -> dict:
        return self.set_recon_decision(period_id, row_key, "", "", "")

    def export_recon_exceptions(self, period_id: int) -> dict:
        return self._export_recon_file(period_id, "exceptions")

    def export_recon_audit_summary(self, period_id: int) -> dict:
        return self._export_recon_file(period_id, "summary")

    def _export_recon_file(self, period_id: int, kind: str) -> dict:
        pid = _clean_bridge_id(period_id)
        if pid is None:
            return {"ok": False, "error": "Period was not found."}
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        pack = get_period_pack(pid)
        if not pack or not pack.get("recon"):
            return {
                "ok": False,
                "error": "Run the month first; there is no reconciliation to export.",
            }
        period = get_period(pid)
        client = get_client(period["client_id"]) if period else None
        folder = Path(pack.get("path") or "")
        export_id = str(uuid4())
        stem = (
            "Exceptions_Only"
            if kind == "exceptions"
            else "Reconciliation_Summary"
        )
        dest = folder / f"{stem}_{export_id}.xlsx"
        firm_name = ""
        try:
            firm_name = str((get_firm() or {}).get("name") or "").strip()
        except Exception:  # a missing firm only leaves the masthead line out
            firm_name = ""
        try:
            if kind == "exceptions":
                write_exceptions_workbook(
                    dest,
                    client_name=(client or {}).get("name") or "",
                    period_label=(period or {}).get("label") or "",
                    recon=pack.get("recon") or {},
                    firm=firm_name,
                    export_id=export_id,
                )
            else:
                write_audit_summary(
                    dest,
                    client_name=(client or {}).get("name") or "",
                    period_label=(period or {}).get("label") or "",
                    recon=pack.get("recon") or {},
                    firm=firm_name,
                    export_id=export_id,
                )
        except OSError as exc:
            return {"ok": False, "error": f"Could not write the file: {exc}"}
        try:
            from apps.engine import export_notice

            export_notice.note_export_written(dest.parent)
        except Exception:
            pass
        try:
            _open_path(str(dest))
        except OSError:
            pass
        return {"ok": True, "path": str(dest), "export_id": export_id}
    def list_pack_versions(self, period_id: int) -> dict:
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        try:
            return {"ok": True, "versions": list_pack_versions(key)}
        except (OSError, ValueError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}

    def restore_pack_version(self, period_id: int, snapshot_id: str) -> dict:
        key = _clean_bridge_id(period_id)
        if key is None:
            return {"ok": False, "error": "Period was not found."}
        blocked = self._integrity_refusal()
        if blocked:
            return blocked
        refusal = self._export_warning_refusal()
        if refusal:
            return refusal
        try:
            result = restore_pack_version(key, str(snapshot_id))
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, **result, "pack": get_period_pack(key)}

    def get_default_profession(self) -> dict:
        return {
            "ok": True,
            "profession_key": get_default_profession(),
            "professions": profession_options(),
        }

    def set_default_profession(self, key: str) -> dict:
        try:
            value = set_default_profession(key)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "Could not save the default profession."}
        return {"ok": True, "profession_key": value}

    def set_snapshot_retention(self, days: int) -> dict:
        if type(days) is not int:
            return {
                "ok": False,
                "error": "Choose how many days to keep previous versions.",
            }
        try:
            value = set_snapshot_retention_days(days)
        except (ValueError, TypeError, OverflowError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "snapshot_retention_days": value}

    # -- recovery key ------------------------------------------------------
    #
    # The DPAPI-wrapped keyring cannot follow a Windows profile to another PC.
    # The screen saves the same keyring wrapped with a passphrase, and restores
    # it after checking the passphrase. Neither method returns key material.

    def get_recovery_status(self) -> dict:
        try:
            return {"ok": True, **recovery_key.status()}
        except Exception:
            return {
                "ok": False,
                "error": "Could not check the recovery key on this PC.",
            }

    def export_recovery_key(self, passphrase: str = "") -> dict:
        try:
            recovery_key.check_passphrase(passphrase)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if _WINDOW is None:
            return {"ok": False, "error": "Window is not ready."}
        try:
            picked = _WINDOW.create_file_dialog(
                _dialog_save(),
                directory=_picker_start_dir(),
                save_filename=recovery_key.suggested_filename(),
                file_types=(
                    "CA Unpacker recovery key (*.carecovery)",
                    "All files (*.*)",
                ),
            )
        except Exception as exc:
            return {"ok": False, "error": f"Could not open the save dialog. {exc}"}
        target = _first_picked(picked)
        if not target:
            return {"ok": False, "cancelled": True}
        try:
            return {"ok": True, **recovery_key.export_to(target, passphrase)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {
                "ok": False,
                "error": "Could not save the recovery key in that folder.",
            }

    def pick_recovery_file(self) -> dict:
        if _WINDOW is None:
            return {"ok": False, "path": "", "error": "Window is not ready."}
        try:
            picked = _pick_paths(
                _dialog_open(),
                _picker_start_dir(),
                allow_multiple=False,
                file_types=(
                    "CA Unpacker recovery key (*.carecovery)",
                    "All files (*.*)",
                ),
            )
        except Exception as exc:
            return {"ok": False, "path": "", "error": str(exc)}
        if not picked:
            return {"ok": False, "path": "", "cancelled": True}
        path = str(picked[0])
        self._grant_paths([path])
        return {"ok": True, "path": path}

    def verify_recovery_file(self, path: str = "", passphrase: str = "") -> dict:
        if self._check_provenance([path]):
            return {
                "ok": False,
                "error": "Choose the recovery key file again from this window.",
            }
        try:
            return {"ok": True, **recovery_key.verify_from(path, passphrase)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "Could not read that recovery key file."}

    def import_recovery_file(
        self, path: str = "", passphrase: str = "", replace: bool = False
    ) -> dict:
        if self._check_provenance([path]):
            return {
                "ok": False,
                "error": "Choose the recovery key file again from this window.",
            }
        try:
            return {
                "ok": True,
                **recovery_key.import_from(path, passphrase, replace=bool(replace)),
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "Could not read that recovery key file."}

    def set_file_password(self, file_id: int, password: str) -> dict:
        key = _clean_bridge_id(file_id)
        if key is None:
            return {"ok": False, "error": "That file was not found."}
        if not str(password or "").strip():
            return {"ok": False, "error": "Enter the PDF password."}
        store_file_password(key, str(password))
        return {"ok": True}

    def get_source_crop(self, file_id: int, page: int, bbox: str = "") -> dict:
        key = _clean_bridge_id(file_id)
        page_key = _clean_bridge_id(page)
        if key is None or page_key is None:
            return {"ok": False, "error": "That file was not found."}
        if bbox is not None and (not isinstance(bbox, str) or len(bbox) > 200):
            return {"ok": False, "error": "Could not crop this page."}
        return get_source_crop(key, page_key, bbox or None)

    def get_file_preview(
        self,
        file_id: int,
        page: int = 1,
        password: str = "",
        sheet: str = "",
        formatted: bool = True,
    ) -> dict:
        """One page of the source document, for the in-app preview pane."""
        key = _clean_bridge_id(file_id)
        page_key = 1 if page in (None, "", 0) else _clean_bridge_id(page)
        if key is None or page_key is None:
            return {"ok": False, "error": "Could not open that file.", "reason": "unreadable"}
        try:
            return build_preview(
                key,
                page_key,
                str(password or ""),
                str(sheet or ""),
                bool(formatted),
            )
        except (TypeError, ValueError):
            return {"ok": False, "error": "Could not open that file.", "reason": "unreadable"}
        except Exception:  # noqa: BLE001 - the pane needs a message, not a traceback
            return {"ok": False, "error": "Could not open that file.", "reason": "unreadable"}

    def get_evidence_source_preview(
        self,
        period_id: int,
        file_id: int,
        source_sha256: str,
        page: int = 1,
        password: str = "",
        sheet: str = "",
        formatted: bool = True,
    ) -> dict:
        """Preview only the retained catalog identity named by a finding."""
        period_key = _clean_bridge_id(period_id)
        file_key = _clean_bridge_id(file_id)
        page_key = 1 if page in (None, "", 0) else _clean_bridge_id(page)
        if (
            period_key is None
            or file_key is None
            or page_key is None
            or not isinstance(source_sha256, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", source_sha256)
        ):
            return {"ok": False, "error": "This finding has no verified source reference.", "reason": "missing"}
        if period_key != self._current_period_id:
            return {"ok": False, "error": "Open this period again before previewing its source.", "reason": "missing"}
        try:
            return build_preview(
                file_key,
                page_key,
                str(password or ""),
                str(sheet or ""),
                bool(formatted),
                evidence_identity=(period_key, source_sha256.lower()),
            )
        except Exception:  # noqa: BLE001 - the pane needs a message, not a traceback
            return {"ok": False, "error": "Could not open the retained source.", "reason": "unreadable"}

    def open_source_file(self, file_id: int) -> dict:
        key = _clean_bridge_id(file_id)
        if key is None:
            return {"ok": False, "error": "Could not open the stored source file."}
        try:
            path = source_file_path(key)
            if path is None:
                return {"ok": False, "error": "The stored source file is missing."}
            if not _external_source_allowed(path):
                return {"ok": False, "error": "For safety, only PDF and standard image sources can be opened externally. Use the in-app preview for other files."}
            _open_path(str(path))
        except (OSError, TypeError, ValueError, OverflowError):
            return {"ok": False, "error": "Could not open the stored source file."}
        return {"ok": True}

    def tesseract_status(self) -> dict:
        try:
            from apps.engine.ocr import tesseract_status

            return {"ok": True, **tesseract_status()}
        except Exception:
            return {"ok": True, "found": False, "path": None, "note": "OCR module not loaded"}

    def wipe_and_reset(self) -> dict:
        """Delete every client, file and pack, then reset in place.

        The window stays open and the sign-in survives: only client data is
        wiped, so the engine lazily rebuilds an empty library and the UI
        returns to the first-run setup without asking for a login again.
        """
        with _job_threads_lock:
            if _job_threads:
                return {
                    "ok": False,
                    "error": "An import or rebuild is still running. Wait for it to finish or cancel it before resetting.",
                }
            login_snapshot = auth.snapshot_auth_settings()
            owner_snapshot = {key: value for key, value in load_settings().items()
                              if key in (OWNER_KEY, VERIFY_KEY)}
            # Windows cannot remove app.log while our native fault handler
            # retains its file handle. Reopen diagnostics after the reset.
            logging_was_active = _close_fault_handler()
            try:
                wipe_all()
            except OSError:
                return {
                    "ok": False,
                    "error": "Could not finish deleting the library. Some local files may already have been removed. Close other apps using the folder before retrying.",
                }
            finally:
                if logging_was_active:
                    _enable_fault_handler()
            auth.restore_auth_settings(login_snapshot)
            if owner_snapshot:
                save_settings(owner_snapshot)
            self._workspace_prepared = False
            self._current_period_id = None
            state = self.get_state()
            return {"ok": True, **state}


def _firm_name() -> str:
    """The firm name recorded on a saved decision's audit trail."""
    try:
        firm = get_firm()
    except Exception:
        return "Firm"
    name = str((firm or {}).get("name") or "").strip()
    return name or "Firm"


def _external_source_allowed(path: Path) -> bool:
    """Do not hand user-imported executables, shortcuts or Office files to Shell."""
    magic = {
        ".pdf": (b"%PDF-",),
        ".png": (b"\x89PNG\r\n\x1a\n",),
        ".jpg": (b"\xff\xd8\xff",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".tif": (b"II*\x00", b"MM\x00*"),
        ".tiff": (b"II*\x00", b"MM\x00*"),
        ".bmp": (b"BM",),
    }.get(path.suffix.lower())
    if not magic:
        return False
    with path.open("rb") as handle:
        return handle.read(8).startswith(magic)


def _open_path(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", path])


def _bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def _has_react_recon_flag() -> bool:
    """Whether the React Reconciliation screen is opted into for this launch.

    The default is the legacy screen, so a build behaves exactly as before
    unless someone asks otherwise. ``CA_UNPACKER_REACT_RECON=1`` (or
    ``react``/``on``) turns it on for one launch; an explicit legacy value is
    accepted so a script can pin the old screen. The page reads it from
    ``get_state()`` — not from the window URL, because pywebview percent-encodes
    a query string in a local file path (``index.html?x`` becomes
    ``index.html%3Fx`` and the document is not found).
    """
    raw = os.environ.get("CA_UNPACKER_REACT_RECON", "").strip().lower()
    return raw in {"1", "on", "true", "yes", "react", "new"}


def ui_index() -> str:
    return (_bundle_root() / "ui" / "index.html").as_uri()


def app_icon_path() -> str | None:
    path = _bundle_root() / "ui" / "app-icon.ico"
    return str(path) if path.is_file() else None


def claim_taskbar_identity(app_id: str = "CAUnpacker.Desktop.1") -> None:
    """Give the process its own taskbar identity.

    Without this Windows groups the window under python.exe, so the taskbar
    button shows the Python icon even though the window frame carries ours.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def _load_icon(path: str, size: int):
    import ctypes
    from ctypes import wintypes

    image_icon = 1
    lr_loadfromfile = 0x0010
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    return user32.LoadImageW(None, path, image_icon, size, size, lr_loadfromfile)


def _send_window_icon(hwnd, path: str) -> None:
    import ctypes
    from ctypes import wintypes

    wm_seticon = 0x0080
    icon_small = 0
    icon_big = 1
    sm_cxicon = 11
    sm_cxsmicon = 49
    user32 = ctypes.windll.user32
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    # Match the desktop's icon metrics; a 32px bitmap looks blurred at 150%.
    big_size = max(32, int(user32.GetSystemMetrics(sm_cxicon) or 0))
    small_size = max(16, int(user32.GetSystemMetrics(sm_cxsmicon) or 0))
    big = _load_icon(path, big_size)
    small = _load_icon(path, small_size)
    if big:
        user32.SendMessageW(hwnd, wm_seticon, icon_big, big)
    if small:
        user32.SendMessageW(hwnd, wm_seticon, icon_small, small)


def _find_window_by_title(title: str):
    """Find our own top-level window by title, falling back to any visible one."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.EnumWindows.argtypes = [
        ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM),
        wintypes.LPARAM,
    ]
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        return hwnd

    matches: list[int] = []
    pid = os.getpid()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _visit(candidate, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(candidate, ctypes.byref(owner))
        if owner.value != pid or not user32.IsWindowVisible(candidate):
            return True
        buffer = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(candidate, buffer, 256)
        if buffer.value == title:
            matches.append(candidate)
            return False
        return True

    user32.EnumWindows(_visit, 0)
    return matches[0] if matches else None


def apply_window_icon(title: str = "CA Unpacker") -> None:
    """Put the app icon on the window (and any dev console) after it is shown."""
    if sys.platform != "win32":
        return
    path = app_icon_path()
    if not path:
        return
    try:
        import ctypes

        hwnd = _find_window_by_title(title)
        if hwnd:
            _send_window_icon(hwnd, path)
        console = ctypes.windll.kernel32.GetConsoleWindow()
        if console:
            _send_window_icon(console, path)
    except Exception:
        pass


def _log_crash(message: str) -> None:
    """Best effort: a failing log must never hide the real failure."""
    try:
        log_path = get_library_path() / "app-diagnostics.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(f"\n===== {stamp} =====\n{message.rstrip()}\n")
        # Bound the diagnostics retained on disk.
        try:
            if log_path.stat().st_size > 1_000_000:
                shutil.copyfile(log_path, log_path.with_name("app-diagnostics.log.1"))
                log_path.write_text("", encoding="utf-8")
        except OSError:
            pass
    except OSError:
        pass


_FAULT_LOG = None


def _enable_fault_handler() -> None:
    """Opt-in native crash diagnostics may include Python source paths."""
    if os.environ.get("CA_UNPACKER_NATIVE_CRASH_LOG") != "1":
        return
    global _FAULT_LOG
    if _FAULT_LOG is not None:
        return
    try:
        import faulthandler

        log_path = get_library_path() / "native-crash.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if log_path.is_file() and log_path.stat().st_size > 1_000_000:
            log_path.write_text("", encoding="utf-8")
        _FAULT_LOG = open(log_path, "a", encoding="utf-8")
        faulthandler.enable(file=_FAULT_LOG)
    except (OSError, AttributeError):
        _FAULT_LOG = None


def _close_fault_handler() -> bool:
    global _FAULT_LOG
    if _FAULT_LOG is None:
        return False
    import faulthandler

    faulthandler.disable()
    handle, _FAULT_LOG = _FAULT_LOG, None
    handle.close()
    return True


def _show_fatal(message: str) -> None:
    """Surface a startup failure as a dialog instead of a silent exit."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            0, message, "CA Unpacker", 0x00000010 | 0x00000000
        )
    except Exception as exc:
        # This is the last chance to tell the user why the app did not start;
        # if the dialog fails, the log must carry the message instead.
        _log.warning("Could not show a startup dialog (%s): %s", message, exc)


def _friendly_startup_message(error: BaseException) -> str:
    """Turn a startup exception into something a CA can act on."""
    text = str(error or "").strip()
    lowered = text.lower()
    if "newer than supported" in lowered:
        return (
            "This data folder was made by a newer version of CA Unpacker.\n\n"
            "Install the latest version and open it again. Nothing was deleted "
            "and every file is still in that folder."
        )
    if "already using this library" in lowered:
        return (
            "Another CA Unpacker window is already using this folder.\n\n"
            "Close it and try again. If no window is open, that folder is on "
            "another computer or a network drive."
        )
    if isinstance(error, PermissionError) or "permission denied" in lowered:
        return (
            "Windows would not let CA Unpacker write to its data folder.\n\n"
            "Move the folder out of OneDrive, Desktop or a synced drive, then "
            "open the app again."
        )
    if "no space left" in lowered:
        return "The disk is full, so CA Unpacker could not save its data. Free some space and try again."
    return text.splitlines()[-1] if text else "Unknown error"


def _install_crash_hooks() -> None:
    """Log uncaught errors from the main thread and from worker threads.

    pythonw has no console, so without this a crash in a worker left nothing
    behind but a closed window.
    """
    def _hook(exc_type, exc, tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            return
        _log_crash(diagnostic("main", exc, tb))

    sys.excepthook = _hook
    try:

        def _thread_hook(args) -> None:
            if args.exc_type is SystemExit:
                return
            if args.exc_value is not None:
                _log_crash(diagnostic("worker", args.exc_value, args.exc_traceback))

        threading.excepthook = _thread_hook
    except Exception as exc:
        _log.warning("Could not install the thread exception hook: %s", exc)


def _admit_job(period_id: int, fn) -> dict:
    # Admission only covers job creation and thread registration; a second
    # click arriving in that tiny window should wait for it, not fail.
    if not _job_threads_lock.acquire(timeout=5.0):
        raise ValueError("The workspace is changing. Wait a moment and try again.")
    try:
        job = start_job(period_id)
        _run_job_thread(job["id"], lambda: fn(job["id"]))
        return job
    finally:
        _job_threads_lock.release()


def _run_job_thread(job_id: int, fn) -> None:
    def work() -> None:
        try:
            fn()
        except Exception as exc:
            from apps.engine.dump import JobCancelled

            if isinstance(exc, JobCancelled):
                # The user asked to cancel: the job is already marked
                # "cancelled" and files processed so far are kept.
                return
            # Log first, but never let a logging failure stop the job from
            # being marked failed - a stuck "parsing" job blocks the period
            # until the library is deleted.
            if isinstance(exc, ValueError):
                # A refusal the CA can act on (plan limit, oversized folder,
                # busy client) already reaches the screen with its own message.
                # Filing it in the crash log made a plan decision look like a
                # fault, so it gets one plain line and no stack.
                try:
                    _log.warning("Import refused: %s", exc)
                except Exception:
                    pass
            else:
                try:
                    _log_crash(diagnostic("job", exc))
                except Exception:
                    pass
            try:
                leftover = get_job(job_id)
                if leftover is None or leftover.get("status") in {
                    "queued",
                    "routing",
                    "parsing",
                    "cancel_requested",
                }:
                    fail_job(job_id, "Could not process these files.")
            except Exception as fail_exc:
                # The job would stay "parsing" and block the period until the
                # library is reset, so record why the fallback failed.
                _log.warning(
                    "Could not mark job %s as failed after a crash: %s",
                    job_id,
                    type(fail_exc).__name__,
                )
        finally:
            with _job_threads_lock:
                _job_threads.discard(threading.current_thread())

    thread = threading.Thread(target=work, daemon=True)
    with _job_threads_lock:
        _job_threads.add(thread)
        try:
            thread.start()
        except BaseException:
            _job_threads.discard(thread)
            fail_job(job_id, "Could not start the import worker.")
            raise


def _drop_paths(event) -> list[str]:
    files = (event or {}).get("dataTransfer", {}).get("files") or []
    paths: list[str] = []
    for item in files:
        if not isinstance(item, dict):
            continue
        path = item.get("pywebviewFullPath") or item.get("path")
        if path:
            paths.append(path)
    return paths


def _bind_explorer_drop(api: DesktopApi) -> None:
    if _WINDOW is None:
        return
    try:
        from webview.dom import DOMEventHandler
    except Exception:
        return

    def on_zone_drop(_event) -> None:
        # Bind so WebView2 injects pywebviewFullPath into the JS File list.
        # JS startDump owns the job so the tray can poll.
        return None

    def _prevent(_event) -> None:
        return None

    try:
        zone = _WINDOW.dom.get_element("#drop-zone")
        if zone is not None:
            zone.events.drop += DOMEventHandler(on_zone_drop, True, True)
    except Exception:
        pass
    try:
        document = _WINDOW.dom.document
        document.events.dragover += DOMEventHandler(_prevent, True, False)
        document.events.drop += DOMEventHandler(_prevent, True, False)
    except Exception:
        pass


def _startup_auth_sync() -> None:
    try:
        auth.refresh_session()
        auth.fetch_quota()
        auth.send_heartbeat()
    except Exception:
        pass


def _acquire_single_instance_mutex() -> bool:
    """Return True when this process is the primary desktop instance."""
    global _mutex_handle
    if sys.platform != "win32":
        return True
    import ctypes

    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    library = os.path.normcase(str(get_library_path().resolve()))
    suffix = hashlib.sha256(library.encode("utf-8")).hexdigest()[:32]
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, True, _SINGLE_INSTANCE_MUTEX_NAME + "-" + suffix)
    if not handle:
        return False
    if ctypes.get_last_error() == 183:
        kernel32.CloseHandle(handle)
        return False
    _mutex_handle = handle
    return True


def _pending_deep_link_path() -> Path:
    return get_library_path() / _PENDING_AUTH_CALLBACK_FILE

# Handoff payloads written by this build carry this prefix: the URL holds
# session tokens, so it is encrypted with the same machine-bound key as the
# tokens themselves (security review L-1).  Older builds wrote the bare URL;
# reading still accepts that so a handoff written by an old build is not lost.
_PENDING_HANDOFF_PREFIX = "enc1:"


def _delegate_deep_link_to_running_instance(url: str) -> None:
    path = _pending_deep_link_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    from apps.engine import auth

    tmp = path.with_suffix(".tmp")
    tmp.write_text(_PENDING_HANDOFF_PREFIX + auth.encrypt_for_storage(url), encoding="utf-8")
    tmp.replace(path)


def _decode_pending_handoff(content: str) -> str | None:
    """The URL in a pending handoff, decrypting when the file is encrypted."""

    text = content.strip()
    if not text:
        return None
    if text.startswith(_PENDING_HANDOFF_PREFIX):
        from apps.engine import auth

        try:
            return auth.decrypt_from_storage(text[len(_PENDING_HANDOFF_PREFIX) :])
        except Exception:
            return None
    return text if text.startswith("caunpacker://") else None


def _discard_stale_pending_deep_link(max_age_seconds: float = 600.0) -> None:
    """Delete a pending sign-in link that nobody consumed.

    The file holds session tokens, so a leftover from a crashed or killed
    instance must not sit on disk.  A file written moments ago by a second
    instance is a live handoff and is left for the poller to consume.
    """

    path = _pending_deep_link_path()
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return
    if age > max_age_seconds:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _read_pending_deep_link() -> str | None:
    path = _pending_deep_link_path()
    if not path.is_file():
        return None
    for _ in range(6):
        try:
            if not path.is_file():
                return None
            url = path.read_text(encoding="utf-8").strip()
            decoded = _decode_pending_handoff(url)
            if decoded and decoded.startswith("caunpacker://"):
                path.unlink(missing_ok=True)
                return decoded
            if url:
                # non matching content, discard
                path.unlink(missing_ok=True)
                return None
            from apps.engine.windows_secrets import unprotect
            try:
                url = unprotect(protected).decode("utf-8")
            except (OSError, UnicodeError):
                # Leftovers from old builds contained plaintext. Never reuse them.
                return None
            return url if url.startswith("caunpacker://") else None
        except OSError:
            time.sleep(0.04)
    try:
        path.unlink(missing_ok=True)
    except Exception:
        pass
    return None


_UI_EVENTS: list[dict] = []
_UI_EVENTS_LOCK = threading.Lock()
_UI_EVENTS_LIMIT = 25


def _queue_ui_event(event: dict) -> None:
    """Hand work to the page from a background thread.

    pywebview's window belongs to the UI thread. Calling evaluate_js from a
    worker thread raised a COM fault (0x8001010d) and took the whole app down,
    so background code only appends here and the page drains this queue on its
    own timer (see DesktopApi.drain_ui_events and the pump in app.js).
    """
    if not event:
        return
    with _UI_EVENTS_LOCK:
        _UI_EVENTS.append(dict(event))
        del _UI_EVENTS[:-_UI_EVENTS_LIMIT]


def _drain_ui_events() -> list[dict]:
    with _UI_EVENTS_LOCK:
        events = list(_UI_EVENTS)
        _UI_EVENTS.clear()
    return events


def _on_window_shown(api: DesktopApi) -> None:
    apply_window_icon()
    _bind_explorer_drop(api)
    if _WINDOW is not None:
        try:
            # WebView2 can reset the frame icon when the document loads.
            _WINDOW.events.loaded += lambda: apply_window_icon()
        except Exception:
            pass


def _release_library_for_shutdown() -> None:
    """Give the library lock back when the window closes.

    ``webview.start()`` returns when the last window closes, and the lock file
    still named this (now finishing) process. The next launch had to work out
    whether the library was really in use. The engine may never have been built
    — a crash before the first read — so a failure here is logged and never
    raised: closing the app must not end in an error dialog.
    """
    try:
        reset_engine()
    except Exception as exc:  # noqa: BLE001 - exit must not fail on cleanup
        _log.warning("Could not release the library lock on exit: %s", exc)


DEFAULT_WINDOW_WIDTH = 1120
DEFAULT_WINDOW_HEIGHT = 760
MIN_WINDOW_WIDTH = 880
MIN_WINDOW_HEIGHT = 580


def _fit_frame_to_work_area(
    x: int,
    y: int,
    width: int,
    height: int,
    work_area_rect: tuple[int, int, int, int],
    *,
    min_width: int = MIN_WINDOW_WIDTH,
    min_height: int = MIN_WINDOW_HEIGHT,
) -> tuple[int, int, int, int]:
    """Clamp a window frame into the usable part of a monitor.

    ``work_area_rect`` is ``(left, top, width, height)`` in the same logical
    pixels the frame uses. Windows keeps the taskbar inside the monitor but
    outside the work area, so a frame sized to the full monitor hides its
    bottom edge (at 1080p and 150% DPI the last row of a client page sat under
    the taskbar and could not be clicked). The frame is only ever shrunk to
    fit, and never below the shell's minimum unless the work area itself is
    smaller than that minimum.
    """
    left, top, area_width, area_height = (int(value) for value in work_area_rect)
    x, y, width, height = int(x), int(y), int(width), int(height)
    if area_width <= 0 or area_height <= 0:
        # A screen that reports no usable area tells us nothing; leave the
        # frame alone rather than clamping it to a rectangle we cannot trust.
        return x, y, width, height

    floor_width = min(int(min_width), area_width)
    floor_height = min(int(min_height), area_height)
    width = max(floor_width, min(width, area_width))
    height = max(floor_height, min(height, area_height))

    x = max(left, min(x, left + area_width - width))
    y = max(top, min(y, top + area_height - height))
    return x, y, width, height


def _work_area_rect(screen) -> tuple[int, int, int, int]:
    """The usable rectangle of one monitor: bounds minus taskbars and app bars.

    ``webview.screens`` carries the WinForms working-area rectangle on
    ``frame``; older pywebview builds only exposed full bounds, which is how
    the taskbar ended up covering the bottom of the window. Everything here is
    in logical pixels, the same space ``create_window`` reads.
    """
    bounds = (
        int(getattr(screen, "x", 0)),
        int(getattr(screen, "y", 0)),
        int(getattr(screen, "width", 0)),
        int(getattr(screen, "height", 0)),
    )
    frame = getattr(screen, "frame", None)
    values = tuple(getattr(frame, name, None) for name in ("X", "Y", "Width", "Height"))
    if all(isinstance(value, (int, float)) for value in values):
        rect = tuple(int(value) for value in values)
    elif isinstance(frame, (tuple, list)) and len(frame) == 4:
        rect = tuple(int(value) for value in frame)
    else:
        rect = bounds

    scale = float(getattr(screen, "scale", 1.0) or 1.0)
    if scale > 0 and (rect[2] > bounds[2] or rect[3] > bounds[3]):
        # Some builds hand back physical pixels while bounds are logical; a
        # work area larger than its own monitor would make the clamp grow the
        # window instead of fitting it.
        rect = tuple(int(round(value / scale)) for value in rect)
    if rect[2] <= 0 or rect[3] <= 0:
        rect = bounds
    return rect


def _main_window_frame() -> tuple[int, int, int, int] | None:
    """The frame to open the main window with, centred in its work area.

    Returns ``None`` when pywebview cannot report screens, so the caller falls
    back to pywebview's own centring rather than guessing.
    """
    try:
        primary = webview.screens[0]
    except Exception:
        return None
    work_area = _work_area_rect(primary)
    left, top, area_width, area_height = work_area
    x = left + max(0, (area_width - DEFAULT_WINDOW_WIDTH) // 2)
    y = top + max(0, (area_height - DEFAULT_WINDOW_HEIGHT) // 2)
    return _fit_frame_to_work_area(
        x, y, DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT, work_area
    )


def main() -> None:
    claim_taskbar_identity()
    _enable_fault_handler()
    _install_crash_hooks()

    deep_link = extract_deep_link_url()
    is_primary = _acquire_single_instance_mutex()
    if not is_primary:
        if deep_link:
            try:
                _delegate_deep_link_to_running_instance(deep_link)
            except OSError:
                _show_fatal("Could not securely hand off this sign-in. Sign in directly in CA Unpacker.")
        else:
            # A second double-click used to exit silently and look like a crash.
            _show_fatal(
                "CA Unpacker is already open.\n\n"
                "Switch to the window that is already running, or close it and "
                "try again."
            )
        return

    # Verify the installed program in the background: hashing a real bundle
    # takes about 25 seconds, so the window is not held back. Document
    # processing waits for the result via DesktopApi._integrity_refusal.
    start_background_check()

    try:
        init_library()
        cleanup_stale()
        try:
            from apps.engine.legacy_preview_cache import prune_old_previews
            from apps.engine.settings import get_snapshot_retention_days

            prune_old_previews(get_snapshot_retention_days())
        except Exception as exc:  # housekeeping must not stop startup
            _log.warning("Could not prune old previews: %s", exc)
        if not _require_cloud_auth():
            get_engine()
            # A pending sign-in link holds session tokens: one left over from a
            # crashed instance must not sit on disk (security review L-1).
            try:
                _discard_stale_pending_deep_link()
            except Exception as exc:
                _log.warning("Could not clear a stale sign-in handoff: %s", exc)
            # Free any period left mid-parse by the last crash or restart,
            # then finish what can safely continue automatically.
            try:
                reconcile_interrupted_work()
                _resume_interrupted_in_background()
            except Exception as exc:
                # Otherwise the period keeps saying it is already being processed.
                _log.warning(
                    "Could not reconcile interrupted work at startup (%s)",
                    type(exc).__name__,
                )
            # Claim caunpacker:// so browser sign-in can hand the session back.
            # Best effort: the in-app form still works if this fails.
            registered, err = ensure_registered()
            if err:
                # Log but don't fail - in-app form still works
                import logging

                logging.getLogger(__name__).warning(
                    "Failed to register caunpacker:// protocol: %s", err
                )
            elif registered:
                import logging

                logging.getLogger(__name__).info(
                    "Registered caunpacker:// protocol for browser handoff"
                )
        # Auth sync talks to the network (up to three round trips). Do it in the
        # background so the window appears immediately instead of after ~45s.
        threading.Thread(target=_startup_auth_sync, daemon=True).start()
        global _WINDOW
        api = DesktopApi()
        # Open inside the monitor's work area (screen minus taskbar), centred:
        # sizing against the full monitor height used to tuck the bottom of the
        # page behind the taskbar at 150% DPI, where nothing there could be
        # clicked until the window was resized.
        frame = _main_window_frame()
        if frame is None:
            x = y = None
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        else:
            x, y, width, height = frame
        _WINDOW = webview.create_window(
            "CA Unpacker",
            ui_index(),
            js_api=api,
            width=width,
            height=height,
            x=x,
            y=y,
            min_size=(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT),
            background_color="#2C3330",
        )
        _WINDOW.events.shown += lambda: _on_window_shown(api)
        # Best-effort, non-blocking: only checks once the user is signed in.
        _schedule_startup_update_check()
        webview.start(icon=app_icon_path())
    except Exception as exc:
        _log_crash(diagnostic("startup", exc))
        _show_fatal(
            "CA Unpacker could not start.\n\n"
            f"{_friendly_startup_message(exc)}\n\n"
            f"Details were written to:\n{get_library_path() / 'app-diagnostics.log'}"
        )
        raise
    finally:
        # webview.start() returns when the window closes, and startup can fail
        # before it is reached; either way this process no longer writes to the
        # library, so the lock must not be left naming it.
        _release_library_for_shutdown()
