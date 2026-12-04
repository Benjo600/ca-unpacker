from __future__ import annotations

import gzip
import io
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import archives
from apps.engine.dump import MAX_FOLDER_FILES, preflight_paths
from make_test_dump import pdf_with_text


@pytest.fixture(autouse=True)
def isolated_archive_staging(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "ca-library"))


def _zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in members.items():
            bundle.writestr(name, payload)
    return path


def _make_dir_link(link: Path, target: Path) -> bool:
    """A directory link for a test: a symlink, or a junction where allowed."""

    try:
        link.symlink_to(target, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    try:
        finished = __import__("subprocess").run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
        )
    except OSError:
        return False
    return finished.returncode == 0 and link.exists()


class ArchiveDetectionTests(unittest.TestCase):
    def test_zip_is_detected_even_when_it_is_named_like_a_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _zip(Path(tmp) / "statement.pdf", {"a.csv": b"Date,Amount\n"})
            self.assertTrue(archives.is_archive(path))

    def test_a_plain_pdf_is_not_an_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "statement.pdf"
            path.write_bytes(b"%PDF-1.4\n% nothing\n")
            self.assertFalse(archives.is_archive(path))

    def test_a_workbook_is_not_mistaken_for_an_archive(self) -> None:
        """An .xlsx is a ZIP; expanding it would shred the document."""

        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Acme_Vendor_Statement_Jul2026.xlsx"
            book = Workbook()
            sheet = book.worksheets[0]
            sheet.append(["Vendor statement", "Acme Traders"])
            book.save(path)
            self.assertFalse(archives.is_archive(path), "a workbook must never be expanded")
            paths, reports = archives.expand_paths([path])
            self.assertEqual(paths, [path])
            self.assertEqual(reports, [])

    def test_a_word_document_is_not_mistaken_for_an_archive(self) -> None:
        import io as _io

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "statement.docx"
            with zipfile.ZipFile(path, "w") as bundle:
                bundle.writestr("[Content_Types].xml", b"<Types/>")
                bundle.writestr("word/document.xml", b"<w:document/>")
            self.assertFalse(archives.is_archive(path))

    def test_gzip_is_detected_by_its_magic_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "register.csv.gz"
            with gzip.open(path, "wb") as handle:
                handle.write(b"Date,Amount\n01-07-2026,100\n")
            self.assertTrue(archives.is_archive(path))


