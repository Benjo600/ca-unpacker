"""The optional online half of the support assistant, and support requests.

Two things can leave the PC from here, and only when the customer says so:

* ``ask`` sends one question (personal data masked) to the ``support-bot`` Edge
  Function, which holds the AI provider key on the server. It is used only when
  the local knowledge base is not confident, the customer has switched the
  helper on, and the app is signed in.
* ``submit_support_request`` sends the customer's own summary and the recent
  chat to ``support-request``, which records a real ticket. The caller must pass
  ``consent=True`` and may only claim the request was saved when a reference
  comes back.

Neither function ever includes a document, a file path, an extracted row or an
account token. A failed request is reported as not sent, never as an answer and
never with an invented reference: the customer can try again or copy the text.

There is deliberately no local outbox. This app is offline-first, but a support
request is the one thing that cannot be queued honestly — a copy waiting on the
disk would have to claim "saved" before a person had it. Instead the text stays
in the panel, the failure says nothing was sent, and a second attempt is safe:
the server recognises a resend of the same words and conversation and returns the
reference it already created instead of filing a second request.
"""

from __future__ import annotations

import threading
import time

from apps.engine import auth
from apps.engine.settings import load_settings, save_settings
from apps.engine.support import guard

AI_FUNCTION = "support-bot"
REQUEST_FUNCTION = "support-request"
CONSENT_KEY = "support_ai_consent"

# Cost controls. A single session may make this many online calls in the
# rolling window; after three consecutive failures the helper stays off until
# the window passes, so a broken provider cannot be hammered.
_MAX_CALLS_PER_WINDOW = 24
_WINDOW_SECONDS = 3600
_BREAKER_FAILURES = 3

_calls: list[float] = []
_failures = 0
_blocked_until = 0.0

# One request at a time. The panel disables its own button, but the bridge is a
# public surface and a second caller arriving mid-send would file the request
# twice; the server deduplicates the words, and this stops the second send.
_SEND_LOCK = threading.Lock()

# The messages auth.py raises for a dead or suspended session. They are the real
# reason a send failed and are safe to show; anything else from the transport is
# replaced by the plain sentences below.
_SESSION_MESSAGES = tuple(
    value
    for value in (
        getattr(auth, "_SUSPENDED_MESSAGE", None),
        getattr(auth, "_SIGN_IN_AGAIN", None),
    )
    if isinstance(value, str) and value
)

_SIGNED_OUT_MESSAGE = (
    "Sign in to CA Unpacker before sending a support request. Nothing was sent."
)
_NETWORK_MESSAGE = (
    "Could not reach the support service. Check your internet connection, then "
    "try again. Nothing was sent."
)
_SERVER_MESSAGE = (
    "The support service had a problem and did not confirm the request. Nothing "
    "was sent — try again, or use 'Copy instead'."
)


def consent_enabled() -> bool:
    return bool(load_settings().get(CONSENT_KEY))


def set_consent(enabled: bool) -> bool:
    if isinstance(enabled, str):
        value = enabled.strip().lower() in {"1", "true", "yes", "on"}
    else:
        value = bool(enabled)
    save_settings({CONSENT_KEY: value})
    if not value:
        _reset_breaker()
    return consent_enabled()


def _reset_breaker() -> None:
    global _failures, _blocked_until
    _failures = 0
    _blocked_until = 0.0


def _window_ok() -> bool:
    now = time.monotonic()
    cutoff = now - _WINDOW_SECONDS
    while _calls and _calls[0] < cutoff:
        _calls.pop(0)
    return len(_calls) < _MAX_CALLS_PER_WINDOW


def available() -> bool:
    """True when an online answer could be attempted right now."""
    if not consent_enabled():
        return False
    if time.monotonic() < _blocked_until:
        return False
    if not _window_ok():
        return False
    try:
        return auth.get_session() is not None
    except Exception:
        return False


def _record_failure() -> None:
    global _failures, _blocked_until
    _failures += 1
    if _failures >= _BREAKER_FAILURES:
        _blocked_until = time.monotonic() + _WINDOW_SECONDS


