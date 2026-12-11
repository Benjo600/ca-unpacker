from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class OutputFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        from apps.engine.db import reset_engine

        self._tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": self._tmp}))
        reset_engine()
        self.addCleanup(reset_engine)

    def test_period_output_under_chosen_folder(self) -> None:
        from apps.engine.settings import period_output_dir, set_output_root

        chosen = Path(self._tmp) / "My CA Outputs"
        set_output_root(str(chosen))
        dest = period_output_dir("Mehta Trading Co", "Jul 2026")
        self.assertTrue(str(dest).startswith(str(chosen)))
        self.assertTrue(dest.exists())
        self.assertEqual(dest.name, "Jul 2026")

    def test_blank_folder_keeps_the_previous_setting(self) -> None:
        from apps.engine.settings import get_output_root, set_output_root

        chosen = Path(self._tmp) / "Actual output"
        set_output_root(str(chosen))
        for blank in ("", "  "):
            with self.subTest(blank=blank):
                with self.assertRaisesRegex(ValueError, "Choose a folder"):
                    set_output_root(blank)
                self.assertEqual(get_output_root(), chosen)

    def test_writability_probe_does_not_touch_an_existing_file(self) -> None:
        from apps.engine.settings import set_output_root

        chosen = Path(self._tmp) / "Output"
        chosen.mkdir()
        existing = chosen / ".ca_unpacker_write_test"
        existing.write_bytes(b"keep this file")

        self.assertEqual(set_output_root(str(chosen)), chosen)
        self.assertEqual(existing.read_bytes(), b"keep this file")
        self.assertEqual(list(chosen.iterdir()), [existing])

    def test_invalid_saved_folder_is_ignored(self) -> None:
        from apps.engine.settings import get_output_root, save_settings

        chosen = Path(self._tmp) / "not a directory"
        chosen.write_text("keep", encoding="utf-8")
        for invalid in (str(chosen), {"path": str(chosen)}, "bad\x00path"):
            with self.subTest(invalid=invalid):
                save_settings({"output_root": invalid})
                self.assertIsNone(get_output_root())
        self.assertEqual(chosen.read_text(encoding="utf-8"), "keep")

    def test_cannot_save_folder_returns_a_friendly_error(self) -> None:
        from apps.engine.settings import get_output_root, set_output_root

        chosen = Path(self._tmp) / "Chosen output"
        with patch("apps.engine.settings.save_settings", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(ValueError, "Could not save the output folder setting"):
                set_output_root(str(chosen))
        self.assertIsNone(get_output_root())

    def test_output_root_recreated_when_folder_disappears(self) -> None:
        """A recorded folder that vanished must come back, not re-ask setup."""
        import shutil

        from apps.engine.settings import get_output_root, set_output_root

        chosen = Path(self._tmp) / "Bills Output"
        set_output_root(str(chosen))
        self.assertTrue(chosen.exists())

        shutil.rmtree(chosen)
        self.assertEqual(get_output_root(), chosen)
        self.assertTrue(chosen.exists())

    def test_guide_dismissed_persists(self) -> None:
        from apps.engine.settings import is_guide_dismissed, set_guide_dismissed

        self.assertFalse(is_guide_dismissed())
        set_guide_dismissed(True)
        self.assertTrue(is_guide_dismissed())
        set_guide_dismissed(False)
        self.assertFalse(is_guide_dismissed())

    def test_corrupt_settings_file_degrades_to_empty(self) -> None:
        """A damaged settings.json must read as {} and be replaced, not raise."""
        import json

        from apps.engine.settings import (
            load_settings,
            save_settings,
            settings_path,
        )

        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"output_root": "D:/x"}{"extra": "data"}', encoding="utf-8")

        self.assertEqual(load_settings(), {})
        saved = save_settings({"guide_dismissed": True})
        self.assertEqual(saved, {"guide_dismissed": True})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"guide_dismissed": True})

    def test_concurrent_saves_keep_every_key(self) -> None:
        """8 threads x 20 saves must leave valid JSON holding all 160 keys.

        Before the lock + atomic replace this reproduced as
        ``json.JSONDecodeError: Extra data`` (or a parseable file that had
        silently lost all but a handful of keys).
        """
        import json
        import threading

        from apps.engine.settings import load_settings, save_settings, settings_path

        threads = 8
        per_thread = 20
        errors: list[BaseException] = []

        def worker(index: int) -> None:
            try:
                for round_no in range(per_thread):
                    save_settings({f"key_{index}_{round_no}": round_no})
            except BaseException as exc:  # pragma: no cover - reported below
                errors.append(exc)

        pool = [threading.Thread(target=worker, args=(i,)) for i in range(threads)]
        for thread in pool:
            thread.start()
        for thread in pool:
            thread.join()

        self.assertEqual(errors, [])
        raw = settings_path().read_text(encoding="utf-8")
        on_disk = json.loads(raw)  # would raise on "Extra data"
        expected = {
            f"key_{index}_{round_no}"
            for index in range(threads)
            for round_no in range(per_thread)
        }
        self.assertEqual(set(on_disk), expected)
        self.assertEqual(set(load_settings()), expected)


