"""Synthetic fixtures prove the report denominator and grading entry point."""

import csv
import json

from apps.engine.tests.test_corpus_facts import ACTUAL_ROWS, actual, bank_entry
from tools.docfactory.field_accuracy import measure_fields, summarize_fields


def test_row_alignment_survives_reorder_and_keeps_expected_denominator():
    changed = dict(ACTUAL_ROWS[1], debit=250.51)
    extra = {"date": "2026-07-12", "description": "Completely different", "credit": 999}
    score = measure_fields(bank_entry(), actual([changed, extra, ACTUAL_ROWS[0]]), True)

    assert score["aligned_rows"] == 2
    assert score["extra_rows"] == 1
    assert score["fields"] == {
        "date": {"correct": 2, "expected": 2},
        "narration": {"correct": 2, "expected": 2},
        "amount": {"correct": 1, "expected": 2},
    }

    missing = measure_fields(bank_entry(), actual([ACTUAL_ROWS[1]]), True)
    assert missing["missing_rows"] == 1
    assert missing["fields"]["amount"] == {"correct": 1, "expected": 2}


def test_ties_are_unaligned_and_inferred_rows_are_counted_as_extra():
    first = ACTUAL_ROWS[0]
    bridge = dict(first, flags=["inferred_from_balance"], description="Inferred from the balance gap")
    score = measure_fields(
        bank_entry([bank_entry()["facts"][0]]),
        actual([dict(first, credit=1001), dict(first, credit=1002), bridge]),
        True,
    )
    assert (score["aligned_rows"], score["missing_rows"], score["extra_rows"]) == (0, 1, 3)
    assert score["ambiguous_truth_rows"] == 1
    assert score["inferred_extra_rows"] == 1


def test_exact_duplicate_rows_consume_truth_one_at_a_time():
    entry = bank_entry([bank_entry()["facts"][0]] * 2)
    score = measure_fields(entry, actual([ACTUAL_ROWS[0], ACTUAL_ROWS[0], ACTUAL_ROWS[0]]), True)
    assert (score["aligned_rows"], score["missing_rows"], score["extra_rows"]) == (2, 0, 1)


def test_scan_narration_unscored_and_truth_origins_kept_separate():
    entry = bank_entry()
    entry.update(path="docs/banks/bank.png", facts_mode="amounts", requires=["ocr"])
    synthetic = measure_fields(entry, actual(), True)
    independent_label = measure_fields(dict(entry, truth_origin="independent_anonymized"), actual(), True)
    unsupported = measure_fields(entry, None, False)
    unannotated = measure_fields({"family": "invoices", "kind": "invoice", "path": "invoice.pdf"}, None, True)
    assert synthetic["fields"]["narration"] == {"correct": 0, "expected": 0}
    summary = summarize_fields([synthetic, independent_label, unsupported, unannotated])
    reports = {(r["family"], r["truth_origin"]): r for r in summary["families"]}
    scan = reports[("bank_scan", "synthetic_fixture")]
    assert scan["fields"]["narration"]["accuracy"] is None
    assert scan["excluded_truth_rows"] == 2
    assert reports[("bank_scan", "independent_anonymized")]["measured_documents"] == 1
    assert reports[("invoices", "synthetic_fixture")]["unannotated_documents"] == 1


def test_corpus_entrypoint_reports_real_bank_and_vendor_extraction(tmp_path, monkeypatch):
    import corpus_run
    from build_corpus import Corpus, build_banks
    from tools.docfactory.generate import build_vendor_statements

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "test-library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "0")
    output = tmp_path / "corpus"
    corpus = Corpus(output, seed=11, profile="smoke", write_gallery=False)
    build_banks(corpus, plan=[("clean_text", 1)], extras=False)
    build_vendor_statements(corpus, [("csv", 1)])
    corpus.write_manifest()
    corpus_run.main(["--out", str(output), "--profile", "smoke", "--no-isolate"])

    report = json.loads((output / "corpus_field_accuracy.json").read_text())
    reports = {row["family"]: row for row in report["families"]}
    assert set(reports) == {"bank_pdf", "vendor_statement"}
    for family in reports.values():
        assert family["truth_origin"] == "synthetic_fixture"
        assert family["fields"]["date"]["expected"] > 0
        assert family["fields"]["amount"]["correct"] == family["truth_rows"]
        assert family["fields"]["amount"]["accuracy"] == 1
        assert family["fields"]["narration"]["expected"] == family["truth_rows"]
    with (output / "corpus_report.csv").open(newline="") as handle:
        graded = list(csv.DictReader(handle))
    measurements = [json.loads(row["field_accuracy"]) for row in graded]
    assert len(measurements) == 2
    assert all(m["status"] == "measured" for m in measurements)
    from factory_report import build_snapshot, write_report

    snapshot = build_snapshot(graded)
    assert snapshot["field_accuracy"] == report
    markdown = write_report(output, snapshot, previous=None).read_text()
    assert "Field accuracy against row truth" in markdown
    assert "24/24" in markdown and "8/8" in markdown
