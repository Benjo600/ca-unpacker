from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class WipeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def test_wipe_removes_clients_and_files(self) -> None:
        from apps.engine.clients import create_client, list_clients
        from apps.engine.firm import get_firm, save_firm
        from apps.engine.library import get_library_path, init_library
        from apps.engine.wipe import wipe_all

        save_firm("Temp firm")
        create_client("Temp client")
        marker = init_library() / "files" / "marker.txt"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("x", encoding="utf-8")
        self.assertTrue(get_library_path().exists())
        self.assertEqual(len(list_clients()), 1)

        wipe_all()
        self.assertFalse(get_library_path().exists())
        self.assertIsNone(get_firm())
        self.assertEqual(list_clients(), [])

    def test_wipe_overwrites_regular_files_before_deleting_the_folder(self) -> None:
        from apps.engine.library import get_library_path, init_library
        from apps.engine.wipe import wipe_all

        root = init_library()
        secret = root / "files" / "retained-secret.bin"
        secret.parent.mkdir(parents=True, exist_ok=True)
        original = b"client-sensitive-bytes-123456"
        secret.write_bytes(original)
        seen: list[bytes] = []
        real_rmtree = shutil.rmtree

        def spy(path, *args, **kwargs):
            if Path(path) == root:
                seen.append(secret.read_bytes() if secret.exists() else b"")
            return real_rmtree(path, *args, **kwargs)

        with mock.patch("apps.engine.library.shutil.rmtree", side_effect=spy):
            wipe_all()
        self.assertTrue(seen)
        self.assertEqual(seen[0], b"\0" * len(original))
        self.assertFalse(get_library_path().exists())

    def test_secure_delete_tree_overwrites_regular_files_before_deleting(self) -> None:
        from apps.engine.library import secure_delete_tree

        target = Path(self._tmp.name) / "delete-me"
        target.mkdir()
        secret = target / "secret.bin"
        original = b"another-client-secret"
        secret.write_bytes(original)
        seen: list[bytes] = []
        real_rmtree = shutil.rmtree

        def spy(path, *args, **kwargs):
            seen.append(secret.read_bytes() if secret.exists() else b"")
            return real_rmtree(path, *args, **kwargs)

        with mock.patch("apps.engine.library.shutil.rmtree", side_effect=spy):
            secure_delete_tree(target)
        self.assertEqual(seen, [b"\0" * len(original)])
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
