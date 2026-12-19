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

    def _signed_in(self):
        """Pretend a session exists, so the failure paths past `auth` are reached."""
        from apps.engine.support import remote

        original = remote.auth.get_session
        remote.auth.get_session = lambda: {"access_token": "test", "user": {"id": "u1"}}
        self.addCleanup(lambda: setattr(remote.auth, "get_session", original))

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

        self._signed_in()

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
        self.assertIn("nothing was sent", result["error"].lower())

    def test_signed_out_says_sign_in_not_check_your_internet(self) -> None:
        """The customer who was never signed in is not told their internet is down."""
        from apps.engine.support import remote

        def explode(name, body):
            raise AssertionError("nothing may be sent while signed out")

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = explode
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("sign in", result["error"].lower())
        self.assertNotIn("internet", result["error"].lower())

    def test_the_daily_limit_reason_reaches_the_customer(self) -> None:
        """A 429 is a refusal with a reason; 'check your connection' is a lie."""
        import httpx

        from apps.engine.support import remote

        self._signed_in()
        request = httpx.Request("POST", "https://example.test/functions/v1/support-request")
        message = "You have sent several requests today. Please wait before sending another."

        def limited(name, body):
            response = httpx.Response(429, json={"error": message}, request=request)
            raise httpx.HTTPStatusError("429", request=request, response=response)

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = limited
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("several requests", result["error"])
        self.assertNotIn("internet", result["error"].lower())

    def test_a_server_problem_is_not_blamed_on_the_connection(self) -> None:
        import httpx

        from apps.engine.support import remote

        self._signed_in()
        request = httpx.Request("POST", "https://example.test/functions/v1/support-request")

        def broken(name, body):
            response = httpx.Response(500, json={}, request=request)
            raise httpx.HTTPStatusError("500", request=request, response=response)

        original = remote.auth.call_authenticated_function
        remote.auth.call_authenticated_function = broken
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote.auth.call_authenticated_function = original
        self.assertFalse(result["ok"])
        self.assertIn("support service had a problem", result["error"])
        self.assertNotIn("internet connection", result["error"].lower())

    def test_a_second_send_while_one_is_in_flight_is_refused(self) -> None:
        """One request at a time: a doubled click cannot file two requests."""
        from apps.engine.support import remote

        self._signed_in()
        self.assertTrue(remote._SEND_LOCK.acquire(blocking=False))  # noqa: SLF001
        try:
            result = remote.submit_support_request(
                summary="The reconciliation export is empty for Nov 2026.",
                consent=True,
            )
        finally:
            remote._SEND_LOCK.release()  # noqa: SLF001
        self.assertFalse(result["ok"])
        self.assertIn("already being sent", result["error"])


class RemotePayloadRobustnessTests(unittest.TestCase):
    """Consent defaults and weird payloads are handled without surprises."""

    def setUp(self) -> None:
        _isolate_library(self)

    def tearDown(self) -> None:
        _restore_library(self)

    def test_consent_understands_explicit_words_and_weird_values(self) -> None:
        from apps.engine.support import remote

        self.assertFalse(remote.consent_enabled())
        for value, expected in [
            ("no", False),
            ("false", False),
            ("off", False),
            ("0", False),
            ("yes", True),
            ("true", True),
            ("on", True),
            ("1", True),
            (None, False),
            (0, False),
            (1, True),
            (True, True),
            (False, False),
        ]:
            with self.subTest(value=value):
                self.assertEqual(remote.set_consent(value), expected)  # type: ignore[arg-type]
                self.assertEqual(remote.consent_enabled(), expected)
                self.assertIs(remote.consent_enabled(), bool(expected))
        remote.set_consent(False)
        self.assertFalse(remote.consent_enabled())

    def test_weird_summary_does_not_crash_or_send(self) -> None:
        from apps.engine.support import remote

        result = remote.submit_support_request(summary=12345, consent=True)  # type: ignore[arg-type]
        self.assertFalse(result["ok"])
        self.assertIn("sentence", result["error"])
        self.assertIsNone(remote.ask(12345, [None, {"text": 5}]))  # type: ignore[arg-type]

    def test_ask_ignores_weird_history_entries_when_consent_is_off(self) -> None:
        from apps.engine.support import remote

        self.assertIsNone(remote.ask("anything", [None, {"text": 5}, "junk"]))  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
