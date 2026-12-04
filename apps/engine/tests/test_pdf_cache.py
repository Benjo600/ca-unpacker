"""Reading a PDF twice must not run the engines twice.

Classification reads a file to decide what it is, and the parser reads the
same file again moments later.  The extraction cache exists for exactly that,
but it held only four results: in a folder of twenty statements the first
file was evicted long before the parse stage reached it, so every file was
extracted twice.  A profile of a 20-statement batch on 4 Dec 2026 showed 36
extractions for 18 PDFs — the second pass was paying full price.

The cache key is the resolved path, size, mtime and password fingerprint, so a
replaced file is never served its old text.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from make_test_dump import pdf_with_text


def _statement(index: int) -> list[str]:
    return [
        "HDFC Bank Statement",
        f"Account Number 5010012345678{index}",
        "IFSC HDFC0001234",
        "Opening Balance 10,000.00",
        f"0{index % 9 + 1}/07/2026 UPI 100.00 9,900.00",
        "Closing Balance 9,900.00",
    ]


class PdfExtractionCacheTests(unittest.TestCase):
    def test_a_batch_of_files_is_extracted_once_each(self) -> None:
        from apps.engine import pdf_extract

        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for index in range(8):
                path = Path(tmp) / f"statement_{index}.pdf"
                path.write_bytes(pdf_with_text(_statement(index)))
                paths.append(path)

            calls = {"n": 0}
            real = pdf_extract._extract_from_document

            def counting(work, secret, **kwargs):
                calls["n"] += 1
                return real(work, secret, **kwargs)

            with mock.patch.object(pdf_extract, "_extract_from_document", side_effect=counting):
                for path in paths:  # the classify pass
                    pdf_extract.extract_pdf(path)
                for path in paths:  # the parse pass, seconds later
                    pdf_extract.extract_pdf(path)

            self.assertEqual(calls["n"], len(paths), "each PDF should be extracted once")

    def test_a_changed_file_is_extracted_again(self) -> None:
        from apps.engine import pdf_extract

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "statement.pdf"
            path.write_bytes(pdf_with_text(_statement(1)))
            first = pdf_extract.extract_pdf(path)

            path.write_bytes(pdf_with_text(_statement(2) + ["Extra line 1,234.00"]))
            second = pdf_extract.extract_pdf(path)

            self.assertNotEqual(
                [page.text for page in first.pages], [page.text for page in second.pages]
            )

    def test_the_cache_has_a_memory_ceiling(self) -> None:
        from apps.engine import pdf_extract

        self.assertGreaterEqual(
            pdf_extract._CACHE_MAX,
            24,
            "the cache must hold a whole folder of statements, not the last few",
        )
        self.assertLessEqual(
            pdf_extract._CACHE_MAX_BYTES,
            48 * 1024 * 1024,
            "an unbounded extraction cache would grow with the client's dump",
        )


if __name__ == "__main__":
    unittest.main()
