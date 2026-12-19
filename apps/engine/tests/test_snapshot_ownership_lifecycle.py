"""Deleted period/client snapshots must never surface for a recreated one."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import safety
from apps.engine.clients import create_client, delete_client
from apps.engine.db import Period, get_session, reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period, delete_period
from apps.engine.pipeline import list_pack_versions, restore_pack_version
from apps.engine.settings import isolated_period_output_dir


class SnapshotOwnershipLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        reset_engine()
        self.root = Path(self._tmp.name)
        self.library = self.root / "CAUnpacker"
        save_firm("Ownership Test Firm")

    def tearDown(self) -> None:
        reset_engine()
        self._tmp.cleanup()

    def _folder(self, period_id: int) -> Path:
        with get_session() as session:
            period = session.get(Period, period_id)
            return isolated_period_output_dir(period, create=True)

    def _write_pack(
        self,
        folder: Path,
        period_id: int,
        client_id: int | None,
        xlsx_name: str,
        payload: bytes,
    ) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / xlsx_name).write_bytes(payload)
        summary = {
            "period_id": period_id,
            "generation": f"gen-{period_id}-{xlsx_name}",
            "total_rows": 1,
            "outputs": [
                {
                    "key": "bank",
                    "name": xlsx_name,
                    "status": "match",
                    "files": [],
                }
            ],
        }
        if client_id is not None:
            summary["client_id"] = client_id
        (folder / "pack_summary.json").write_text(
            json.dumps(summary), encoding="utf-8"
        )

    def _snapshot(self, folder: Path, owner=None, *, encrypt: bool = True) -> dict:
        record = safety.snapshot(
            folder, reason="before-rewrite", encrypt=encrypt, owner=owner
        )
        self.assertIsNotNone(record)
        return record

    def test_deleted_period_snapshot_is_purged_and_recreated_period_is_empty(self) -> None:
        client = create_client("Acme Traders")
        cid = client["id"]
        old_period = create_period(cid, "Aug 2026")
        old_pid = old_period["id"]
        folder = self._folder(old_pid)
        self._write_pack(folder, old_pid, cid, "OldClientPack.xlsx", b"OLD SECRET")
        old_snap = self._snapshot(folder, (old_pid, cid))
        self.assertEqual(old_snap["owner"], {"period_id": old_pid, "client_id": cid})
        self.assertEqual(
            [item["id"] for item in list_pack_versions(old_pid)], [old_snap["id"]]
        )

        # A neighbouring period and a daily packs-root snapshot must survive.
        neighbour = create_period(cid, "Sep 2026")
        neighbour_folder = self._folder(neighbour["id"])
        self._write_pack(neighbour_folder, neighbour["id"], cid, "Neighbour.xlsx", b"N")
        neighbour_snap = self._snapshot(neighbour_folder, (neighbour["id"], cid))
        daily = self._snapshot(self.library / "packs")

        delete_period(old_pid)

        self.assertFalse(folder.exists())
        self.assertFalse((safety.snapshots_root() / old_snap["id"]).exists())
        self.assertTrue((safety.snapshots_root() / neighbour_snap["id"]).is_dir())
        self.assertTrue((safety.snapshots_root() / daily["id"]).is_dir())
        self.assertEqual(
            [item["id"] for item in list_pack_versions(neighbour["id"])],
            [neighbour_snap["id"]],
        )

        recreated = create_period(cid, "Aug 2026")
        new_pid = recreated["id"]
        self.assertNotEqual(new_pid, old_pid)
        new_folder = self._folder(new_pid)
        self.assertEqual(new_folder, folder)
        self._write_pack(
            new_folder, new_pid, cid, "NewPack.xlsx", b"NEW PACK"
        )

        self.assertEqual(list_pack_versions(new_pid), [])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(new_pid, old_snap["id"])

        # Refusal wrote nothing: no old workbook, summary still the new period's,
        # and no pre-restore snapshot was made around the refused attempt.
        self.assertFalse((new_folder / "OldClientPack.xlsx").exists())
        summary = json.loads((new_folder / "pack_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["period_id"], new_pid)
        self.assertEqual(
            sorted(path.name for path in new_folder.iterdir()),
            ["NewPack.xlsx", "pack_summary.json"],
        )
        self.assertEqual(safety.list_snapshots(target=new_folder), [])

        # Normal snapshot/list/restore still works for the recreated period.
        good = self._snapshot(new_folder, (new_pid, cid))
        self.assertEqual(
            [item["id"] for item in list_pack_versions(new_pid)], [good["id"]]
        )
        (new_folder / "NewPack.xlsx").write_bytes(b"CHANGED")
        result = restore_pack_version(new_pid, good["id"])
        self.assertEqual(result["path"], str(new_folder))
        self.assertEqual((new_folder / "NewPack.xlsx").read_bytes(), b"NEW PACK")
        self.assertIn(good["id"], [item["id"] for item in list_pack_versions(new_pid)])
        self.assertIsNotNone(result.get("pre_restore_snapshot_id"))
        self.assertTrue(
            all(
                item.get("owner") == {"period_id": new_pid, "client_id": cid}
                for item in list_pack_versions(new_pid)
            )
        )

        # Another live period still cannot restore this period's version.
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(neighbour["id"], old_snap["id"])
        self.assertEqual(
            (neighbour_folder / "Neighbour.xlsx").read_bytes(), b"N"
        )

    def test_deleted_client_snapshot_is_purged_and_stale_leftover_rejected(self) -> None:
        other = create_client("Gamma Ltd")
        other_period = create_period(other["id"], "Oct 2026")
        other_folder = self._folder(other_period["id"])
        self._write_pack(
            other_folder, other_period["id"], other["id"], "Gamma.xlsx", b"G"
        )
        other_snap = self._snapshot(other_folder, (other_period["id"], other["id"]))

        client = create_client("Beta Corp")
        cid = client["id"]
        period = create_period(cid, "Oct 2026")
        pid = period["id"]
        folder = self._folder(pid)
        self._write_pack(
            folder, pid, cid, "BetaClientConfidential.xlsx", b"PK BETA SECRET"
        )
        old_snap = self._snapshot(folder, (pid, cid))

        # Keep a copy to simulate a locked file / crash leaving a stale snapshot.
        stale_copy = self.root / "stale-beta-snapshot"
        shutil.copytree(safety.snapshots_root() / old_snap["id"], stale_copy)

        delete_client(cid)

        self.assertFalse(folder.exists())
        self.assertFalse((safety.snapshots_root() / old_snap["id"]).exists())
        self.assertTrue((safety.snapshots_root() / other_snap["id"]).is_dir())
        self.assertEqual(
            [item["id"] for item in list_pack_versions(other_period["id"])],
            [other_snap["id"]],
        )

        # Put the stale snapshot back, then recreate the same client and period.
        shutil.copytree(stale_copy, safety.snapshots_root() / old_snap["id"])
        new_client = create_client("Beta Corp")
        new_period = create_period(new_client["id"], "Oct 2026")
        new_pid = new_period["id"]
        self.assertNotEqual(new_client["id"], cid)
        self.assertNotEqual(new_pid, pid)
        new_folder = self._folder(new_pid)
        self.assertEqual(new_folder, folder)
        self._write_pack(
            new_folder, new_pid, new_client["id"], "BetaNew.xlsx", b"NEW BETA"
        )

        self.assertEqual(list_pack_versions(new_pid), [])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(new_pid, old_snap["id"])

        self.assertFalse((new_folder / "BetaClientConfidential.xlsx").exists())
        summary = json.loads((new_folder / "pack_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["period_id"], new_pid)
        self.assertEqual(summary["client_id"], new_client["id"])
        # The stale folder is physically present but hidden and never restored;
        # no extra before-restore snapshot was made by the refused attempt.
        self.assertEqual(
            [item["id"] for item in safety.list_snapshots(target=new_folder)],
            [old_snap["id"]],
        )

        # New snapshots for the recreated client work normally.
        fresh = self._snapshot(new_folder, (new_pid, new_client["id"]))
        self.assertEqual(
            [item["id"] for item in list_pack_versions(new_pid)], [fresh["id"]]
        )
        delete_client(new_client["id"])
        self.assertFalse((safety.snapshots_root() / fresh["id"]).exists())
        self.assertTrue((safety.snapshots_root() / other_snap["id"]).is_dir())

    def test_legacy_snapshot_without_metadata_is_refused_after_recreate(self) -> None:
        client = create_client("Legacy Co")
        cid = client["id"]
        old_period = create_period(cid, "Aug 2026")
        old_pid = old_period["id"]
        folder = self._folder(old_pid)
        self._write_pack(folder, old_pid, cid, "LegacySecret.xlsx", b"LEGACY SECRET")
        # No explicit owner, like a snapshot created before ownership metadata.
        legacy = self._snapshot(folder, None)
        self.assertNotIn("owner", legacy)
        self.assertEqual(
            [item["id"] for item in list_pack_versions(old_pid)], [legacy["id"]]
        )

        stale_copy = self.root / "stale-legacy-snapshot"
        shutil.copytree(safety.snapshots_root() / legacy["id"], stale_copy)
        delete_period(old_pid)
        self.assertFalse((safety.snapshots_root() / legacy["id"]).exists())

        # Simulate a pre-fix leftover reappearing under the old snapshot id.
        shutil.copytree(stale_copy, safety.snapshots_root() / legacy["id"])
        new_period = create_period(cid, "Aug 2026")
        new_pid = new_period["id"]
        new_folder = self._folder(new_pid)
        self._write_pack(
            new_folder, new_pid, cid, "Fresh.xlsx", b"FRESH"
        )

        self.assertEqual(list_pack_versions(new_pid), [])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(new_pid, legacy["id"])
        self.assertFalse((new_folder / "LegacySecret.xlsx").exists())
        summary = json.loads((new_folder / "pack_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["period_id"], new_pid)
        self.assertEqual(
            sorted(path.name for path in new_folder.iterdir()),
            ["Fresh.xlsx", "pack_summary.json"],
        )

    def test_fresh_same_named_period_has_no_versions_and_refuses_foreign(self) -> None:
        first = create_client("Alpha")
        alpha_period = create_period(first["id"], "Aug 2026")
        alpha_folder = self._folder(alpha_period["id"])
        self._write_pack(
            alpha_folder, alpha_period["id"], first["id"], "Alpha.xlsx", b"ALPHA"
        )
        alpha_snap = self._snapshot(alpha_folder, (alpha_period["id"], first["id"]))

        second = create_client("Omega")
        omega_period = create_period(second["id"], "Aug 2026")
        self.assertEqual(list_pack_versions(omega_period["id"]), [])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(omega_period["id"], alpha_snap["id"])
        # Deleting a period with no snapshots succeeds and leaves Alpha's alone.
        delete_period(omega_period["id"])
        self.assertTrue((safety.snapshots_root() / alpha_snap["id"]).is_dir())
        self.assertEqual(
            [item["id"] for item in list_pack_versions(alpha_period["id"])],
            [alpha_snap["id"]],
        )

    def test_unowned_snapshot_without_period_summary_is_not_listed_or_restored(self) -> None:
        client = create_client("No Summary Co")
        cid = client["id"]
        period = create_period(cid, "Aug 2026")
        pid = period["id"]
        folder = self._folder(pid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "Mystery.xlsx").write_bytes(b"mystery")
        unowned = self._snapshot(folder, None)
        self.assertIn(unowned["id"], [item["id"] for item in safety.list_snapshots(target=folder)])
        self.assertEqual(list_pack_versions(pid), [])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            restore_pack_version(pid, unowned["id"])
        self.assertEqual(
            sorted(path.name for path in folder.iterdir()), ["Mystery.xlsx"]
        )


if __name__ == "__main__":
    unittest.main()
