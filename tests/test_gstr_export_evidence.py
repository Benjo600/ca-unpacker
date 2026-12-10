import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from apps.engine.pack.gstr_export_evidence import EVIDENCE_NAME, source_reference, write_evidence
from apps.engine.pack.gstr_json import build_gstr1_json, build_gstr3b_json
from apps.engine.validators.gstin import CHARS, gstin_checksum_ok


def _gstin(prefix):
    return next(prefix + check for check in CHARS if gstin_checksum_ok(prefix + check))


def fixture():
    seller = _gstin("29AAAAA0000A1Z")
    buyer = _gstin("29BBBBB1111B1Z")
    meta = {"gstin": seller, "fp": "112026"}
    def item(ref, amount, *, gstin=None, pos="29", hsn="1001", note=None):
        return {
            "source": r"C:\\Client Private\\sensitive.xlsx",
            "invoice_number": ref,
            "invoice_date": "2026-11-04",
            "gstin": gstin,
            "taxable_value": amount,
            "place_of_supply": pos,
            "hsn": hsn,
            "document_type": "credit note" if note == "C" else "",
            "igst": amount * 0.18 if pos != "29" else 0,
            "cgst": amount * 0.09 if pos == "29" else 0,
            "sgst": amount * 0.09 if pos == "29" else 0,
            "rate": 18,
        }
    rows = [
        item("I-1", 100, gstin=buyer),
        item("I-1", 200, gstin=buyer),
        item("I-1", 300, gstin=buyer, hsn="1002"),
        item("I-2", 400),
        item("I-3", 500),
        item("I-4", 300000, pos="27"),
        item("N-1", 60, gstin=buyer, note="C"),
        item("N-2", 70, note="C"),
        item("I-5", 0),
    ]
    rows.append(dict(rows[0]))  # duplicate of first input; must not appear in lineage
    return rows, meta


def _get_pointer(document, pointer):
    for key in pointer.split("/")[1:]:
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