def ask(question: str, history: list[dict] | None = None) -> str | None:
    """One online answer, or ``None``. Never raises."""
    global _failures
    if not available():
        return None
    raw_question = question[:1200] if isinstance(question, str) else ""
    # Defence in depth: the assistant redacts before calling, and this wrapper
    # redacts again so no other caller can put raw personal data or a secret
    # into the request body.  Instruction attacks are not forwarded at all.
    if guard.injection_category(raw_question):
        return None
    remote_history = []
    for item in list(history or [])[-6:]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("text"), str)
            or not item.get("text", "").strip()
        ):
            continue
        remote_history.append(
            {
                "role": "assistant" if item.get("role") == "assistant" else "user",
                "text": guard.remote_safe_text(item["text"][:600]),
            }
        )
    body = {
        "question": guard.redact(raw_question),
        "history": remote_history,
    }
    _calls.append(time.monotonic())
    try:
        result = auth.call_authenticated_function(AI_FUNCTION, body)
    except Exception:
        _record_failure()
        return None
    answer = str((result or {}).get("answer") or "").strip()
    if not answer:
        _record_failure()
        return None
    _failures = 0
    return answer[:2000]


def _signed_out() -> bool:
    try:
        return auth.get_session() is None
    except Exception:
        return True


def _server_error_text(exc: Exception) -> str:
    """The letter the server wrote, when it wrote one.

    A rate limit or a refused message is a real answer about the request, and
    telling the customer to "check your internet connection" sends them round the
    same loop that just failed.
    """
    response = getattr(exc, "response", None)
    if response is None:
        return ""
    try:
        payload = response.json()
    except Exception:
        return ""
    if not isinstance(payload, dict):
        return ""
    message = payload.get("error")
    return message.strip()[:300] if isinstance(message, str) else ""


def _describe_failure(exc: Exception) -> str:
    """A sentence the customer can act on, chosen from what actually happened."""
    if _signed_out():
        return _SIGNED_OUT_MESSAGE
    mine = str(exc or "").strip()
    if mine in _SESSION_MESSAGES:
        return f"{mine} Nothing was sent."
    status = getattr(getattr(exc, "response", None), "status_code", None)
    server_text = _server_error_text(exc)
    if status in (400, 409, 413, 422, 429):
        # The service refused this request on purpose and said why; quote it.
        if server_text:
            return server_text
        return _SERVER_MESSAGE
    if status in (401, 403):
        if server_text:
            return server_text
        if mine:
            return f"{mine} Nothing was sent."
        return _SIGNED_OUT_MESSAGE
    if isinstance(status, int) and status >= 500:
        return _SERVER_MESSAGE
    return _NETWORK_MESSAGE


def submit_support_request(
    *,
    summary: str,
    transcript: list[dict] | None = None,
    email: str = "",
    topic: str = "",
    consent: bool = False,
) -> dict:
    """Record a real support request. Returns ``{ok, reference, error}``.

    ``ok`` is only true when the server returned a reference. Anything else —
    signed out, offline, server error, rate limited — is reported honestly, with
    the reason the customer needs, so the UI can say the request was not saved.
    """
    if not consent:
        return {"ok": False, "reference": "", "error": "Consent is required to send this request."}
    text = " ".join(summary.split()) if isinstance(summary, str) else ""
    if len(text) < 10:
        return {
            "ok": False,
            "reference": "",
            "error": "Add a sentence describing the problem before sending.",
        }
    if len(text) > 1500:
        text = text[:1500]
    turns = []
    for item in list(transcript or [])[-10:]:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        body = " ".join(item.get("text", "").split())[:500]
        if not body:
            continue
        turns.append(
            {
                "role": "assistant" if item.get("role") == "assistant" else "user",
                "text": body,
            }
        )
    body = {
        "summary": text,
        "transcript": turns,
        "email": email.strip()[:200] if isinstance(email, str) else "",
        "topic": topic.strip()[:80] if isinstance(topic, str) else "",
        "consent": True,
    }
    if not _SEND_LOCK.acquire(blocking=False):
        return {
            "ok": False,
            "reference": "",
            "error": "A support request is already being sent. Wait for its reference number.",
        }
    try:
        result = auth.call_authenticated_function(REQUEST_FUNCTION, body)
    except Exception as exc:  # noqa: BLE001 - every failure is reported as text
        return {"ok": False, "reference": "", "error": _describe_failure(exc)}
    finally:
        _SEND_LOCK.release()
    reference = str((result or {}).get("reference") or "").strip()
    if not reference:
        return {
            "ok": False,
            "reference": "",
            "error": "The support service did not confirm the request. Nothing was sent.",
        }
    return {"ok": True, "reference": reference[:40], "error": ""}
