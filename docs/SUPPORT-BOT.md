# Support chat — the automated customer-service assistant

**Written:** 4 Dec 2026. **Status:** shipped on `darshan-branch`, behind two
deploy steps that need Ben (listed at the end).

A floating "Help & answers" button on the practice desk opens a chat window
that answers questions about CA Unpacker. It is designed around one promise:
**it never says something the app does not do, and it never claims a human
handled a request that no human has seen.**

## What the customer gets

- Floating launcher, expandable panel, welcome message, suggested questions.
- Answers with numbered steps where the real workflow has steps.
- Follow-up handling: "what about scans?" continues the topic already open.
- Conversation history kept locally between restarts; "New" starts fresh;
  Escape or Close dismisses the panel; full-screen sheet on small windows.
- A visible "Contact support" route whenever the answer is not certain.
- An honest error path: if a support request cannot be sent, the panel says
  "Not sent", offers a copy-to-clipboard alternative, and never shows a fake
  reference number.

## Architecture

```
apps/ui/support-bot.js/.css      widget: launcher, panel, escalation card
apps/desktop/app.py              DesktopApi.support_bot_* bridge methods
apps/engine/support/
  knowledge.json                 verified answer base (see rules below)
  knowledge.py                   deterministic offline search
  guard.py                       input cleaning, injection/secret refusal,
                                 personal-data notice, redaction
  assistant.py                   intents, ranking, escalation summary
  store.py                       chat history in the local library (SQLite)
  remote.py                      optional online helper + support requests
supabase/functions/
  support-bot/index.ts           AI answer; key stays server-side
  support-request/index.ts       real support ticket with a reference
  _shared/support_facts.ts       server-side product facts for the model
supabase/migrations/
  20261204120000_support_requests.sql   support_requests + support_bot_log
```

## The knowledge base rules

`knowledge.json` is the source of truth. Every entry:

- was checked against this repository, and names the file that proves it in
  `source` (for example `docs/COVERAGE-MATRIX.md`, `apps/engine/dump.py`);
- states limits honestly: Tally/SAP/Zoho are read but not written to, credit
  card and FD statements are not read, GSTR-9/9C are not read, HEIC is not
  supported, there is no CSV export;
- never promises a future feature.

`test_support_bot.py` pins the honesty cases so a future edit cannot quietly
make the bot claim something the app does not do. Search is deterministic
token ranking with a phrase bonus and a context boost — no model, no network,
no cost, and the same question always gets the same answer. When nothing
matches well, the assistant says "I don't know that one well enough to answer
safely" and offers a human. That is a feature, not a failure state.

## Privacy and security model

- **No file access.** The assistant has no tools, no paths and no SQL. The
  bridge validates payloads (`_support_payload`) and rejects unexpected keys,
  so nothing can smuggle a file path or a query into it.
- **Local by default.** Every question is answered on the PC. Chat history
  lives in the customer's own library (`support_messages` table) and is deleted
  with the library. The chat UI tells customers not to paste client details,
  and the engine adds a visible warning when it detects PAN, GSTIN, Aadhaar-like,
  card-like, phone, email or long-number shapes, saying that personal details
  are masked before anything goes to the online helper and stay on the PC
  unless the customer chooses to contact support.
- **The online helper is opt-in.** A checkbox in the panel
  (`support_ai_consent` in settings) must be on before anything is sent. Only
  then, and only when the local base is not confident, one redacted question
  plus the last six turns go to the `support-bot` Edge Function. Redaction
  (`guard.redact`) masks emails, provider keys (`sk-`, case-insensitive), JWTs
  (including short and padded forms), base64 secret blobs (long blobs and short
  tokens that decode to readable text), GSTIN, PAN, card-like numbers,
  Aadhaar-like numbers, phone numbers and 9-18 digit numbers. PAN, GSTIN and
  Aadhaar are also matched with spaces, hyphens or underscores between groups
  and next to underscores/alphanumeric codes, and the replacement covers the
  whole original span so no raw identifier is left. `remote.ask` applies the
  same redaction again as defence in depth, refuses an injected question
  outright and replaces injected earlier turns with
  `[removed: blocked content]`; secrets in earlier turns are masked in place.
  Consent is enforced client- and test-side, and the helper itself is useless
  without a signed-in session.
- **Prompt injection is refused.** `guard.injection_category` catches
  "ignore previous instructions", roleplay, system-prompt fishing, secret
  requests and SQL/command requests and answers with a fixed refusal. The
  server-side system prompt repeats the same rules and restricts the model to
  `support_facts.ts`, so a poisoned customer message cannot manufacture a
  feature claim.
- **No keys in the app.** The provider key is only ever an Edge Function
  environment secret (`OPENAI_API_KEY`), read by `support-bot`. The desktop
  app holds no key and never talks to the provider directly.
- **Server-side authorisation.** Both Edge Functions use `requireUser`;
  support requests are written with the service role into RLS-protected
  tables where a customer can read back only their own rows.

## Cost controls (online helper)

- Local answers are free and unlimited; the helper is only asked when the
  local base scores low.
- Client-side: 24 calls per rolling hour, circuit breaker after 3 consecutive
  failures for an hour.
