from apps.desktop.app import DesktopApi
from apps.engine.db import reset_engine
from apps.engine.settings import load_settings, save_settings


def test_default_profession_round_trip_and_clear(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    try:
        api = DesktopApi()
        initial = api.get_default_profession()
        assert initial["ok"]
        assert initial["profession_key"] == ""
        assert "doctor" in {item["key"] for item in initial["professions"]}
        assert "custom" not in {item["key"] for item in initial["professions"]}
        save_settings({"guide_dismissed": True})

        assert api.set_default_profession("doctor") == {"ok": True, "profession_key": "doctor"}
        assert DesktopApi().get_default_profession()["profession_key"] == "doctor"

        assert not api.set_default_profession("not-a-profession")["ok"]
        assert not api.set_default_profession("custom")["ok"]
        assert DesktopApi().get_default_profession()["profession_key"] == "doctor"

        assert api.set_default_profession("") == {"ok": True, "profession_key": ""}
        assert DesktopApi().get_default_profession()["profession_key"] == ""
        assert load_settings()["guide_dismissed"] is True
    finally:
        reset_engine()


def test_default_profession_write_failure_is_reported(monkeypatch):
    def fail_to_save(_):
        raise OSError("disk full")

    monkeypatch.setattr("apps.desktop.app.set_default_profession", fail_to_save)
    result = DesktopApi().set_default_profession("doctor")
    assert result == {"ok": False, "error": "Could not save the default profession."}


def test_default_controls_new_reviews_without_overwriting_client_or_old_pack(monkeypatch, tmp_path):
    from pathlib import Path

    from apps.engine.tests.test_stage3_bank import write_hdfc

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr("apps.desktop.app._run_job_thread", lambda _, run: run())
    monkeypatch.setattr("apps.desktop.app.updates.assert_update_allows_ingest", lambda: None)
    monkeypatch.setattr("apps.desktop.app.assert_can_ingest", lambda _: None)
    reset_engine()
    try:
        api = DesktopApi()
        source = str(write_hdfc(tmp_path))
        assert api.set_default_profession("doctor")["ok"]
        for name, chosen, expected, evidence_key in (
            ("Synthetic fallback", "", "doctor", "clinic_collection_register"),
            ("Synthetic override", "lawyer", "lawyer", "matter_fee_register"),
        ):
            client = api.create_client(name, profile={"profession_key": chosen})["client"]
            period = api.create_period(client["id"], "Jul 2026")["period"]
            api._grant_paths([source])
            result = api.start_dump(period["id"], [source])
            assert result["ok"], result
            desk = api.get_period_desk(period["id"])
            pack = desk["pack"]
            assert desk["client"]["profile"]["profession_key"] == chosen
            assert pack["file_review"]["profile"]["profession_key"] == expected
            assert evidence_key in {item["key"] for item in pack["file_review"]["checklist"]}
            assert (Path(pack["path"]) / "Treatment_Review.xlsx").is_file()
            assert (Path(pack["path"]) / "File_Review.xlsx").is_file()
            if not chosen:
                fallback_period = period["id"]

        assert api.set_default_profession("architect")["ok"]
        original = api.get_period_desk(fallback_period)["pack"]
        assert original["file_review"]["profile"]["profession_key"] == "doctor"
        assert api.reparse_period(fallback_period)["ok"]
        refreshed = api.get_period_desk(fallback_period)["pack"]
        assert refreshed["file_review"]["profile"]["profession_key"] == "architect"
        assert "project_stage_schedule" in {item["key"] for item in refreshed["file_review"]["checklist"]}
    finally:
        reset_engine()