class ZipExpansionTests(unittest.TestCase):
    def test_documents_inside_a_zip_are_returned_flat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(
                Path(tmp) / "dump.zip",
                {
                    "client/statement.csv": b"Date,Amount\n01-07-2026,100\n",
                    "client/invoice.csv": b"Invoice,Total\nINV-1,118\n",
                },
            )
            paths, reports = archives.expand_paths([source])
            self.assertEqual(len(paths), 2)
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["files"], 2)
            self.assertEqual(reports[0]["error"], "")
            self.assertEqual(
                sorted(path.name for path in paths), ["invoice.csv", "statement.csv"]
            )
            self.assertEqual(
                (Path(paths[0]).parent.name != ""), True, "members live in the cache folder"
            )

    def test_a_member_cannot_escape_the_cache_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            escape = Path(tmp) / "escaped.csv"
            source = _zip(Path(tmp) / "evil.zip", {"../../escaped.csv": b"a,b\n"})
            paths, _reports = archives.expand_paths([source])
            self.assertFalse(escape.exists(), "zip-slip wrote outside the cache folder")
            self.assertTrue(paths, "the member is still taken, under a flat name")
            self.assertEqual(Path(paths[0]).name, "escaped.csv")

    def test_a_nested_archive_is_reported_not_expanded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inner = io.BytesIO()
            with zipfile.ZipFile(inner, "w") as bundle:
                bundle.writestr("deep.csv", b"a,b\n")
            source = _zip(Path(tmp) / "outer.zip", {"inner.zip": inner.getvalue()})
            paths, reports = archives.expand_paths([source])
            self.assertEqual(paths, [])
            self.assertTrue(any("archives inside archives" in note for note in reports[0]["skipped"]))
            self.assertEqual(paths, [])

    def test_hidden_files_and_office_noise_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(
                Path(tmp) / "dump.zip",
                {
                    ".DS_Store": b"x",
                    "__MACOSX/._statement.csv": b"x",
                    "readme.md": b"notes",
                    "statement.csv": b"Date,Amount\n",
                },
            )
            paths, reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["statement.csv"])
            self.assertTrue(reports[0]["skipped"])

    def test_two_members_with_one_name_both_survive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_path = Path(tmp) / "dump.zip"
            with zipfile.ZipFile(bundle_path, "w") as bundle:
                bundle.writestr("july/statement.csv", b"first\n")
                bundle.writestr("august/statement.csv", b"second\n")
            paths, _reports = archives.expand_paths([bundle_path])
            self.assertEqual(len(paths), 2)
            self.assertEqual(len({Path(path).name for path in paths}), 2)

    def test_windows_unsafe_member_names_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {
                "CON.csv": b"bad", "LPT².csv": b"bad",
                "ignored.csv:stream": b"bad", "statement.csv. ": b"good",
                "other/statement.csv": b"also good",
            })
            result = archives.expand(source)
            self.assertTrue(result.ok)
            self.assertEqual([p.name for p in result.paths],
                             ["statement.csv", "statement (2).csv"])
            self.assertEqual([p.read_bytes() for p in result.paths], [b"good", b"also good"])

    def test_each_expansion_uses_fresh_staging(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"original"})
            first = archives.expand(source).paths[0]
            first.write_bytes(b"stale")
            second = archives.expand(source).paths[0]
            self.assertNotEqual(first.parent, second.parent)
            self.assertEqual(second.read_bytes(), b"original")

    def test_entry_cap_stops_a_bomb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            members = {f"doc{index}.csv": b"a,b\n" for index in range(5)}
            source = _zip(Path(tmp) / "dump.zip", members)
            with mock.patch.object(archives, "MAX_ARCHIVE_ENTRIES", 3):
                paths, reports = archives.expand_paths([source])
            self.assertEqual(len(paths), 3)
            self.assertTrue(any("stopped after 3" in note for note in reports[0]["skipped"]))

    def test_one_oversized_member_is_refused_while_the_rest_come_through(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(
                Path(tmp) / "dump.zip",
                {"big.csv": b"x" * 4096, "small.csv": b"a,b\n"},
            )
            with mock.patch.object(archives, "MAX_MEMBER_BYTES", 64):
                paths, reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["small.csv"])
            self.assertTrue(any("larger than 100 MB" in note for note in reports[0]["skipped"]))

    def test_a_zip_that_is_actually_corrupt_keeps_the_file_and_says_why(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.zip"
            path.write_bytes(b"PK\x03\x04" + b"\x00" * 40)
            paths, reports = archives.expand_paths([path])
            self.assertEqual(paths, [path], "the archive stays so the app can explain it")
            self.assertTrue(reports[0]["error"], "the reason is not silent")
            self.assertEqual(paths, [path])


class TarAndGzipExpansionTests(unittest.TestCase):
    def test_tar_gz_members_are_extracted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "dump.tar.gz"
            payload = b"Date,Amount\n01-07-2026,250\n"
            with tarfile.open(source, "w:gz") as bundle:
                info = tarfile.TarInfo("client/bank.csv")
                info.size = len(payload)
                bundle.addfile(info, io.BytesIO(payload))
            paths, reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["bank.csv"])
            self.assertEqual(Path(paths[0]).read_bytes(), payload)
            self.assertEqual(reports[0]["error"], "")

    def test_tar_links_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "dump.tar"
            with tarfile.open(source, "w") as bundle:
                link = tarfile.TarInfo("link.csv")
                link.type = tarfile.SYMTYPE
                link.linkname = "/etc/passwd"
                bundle.addfile(link)
                payload = b"a,b\n"
                info = tarfile.TarInfo("real.csv")
                info.size = len(payload)
                bundle.addfile(info, io.BytesIO(payload))
            paths, _reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["real.csv"])

    def test_bare_gzip_is_named_after_its_inner_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "purchase_register.csv.gz"
            with gzip.open(source, "wb") as handle:
                handle.write(b"Invoice,Total\nINV-1,118\n")
            paths, _reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["purchase_register.csv"])

    def test_a_gzip_of_an_archive_is_not_expanded_twice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "dump.zip.gz"
            with gzip.open(source, "wb") as handle:
                handle.write(b"PK\x03\x04nonsense")
            paths, reports = archives.expand_paths([source])
            self.assertEqual(paths, [], "a gzip of an archive is reported, not expanded")
            self.assertTrue(any("archives inside archives" in note for note in reports[0]["skipped"]))


