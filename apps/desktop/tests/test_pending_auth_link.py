"""The pending sign-in handoff holds session tokens, so it is not plaintext.

When a browser hands a finished sign-in to an already-running app, the URL
(access + refresh tokens) is written to a file for the primary instance to
pick up.  A crashed or killed instance used to leave those tokens on disk in
the clear.  Now the file is encrypted with the same machine-bound key as the
tokens themselves, and a leftover that nobody consumed within ten minutes is
deleted at startup.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.desktop.app import (
    _PENDING_HANDOFF_PREFIX,
    _decode_pending_handoff,
    _delegate_deep_link_to_running_instance,
    _discard_stale_pending_deep_link,
    _pending_deep_link_path,
    _read_pending_deep_link,
)

URL = (
    "caunpacker://auth/callback#access_token=access.abc&refresh_token=refresh.xyz"
)


class PendingHandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._library = Path(self._tmp.name)
        self._patch = mock.patch(
            "apps.desktop.app.get_library_path", return_value=self._library
        )
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_the_handoff_is_written_encrypted(self) -> None:
        _delegate_deep_link_to_running_instance(URL)

        raw = _pending_deep_link_path().read_text(encoding="utf-8")
        self.assertTrue(raw.startswith(_PENDING_HANDOFF_PREFIX))
        self.assertNotIn("access_token=", raw)
        self.assertNotIn("refresh_token=", raw)

    def test_a_pending_handoff_round_trips_and_is_consumed(self) -> None:
        _delegate_deep_link_to_running_instance(URL)

        self.assertEqual(_read_pending_deep_link(), URL)
        self.assertFalse(_pending_deep_link_path().exists())

    def test_a_plaintext_handoff_from_an_older_build_still_works(self) -> None:
        path = _pending_deep_link_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(URL, encoding="utf-8")

        self.assertEqual(_read_pending_deep_link(), URL)
        self.assertFalse(path.exists())

    def test_garbage_in_the_file_is_discarded(self) -> None:
        path = _pending_deep_link_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("not a sign-in link", encoding="utf-8")

        self.assertIsNone(_read_pending_deep_link())
        self.assertFalse(path.exists())

    def test_a_stale_handoff_is_deleted_and_a_fresh_one_is_kept(self) -> None:
        path = _pending_deep_link_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        stale = path.with_name("stale.test")
        stale.write_text(URL, encoding="utf-8")
        fresh = path.with_name("fresh.test")
        fresh.write_text(URL, encoding="utf-8")
        old = time.time() - 3600
        os.utime(stale, (old, old))

        with mock.patch(
            "apps.desktop.app._pending_deep_link_path", return_value=stale
        ):
            _discard_stale_pending_deep_link()
        self.assertFalse(stale.exists())

        with mock.patch(
            "apps.desktop.app._pending_deep_link_path", return_value=fresh
        ):
            _discard_stale_pending_deep_link()
        self.assertTrue(fresh.exists())


if __name__ == "__main__":
    unittest.main()
