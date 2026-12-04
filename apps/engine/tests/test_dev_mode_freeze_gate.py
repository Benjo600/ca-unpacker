"""Pin the freeze gate around development licence overrides.

An installed (frozen) copy must never let the ``CA_UNPACKER_DEV`` environment
variable switch off payment or the sign-in gate; the overrides exist only for
an unfrozen checkout or test run.
"""

import sys
import unittest
from unittest import mock

from apps.engine import license as license_module


class DevModeFreezeGateTests(unittest.TestCase):
    def test_env_var_enables_dev_mode_in_a_source_checkout(self) -> None:
        with mock.patch.dict("os.environ", {"CA_UNPACKER_DEV": "1"}):
            self.assertTrue(license_module._dev_mode())

    def test_env_var_alone_is_not_enough(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=False):
            import os

            os.environ.pop("CA_UNPACKER_DEV", None)
            self.assertFalse(license_module._dev_mode())

    def test_frozen_copy_ignores_the_dev_variable(self) -> None:
        with mock.patch.object(sys, "frozen", True, create=True):
            with mock.patch.dict("os.environ", {"CA_UNPACKER_DEV": "1"}):
                self.assertFalse(license_module._dev_mode())

    def test_frozen_copy_cannot_activate_a_dev_key(self) -> None:
        with mock.patch.object(sys, "frozen", True, create=True):
            with mock.patch.dict("os.environ", {"CA_UNPACKER_DEV": "1"}):
                with self.assertRaises(ValueError):
                    license_module.activate_key("PRO-TEST")

    def test_unfrozen_test_key_still_activates(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"LOCALAPPDATA": tmp, "CA_UNPACKER_DEV": "1"}):
                status = license_module.activate_key("PRO-TEST")
        self.assertEqual(status.get("plan"), "pro")


if __name__ == "__main__":
    unittest.main()