class IntakeIntegrationTests(unittest.TestCase):
    def test_a_zip_counts_as_the_documents_inside_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(
                Path(tmp) / "dump.zip",
                {
                    "statement.csv": b"Date,Amount\n01-07-2026,100\n",
                    "invoice.csv": b"Invoice,Total\nINV-1,118\n",
                },
            )
            preflight = preflight_paths([str(source)])
            self.assertEqual(preflight.accepted_count, 2)
            self.assertEqual(preflight.discovered_count, 2)
            self.assertEqual(len(preflight.archives), 1)
            self.assertEqual(preflight.archives[0]["files"], 2)
            self.assertTrue(all(path.suffix == ".csv" for path in preflight.paths))

    def test_a_folder_holding_a_zip_is_expanded_without_touching_the_rest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "client"
            folder.mkdir()
            _zip(folder / "dump.zip", {"inside.csv": b"a,b\n"})
            (folder / "loose.csv").write_text("a,b\n", encoding="utf-8")
            preflight = preflight_paths([str(folder)])
            names = sorted(path.name for path in preflight.paths)
            self.assertEqual(names, ["inside.csv", "loose.csv"])

    def test_archives_holding_too_many_documents_are_refused_with_a_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            members = {f"doc{index}.csv": b"a,b\n" for index in range(MAX_FOLDER_FILES + 5)}
            source = _zip(Path(tmp) / "dump.zip", members)
            with mock.patch.object(archives, "MAX_ARCHIVE_ENTRIES", MAX_FOLDER_FILES + 20):
                with self.assertRaises(ValueError) as caught:
                    preflight_paths([str(source)])
            self.assertIn(str(MAX_FOLDER_FILES), str(caught.exception))

    def test_a_statement_inside_a_zip_is_read_as_a_bank_statement(self) -> None:
        from apps.engine.classifier import classify_path

        pdf = pdf_with_text(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Withdrawal 100.00",
                "Deposit 200.00",
                "Closing Balance 1,100.00",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "client-dump.zip", {"statements/July.pdf": pdf})
            preflight = preflight_paths([str(source)])
            self.assertEqual(preflight.accepted_count, 1)
            self.assertEqual(len(preflight.archives), 1)
            self.assertEqual(classify_path(preflight.paths[0]).kind, "bank")

    def test_each_preflight_returns_only_original_member_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"a,b\n"})
            first = preflight_paths([str(source)]).paths
            second = preflight_paths([str(source)]).paths
            self.assertEqual([p.name for p in first], ["statement.csv"])
            self.assertEqual([p.name for p in second], ["statement.csv"])
            self.assertEqual(first[0].read_bytes(), second[0].read_bytes())
            self.assertNotEqual(first[0].parent, second[0].parent)