class GstrExportEvidenceTests(unittest.TestCase):
    def test_trace_covers_all_gstr1_tables_and_aggregates_exactly(self):
        rows, meta = fixture()
        trace = {}
        payload = build_gstr1_json(rows, meta, trace=trace)
        self.assertEqual(json.dumps(payload), json.dumps(build_gstr1_json(rows, meta)))
        self.assertEqual(trace, {
            "/b2b/0/inv/0": [0, 1, 2],
            "/b2b/0/inv/0/itms/0": [0, 1],
            "/b2b/0/inv/0/itms/1": [2],
            "/b2cs/0": [3, 4],
            "/b2cl/0/inv/0": [5],
            "/b2cl/0/inv/0/itms/0": [5],
            "/cdnr/0/nt/0": [6],
            "/cdnr/0/nt/0/itms/0": [6],
            "/cdnur/0": [7],
            "/hsn/data/0": [0, 1, 3, 4, 5, 6, 7],
            "/hsn/data/1": [2],
            "/gt": list(range(8)),
            "/cur_gt": list(range(8)),
        })
        for pointer in trace:
            self.assertIsNotNone(_get_pointer(payload, pointer))

    def test_gstr3b_many_to_one_excludes_non_contributors_and_preserves_credit_sign(self):
        rows, meta = fixture()
        trace = {}
        payload = build_gstr3b_json(rows, meta, trace=trace)
        self.assertEqual(payload, build_gstr3b_json(rows, meta))
        pointer = "/sup_details/osup_det"
        self.assertEqual(trace, {pointer: list(range(8))})
        self.assertEqual(_get_pointer(payload, pointer)["txval"], 301370)

    def test_manifest_hashes_exact_bytes_and_never_leaks_source_paths(self):
        rows, meta = fixture()
        refs = [
            {**source_reference(17, "A"*64, 3), "absolute_path": "never-copy-this"},
            source_reference(17, r"C:\\Private.xlsx", 4),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            prepared = []
            for key, name, builder in (
                ("gstr_1_json", "GSTR_1_Upload.json", build_gstr1_json),
                ("gstr_3b_json", "GSTR_3B_Upload.json", build_gstr3b_json),
            ):
                trace = {}
                payload = path / name
                # CRLF also verifies hashing uses actual file bytes.
                payload.write_bytes(json.dumps(builder(rows, meta, trace=trace), indent=2)
                                    .replace("\n", "\r\n").encode("utf-8"))
                prepared.append((key, payload, trace))
            evidence = path / EVIDENCE_NAME
            write_evidence(evidence, prepared, refs)
            original_text = evidence.read_text(encoding="utf-8")
            original = json.loads(original_text)
            self.assertTrue(original["do_not_upload"])
            self.assertNotIn("never-copy-this", original_text)
            self.assertNotIn("Private", original_text)
            self.assertNotIn("sensitive.xlsx", original_text)
            ids = [original["evidence_id"]]
            for export, (_, payload, _) in zip(original["exports"], prepared):
                ids.append(export["export_id"])
                self.assertEqual(export["payload_sha256"], hashlib.sha256(payload.read_bytes()).hexdigest())
                records = export["source_records"]
                self.assertEqual(set(records), {str(i) for i in range(1, 9)})
                self.assertEqual(records["1"], source_reference(17, "a"*64, 3))
                self.assertIsNone(records["2"]["source_content_sha256"])
                self.assertIsNone(records["3"])
            write_evidence(evidence, prepared, refs)
            repeated = json.loads(evidence.read_text(encoding="utf-8"))
            ids.extend([repeated["evidence_id"]] + [item["export_id"] for item in repeated["exports"]])
            self.assertEqual(len(set(ids)), 6)
            self.assertTrue(all(UUID(item).version == 4 for item in ids))


class GstrEvidencePackTests(unittest.TestCase):
    def test_uploads_and_evidence_published_together_and_removed_on_no_sales(self):
        from apps.engine import pipeline, safety

        rows, meta = fixture()
        rows = rows[:8]
        refs = [source_reference(31, "a" * 64, i + 1) for i in range(len(rows))]
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp) / "output"
            live.mkdir()
            (live / "prior.txt").write_text("old pack", encoding="utf-8")
            stage = safety.begin_pack_publish(live, "test-A")
            outputs = []
            result = pipeline._write_gstr_upload_files(stage, outputs, rows, meta, source_refs=refs)
            self.assertEqual(result["evidence_file"], EVIDENCE_NAME)
            self.assertNotIn(EVIDENCE_NAME, [entry["file"] for entry in result["files"].values()])
            for key, builder in (("gstr_1_json", build_gstr1_json), ("gstr_3b_json", build_gstr3b_json)):
                portal = stage / result["files"][key]["file"]
                self.assertEqual(portal.read_text(encoding="utf-8"), json.dumps(builder(rows, meta), indent=2))
            (stage / "pack_summary.json").write_text('{"generation":"test-A"}', encoding="utf-8")
            names = {"pack_summary.json", *(Path(item["path"]).name for item in outputs)}
            safety.seal_pack_publish(live, stage, names)
            self.assertEqual((live / "prior.txt").read_text(encoding="utf-8"), "old pack")
            safety.recover_interrupted_publish(live, "test-A")
            self.assertEqual({item.name for item in live.iterdir()}, names)
            pairs = [dict(item, path=str(live / Path(item["path"]).name)) for item in outputs]
            self.assertTrue(any(
                out["key"] == "gstr_export_evidence"
                for out in pipeline._pack_outputs({"outputs": pairs}, live)
            ))

            empty = safety.begin_pack_publish(live, "test-B")
            empty_outputs = []
            self.assertEqual(pipeline._write_gstr_upload_files(empty, empty_outputs, [], meta)["status"], "skipped")
            self.assertEqual(empty_outputs, [])
            (empty / "pack_summary.json").write_text('{"generation":"test-B"}', encoding="utf-8")
            safety.seal_pack_publish(live, empty, {"pack_summary.json"})
            safety.recover_interrupted_publish(live, "test-B")
            self.assertEqual({item.name for item in live.iterdir()}, {"pack_summary.json"})

    def test_failed_evidence_does_not_register_untraceable_uploads(self):
        from apps.engine import pipeline, safety

        rows, meta = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp) / "output"
            live.mkdir()
            stage = safety.begin_pack_publish(live, "test-A")
            outputs = []
            with patch.object(pipeline, "write_gstr_evidence", side_effect=OSError("disk unavailable")):
                with self.assertRaises(OSError):
                    pipeline._write_gstr_upload_files(stage, outputs, rows[:8], meta)
            self.assertEqual(outputs, [])
            (stage / "pack_summary.json").write_text('{"generation":"test-A"}', encoding="utf-8")
            safety.seal_pack_publish(live, stage, {"pack_summary.json"})
            safety.recover_interrupted_publish(live, "test-A")
            self.assertEqual({item.name for item in live.iterdir()}, {"pack_summary.json"})


if __name__ == "__main__":
    unittest.main()
