from __future__ import annotations

import os
import tempfile
import unittest


def _isolate_library(test: unittest.TestCase) -> None:
    tmp = tempfile.TemporaryDirectory()
    test._support_tmp = tmp  # noqa: SLF001 - unittest plumbing
    test._original_localappdata = os.environ.get("LOCALAPPDATA")  # noqa: SLF001
    os.environ["LOCALAPPDATA"] = tmp.name  # noqa: SLF001
    from apps.engine.db import reset_engine

    reset_engine()


def _restore_library(test: unittest.TestCase) -> None:
    from apps.engine.db import reset_engine

    reset_engine()
    test._support_tmp.cleanup()  # noqa: SLF001
    if test._original_localappdata is None:  # noqa: SLF001
        os.environ.pop("LOCALAPPDATA", None)  # noqa: SLF001
    else:  # noqa: SLF001
        os.environ["LOCALAPPDATA"] = test._original_localappdata  # noqa: SLF001


class RemoteConsentTests(unittest.TestCase):
    """The online helper never runs unless the customer switched it on."""

    def setUp(self) -> None:
        _isolate_library(self)

    def tearDown(self) -> None:
        _restore_library(self)

    def test_default_consent_is_off(self) -> None:
        from apps.engine.support import remote

        self.assertFalse(remote.consent_enabled())

    def test_consent_toggle_round_trip(self) -> None:
        from apps.engine.support import remote

        self.assertTrue(remote.set_consent(True))
        self.assertTrue(remote.consent_enabled())
        self.assertFalse(remote.set_consent(False))
        self.assertFalse(remote.consent_enabled())

    def test_available_requires_consent_and_sign_in(self) -> None:
        from apps.engine.support import remote

        remote.set_consent(True)
        # No signed-in session in a fresh test library.
        self.assertFalse(remote.available())

    def test_ask_is_none_without_consent(self) -> None:
        from apps.engine.support import remote

        def explode(name, body):
            raise AssertionError("the online helper must not be called without consent")

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = explode
        try:
            self.assertIsNone(remote.ask("what is not covered anywhere", []))
        finally:
            remote.auth.call_authenticated_function = original

    def test_ask_returns_none_when_the_service_fails(self) -> None:
        from apps.engine.support import remote

        remote.set_consent(True)

        def failing(name, body):
            raise RuntimeError("network down")

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = failing
        try:
            self.assertIsNone(remote.ask("question", []))
        finally:
            remote.auth.call_authenticated_function = original


class SupportRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        _isolate_library(self)

    def tearDown(self) -> None:
        _restore_library(self)

    def test_consent_is_required_before_anything_is_sent(self) -> None:
        from apps.engine.support import remote

        def explode(name, body):
            raise AssertionError("nothing may be sent without consent")

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = explode
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=False,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("consent", result["error"].lower())
        self.assertEqual(result["reference"], "")

    def test_too_short_summary_is_refused_locally(self) -> None:
        from apps.engine.support import remote

        result = remote.submit_support_request(summary="help", consent=True)
        self.assertFalse(result["ok"])
        self.assertIn("sentence", result["error"])

    def test_a_reference_is_returned_only_when_the_server_saves_the_ticket(self) -> None:
        from apps.engine.support import remote

        def saving(name, body):
            self.assertEqual(name, remote.REQUEST_FUNCTION)
            self.assertTrue(body["consent"])
            self.assertLessEqual(len(body["summary"]), 1500)
            self.assertLessEqual(len(body["transcript"]), 10)
            return {"ok": True, "reference": "SR-AB12CD34"}

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = saving
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                transcript=[{"role": "user", "text": "export is empty"}],
                email="ca@firm.in",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertTrue(result["ok"])
        self.assertEqual(result["reference"], "SR-AB12CD34")

    def test_no_reference_means_not_sent(self) -> None:
        from apps.engine.support import remote

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = lambda name, body: {"ok": True}
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("did not confirm", result["error"])

    def test_network_failure_is_reported_honestly(self) -> None:
        from apps.engine.support import remote

        def failing(name, body):
            raise RuntimeError("offline")

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = failing
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("could not reach", result["error"].lower())


if __name__ == "__main__":
    unittest.main()
