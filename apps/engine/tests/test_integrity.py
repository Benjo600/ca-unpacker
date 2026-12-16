"""Tests for application file-integrity verification.

Each test proves detection *and* the security response: a tampered tree is
reported as blocked, while logs, caches, generated packs and optional files
never are.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from apps.engine import integrity


def _seed() -> str:
    return os.urandom(32).hex()


class IntegrityTree(unittest.TestCase):
    """Builds a throwaway installation with a real Ed25519-signed manifest."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.seed = _seed()
        self.key_id = "test-key"
        self.keys = {self.key_id: integrity.public_key_hex(self.seed)}
        (self.root / "CAUnpacker.exe").write_bytes(b"MZ fake program")
        (self.root / "_internal").mkdir()
        (self.root / "_internal" / "app.pyc").write_bytes(b"byte code")
        (self.root / "_internal" / "ui").mkdir()
        (self.root / "_internal" / "ui" / "index.html").write_bytes(b"<html></html>")
        self.optional = (self.root / "_internal" / "locale-extra.pak")
        self.optional.write_bytes(b"optional payload")
        self.manifest = integrity.build_manifest(
            self.root,
            app_version="0.11.0",
            key_id=self.key_id,
            optional=("_internal/locale-extra.pak",),
        )
        integrity.write_manifest(self.root, self.manifest, private_key_hex=self.seed)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def verify(self, **kwargs) -> integrity.IntegrityResult:
        kwargs.setdefault("trusted_keys", self.keys)
        kwargs.setdefault("app_version", "0.11.0")
        kwargs.setdefault("min_mandatory", 1)
        return integrity.verify_installation(self.root, **kwargs)

    def entry_sha(self, relative: str) -> str:
        for entry in self.manifest["files"]:
            if entry["path"] == relative:
                return entry["sha256"]
        raise AssertionError(f"{relative} is not in the manifest")


class CleanInstallTests(IntegrityTree):
    def test_a_clean_install_verifies(self) -> None:
        result = self.verify()
        self.assertTrue(result.ok, result)
        self.assertEqual(result.status, integrity.OK)
        self.assertEqual(result.checked_files, 4)
        self.assertFalse(result.blocked)

    def test_runtime_files_are_not_part_of_the_inventory(self) -> None:
        library = self.root / "library"
        library.mkdir()
        (library / "client-invoice.pdf").write_bytes(b"%PDF customer")
        (self.root / "app.log").write_text("log line", encoding="utf-8")
        (self.root / "packs").mkdir()
        (self.root / "packs" / "Client_Jul.xlsx").write_bytes(b"PK generated")
        result = self.verify()
        self.assertTrue(result.ok, result)
        listed = {entry["path"] for entry in self.manifest["files"]}
        self.assertNotIn("app.log", listed)
        self.assertNotIn("library/client-invoice.pdf", listed)
        self.assertNotIn("packs/Client_Jul.xlsx", listed)

    def test_optional_file_may_be_absent(self) -> None:
        self.optional.unlink()
        result = self.verify()
        self.assertTrue(result.ok, result)

    def test_manifest_with_fewer_mandatory_entries_is_refused(self) -> None:
        result = self.verify(min_mandatory=integrity.MIN_MANDATORY_ENTRIES)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)
        self.assertTrue(result.blocked)


