from types import SimpleNamespace


def test_support_summary_only_returns_allowlisted_fields(monkeypatch):
    from apps.desktop import app

    update = SimpleNamespace(
        status="error",
        error="client invoice at a private location",
        downloaded_path="private installer path",
        title="remote release title",
    )
    monkeypatch.setattr(app, "update_controller", lambda: SimpleNamespace(snapshot=lambda: update))
    result = app.DesktopApi().support_summary()
    assert set(result) == {"schema", "app_version", "platform", "build", "update_state"}
    assert result["update_state"] == "error"
    assert "private" not in repr(result)


def test_support_summary_rejects_arbitrary_state_text(monkeypatch):
    from apps.desktop import app

    monkeypatch.setattr(app, "update_controller", lambda: SimpleNamespace(
        snapshot=lambda: SimpleNamespace(status="unrecognized client text"),
    ))
    assert app.DesktopApi().support_summary()["update_state"] == "unknown"
