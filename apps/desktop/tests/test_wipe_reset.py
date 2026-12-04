from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _signed_in_access_token(email: str = "owner@example.com") -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"email": email, "exp": int(time.time()) + 3600}).encode("utf-8")
    )
    return "header." + payload.decode("ascii").rstrip("=") + ".sig"


class WipeAndResetTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def test_wipe_and_reset_clears_data_and_keeps_the_window(self) -> None:
        import apps.desktop.app as desktop_app
        from apps.engine.clients import create_client, list_clients
        from apps.engine.firm import get_firm, save_firm
        from apps.engine.library import get_library_path

        save_firm("Before reset")
        create_client("Old client")

        api = desktop_app.DesktopApi()
        result = api.wipe_and_reset()

        self.assertTrue(result["ok"], result.get("error"))
        self.assertIsNone(result["firm"])
        self.assertEqual(result["clients"], [])
        # No fresh process was spawned for this.
        self.assertIsNone(desktop_app._WINDOW)
        # The library was rebuilt empty in place, not left deleted.
        self.assertTrue(get_library_path().exists())
        self.assertIsNone(get_firm())
        self.assertEqual(list_clients(), [])

    def test_reset_rejects_live_worker_and_never_wipes_after_it_finishes(self) -> None:
        import apps.desktop.app as desktop_app
        from apps.engine.firm import get_firm, save_firm

        api = desktop_app.DesktopApi()
        save_firm("Before")
        release = threading.Event()
        entered = threading.Event()

        def work():
            entered.set()
            release.wait(5)

        desktop_app._run_job_thread(123, work)
        try:
            self.assertTrue(entered.wait(2))
            result = api.wipe_and_reset()
            self.assertFalse(result["ok"])
            self.assertIn("still running", result["error"])
            self.assertEqual(get_firm()["name"], "Before")
        finally:
            release.set()
            for worker in list(desktop_app._job_threads):
                worker.join(5)
        self.assertTrue(api.wipe_and_reset()["ok"])
        save_firm("New firm")
        self.assertEqual(get_firm()["name"], "New firm")

    def test_reset_does_not_admit_a_job_to_the_old_workspace(self) -> None:
        import apps.desktop.app as desktop_app

        api = desktop_app.DesktopApi()
        entered = threading.Event()
        release = threading.Event()
        outcomes = []
        actual_wipe = desktop_app.wipe_all

        def paused_wipe():
            entered.set()
            release.wait(5)
            actual_wipe()

        def reset():
            outcomes.append(api.wipe_and_reset())

        thread = threading.Thread(target=reset)
        with mock.patch.object(desktop_app, "wipe_all", side_effect=paused_wipe):
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                with mock.patch.object(desktop_app, "start_job") as start:
                    with self.assertRaisesRegex(ValueError, "workspace is changing"):
                        desktop_app._admit_job(1, lambda _: None)
                    start.assert_not_called()
            finally:
                release.set()
                thread.join(5)
        self.assertEqual(len(outcomes), 1)
        self.assertTrue(outcomes[0]["ok"])

    def test_fault_log_is_closed_during_reset_and_reopened(self) -> None:
        import apps.desktop.app as desktop_app

        # Native crash logging is opt-in: the log can contain source paths.
        previous = os.environ.get("CA_UNPACKER_NATIVE_CRASH_LOG")
        os.environ["CA_UNPACKER_NATIVE_CRASH_LOG"] = "1"
        desktop_app._enable_fault_handler()
        old_log = desktop_app._FAULT_LOG
        self.assertIsNotNone(old_log)
        actual_wipe = desktop_app.wipe_all

        def checked_wipe():
            self.assertTrue(old_log.closed)
            actual_wipe()

        try:
            with mock.patch.object(desktop_app, "wipe_all", side_effect=checked_wipe):
                self.assertTrue(desktop_app.DesktopApi().wipe_and_reset()["ok"])
            self.assertIsNot(desktop_app._FAULT_LOG, old_log)
            self.assertFalse(desktop_app._FAULT_LOG.closed)
        finally:
            desktop_app._close_fault_handler()
            if previous is None:
                os.environ.pop("CA_UNPACKER_NATIVE_CRASH_LOG", None)
            else:
                os.environ["CA_UNPACKER_NATIVE_CRASH_LOG"] = previous

    def test_wipe_and_reset_leaves_a_usable_engine(self) -> None:
        import apps.desktop.app as desktop_app
        from apps.engine.firm import save_firm

        api = desktop_app.DesktopApi()
        first = api.wipe_and_reset()
        self.assertTrue(first["ok"], first.get("error"))

        # The app is immediately usable again on the rebuilt library.
        saved = save_firm("After reset")
        self.assertIsNotNone(saved)

        second = api.wipe_and_reset()
        self.assertTrue(second["ok"], second.get("error"))
        self.assertIsNone(second["firm"])

    def test_wipe_and_reset_keeps_you_signed_in(self) -> None:
        """Delete everything clears client data, not the login."""
        import apps.desktop.app as desktop_app
        from apps.engine import auth as auth_module
        from apps.engine.clients import create_client, list_clients
        from apps.engine.firm import save_firm

        auth_module.login_via_tokens(_signed_in_access_token(), "refresh-token")
        save_firm("Wipe me")
        create_client("Gone client")

        api = desktop_app.DesktopApi()
        with mock.patch.object(auth_module, "_network_available", return_value=False):
            result = api.wipe_and_reset()

        self.assertTrue(result["ok"], result.get("error"))
        # Client data is gone…
        self.assertIsNone(result["firm"])
        self.assertEqual(result["clients"], [])
        self.assertEqual(list_clients(), [])
        # …but the login survived.
        self.assertTrue(result["auth"]["signed_in"], result.get("auth"))
        self.assertEqual(result["auth"]["email"], "owner@example.com")
        self.assertIsNotNone(auth_module.get_session())


if __name__ == "__main__":
    unittest.main()
