"""Exercise persisted tracker reminders in a new desktop process without mail."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.desktop.app import DesktopApi
from apps.engine import client_reminders as reminders
from apps.engine.clients import create_client
from apps.engine.db import Client, DataPack, Job, Period, StoredFile, get_session, reset_engine
from apps.engine.evidence_review import VERSION, profile_signature, source_signature
from apps.engine.periods import create_period

_START = 1_800_000_000
_ROOT = Path(__file__).resolve().parents[3]
_RESTART = """
import json
import sys
from types import SimpleNamespace

from apps.desktop.app import DesktopApi
from apps.engine import auth, client_reminders as reminders
from apps.engine.db import reset_engine

period_id, now, sender = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
clock = SimpleNamespace(now=now - 1)
reminders.time = SimpleNamespace(time=lambda: clock.now)
reminders._smtp_config = lambda: ("relay.invalid", "dummy", "dummy", sender)
mail = []

class DummyRelay:
    def login(self, *_): pass

    def send_message(self, message, *, from_addr, to_addrs):
        assert not list(message.iter_attachments())
        mail.append({"sender":from_addr, "recipients":to_addrs,
                     "subject":str(message["Subject"]), "body":message.get_content()})
        return {}

    def close(self): pass

reminders.smtplib.SMTP_SSL = lambda *args, **kwargs: DummyRelay()
api = DesktopApi()
access = {"signed_in": True, "offline": False}
auth.get_auth_state = lambda: access.copy()
try:
    tracker_before = api.client_reminder_view(period_id)["task"]
    not_due = api.client_reminder_tick()["sent_check"]
    clock.now = now + 600
    access["signed_in"] = False
    signed_out = api.client_reminder_tick()["sent_check"]
    access.update({"signed_in": True, "offline": True})
    offline = api.client_reminder_tick()["sent_check"]
    access["offline"] = False
    after_restart = api.client_reminder_tick()["sent_check"]
    repeated = api.client_reminder_tick()["sent_check"]
    tracker_after = api.client_reminder_view(period_id)["task"]
    print(json.dumps({"before":tracker_before, "not_due":not_due,
                      "signed_out":signed_out, "offline":offline,
                      "after_restart":after_restart, "repeated":repeated,
                      "after":tracker_after, "mail":mail}))
finally:
    reset_engine()
"""


def _review(client_id, period_id, *, missing, new_file):
    """Write a valid local evidence snapshot for the current synthetic files."""
    with get_session() as db:
        job = Job(client_id=client_id, period_id=period_id, status="done")
        db.add(job)
        db.flush()
        db.add(StoredFile(job_id=job.id, period_id=period_id, original_name=new_file,
                          storage_key=f"test/{new_file}"))
        db.flush()
        files = db.query(StoredFile).filter_by(period_id=period_id).all()
        snapshot = {
            "version": VERSION, "source_signature": source_signature(files),
            "profile_signature": profile_signature(db.get(Client, client_id), db.get(Period, period_id)),
            "expected_missing": missing, "findings": [], "finding_counts": {},
        }
        db.add(DataPack(period_id=period_id, review_evidence_json=json.dumps(snapshot)))
        db.commit()


@pytest.mark.parametrize("case,final_status", [
    ("overdue", "followed_up"),
    ("sender_changed", "sender_changed"),
    ("received", "received"),
    ("closed", "closed"),
])
def test_tracker_survives_restart_and_only_sends_still_valid_follow_ups(
    tmp_path, monkeypatch, case, final_status,
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    initial_mail = []
    monkeypatch.setattr(reminders, "time", SimpleNamespace(time=lambda: _START))
    monkeypatch.setattr(reminders, "_smtp_config",
                        lambda: ("relay.invalid", "dummy", "dummy", "firm@example.com"))
    monkeypatch.setattr(reminders, "_send", lambda message, _: initial_mail.append(message))
    try:
        client = create_client("Dummy client")
        period = create_period(client["id"], "Nov 2026")
        period_id = period["id"]
        _review(client["id"], period_id, missing=["Bank statement"], new_file="sales.pdf")
        assert reminders._current_missing(period_id) == ["Bank statement"]
        api = DesktopApi()
        api._current_period_id = period_id
        preview = api.client_reminder_preview(period_id, "client@example.com", ["Bank statement"])
        assert preview["ok"], preview
        started = api.client_reminder_send(preview["token"], True)
        assert started["ok"] and started["task"]["status"] == "waiting"
        due = started["task"]["next_at"]
        assert due == _START + reminders.FOLLOW_UP_SECONDS
        assert len(initial_mail) == 1

        if case == "received":
            _review(client["id"], period_id, missing=[], new_file="bank.pdf")
            assert reminders._current_missing(period_id) == []
        if case == "closed":
            assert api.client_reminder_resolve(period_id, close=True)["task"]["status"] == "closed"
    finally:
        reset_engine()

    sender = "replacement@example.com" if case == "sender_changed" else "firm@example.com"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", _RESTART, str(period_id), str(due), sender],
        cwd=_ROOT, env=os.environ.copy(), capture_output=True, text=True, timeout=20, check=True,
    )
    outcome = json.loads(proc.stdout.strip().splitlines()[-1])
    assert outcome["before"]["status"] == ("closed" if case == "closed" else "waiting")
    if case != "closed":
        assert outcome["before"]["next_at"] == due
    assert not (outcome["not_due"] or outcome["signed_out"] or outcome["offline"] or outcome["repeated"])
    assert outcome["after"]["status"] == final_status
    assert outcome["after"]["next_at"] is None
    if case == "overdue":
        assert outcome["after_restart"]
        follow_up, = outcome["mail"]
        assert follow_up["sender"] == "firm@example.com"
        assert follow_up["recipients"] == ["client@example.com"]
        assert follow_up["subject"].startswith("Reminder:")
        assert "Bank statement" in follow_up["body"]
        assert "Dummy client" not in follow_up["body"]
    else:
        assert not outcome["after_restart"]
        assert not outcome["mail"]
