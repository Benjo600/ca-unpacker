from types import SimpleNamespace

import pytest

from apps.engine import client_reminders as reminders
from apps.engine.clients import create_client
from apps.engine.db import ClientEmailReminder, get_session, reset_engine
from apps.engine.periods import create_period


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    client = create_client("Dummy client")
    period = create_period(client["id"], "Nov 2026")
    other = create_period(client["id"], "Dec 2026")
    missing = {period["id"]: ["Bank statement", "Sales record"], other["id"]: []}
    sent = []
    time = SimpleNamespace(now=1_800_000_000)
    monkeypatch.setattr(reminders, "time", SimpleNamespace(time=lambda: time.now))
    monkeypatch.setattr(reminders, "_current_missing", missing.get)
    monkeypatch.setattr(reminders, "_smtp_config", lambda: ("relay.example", "dummy", "secret", "firm@example.com"))
    monkeypatch.setattr(reminders, "_send", lambda message, _: sent.append(message))
    try:
        yield period["id"], other["id"], missing, sent, time
    finally:
        reset_engine()


def start(pid, items=None):
    return reminders.start(pid, "client@example.com", items or ["Bank statement", "Sales record"],
                           True, expected_sender="firm@example.com")["task"]


def test_only_ca_approved_current_items_are_sent(workspace):
    pid, other, _, sent, _ = workspace
    for unsafe in ("client@example.com, other@example.com", "client@example.com\nBcc: bad@example.com"):
        with pytest.raises(ValueError, match="one valid"):
            reminders.preview(pid, unsafe, ["Bank statement"])
    with pytest.raises(ValueError, match="Confirm which"):
        reminders.preview(other, "client@example.com", ["Bank statement"])
    with pytest.raises(ValueError, match="Confirm which"):
        reminders.preview(pid, "client@example.com", ["Account 123456789"])
    with pytest.raises(ValueError, match="approve"):
        reminders.start(pid, "client@example.com", ["Bank statement"], False, expected_sender="firm@example.com")
    with pytest.raises(ValueError, match="sender changed"):
        reminders.start(pid, "client@example.com", ["Bank statement"], True, expected_sender="old@example.com")
    assert not sent
    assert start(pid, ["Bank statement"])["status"] == "waiting"
    assert str(sent[0]["To"]) == "client@example.com"
    body = sent[0].get_content()
    assert "Bank statement" in body and "Sales record" not in body
    assert all(x not in body for x in ["Dummy client", "Nov 2026", "secret"])
    assert not list(sent[0].iter_attachments())
    with pytest.raises(ValueError, match="Close the current"):
        start(pid, ["Bank statement"])
    assert len(sent) == 1


def test_one_follow_up_after_72_hours_only_for_pending_items(workspace):
    pid, _, missing, sent, time = workspace
    start(pid)
    reminders.resolve(pid, ["Sales record"])
    assert not reminders.tick()
    time.now += reminders.FOLLOW_UP_SECONDS
    assert reminders.tick()
    assert "Bank statement" in sent[1].get_content() and "Sales record" not in sent[1].get_content()
    assert reminders.view(pid)["task"]["status"] == "followed_up"
    time.now += reminders.FOLLOW_UP_SECONDS
    assert not reminders.tick() and len(sent) == 2


def test_stale_pack_waits_and_received_items_stop_the_follow_up(workspace):
    pid, _, missing, sent, time = workspace
    start(pid)
    time.now += reminders.FOLLOW_UP_SECONDS
    missing[pid] = None
    assert not reminders.tick()
    time.now += 300
    missing[pid] = []
    assert not reminders.tick() and len(sent) == 1
    assert reminders.view(pid)["task"]["status"] == "received"


def test_close_and_ambiguous_delivery_do_not_resend(workspace, monkeypatch):
    pid, _, _, sent, time = workspace
    start(pid)
    reminders.resolve(pid, close=True)
    time.now += reminders.FOLLOW_UP_SECONDS
    assert not reminders.tick() and len(sent) == 1

    def ambiguous(*_):
        raise TimeoutError("mock timeout")

    monkeypatch.setattr(reminders, "_send", ambiguous)
    assert start(pid)["status"] == "delivery_unknown"
    time.now += reminders.FOLLOW_UP_SECONDS
    assert not reminders.tick()
    with get_session() as db:
        assert db.get(ClientEmailReminder, pid).next_at is None


def test_disabled_without_relay(workspace, monkeypatch):
    pid, _, _, sent, _ = workspace
    monkeypatch.setattr(reminders, "_smtp_config", lambda: None)
    assert not reminders.view(pid)["configured"]
    with pytest.raises(ValueError, match="not configured"):
        start(pid)
    assert not sent and not reminders.tick()


def test_latest_real_evidence_filters_to_standard_labels(tmp_path, monkeypatch):
    import json

    from apps.engine.db import Client, DataPack, Job, Period, StoredFile
    from apps.engine.evidence_review import VERSION, profile_signature, source_signature

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    try:
        client = create_client("Dummy firm client")
        period = create_period(client["id"], "Nov 2026")
        with get_session() as db:
            job = Job(client_id=client["id"], period_id=period["id"], status="done")
            db.add(job)
            db.flush()
            file = StoredFile(job_id=job.id, period_id=period["id"], original_name="private123.pdf",
                              storage_key="test/input.pdf")
            db.add(file)
            db.flush()
            snapshot = {
                "version": VERSION, "source_signature": source_signature([file]),
                "profile_signature": profile_signature(db.get(Client, client["id"]), db.get(Period, period["id"])),
                "expected_missing": ["Bank statement", "Account 123456789", "private123.pdf"],
                "findings": [{"detail": "private data"}], "finding_counts": {},
            }
            db.add(DataPack(period_id=period["id"], review_evidence_json=json.dumps(snapshot)))
            db.commit()
        assert reminders._current_missing(period["id"]) == ["Bank statement"]
        with get_session() as db:
            db.query(StoredFile).filter_by(period_id=period["id"]).one().parse_outcome = "processed"
            db.commit()
        assert reminders._current_missing(period["id"]) is None
    finally:
        reset_engine()


def test_changed_sender_prevents_scheduled_send(workspace, monkeypatch):
    pid, _, _, sent, time = workspace
    start(pid)
    monkeypatch.setattr(reminders, "_smtp_config", lambda: ("relay.example", "dummy", "secret", "other@example.com"))
    time.now += reminders.FOLLOW_UP_SECONDS
    assert not reminders.tick() and len(sent) == 1
    assert reminders.view(pid)["task"]["status"] == "sender_changed"


def test_smtp_uses_tls_and_a_single_envelope_recipient(monkeypatch):
    seen = {}
    class Relay:
        def login(self, username, password):
            seen["login"] = username, password

        def send_message(self, message, *, from_addr, to_addrs):
            seen["envelope"] = from_addr, to_addrs
            assert not list(message.iter_attachments())

        def close(self):
            seen["closed"] = True

    def connect(host, port, *, timeout, context):
        import ssl
        seen["connection"] = host, port, timeout
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname
        return Relay()

    monkeypatch.setattr(reminders.smtplib, "SMTP_SSL", connect)
    config = ("relay.example", "dummy", "local-only-credential", "firm@example.com")
    reminders._send(reminders._message("client@example.com", ["Bank statement"], config[3], follow_up=False), config)
    assert seen["connection"] == ("relay.example", 465, 8)
    assert seen["envelope"] == ("firm@example.com", ["client@example.com"])
    assert seen["closed"] is True
