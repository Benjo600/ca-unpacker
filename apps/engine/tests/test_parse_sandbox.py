"""Parser isolation: the child process, its limits, and its failure modes."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import parse_sandbox  # noqa: E402


def _invoice() -> Path:
    from apps.engine.tests.dump_paths import ACME, ensure_sample_dump

    ensure_sample_dump()
    return ACME


@pytest.fixture
def sandbox_env(monkeypatch):
    monkeypatch.setenv("CA_UNPACKER_ISOLATE_PARSERS", "1")
    yield
    monkeypatch.delenv("CA_UNPACKER_ISOLATE_PARSERS", raising=False)


class TestConfigContracts:
    def test_installed_builds_are_always_isolated(self, monkeypatch) -> None:
        monkeypatch.setattr(parse_sandbox, "is_frozen", lambda: True)
        monkeypatch.setenv("CA_UNPACKER_ISOLATE_PARSERS", "0")
        assert parse_sandbox.isolation_enabled() is True

    def test_source_runs_are_opt_in(self, monkeypatch) -> None:
        monkeypatch.setattr(parse_sandbox, "is_frozen", lambda: False)
        monkeypatch.delenv("CA_UNPACKER_ISOLATE_PARSERS", raising=False)
        assert parse_sandbox.isolation_enabled() is False
        monkeypatch.setenv("CA_UNPACKER_ISOLATE_PARSERS", "on")
        assert parse_sandbox.isolation_enabled() is True

    def test_the_installed_worker_is_the_same_executable(self, monkeypatch) -> None:
        monkeypatch.setattr(parse_sandbox, "is_frozen", lambda: True)
        assert parse_sandbox.worker_command()[1:] == ["--parse-worker"]

    def test_a_source_worker_uses_the_module(self, monkeypatch) -> None:
        monkeypatch.setattr(parse_sandbox, "is_frozen", lambda: False)
        assert parse_sandbox.worker_command()[1:] == [
            "-m", "apps.engine.parse_worker",
        ]

    def test_the_child_gets_no_login_or_secret_environment(self, monkeypatch, tmp_path):
        monkeypatch.setenv("CA_UNPACKER_ISO_TEST_TOKEN", "do-not-pass")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "do-not-pass")
        env = parse_sandbox._child_env(tmp_path)
        assert "CA_UNPACKER_ISO_TEST_TOKEN" not in env
        assert "SUPABASE_ANON_KEY" not in env
        assert env["TEMP"] == str(tmp_path)
        assert env["TMP"] == str(tmp_path)

    def test_the_pipeline_routes_documents_through_the_sandbox(self) -> None:
        source = (ROOT / "apps" / "engine" / "pipeline.py").read_text(encoding="utf-8")
        stored = source[source.index("def _dispatch_stored("):]
        stored = stored[: stored.index("\ndef ", 1)]
        assert "parse_sandbox.isolated_dispatch(" in stored
        assert "if parse_sandbox.isolation_enabled():" in stored


class TestRoundTrip:
    def test_a_real_invoice_parses_the_same_in_isolation(
        self, sandbox_env, monkeypatch
    ) -> None:
        from apps.engine.pipeline import _dispatch

        monkeypatch.chdir(ROOT)
        path = _invoice()
        direct_rows, direct_meta = _dispatch(path, "invoice", path.name)
        rows, meta = parse_sandbox.isolated_dispatch(path, "invoice", path.name)
        assert rows == direct_rows
        assert meta == direct_meta
        assert rows

    def test_a_document_with_a_unicode_name_still_parses(self, sandbox_env) -> None:
        import shutil

        path = _invoice()
        copy = Path(tempfile.mkdtemp()) / "Invoice ₹ July — Acme.pdf"
        shutil.copy2(path, copy)
        rows, _meta = parse_sandbox.isolated_dispatch(copy, "invoice", copy.name)
        assert rows

    def test_the_working_directory_is_removed_afterwards(self, sandbox_env) -> None:
        before = {p.name for p in Path(tempfile.gettempdir()).glob("caunpacker-parse-*")}
        parse_sandbox.isolated_dispatch(_invoice(), "invoice", "Acme.pdf")
        after = {p.name for p in Path(tempfile.gettempdir()).glob("caunpacker-parse-*")}
        assert after == before


class TestPipelineWiring:
    def test_the_pipeline_uses_the_sandbox_and_passes_the_password(
        self, monkeypatch, tmp_path
    ) -> None:
        from apps.engine import pipeline

        seen: dict = {}

        def spy(path, kind, filename, client_id=None, password=None, **kwargs):
            seen.update(path=path, kind=kind, filename=filename, password=password)
            return [{"ok": 1}], {"meta": "yes"}

        monkeypatch.setattr(parse_sandbox, "isolation_enabled", lambda: True)
        monkeypatch.setattr(parse_sandbox, "isolated_dispatch", spy)
        monkeypatch.setattr(pipeline, "get_file_password", lambda file_id: "secret")

        class Stored:
            id = 7
            period_id = None
            original_name = "Acme.pdf"

        rows, meta = pipeline._dispatch_stored(Stored(), tmp_path / "a.pdf", "invoice")
        assert seen["kind"] == "invoice"
        assert seen["filename"] == "Acme.pdf"
        assert seen["password"] == "secret"
        assert rows == [{"ok": 1}] and meta == {"meta": "yes"}

    def test_a_sandbox_refusal_becomes_a_plain_value_error(
        self, monkeypatch, tmp_path
    ) -> None:
        from apps.engine import pipeline

        def refuse(*args, **kwargs):
            raise parse_sandbox.ParseSandboxError("This document took too long")

        monkeypatch.setattr(parse_sandbox, "isolation_enabled", lambda: True)
        monkeypatch.setattr(parse_sandbox, "isolated_dispatch", refuse)
        monkeypatch.setattr(pipeline, "get_file_password", lambda file_id: None)

        class Stored:
            id = 8
            period_id = None
            original_name = "Slow.pdf"

        with pytest.raises(ValueError, match="took too long"):
            pipeline._dispatch_stored(Stored(), tmp_path / "a.pdf", "invoice")

class TestFailureModes:
    def test_the_request_file_never_contains_a_plaintext_password(
        self, sandbox_env, monkeypatch
    ) -> None:
        import json as jsonlib
        import subprocess as sp

        from apps.engine import private_staging

        captured: dict = {}
        real_popen = sp.Popen

        def spy(command, **kwargs):
            request_path = Path(command[-2])
            captured["dir"] = request_path.parent
            captured["raw"] = request_path.read_text(encoding="utf-8")
            captured["payload"] = jsonlib.loads(captured["raw"])
            return real_popen(command, **kwargs)

        monkeypatch.setattr(sp, "Popen", spy)
        parse_sandbox.isolated_dispatch(
            _invoice(), "invoice", "Acme.pdf", password="hunter22-secret"
        )
        payload = captured["payload"]
        staging_root = private_staging._root(create=False)
        assert str(captured["dir"]).startswith(str(staging_root)), (
            "the parser work folder is not inside app-private staging"
        )
        assert "hunter22-secret" not in captured["raw"]
        assert "password" not in payload
        assert payload.get("password_sealed")

    def test_a_hanging_parse_is_killed(self, sandbox_env, monkeypatch) -> None:
        monkeypatch.setenv("CA_UNPACKER_PARSE_WORKER_TEST", "delay:10")
        started = time.monotonic()
        with pytest.raises(parse_sandbox.ParseSandboxError, match="too long"):
            parse_sandbox.isolated_dispatch(
                _invoice(), "invoice", "Acme.pdf", timeout=1.5
            )
        assert time.monotonic() - started < 9

    def test_a_crashing_worker_becomes_one_failed_document(
        self, sandbox_env, monkeypatch
    ) -> None:
        monkeypatch.setenv("CA_UNPACKER_PARSE_WORKER_TEST", "crash")
        with pytest.raises(parse_sandbox.ParseSandboxError):
            parse_sandbox.isolated_dispatch(_invoice(), "invoice", "Acme.pdf")

    def test_an_oversized_result_is_refused(self, sandbox_env, monkeypatch) -> None:
        monkeypatch.setenv("CA_UNPACKER_PARSE_WORKER_TEST", "huge")
        with pytest.raises(parse_sandbox.ParseSandboxError, match="too much data"):
            parse_sandbox.isolated_dispatch(_invoice(), "invoice", "Acme.pdf")

    def test_a_missing_file_is_refused_before_any_worker_starts(self, sandbox_env):
        with pytest.raises(parse_sandbox.ParseSandboxError, match="no longer"):
            parse_sandbox.isolated_dispatch(
                Path(tempfile.gettempdir()) / "not-there.pdf", "invoice", "x.pdf"
            )

    def test_a_parse_error_is_reported_as_a_safe_sentence(
        self, sandbox_env, monkeypatch
    ) -> None:
        monkeypatch.setenv("CA_UNPACKER_PARSE_WORKER_TEST", "crash")
        with pytest.raises(parse_sandbox.ParseSandboxError) as caught:
            parse_sandbox.isolated_dispatch(_invoice(), "invoice", "broken.pdf")
        message = str(caught.value)
        assert "worker test crash" in message
        assert str(Path(tempfile.gettempdir())) not in message