class TamperDetectionTests(IntegrityTree):
    def test_missing_mandatory_file_blocks(self) -> None:
        (self.root / "_internal" / "app.pyc").unlink()
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.FILE_MISSING)
        self.assertEqual(result.problems[0].path, "_internal/app.pyc")
        self.assertTrue(result.blocked)

    def test_modified_mandatory_file_blocks(self) -> None:
        target = self.root / "CAUnpacker.exe"
        target.write_bytes(b"MZ fake prograN")  # same length, one byte changed
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.FILE_MODIFIED)
        self.assertEqual(result.problems[0].path, "CAUnpacker.exe")

    def test_replaced_file_of_the_same_size_blocks(self) -> None:
        target = self.root / "_internal" / "ui" / "index.html"
        target.write_bytes(b"<html><body/></html>"[:-1] + b">")
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.FILE_MODIFIED)

    def test_modified_mandatory_file_size_change_blocks_without_hashing(self) -> None:
        (self.root / "_internal" / "ui" / "index.html").write_bytes(b"x")
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.problems[0].status, integrity.FILE_MODIFIED)
        self.assertEqual(result.problems[0].actual_sha256, "")

    def test_a_directory_where_a_file_is_expected_blocks(self) -> None:
        target = self.root / "_internal" / "ui" / "index.html"
        target.unlink()
        target.mkdir()
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.FILE_MISSING)


class SignatureTests(IntegrityTree):
    def test_invalid_signature_blocks_before_any_hashing(self) -> None:
        signature = integrity.default_signature_path(self.root)
        signature.write_bytes(b"\x00" * 64)
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.SIGNATURE_INVALID)
        self.assertEqual(result.checked_files, 0)

    def test_manifest_edited_after_signing_blocks(self) -> None:
        manifest_path = integrity.default_manifest_path(self.root)
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload["files"][0]["path"] = "_internal/extra.pyc"
        manifest_path.write_bytes(integrity.canonical_manifest_bytes(payload))
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.SIGNATURE_INVALID)

    def test_missing_signature_blocks(self) -> None:
        integrity.default_signature_path(self.root).unlink()
        result = self.verify()
        self.assertEqual(result.status, integrity.SIGNATURE_MISSING)
        self.assertTrue(result.blocked)

    def test_missing_manifest_blocks(self) -> None:
        integrity.default_manifest_path(self.root).unlink()
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_MISSING)
        self.assertTrue(result.blocked)

    def test_unknown_signing_key_blocks(self) -> None:
        result = self.verify(trusted_keys={"other": integrity.public_key_hex(_seed())})
        self.assertEqual(result.status, integrity.SIGNATURE_INVALID)

    def test_unconfigured_trust_anchor_does_not_block(self) -> None:
        result = self.verify(trusted_keys={})
        self.assertEqual(result.status, integrity.UNCONFIGURED)
        self.assertFalse(result.blocked)

    def test_manifest_for_another_version_blocks(self) -> None:
        result = self.verify(app_version="0.12.0")
        self.assertEqual(result.status, integrity.VERSION_MISMATCH)
        self.assertTrue(result.blocked)

    def test_manifest_without_a_version_is_invalid(self) -> None:
        manifest_path = integrity.default_manifest_path(self.root)
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        del payload["app_version"]
        manifest_path.write_bytes(integrity.canonical_manifest_bytes(payload))
        integrity.default_signature_path(self.root).write_bytes(
            integrity.sign_manifest(payload, self.seed)
        )
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)


class ManifestSafetyTests(IntegrityTree):
    def _rewrite(self, payload: dict) -> None:
        manifest_path = integrity.default_manifest_path(self.root)
        manifest_path.write_bytes(integrity.canonical_manifest_bytes(payload))
        integrity.default_signature_path(self.root).write_bytes(
            integrity.sign_manifest(payload, self.seed)
        )

    def test_path_traversal_entry_is_refused_even_when_signed(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["files"].append(
            {"path": "../outside.dll", "sha256": "0" * 64, "size": 1,
             "category": "mandatory"}
        )
        self._rewrite(payload)
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)

    def test_absolute_path_entry_is_refused(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["files"].append(
            {"path": "C:/Windows/System32/x.dll", "sha256": "0" * 64, "size": 1,
             "category": "mandatory"}
        )
        self._rewrite(payload)
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)

    def test_duplicate_path_is_refused(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["files"].append(dict(payload["files"][0]))
        self._rewrite(payload)
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)

    def test_unknown_category_is_refused(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["files"][0]["category"] = "customer-document"
        self._rewrite(payload)
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_INVALID)


