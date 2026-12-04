"""The automated customer-service assistant for CA Unpacker.

The package answers from a verified local knowledge base (``knowledge.json``),
with an optional, consented, server-side AI helper for questions the base cannot
answer. See ``docs/SUPPORT-BOT.md`` for the rules it follows and the guarantees
it does not claim.
"""

from apps.engine.support.assistant import answer, escalation_summary, help_topics, welcome
from apps.engine.support.knowledge import suggestions

__all__ = ["answer", "escalation_summary", "help_topics", "suggestions", "welcome"]