- Server-side: 15/day and 120/month per user, 60/day per organisation, counted
  in `support_bot_log`; 450 completion tokens; a 15 s timeout; one attempt; no
  streaming.
- If the provider key is absent the function answers `503 ai_unavailable` and
  the desktop falls back to the knowledge base without telling the customer
  that a provider exists.

## Support requests

`support-request` records a real row in `support_requests` and returns
`SR-xxxxxxxx`. The bridge returns `ok` only when a reference comes back, the
UI shows the reference only then, and otherwise says "Not sent" with a copy
option. Rate limit: 5 requests per user per **Indian calendar day (IST)** — not
UTC, which used to reset at 05:30 IST and so handed out ten requests in one
Indian day or took the day's quota away at 00:30.

- **Consent is checked three times**: the panel's tick, the bridge
  (`consent` must be true) and the function (`body.consent !== true` → 400).
  With the box clear nothing is sent and the panel says so.
- **A failure says why.** A refused request (daily limit, message too short)
  shows the service's own sentence; a signed-out customer is told to sign in
  rather than to check their internet; only a real transport failure mentions
  the connection. Every one of them says nothing was sent.
- **No local outbox.** Nothing is queued on disk while offline: the text stays
  in the panel, the send button comes back, and the customer can retry or use
  "Copy instead". Queueing would mean claiming a request was saved before a
  person had it.
- **A resend is safe.** The same summary and conversation sent again within ten
  minutes returns the request already filed (same reference, no second ticket and
  no second count against the limit), so a lost response followed by a retry does
  not file the request twice. The panel also times the send out and says it could
  not confirm rather than leaving "Send" disabled.

It also opens a ticket in the web support desk with the same reference, so the
team answers it in one queue (`docs/SUPPORT-TICKETS.md`). The assistant
transcript from that conversation is kept as an internal note on the ticket,
clipped to the queue's message limit. If the ticket cannot be opened the customer
still has a saved request and its reference; the request row is marked
`ticket_missing` and the next send of the same request opens the ticket.

## Bridge contract (DesktopApi)

| Method | Purpose |
|---|---|
| `support_bot_open(conversation_id)` | state, welcome, suggestions, history |
| `support_bot_ask({conversation_id, text})` | one answer, saved locally |
| `support_bot_history(conversation_id)` | stored messages, oldest first |
| `support_bot_new_conversation()` | fresh id + welcome |
| `support_bot_clear(conversation_id)` | delete one conversation's rows |
| `support_bot_set_consent(bool)` | store the online-helper opt-in |
| `support_bot_escalate({conversation_id, summary, email, consent})` | send a ticket |

All return `{"ok": False, "error": ...}` instead of raising, so a failure is
one clean message in the panel.

## Tests

- `apps/engine/tests/test_support_bot.py` — 37 tests: knowledge-base
  integrity, 23 pinned customer questions, honesty (no invented Tally export,
  no credit-card support, no CSV export), follow-ups, repetition handling,
  injection/secrets/personal-data, troubleshooting, remote policy, escalation
  summary.
- `apps/engine/tests/test_support_store.py` — conversation isolation, id
  validation, truncation, wipe behaviour.
- `apps/engine/tests/test_support_remote.py` — 14 tests: consent gating, honest
  failure reporting, reference-only-on-save, and each refusal reason (daily
  limit, server error, signed out) reaching the customer as itself.
- `apps/desktop/tests/test_support_api.py` — bridge contract: payload key
  rejection, refusal paths, no-file-access, escalation honesty.
- `apps/ui/tests/support-bot.test.js` — pure helpers, index.html wiring, and the
  escalation card: an unticked box sends nothing, a refusal re-enables Send, a
  hung send times out instead of disabling the card, and a reference is shown
  only when the server gave one.

## 11 December 2026 — sources and history defence

- **Answers cite their source.** A knowledge answer now carries `sources` (the
  file that proves it, e.g. `docs/COVERAGE-MATRIX.md`) and the panel shows it
  under the answer. Refusals, fallbacks and online-helper answers carry none,
  because inventing a citation would be worse than having none.
- **An earlier turn is treated as customer text.** Before any history goes to
  the optional online helper, each previous message is redacted and checked; a
  turn that asks the model to change its rules, or that looks like a key, is
  replaced with `[removed: blocked content]`. Previously a poisoned message
  could be refused as the current question yet still travel inside the history.
- Tests: `test_support_bot.py` gained `SourceCitationTests` (4) and
  `HistoryPoisoningTests` (3). The support suites and the UI behaviour test
  remain green (75 Python tests, 1 skip).

## What still needs a human

1. **Deploy the migration** (`support_requests`, `support_bot_log`) and the
   two new Edge Functions; set `OPENAI_API_KEY` and optionally
   `SUPPORT_BOT_MODEL` as function secrets.
2. **Deploy the support desk** - the queue, thread and email path are built and
   tested on branch `feat/support-tickets`; see `docs/SUPPORT-TICKETS.md` for
   the migration, functions and Resend secrets it needs. Until then the desk is
   not live and no email exists.
3. **Ben's visual sign-off** - per the standing rule, the panel was not seen
   on a real desktop; the wording and layout need his click-through.
