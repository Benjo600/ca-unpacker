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
account token. Failures are silent to the chat and visible to the customer as
"the online helper is unavailable", never as a fake answer.
"""

from __future__ import annotations

import time

from apps.engine import auth
from apps.engine.settings import load_settings, save_settings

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


def consent_enabled() -> bool:
    return bool(load_settings().get(CONSENT_KEY))


def set_consent(enabled: bool) -> bool:
    save_settings({CONSENT_KEY: bool(enabled)})
    if not enabled:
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
    body = {
        "question": str(question or "")[:1200],
        "history": [
            {
                "role": "assistant" if item.get("role") == "assistant" else "user",
                "text": str(item.get("text") or "")[:600],
            }
            for item in list(history or [])[-6:]
            if str(item.get("text") or "").strip()
        ],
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
    signed out, offline, server error — is reported honestly so the UI can say
    the request was not sent.
    """
    if not consent:
        return {"ok": False, "reference": "", "error": "Consent is required to send this request."}
    text = " ".join(str(summary or "").split())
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
        body = " ".join(str(item.get("text") or "").split())[:500]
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
        "email": str(email or "").strip()[:200],
        "topic": str(topic or "")[:80],
        "consent": True,
    }
    try:
        result = auth.call_authenticated_function(REQUEST_FUNCTION, body)
    except Exception:
        return {
            "ok": False,
            "reference": "",
            "error": "Could not reach the support service. Check your internet connection and try again.",
        }
    reference = str((result or {}).get("reference") or "").strip()
    if not reference:
        return {
            "ok": False,
            "reference": "",
            "error": "The support service did not confirm the request. Nothing was sent.",
        }
    return {"ok": True, "reference": reference[:40], "error": ""}
