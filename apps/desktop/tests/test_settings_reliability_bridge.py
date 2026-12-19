"""Bridge-level settings concurrency and import usage accounting regressions."""
from __future__ import annotations

import threading

import pytest

from apps.desktop import app as desktop_app
from apps.engine import auth, dump, license as license_module, settings
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period


_HEADER = "Date,Description,Debit,Credit,Balance\n"


@pytest.fixture
def bridge_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(auth, "get_session", lambda: None)
    reset_engine()
    try:
        save_firm("Bridge reliability firm")
        create_client("Bridge reliability client")
        yield tmp_path
    finally:
        reset_engine()


def test_bridge_settings_concurrency_and_import_usage_never_fail_or_drop_charges(
    bridge_env, monkeypatch
):
    license_module.activate_key("PRO-TEST", network_available=False)
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    api = desktop_app.DesktopApi()
    client_id = api.get_state()["clients"][0]["id"]
    period = create_period(client_id, "Jul 2026")["id"]
    folder = bridge_env / "batch"
    folder.mkdir()
    for index in range(24):
        opening = 5000 + index * 10
        (folder / f"statement_{index}.csv").write_text(
            _HEADER
            + f"01/07/2026,Opening deposit,,{opening}.00,{opening}.00\n"
            + f"02/07/2026,UPI/FEE{index},15.00,,{opening - 15}.00\n",
            encoding="utf-8",
        )
    job_id = dump.start_job(period)["id"]
    stop = threading.Event()
    errors: list[BaseException] = []
    failed_saves: list[object] = []

    def writer(seed: int) -> None:
        try:
            for step in range(35):
                results = [
                    api.set_guide_dismissed(bool((step + seed) % 2)),
                    api.save_ui_location(
                        {"pane": "dump", "clientId": client_id, "periodId": period, "step": step}
                    ),
                    api.set_snapshot_retention(3 + ((step + seed) % 5)),
                ]
                for result in results:
                    if not (isinstance(result, dict) and result.get("ok") is True):
                        failed_saves.append(result)
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    def reader() -> None:
        try:
            while not stop.is_set():
                api.get_state()
                api.get_default_profession()
                api.get_export_warning_status()
                settings.load_settings()
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=reader) for _ in range(3)]
    threads.extend(threading.Thread(target=writer, args=(i,)) for i in range(2))
    for thread in threads:
        thread.start()
    try:
        result = dump.ingest_paths(job_id, [str(folder)])
    finally:
        stop.set()
        for thread in threads:
            thread.join()

    assert errors == []
    assert failed_saves == []
    assert result["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 24
    job = api.get_job(job_id)
    assert job["ok"] and job["job"]["status"] in {"done", "done_with_warnings"}
    state = api.get_state()
    assert state["license"]["files_used"] == 24
    assert settings.load_settings().get("guide_dismissed") in {True, False}