class UnsafeMemberNameTests(unittest.TestCase):
    """Names Win32 silently rewrites must never reach the disk as given."""

    def test_a_windows_device_name_is_skipped_and_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(
                Path(tmp) / "dump.zip",
                {"CON.txt": b"a,b\n", "NUL": b"a,b\n", "LPT3.csv": b"a,b\n", "fine.csv": b"a,b\n"},
            )
            paths, reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["fine.csv"])
            reasons = " ".join(reports[0]["skipped"])
            self.assertIn("CON.txt", reasons)
            self.assertIn("NUL", reasons)
            self.assertIn("LPT3.csv", reasons)
            self.assertFalse(any(Path(path).name.upper().startswith(("CON", "NUL", "LPT")) for path in paths))

    def test_a_device_name_with_an_extension_is_still_a_device(self) -> None:
        # ``CON.backup.xlsx`` opens the console device on Windows, not a file.
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"COM1.backup.csv": b"a,b\n"})
            paths, reports = archives.expand_paths([source])
            self.assertEqual(paths, [])
            self.assertTrue(reports[0]["skipped"])

    def test_a_trailing_dot_or_space_cannot_collapse_two_members(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_path = Path(tmp) / "dump.zip"
            with zipfile.ZipFile(bundle_path, "w") as bundle:
                bundle.writestr("statement.csv.", b"first\n")
                bundle.writestr("statement.csv ", b"second\n")
                bundle.writestr("statement.csv", b"third\n")
            paths, _reports = archives.expand_paths([bundle_path])
            self.assertEqual(len(paths), 3, "no member may overwrite another")
            self.assertEqual(len({path.name.lower() for path in paths}), 3)
            bodies = sorted(Path(path).read_bytes() for path in paths)
            self.assertEqual(bodies, [b"first\n", b"second\n", b"third\n"])

    def test_a_gzip_whose_name_is_a_device_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "CON.csv.gz"
            with gzip.open(source, "wb") as handle:
                handle.write(b"a,b\n")
            paths, reports = archives.expand_paths([source])
            self.assertEqual(paths, [])
            self.assertTrue(reports[0]["skipped"] or reports[0]["error"])


class CacheIntegrityTests(unittest.TestCase):
    """The cache is keyed by content; reuse must not trust a bare marker."""

    def _cache_entry(self, archive: Path) -> Path:
        entry = archives._cache_dir(archive)
        archives._discard(entry)  # the test owns this slot; start it empty
        return entry

    def test_a_prepared_cache_folder_cannot_supply_its_own_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"Date,Amount\n"})
            poisoned = self._cache_entry(source)
            poisoned.mkdir(parents=True, exist_ok=True)
            (poisoned / "planted.csv").write_text("evil\n", encoding="utf-8")
            (poisoned / ".complete").write_text('{"files": []}', encoding="utf-8")
            paths, _reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["statement.csv"])
            self.assertFalse(
                any(Path(path).name == "planted.csv" for path in paths),
                "a file the cache folder invented is never handed to intake",
            )

    def test_a_tampered_cached_file_is_replaced_from_the_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"Date,Amount\n"})
            first = archives.expand_paths([source])[0]
            Path(first[0]).write_text("tampered\n", encoding="utf-8")
            second = archives.expand_paths([source])[0]
            self.assertEqual(Path(second[0]).read_bytes(), b"Date,Amount\n")
            self.assertEqual(
                Path(second[0]).parent, Path(first[0]).parent, "the same entry is reused, repaired"
            )

    def test_an_extra_file_in_a_cached_folder_discards_the_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"Date,Amount\n"})
            first = archives.expand_paths([source])[0]
            entry = Path(first[0]).parent
            (entry / "planted.csv").write_text("evil\n", encoding="utf-8")
            second = archives.expand_paths([source])[0]
            self.assertEqual([Path(path).name for path in second], ["statement.csv"])
            self.assertFalse((entry / "planted.csv").exists())

    def test_a_cached_folder_holding_a_link_is_not_trusted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"Date,Amount\n"})
            entry = self._cache_entry(source)
            entry.mkdir(parents=True, exist_ok=True)
            outside = Path(tmp) / "outside"
            outside.mkdir()
            (outside / "secret.txt").write_text("private\n", encoding="utf-8")
            if not _make_dir_link(entry / "linked", outside):
                self.skipTest("this machine cannot create a link")
            paths, _reports = archives.expand_paths([source])
            self.assertTrue(
                all(not archives._is_reparse_point(Path(path)) for path in paths),
                "a linked cached path must never be returned as a document",
            )
            self.assertEqual([Path(path).name for path in paths], ["statement.csv"])
            self.assertTrue((outside / "secret.txt").exists())

    def test_a_cached_folder_with_a_planted_manifest_is_rebuilt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _zip(Path(tmp) / "dump.zip", {"statement.csv": b"Date,Amount\n"})
            entry = self._cache_entry(source)
            entry.mkdir(parents=True, exist_ok=True)
            (entry / "planted.csv").write_text("evil\n", encoding="utf-8")
            (entry / ".complete").write_text(
                '{"files": [{"name": "planted.csv", "size": 5, "sha256": "'
                + "0" * 64
                + '"}]}',
                encoding="utf-8",
            )
            paths, _reports = archives.expand_paths([source])
            self.assertEqual([Path(path).name for path in paths], ["statement.csv"])


class CleanupSafetyTests(unittest.TestCase):
    def test_cleanup_never_deletes_through_a_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "ca-unpacker-archives"
            base.mkdir()
            outside = Path(tmp) / "precious"
            outside.mkdir()
            (outside / "keep.csv").write_text("keep\n", encoding="utf-8")
            link = base / ("a" * 32)
            if not _make_dir_link(link, outside):
                self.skipTest("this machine cannot create a link")
            with mock.patch.object(archives.tempfile, "gettempdir", return_value=tmp):
                archives.cleanup_cache(max_age_days=-1)
            self.assertTrue((outside / "keep.csv").exists(), "the link's target was deleted")

    def test_cleanup_leaves_a_link_inside_an_entry_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "ca-unpacker-archives"
            base.mkdir()
            outside = Path(tmp) / "precious"
            outside.mkdir()
            (outside / "keep.csv").write_text("keep\n", encoding="utf-8")
            entry = base / ("b" * 32)
            entry.mkdir()
            if not _make_dir_link(entry / "sub", outside):
                self.skipTest("this machine cannot create a link")
            with mock.patch.object(archives.tempfile, "gettempdir", return_value=tmp):
                archives.cleanup_cache(max_age_days=-1)
            self.assertTrue((outside / "keep.csv").exists(), "a link inside the entry was followed")

    def test_cleanup_leaves_unrelated_folders_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "ca-unpacker-archives"
            base.mkdir()
            keep = base / "not-a-cache-entry"
            keep.mkdir()
            (keep / "notes.txt").write_text("mine\n", encoding="utf-8")
            with mock.patch.object(archives.tempfile, "gettempdir", return_value=tmp):
                archives.cleanup_cache(max_age_days=-1)
            self.assertTrue((keep / "notes.txt").exists())


if __name__ == "__main__":
    unittest.main()