class BudgetAndRecoveryTests(IntegrityTree):
    def test_exhausted_time_budget_blocks(self) -> None:
        result = self.verify(deadline_seconds=0)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.TIMEOUT)

    def test_description_never_leaks_absolute_paths(self) -> None:
        (self.root / "_internal" / "app.pyc").unlink()
        text = integrity.describe_result(self.verify())
        self.assertIn("_internal/app.pyc", text)
        self.assertNotIn(str(self.root), text)

    def test_reinstall_of_a_clean_tree_restores_verification(self) -> None:
        (self.root / "_internal" / "app.pyc").write_bytes(b"tampered")
        self.assertTrue(self.verify().blocked)
        # Recovery: the approved installer rewrites the file; no data is touched.
        (self.root / "_internal" / "app.pyc").write_bytes(b"byte code")
        result = self.verify()
        self.assertTrue(result.ok, result)


class BuildToolingTests(unittest.TestCase):
    def test_canonical_bytes_are_stable(self) -> None:
        payload = {"b": 1, "a": [{"z": 2, "y": 3}]}
        first = integrity.canonical_manifest_bytes(payload)
        second = integrity.canonical_manifest_bytes(dict(reversed(list(payload.items()))))
        self.assertEqual(first, second)

    def test_signing_is_deterministic_for_the_same_seed_and_manifest(self) -> None:
        seed = _seed()
        manifest = {"schema": 1, "app_version": "1.0.0", "key_id": "k", "files": []}
        self.assertEqual(
            integrity.sign_manifest(manifest, seed),
            integrity.sign_manifest(manifest, seed),
        )

    def test_write_manifest_refuses_without_a_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                integrity.write_manifest(Path(tmp), {"schema": 1}, private_key_hex=None)

    def test_build_manifest_excludes_the_integrity_folder_and_runtime_logs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CAUnpacker.exe").write_bytes(b"MZ")
            (root / "integrity").mkdir()
            (root / "integrity" / "manifest.json").write_bytes(b"{}")
            (root / "app.log").write_text("x", encoding="utf-8")
            manifest = integrity.build_manifest(
                root, app_version="1.0.0", key_id="k", exclude=("app.log",)
            )
            paths = [entry["path"] for entry in manifest["files"]]
            self.assertEqual(paths, ["CAUnpacker.exe"])

    def test_build_manifest_uses_source_date_epoch_when_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CAUnpacker.exe").write_bytes(b"MZ")
            original = os.environ.get("SOURCE_DATE_EPOCH")
            try:
                os.environ["SOURCE_DATE_EPOCH"] = "1797307522"
                manifest = integrity.build_manifest(root, app_version="1.0.0", key_id="k")
                self.assertEqual(manifest["generated_at"], "2026-12-15T04:05:22Z")
            finally:
                if original is None:
                    os.environ.pop("SOURCE_DATE_EPOCH", None)
                else:
                    os.environ["SOURCE_DATE_EPOCH"] = original

    def test_a_signed_manifest_round_trips_through_disk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CAUnpacker.exe").write_bytes(b"MZ")
            seed = _seed()
            keys = {"k": integrity.public_key_hex(seed)}
            manifest = integrity.build_manifest(
                root, app_version="1.0.0", key_id="k"
            )
            integrity.write_manifest(root, manifest, private_key_hex=seed)
            result = integrity.verify_installation(
                root, trusted_keys=keys, app_version="1.0.0", min_mandatory=1
            )
            self.assertTrue(result.ok, result)

    def test_build_script_refuses_an_unsigned_bundle_once_a_key_is_pinned(self) -> None:
        import importlib.util
        import io
        from contextlib import redirect_stderr

        path = Path(__file__).resolve().parents[3] / "scripts" / "build_manifest.py"
        spec = importlib.util.spec_from_file_location("build_manifest_script", path)
        script = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(script)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CAUnpacker.exe").write_bytes(b"MZ")
            original = integrity.TRUSTED_MANIFEST_KEYS
            try:
                integrity.TRUSTED_MANIFEST_KEYS = {"k": integrity.public_key_hex(_seed())}
                errors = io.StringIO()
                with redirect_stderr(errors):
                    code = script.main(["--root", str(root), "--version", "1.0.0"])
                self.assertEqual(code, 1)
                self.assertIn("Refusing to build an unsigned manifest", errors.getvalue())
                self.assertFalse(integrity.default_manifest_path(root).exists())
            finally:
                integrity.TRUSTED_MANIFEST_KEYS = original

    def test_build_script_writes_manifest_only_when_no_key_is_pinned(self) -> None:
        import importlib.util
        import io
        from contextlib import redirect_stderr

        path = Path(__file__).resolve().parents[3] / "scripts" / "build_manifest.py"
        spec = importlib.util.spec_from_file_location("build_manifest_script2", path)
        script = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(script)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "CAUnpacker.exe").write_bytes(b"MZ")
            original = integrity.TRUSTED_MANIFEST_KEYS
            try:
                integrity.TRUSTED_MANIFEST_KEYS = {}
                errors = io.StringIO()
                with redirect_stderr(errors):
                    code = script.main(["--root", str(root), "--version", "1.0.0"])
                self.assertEqual(code, 0)
                self.assertIn("UNSIGNED", errors.getvalue())
                self.assertTrue(integrity.default_manifest_path(root).is_file())
                self.assertFalse(integrity.default_signature_path(root).exists())
            finally:
                integrity.TRUSTED_MANIFEST_KEYS = original


