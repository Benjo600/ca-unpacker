from types import SimpleNamespace

import pytest

from apps.engine import classifier, import_limits, library, pipeline
from apps.engine.parsers.gstr import parse_gstr_file


def _pack(tmp_path, monkeypatch, outputs):
    root = tmp_path / "pack"
    root.mkdir()
    monkeypatch.setattr(pipeline, "_period_output_folder", lambda _id: root)
    monkeypatch.setattr(pipeline, "get_period_pack", lambda _id: {"outputs": outputs})
    return root


def test_pack_open_allows_only_expected_app_outputs(tmp_path, monkeypatch):
    outputs = []
    root = _pack(tmp_path, monkeypatch, outputs)
    good = root / "Bank_Statement_Cleaned.xlsx"
    good.touch()
    outputs.append({"key": "bank", "path": str(good)})
    assert pipeline.open_pack_path(1, "bank") == str(good)

    wrong = tmp_path / good.name
    wrong.touch()
    outputs[0]["path"] = str(wrong)
    with pytest.raises(ValueError, match="not available"):
        pipeline.open_pack_path(1, "bank")


def test_pack_open_does_not_follow_linked_export(tmp_path, monkeypatch):
    outputs = []
    root = _pack(tmp_path, monkeypatch, outputs)
    target = tmp_path / "actual.xlsx"
    target.touch()
    link = root / "Bank_Statement_Cleaned.xlsx"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks unavailable")
    outputs.append({"key": "bank", "path": str(link)})
    with pytest.raises(ValueError, match="not available"):
        pipeline.open_pack_path(1, "bank")


def test_gstr_limit_enforced_for_both_classification_and_parser(tmp_path, monkeypatch):
    monkeypatch.setattr(import_limits, "MAX_GSTR_JSON_BYTES", 20)
    source = tmp_path / "export.json"
    source.write_bytes(b'{"b2b": []}' + b" " * 20)
    assert "size limit" in classifier.classify_path(source).reason
    assert "size limit" in parse_gstr_file(source, "gstr_1")["error"]


def test_tally_classification_does_not_read_beyond_sample(tmp_path):
    source = tmp_path / "report.xml"
    source.write_bytes(b" " * 8000 + b"<ENVELOPE><VOUCHER/></ENVELOPE>")
    assert classifier.classify_path(source).kind == "unknown"


def test_parse_diagnostics_omit_names_and_exception_text(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "get_library_path", lambda: tmp_path)
    row = SimpleNamespace(id=10, original_name="private-client-name.pdf")
    try:
        raise ValueError("private-client-value-and-password")
    except ValueError as error:
        pipeline._log_parse_failure(row, "bank", error)
    log = (tmp_path / "parse-diagnostics.log").read_text(encoding="utf-8")
    assert "file=10" in log and "error=ValueError" in log
    assert "private-client" not in log


def test_pack_component_is_safe_on_windows_and_stays_under_export_root(tmp_path, monkeypatch):
    from apps.engine import settings

    monkeypatch.setattr(settings, "get_output_root", lambda: tmp_path)
    assert settings.period_output_dir("...", "CON. ").relative_to(tmp_path).parts == (
        "Untitled", "_CON",
    )
