from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CLIENT_GSTIN = "29ABCDE1234F1ZW"
SUPPLIER = "27AAPFU0939F1ZV"
SUPPLIER_TWO = "29AABCU9603R1ZJ"


def _item(taxable: float, rate: float, igst: float = 0, cgst: float = 0, sgst: float = 0) -> dict:
    return {
        "num": 1,
        "itm_det": {"txval": taxable, "rt": rate, "iamt": igst, "camt": cgst, "samt": sgst, "csamt": 0},
    }


def gstr_2a_payload() -> dict:
    """Shaped like the portal's 2A download: parties at the top level."""

    return {
        "gstin": CLIENT_GSTIN,
        "fp": "072026",
        "b2b": [
            {
                "ctin": SUPPLIER,
                "trdnm": "Acme Traders",
                "inv": [
                    {
                        "inum": "INV-77",
                        "idt": "12-07-2026",
                        "val": 11800,
                        "pos": "27",
                        "itms": [_item(10000, 18, cgst=900, sgst=900)],
                    }
                ],
            }
        ],
        "b2ba": [
            {
                "ctin": SUPPLIER_TWO,
                "inv": [
                    {
                        "inum": "INV-88",
                        "idt": "20-07-2026",
                        "val": 2360,
                        "pos": "29",
                        "itms": [_item(2000, 18, igst=360)],
                    }
                ],
            }
        ],
        "cdnr": [
            {
                "ctin": SUPPLIER,
                "nt": [
                    {
                        "ntnum": "CN-1",
                        "ntty": "C",
                        "nt_dt": "15-07-2026",
                        "val": 1180,
                        "pos": "27",
                        "itms": [_item(1000, 18, cgst=90, sgst=90)],
                    }
                ],
            }
        ],
        "cdnra": [],
        "impg": [],
        "isd": [],
        "tds": [],
        "tcs": [],
    }


class ParseGstr2aTests(unittest.TestCase):
    def _write(self, payload: dict, name: str = "GSTR-2A_July.json") -> Path:
        directory = tempfile.mkdtemp()
        path = Path(directory) / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_invoices_and_notes_are_read(self) -> None:
        from apps.engine.parsers.gstr import parse_gstr_file

        parsed = parse_gstr_file(self._write(gstr_2a_payload()), "gstr_2a")
        self.assertFalse(parsed.get("error"))
        self.assertEqual(len(parsed["rows"]), 3)
        by_number = {row["invoice_number"]: row for row in parsed["rows"]}
        self.assertEqual(set(by_number), {"INV-77", "INV-88", "CN-1"})

        invoice = by_number["INV-77"]
        self.assertEqual(invoice["gstin"], SUPPLIER)
        self.assertEqual(invoice["trade_name"], "Acme Traders")
        self.assertEqual(invoice["invoice_date"], "12-07-2026")
        self.assertEqual(invoice["invoice_date_iso"], "2026-07-12")
        self.assertAlmostEqual(invoice["invoice_value"], 11800)
        self.assertAlmostEqual(invoice["taxable"], 10000)
        self.assertAlmostEqual(invoice["cgst"], 900)
        self.assertIn("#2a.b2b", invoice["source"])

        amended = by_number["INV-88"]
        self.assertEqual(amended["document_type"], "B2BA")
        self.assertAlmostEqual(amended["igst"], 360)

        note = by_number["CN-1"]
        self.assertEqual(note["document_type"], "CDN")

    def test_an_unknown_gstr_kind_is_refused_not_answered_with_a_blank_row(self) -> None:
        from apps.engine.parsers.gstr import parse_gstr_file

        parsed = parse_gstr_file(self._write(gstr_2a_payload(), "GSTR-9_July.json"), "gstr_9")
        self.assertEqual(parsed["rows"], [])
        self.assertIn("not a GSTR return", parsed["error"])

    def test_a_3b_file_still_parses_as_3b(self) -> None:
        from apps.engine.parsers.gstr import parse_gstr_file

        payload = {
            "gstin": CLIENT_GSTIN,
            "ret_period": "072026",
            "sup_details": {"osup_det": {"txval": 1000, "iamt": 180, "camt": 0, "samt": 0, "csamt": 0}},
        }
        parsed = parse_gstr_file(self._write(payload, "GSTR-3B.json"), "gstr_3b")
        self.assertFalse(parsed.get("error"))
        self.assertTrue(parsed["rows"])


