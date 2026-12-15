"""Independent fictional/anonymised noisy and mixed-page validation baseline."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures" / "independent_validation"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_manifest_describes_hashed_fictional_documents():
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["corpus"] == "ca-unpacker-independent-validation"
    assert manifest["fictional"] is True
    assert manifest["truth_origin"] == "independent_anonymized"
    assert "No real client document" in manifest["provenance"]
    assert manifest["file_count"] == len(manifest["files"]) == 2
    paths = {entry["path"]: entry for entry in manifest["files"]}
    assert set(paths) == {"noisy_scan_hdfc_aug2026.png", "mixed_pages_hdfc_aug2026.pdf"}
    for name, entry in paths.items():
        path = FIXTURES / name
        assert entry["truth_origin"] == "independent_anonymized"
        assert entry["kind"] == "bank"
        assert entry["rows"] == 4
        assert entry["sha256"] == _sha256(path)
        assert entry["size"] == path.stat().st_size
        assert entry["facts_mode"] in {"full", "amounts"}
        assert len(entry["facts"]) == 4

    assert paths["noisy_scan_hdfc_aug2026.png"]["facts_mode"] == "amounts"
    assert paths["mixed_pages_hdfc_aug2026.pdf"]["facts_mode"] == "full"


def test_generator_builds_a_complete_independent_set(tmp_path):
    from tools.independent_validation import build_validation_set

    manifest = build_validation_set(tmp_path / "set")
    root = tmp_path / "set"
    assert manifest["truth_origin"] == "independent_anonymized"
    assert sorted(path.name for path in root.iterdir()) == [
        "manifest.json",
        "mixed_pages_hdfc_aug2026.pdf",
        "noisy_scan_hdfc_aug2026.png",
    ]
    on_disk = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk["file_count"] == 2
    for entry in on_disk["files"]:
        assert entry["sha256"] == _sha256(root / entry["path"])


def test_noisy_and_mixed_page_documents_grade_separately(tmp_path, monkeypatch):
    from apps.engine.ocr import ocr_available

    if not ocr_available():
        pytest.skip("independent noisy/mixed validation needs the local OCR engine")

    import corpus_run

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "test-library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "0")
    out = tmp_path / "validation"
    shutil.copytree(FIXTURES, out)
    corpus_run.main(["--out", str(out), "--profile", "smoke", "--no-isolate"])

    report = json.loads((out / "corpus_field_accuracy.json").read_text(encoding="utf-8"))
    families = {(row["family"], row["truth_origin"]): row for row in report["families"]}
    assert set(families) == {
        ("bank_scan", "independent_anonymized"),
        ("bank_pdf", "independent_anonymized"),
    }
    for row in families.values():
        assert row["measured_documents"] == 1
        assert row["truth_rows"] == row["aligned_rows"] == 4
        assert row["missing_rows"] == row["extra_rows"] == 0
        assert row["fields"]["date"] == {"correct": 4, "expected": 4, "accuracy": 1.0}
        assert row["fields"]["amount"] == {"correct": 4, "expected": 4, "accuracy": 1.0}

    scan = families[("bank_scan", "independent_anonymized")]
    assert scan["fields"]["narration"]["expected"] == 0
    mixed = families[("bank_pdf", "independent_anonymized")]
    assert mixed["fields"]["narration"] == {"correct": 4, "expected": 4, "accuracy": 1.0}

    with (out / "corpus_report.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert {row["result"] for row in rows} == {"pass"}
    assert {row["actual_balance"] for row in rows} == {"match"}