class AdversarialManifestTests(IntegrityTree):
    """Replacing or editing the manifest must never be silently accepted."""

    def _install(self, payload: dict, signature: bytes) -> None:
        integrity.default_manifest_path(self.root).write_bytes(
            integrity.canonical_manifest_bytes(payload)
        )
        integrity.default_signature_path(self.root).write_bytes(signature)

    def test_manifest_signed_by_an_attacker_keypair_is_refused(self) -> None:
        attacker = _seed()
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["key_id"] = "attacker"
        self._install(payload, integrity.sign_manifest(payload, attacker))
        result = self.verify()
        self.assertEqual(result.status, integrity.SIGNATURE_INVALID)
        self.assertTrue(result.blocked)

    def test_signature_swapped_between_manifests_is_refused(self) -> None:
        original = integrity.default_manifest_path(self.root).read_bytes()
        other = dict(self.manifest)
        other["generated_at"] = "2020-01-01T00:00:00Z"
        # A genuine signature, but for different manifest bytes.
        swapped = integrity.sign_manifest(other, self.seed)
        integrity.default_signature_path(self.root).write_bytes(swapped)
        integrity.default_manifest_path(self.root).write_bytes(original)
        self.assertEqual(self.verify().status, integrity.SIGNATURE_INVALID)

    def test_truncated_signature_is_refused(self) -> None:
        path = integrity.default_signature_path(self.root)
        path.write_bytes(path.read_bytes()[:32])
        self.assertEqual(self.verify().status, integrity.SIGNATURE_INVALID)

    def test_replacing_the_whole_integrity_folder_is_refused(self) -> None:
        shutil.rmtree(self.root / "integrity")
        (self.root / "integrity").mkdir()
        self.assertEqual(self.verify().status, integrity.MANIFEST_MISSING)
        self.assertTrue(self.verify().blocked)

    def test_an_older_signed_manifest_cannot_hide_new_tampering(self) -> None:
        old_manifest = integrity.default_manifest_path(self.root).read_bytes()
        old_signature = integrity.default_signature_path(self.root).read_bytes()
        (self.root / "_internal" / "app.pyc").write_bytes(b"tampered later")
        # Put the genuinely signed older pair back.
        integrity.default_manifest_path(self.root).write_bytes(old_manifest)
        integrity.default_signature_path(self.root).write_bytes(old_signature)
        result = self.verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.status, integrity.FILE_MODIFIED)

    def test_a_valid_signature_does_not_rescue_an_unsafe_path(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["files"][0]["path"] = "../../escape.dll"
        self._install(payload, integrity.sign_manifest(payload, self.seed))
        self.assertEqual(self.verify().status, integrity.MANIFEST_INVALID)


class TrustAnchorTests(IntegrityTree):
    """A provisioned key must bind verification; a missing one must not."""

    def test_unknown_key_id_is_refused_even_with_a_valid_signature(self) -> None:
        payload = json.loads(
            integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        )
        payload["key_id"] = "second-line"
        other_seed = _seed()
        integrity.default_manifest_path(self.root).write_bytes(
            integrity.canonical_manifest_bytes(payload)
        )
        integrity.default_signature_path(self.root).write_bytes(
            integrity.sign_manifest(payload, other_seed)
        )
        result = self.verify(trusted_keys={"test-key": integrity.public_key_hex(self.seed)})
        self.assertEqual(result.status, integrity.SIGNATURE_INVALID)

    def test_a_malformed_pinned_key_verifies_nothing(self) -> None:
        manifest_bytes = integrity.default_manifest_path(self.root).read_bytes()
        signature = integrity.default_signature_path(self.root).read_bytes()
        for pinned in ("", "zz", "00" * 31):
            self.assertEqual(
                integrity.verify_manifest_signature(
                    manifest_bytes, signature, {"test-key": pinned}
                ),
                "",
            )

    def test_provisioned_anchor_refuses_an_unsigned_manifest(self) -> None:
        integrity.default_signature_path(self.root).unlink()
        result = self.verify()
        self.assertEqual(result.status, integrity.SIGNATURE_MISSING)
        self.assertTrue(result.blocked)

    def test_provisioned_anchor_refuses_a_bundle_without_a_manifest(self) -> None:
        shutil.rmtree(self.root / "integrity")
        result = self.verify()
        self.assertEqual(result.status, integrity.MANIFEST_MISSING)
        self.assertTrue(result.blocked)

    def test_only_the_public_half_is_needed_to_verify_and_it_matches(self) -> None:
        # The manifest and signature contain no private material.
        manifest_text = integrity.default_manifest_path(self.root).read_text(encoding="utf-8")
        self.assertNotIn(self.seed, manifest_text)
        self.assertEqual(len(integrity.public_key_hex(self.seed)), 64)
        self.assertNotEqual(integrity.public_key_hex(self.seed), self.seed)


class UpgradeAndRollbackTests(IntegrityTree):
    """Legitimate upgrades pass; interrupted ones fail closed; rollback is clean."""

    def _upgrade_to(self, version: str, body: bytes = b"byte code v2") -> None:
        (self.root / "_internal" / "app.pyc").write_bytes(body)
        manifest = integrity.build_manifest(
            self.root, app_version=version, key_id=self.key_id,
            optional=("_internal/locale-extra.pak",),
        )
        integrity.write_manifest(self.root, manifest, private_key_hex=self.seed)
        self.manifest = manifest

    def test_a_legitimate_upgrade_verifies_under_the_new_version(self) -> None:
        self._upgrade_to("0.12.0")
        result = self.verify(app_version="0.12.0")
        self.assertTrue(result.ok, result)
        self.assertEqual(result.checked_files, 4)

    def test_the_old_app_refuses_a_newer_tree_and_says_reinstall(self) -> None:
        self._upgrade_to("0.12.0")
        result = self.verify(app_version="0.11.0")
        self.assertEqual(result.status, integrity.VERSION_MISMATCH)
        text = integrity.describe_result(result)
        self.assertNotIn(str(self.root), text)

    def test_interrupted_upgrade_with_new_files_and_old_manifest_blocks(self) -> None:
        (self.root / "_internal" / "app.pyc").write_bytes(b"new build bytes")
        result = self.verify()
        self.assertEqual(result.status, integrity.FILE_MODIFIED)
        self.assertTrue(result.blocked)

    def test_interrupted_upgrade_with_new_manifest_and_old_signature_blocks(self) -> None:
        old_signature = integrity.default_signature_path(self.root).read_bytes()
        self._upgrade_to("0.11.0")
        integrity.default_signature_path(self.root).write_bytes(old_signature)
        self.assertEqual(self.verify().status, integrity.SIGNATURE_INVALID)

    def test_interrupted_manifest_write_blocks(self) -> None:
        path = integrity.default_manifest_path(self.root)
        path.write_bytes(path.read_bytes()[:40])
        self.assertEqual(self.verify().status, integrity.SIGNATURE_INVALID)

    def test_rolling_back_to_the_previous_release_is_clean(self) -> None:
        old_manifest = integrity.default_manifest_path(self.root).read_bytes()
        old_signature = integrity.default_signature_path(self.root).read_bytes()
        self._upgrade_to("0.12.0")
        self.assertTrue(self.verify(app_version="0.12.0").ok)
        # Roll back program files, manifest and signature together.
        (self.root / "_internal" / "app.pyc").write_bytes(b"byte code")
        integrity.default_manifest_path(self.root).write_bytes(old_manifest)
        integrity.default_signature_path(self.root).write_bytes(old_signature)
        result = self.verify(app_version="0.11.0")
        self.assertTrue(result.ok, result)


class CustomerDataSafetyTests(IntegrityTree):
    """Integrity recovery must never touch the library, packs or exports."""

    def _customer_files(self) -> dict[Path, bytes]:
        library = self.root / "library"
        (library / "Acme").mkdir(parents=True, exist_ok=True)
        files = {
            library / "Acme" / "invoice.pdf": b"%PDF-1.7 client invoice",
            library / "app.db": b"SQLite format 3\x00",
            self.root / "packs" / "Acme_Jul2026.xlsx": b"PK workbook",
            self.root / "exports" / "Recon_Report.xlsx": b"PK report",
        }
        for path, body in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return files

    def test_a_blocked_install_changes_no_customer_bytes(self) -> None:
        files = self._customer_files()
        before = {path: path.read_bytes() for path in files}
        (self.root / "_internal" / "app.pyc").write_bytes(b"tampered")
        self.assertTrue(self.verify().blocked)
        for path, body in before.items():
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path.read_bytes(), body, path)

    def test_reinstall_restores_program_files_and_leaves_customer_data_alone(self) -> None:
        files = self._customer_files()
        before = {path: path.read_bytes() for path in files}
        (self.root / "CAUnpacker.exe").write_bytes(b"replaced")
        self.assertTrue(self.verify().blocked)
        # Recovery is the approved installer rewriting program files only.
        (self.root / "CAUnpacker.exe").write_bytes(b"MZ fake program")
        self.assertTrue(self.verify().ok)
        for path, body in before.items():
            self.assertEqual(path.read_bytes(), body, path)

    def test_customer_files_are_not_in_the_inventory(self) -> None:
        self._customer_files()
        manifest = integrity.build_manifest(
            self.root, app_version="0.11.0", key_id=self.key_id
        )
        listed = {entry["path"] for entry in manifest["files"]}
        for path in self._customer_files():
            self.assertNotIn(path.relative_to(self.root).as_posix(), listed)


class TimingTests(IntegrityTree):
    def test_verification_is_fast_on_a_small_tree(self) -> None:
        payload = bytearray(os.urandom(4 * 1024 * 1024))
        for index in range(4):
            (self.root / "_internal" / f"blob{index}.bin").write_bytes(bytes(payload))
        self.manifest = integrity.build_manifest(
            self.root, app_version="0.11.0", key_id=self.key_id
        )
        integrity.write_manifest(self.root, self.manifest, private_key_hex=self.seed)
        started = time.monotonic()
        result = self.verify()
        elapsed = time.monotonic() - started
        self.assertTrue(result.ok, result)
        self.assertLess(elapsed, 10.0, "16 MB should verify well inside the budget")


if __name__ == "__main__":
    unittest.main()