class PackFolderNamingTests(unittest.TestCase):
    """A CA must be able to find a client's pack in Explorer."""

    def setUp(self) -> None:
        from apps.engine.db import reset_engine

        self._tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": self._tmp}))
        reset_engine()
        self.addCleanup(reset_engine)

    def _period(self, name: str = "Mehta Trading Co"):
        from apps.engine.clients import create_client
        from apps.engine.db import Period, get_session
        from apps.engine.periods import create_period

        client = create_client(name)
        created = create_period(client["id"], "Jul 2026")
        session = get_session()
        self.addCleanup(session.close)
        return session.get(Period, created["id"])

    def test_a_new_period_gets_a_readable_folder(self) -> None:
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        chosen = Path(self._tmp) / "out"
        set_output_root(str(chosen))
        period = self._period()

        dest = isolated_period_output_dir(period, create=True)

        self.assertEqual(dest.parent.name, "Mehta Trading Co")
        # The plain name: "Jul 2026 (8)" read as the eighth copy of July.
        self.assertEqual(dest.name, "Jul 2026")
        # Windows may spell the temp directory using a short (8.3) alias.
        self.assertTrue(dest.parent.parent.samefile(chosen))
        self.assertTrue(dest.is_dir())

    def test_a_second_period_with_the_same_label_gets_the_numbered_folder(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.db import Period, get_session
        from apps.engine.periods import create_period
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        set_output_root(str(Path(self._tmp) / "out"))
        # Two clients whose names collapse to one folder name (a slash is not a
        # folder character), which is the only way two "Jul 2026" folders can
        # ever want the same path.
        one = self._period("A/B Traders")
        two_client = create_client("A B Traders")
        two_id = create_period(two_client["id"], "Jul 2026")["id"]
        session = get_session()
        self.addCleanup(session.close)
        two = session.get(Period, two_id)

        first_dir = isolated_period_output_dir(one, create=True)
        (first_dir / "pack_summary.json").write_text(
            json.dumps({"period_id": one.id, "generation": "2026-07-31T10:00:00"}),
            encoding="utf-8",
        )
        second_dir = isolated_period_output_dir(two, create=True)

        self.assertNotEqual(first_dir, second_dir)
        self.assertEqual(first_dir.name, "Jul 2026")
        self.assertEqual(second_dir.name, f"Jul 2026 ({two.id})")

    def test_this_period_reclaims_its_own_plain_folder(self) -> None:
        """A failed memory of the folder must not add a second " (7)" copy."""
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        set_output_root(str(Path(self._tmp) / "out"))
        period = self._period()
        first = isolated_period_output_dir(period, create=True)
        (first / "pack_summary.json").write_text(
            json.dumps({"period_id": period.id}), encoding="utf-8"
        )
        # The row's note was lost (a detached period), so the folder has to be
        # recognised from its own summary instead of being treated as taken.
        period.output_dir = ""

        again = isolated_period_output_dir(period, create=True)

        self.assertEqual(first, again)
        self.assertEqual(again.name, "Jul 2026")

    def test_a_folder_left_by_an_interrupted_run_is_reused(self) -> None:
        """Only this app's own files are there, so the second attempt is not " (7)"."""
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        set_output_root(str(Path(self._tmp) / "out"))
        period = self._period()
        plain = Path(self._tmp) / "out" / "Mehta Trading Co" / "Jul 2026"
        plain.mkdir(parents=True)
        (plain / "Preflight_Report.xlsx").write_bytes(b"half-written run")

        dest = isolated_period_output_dir(period, create=True)

        self.assertTrue(dest.samefile(plain))

    def test_a_folder_with_a_foreign_file_keeps_its_name(self) -> None:
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        set_output_root(str(Path(self._tmp) / "out"))
        period = self._period()
        plain = Path(self._tmp) / "out" / "Mehta Trading Co" / "Jul 2026"
        plain.mkdir(parents=True)
        (plain / "my-own-notes.txt").write_text("not the app's", encoding="utf-8")

        dest = isolated_period_output_dir(period, create=True)

        self.assertFalse(dest.samefile(plain))
        self.assertEqual(dest.name, f"Jul 2026 ({period.id})")
        self.assertTrue((plain / "my-own-notes.txt").is_file())

    def _legacy_numbered_folder(self, period, *, pack: bool = False):
        """A period stored under the old unconditional "Jul 2026 (8)" name."""
        from apps.engine.db import get_session
        from apps.engine.settings import set_output_root

        root = Path(self._tmp) / "out"
        set_output_root(str(root))
        numbered = root / "Mehta Trading Co" / f"Jul 2026 ({period.id})"
        numbered.mkdir(parents=True)
        if pack:
            (numbered / "Bank_Statement_Cleaned.xlsx").write_bytes(b"previous pack")
            (numbered / "pack_summary.json").write_text(
                json.dumps({"period_id": period.id, "generation": "2026-07-31T10:00:00"}),
                encoding="utf-8",
            )
        # What an older build wrote into the period row.
        period.output_dir = f"Mehta Trading Co/Jul 2026 ({period.id})"
        get_session().commit()
        return root, numbered

    def test_a_legacy_numbered_period_takes_the_clean_name_on_the_next_pack(self) -> None:
        from apps.engine.settings import isolated_period_output_dir

        period = self._period()
        root, numbered = self._legacy_numbered_folder(period, pack=True)

        dest = isolated_period_output_dir(period, create=True)

        self.assertEqual(dest.name, "Jul 2026")
        self.assertEqual(dest.parent.name, "Mehta Trading Co")
        # The old folder and its workbook came with the period instead of being
        # left behind, so one client still owns exactly one July folder.
        self.assertFalse(numbered.exists())
        self.assertTrue((dest / "Bank_Statement_Cleaned.xlsx").is_file())
        self.assertEqual(period.output_dir, "Mehta Trading Co/Jul 2026")
        self.assertEqual(isolated_period_output_dir(period), dest)

    def test_a_renamed_folder_is_recognised_when_the_note_was_not_saved(self) -> None:
        """A half-finished rename must not recreate the numbered folder."""
        from apps.engine.db import get_session
        from apps.engine.settings import isolated_period_output_dir

        period = self._period()
        _root, numbered = self._legacy_numbered_folder(period, pack=True)
        dest = isolated_period_output_dir(period, create=True)
        self.assertEqual(dest.name, "Jul 2026")
        # The folder moved but the row still carries the old name.
        period.output_dir = f"Mehta Trading Co/Jul 2026 ({period.id})"
        get_session().commit()

        again = isolated_period_output_dir(period, create=True)

        self.assertEqual(again, dest)
        self.assertFalse(numbered.exists())
        self.assertEqual(period.output_dir, "Mehta Trading Co/Jul 2026")

    def test_a_numbered_period_keeps_its_name_when_another_period_owns_the_plain_one(self) -> None:
        from apps.engine.db import Period, get_session
        from apps.engine.settings import isolated_period_output_dir

        period = self._period()
        root, numbered = self._legacy_numbered_folder(period, pack=True)
        # A second client whose name collapses to the same folder name, as
        # "A/B Traders" and "A B Traders" do: both want "Jul 2026".
        other_id = self._period("Mehta Trading Co.").id
        session = get_session()
        session.get(Period, other_id).output_dir = "Mehta Trading Co/Jul 2026"
        session.commit()

        dest = isolated_period_output_dir(period, create=True)

        self.assertTrue(dest.samefile(numbered))
        self.assertEqual(period.output_dir, f"Mehta Trading Co/Jul 2026 ({period.id})")

    def test_a_numbered_period_keeps_its_name_when_the_plain_folder_holds_a_user_file(self) -> None:
        from apps.engine.settings import isolated_period_output_dir

        period = self._period()
        root, numbered = self._legacy_numbered_folder(period, pack=True)
        plain = root / "Mehta Trading Co" / "Jul 2026"
        plain.mkdir(parents=True)
        (plain / "my-own-notes.txt").write_text("not the app's", encoding="utf-8")

        dest = isolated_period_output_dir(period, create=True)

        self.assertTrue(dest.samefile(numbered))
        self.assertEqual(period.output_dir, f"Mehta Trading Co/Jul 2026 ({period.id})")
        self.assertTrue((plain / "my-own-notes.txt").is_file())
        self.assertTrue((numbered / "Bank_Statement_Cleaned.xlsx").is_file())

    def test_the_chosen_folder_is_remembered_and_survives_a_rename(self) -> None:
        from apps.engine.clients import update_client_identity
        from apps.engine.settings import isolated_period_output_dir, set_output_root

        set_output_root(str(Path(self._tmp) / "out"))
        period = self._period()
        first = isolated_period_output_dir(period, create=True)

        update_client_identity(period.client_id, "Mehta Trading LLP")
        again = isolated_period_output_dir(period)

        self.assertEqual(first, again)

    def test_an_existing_opaque_folder_is_still_used(self) -> None:
        from apps.engine.settings import (
            _legacy_period_relative,
            isolated_period_output_dir,
            load_settings,
            set_output_root,
        )

        root = Path(self._tmp) / "out"
        set_output_root(str(root))
        from apps.engine.settings import save_settings

        save_settings({"pack_library_id": "a" * 32})
        period = self._period()
        import hashlib

        created = period.created_at.replace(tzinfo=None).isoformat(timespec="microseconds")
        identity = hashlib.sha256(created.encode("ascii")).hexdigest()[:16]
        legacy = _legacy_period_relative(period, "a" * 32, identity)
        (root / legacy).mkdir(parents=True)

        dest = isolated_period_output_dir(period)

        self.assertEqual(dest.name, legacy.name)


if __name__ == "__main__":
    unittest.main()