class ClassifyGstr2aTests(unittest.TestCase):
    def test_a_named_2a_download_is_2a(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "GSTR-2A_July2026.json"
            path.write_text(json.dumps(gstr_2a_payload()), encoding="utf-8")
            self.assertEqual(classify_path(path).kind, "gstr_2a")

    def test_the_schema_alone_identifies_2a(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "return.json"
            path.write_text(json.dumps(gstr_2a_payload()), encoding="utf-8")
            self.assertEqual(classify_path(path).kind, "gstr_2a")

    def test_a_2b_download_is_still_2b(self) -> None:
        from apps.engine.classifier import classify_path

        payload = {
            "gstin": CLIENT_GSTIN,
            "rtnprd": "072026",
            "data": {
                "docdata": {
                    "b2b": [
                        {
                            "ctin": SUPPLIER,
                            "inv": [
                                {
                                    "inum": "INV-77",
                                    "idt": "12-07-2026",
                                    "val": 1180,
                                    "pos": "27",
                                    "itms": [_item(1000, 18, cgst=90, sgst=90)],
                                }
                            ],
                        }
                    ],
                    "cdnr": [],
                },
                "itcsum": {},
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "GSTR-2B_July.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(classify_path(path).kind, "gstr_2b")

    def test_an_outward_file_is_not_called_2a(self) -> None:
        from apps.engine.classifier import classify_path

        payload = {
            "gstin": CLIENT_GSTIN,
            "fp": "072026",
            "b2b": [{"ctin": SUPPLIER, "inv": [{"inum": "INV-1", "idt": "12-07-2026", "val": 118}]}],
            "b2cs": [{"sply_ty": "INTRA", "txval": 100, "rt": 18}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "return.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(classify_path(path).kind, "gstr_1")


class Gstr2aPackTests(unittest.TestCase):
    """A 2A file must reach the pack and be named provisional, never 2B."""

    def test_pack_names_the_2a_workbook_and_reports_it_as_provisional(self) -> None:
        import os
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LOCALAPPDATA"] = tmp
            from apps.engine.db import reset_engine

            reset_engine()
            from apps.engine.clients import create_client
            from apps.engine.periods import create_period
            from apps.engine.dump import ingest_paths, start_job
            from apps.engine.pipeline import get_period_pack

            client = create_client("Portal Client", gstin=CLIENT_GSTIN)
            period = create_period(client["id"], "Jul 2026")
            root = Path(tmp)

            gstr = root / "GSTR-2A_July.json"
            gstr.write_text(json.dumps(gstr_2a_payload()), encoding="utf-8")

            book = Workbook()
            sheet = book.worksheets[0]
            sheet.append(["Tax Invoice", "Acme Traders", "GSTIN 27AAPFU0939F1ZV"])
            sheet.append(["Invoice No", "Date", "Taxable", "CGST", "SGST", "Total"])
            sheet.append(["INV-77", "12-07-2026", 10000, 900, 900, 11800])
            invoice = root / "Acme_Invoice.xlsx"
            book.save(invoice)

            job = start_job(period["id"])
            result = ingest_paths(job["id"], [str(gstr), str(invoice)])
            kinds = {row["detected_kind"] for row in result["files"]}
            self.assertIn("gstr_2a", kinds)

            pack = get_period_pack(period["id"])
            assert pack is not None
            folder = Path(pack["path"])
            self.assertTrue(
                (folder / "GSTR_2A_Provisional.xlsx").is_file(),
                "the 2A rows get their own publicly named workbook",
            )
            self.assertFalse(
                (folder / "GSTR_2B_Formatted.xlsx").is_file(),
                "a provisional 2A must never be written as a settled 2B",
            )
            summary = json.loads((folder / "pack_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary.get("portal_provisional_only"), 3)

            reset_engine()


if __name__ == "__main__":
    unittest.main()
