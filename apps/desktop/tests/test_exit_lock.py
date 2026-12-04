from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class LibraryLockOnExitTests(unittest.TestCase):
    """Closing the window must hand the library back to the next launch."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def test_the_lock_file_is_removed_when_the_window_closes(self) -> None:
        from apps.desktop.app import _release_library_for_shutdown
        from apps.engine.db import get_engine
        from apps.engine.library import LOCK_FILENAME, get_library_path

        lock = get_library_path() / LOCK_FILENAME
        get_engine()
        self.assertTrue(lock.exists(), "the running engine must hold the lock")

        _release_library_for_shutdown()

        self.assertFalse(lock.exists(), "the lock still names the closed process")

    def test_releasing_without_an_engine_does_not_raise(self) -> None:
        from apps.desktop.app import _release_library_for_shutdown

        # A crash before the first read leaves no engine at all; exiting must
        # still be quiet.
        _release_library_for_shutdown()


if __name__ == "__main__":
    unittest.main()
