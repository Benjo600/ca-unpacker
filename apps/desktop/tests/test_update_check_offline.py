"""The update check must always answer, and must never claim all is well.

Two defects live here. A blocked network used to leave the account panel on
"Checking for updates…" for ever, because the release request had no bound the
caller could rely on. And a failed check came back as ``idle`` with a reason,
which the panel renders as "no update", so an offline CA was told the app was
current when nothing had been checked at all.

Everything here is offline: the release seam is a local fake.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class UpdateCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        self.addCleanup(self._restore_env)

        from apps.engine.db import reset_engine

        reset_engine()
        self.addCleanup(reset_engine)

        from apps.engine import updates

        self.updates = updates

    def _restore_env(self) -> None:
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def test_a_hanging_release_call_gives_up_within_the_deadline(self) -> None:
        hung = threading.Event()
        self.addCleanup(hung.set)

        def never_answers(name, body):
            hung.wait(30)
            return {"update_available": False}

        with patch.object(
            self.updates, "CHECK_TIMEOUT_SECONDS", 0.2
        ), patch.object(self.updates, "_latest_release_call", never_answers):
            started = time.monotonic()
            state = self.updates.check_for_update(force=True)
            elapsed = time.monotonic() - started

        self.assertLess(elapsed, 5)
        self.assertNotEqual(state.status, "checking")
        self.assertFalse(state.available)
        self.assertEqual(state.status, "error")
        self.assertTrue(state.title)
        self.assertTrue(state.error)
        self.assertIn("offline", state.error.lower())
        # The attempt is recorded so a retry starts from a known point.
        self.assertTrue(state.checked_at)

    def test_a_read_timeout_is_a_failure_not_a_quiet_no_update(self) -> None:
        error = httpx.ReadTimeout(
            "slow", request=httpx.Request("POST", "https://example.supabase.co/x")
        )
        with patch.object(self.updates, "_latest_release_call", side_effect=error):
            state = self.updates.check_for_update(force=True)

        self.assertEqual(state.status, "error")
        self.assertFalse(state.available)
        self.assertIn("offline", state.error.lower())

    def test_an_offline_failure_keeps_the_reason_and_the_attempt_time(self) -> None:
        error = httpx.ConnectError("offline")
        with patch.object(self.updates, "_latest_release_call", side_effect=error):
            state = self.updates.check_for_update(force=True)

        self.assertFalse(state.available)
        self.assertNotEqual(state.status, "available")
        self.assertTrue(state.error)
        self.assertIn("offline", state.error.lower())
        self.assertTrue(state.checked_at)
        # The engine keeps its documented "no newer release" fallback; the
        # shell is what turns that into the honest, retryable failure.
        from apps.desktop import app as app_module

        presented = app_module._present_check_state(state)
        self.assertEqual(presented.status, "error")
        self.assertTrue(presented.title)
        self.assertEqual(presented.checked_at, state.checked_at)

    def test_the_panel_receives_the_offline_failure_and_offers_a_retry(self) -> None:
        import apps.desktop.app as app_module

        self.addCleanup(setattr, app_module, "_UPDATE_CONTROLLER", None)
        app_module._UPDATE_CONTROLLER = None
        self.addCleanup(setattr, app_module, "_WINDOW", app_module._WINDOW)

        with patch.object(
            self.updates,
            "_latest_release_call",
            side_effect=httpx.ConnectError("offline"),
        ):
            api = app_module.DesktopApi()
            api.get_update_state(force_check=True)
            self.assertTrue(app_module.update_controller().wait_idle())
            result = api.get_update_state()

        self.assertFalse(result["ok"])
        self.assertEqual(result["update"]["status"], "error")
        self.assertFalse(result["update"]["available"])
        self.assertIn("offline", result["update"]["error"].lower())

    def test_a_failed_check_is_not_cached_as_a_result(self) -> None:
        error = httpx.ConnectError("offline")
        with patch.object(self.updates, "_latest_release_call", side_effect=error):
            self.updates.check_for_update(force=True)

        calls: list[dict] = []

        def answers(name, body):
            calls.append(body)
            return {"update_available": False}

        with patch.object(self.updates, "_latest_release_call", answers):
            retried = self.updates.check_for_update()

        self.assertEqual(len(calls), 1)
        self.assertEqual(retried.status, "idle")
        self.assertFalse(retried.error)
        self.assertTrue(retried.checked_at)


if __name__ == "__main__":
    unittest.main()
