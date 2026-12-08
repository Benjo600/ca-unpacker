"""The React Reconciliation screen is opt-in and off unless asked for."""

from apps.desktop.app import _has_react_recon_flag, ui_index


def test_ui_index_has_no_query_string(monkeypatch) -> None:
    """The flag travels in get_state, not the URL.

    pywebview percent-encodes a query string in a local file path
    (``index.html?x`` becomes ``index.html%3Fx``), so a query string here
    produced a "File not found" window. The URL must stay a plain file URI.
    """

    monkeypatch.setenv("CA_UNPACKER_REACT_RECON", "1")
    url = ui_index()
    assert url.endswith("/ui/index.html")
    assert "?recon=" not in url
    assert "%3F" not in url


def test_the_flag_is_off_by_default(monkeypatch) -> None:
    monkeypatch.delenv("CA_UNPACKER_REACT_RECON", raising=False)
    assert _has_react_recon_flag() is False


def test_react_recon_flag_is_recognised(monkeypatch) -> None:
    for value in ("1", "on", "true", "yes", "react", "new", " React "):
        monkeypatch.setenv("CA_UNPACKER_REACT_RECON", value)
        assert _has_react_recon_flag() is True, value


def test_blank_or_unknown_flag_keeps_the_legacy_screen(monkeypatch) -> None:
    for value in ("", "0", "off", "legacy", "sometimes"):
        monkeypatch.setenv("CA_UNPACKER_REACT_RECON", value)
        assert _has_react_recon_flag() is False, value
