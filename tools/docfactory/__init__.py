"""Synthetic document factory for CA Unpacker.

The factory turns a planning allocation (20,000,000 documents) into an ordered
list of independent shards, generates each shard from a deterministic seed, and
writes the expected extraction result next to the documents.  Shards are the
unit of work: they can be regenerated, verified, graded and resumed on their
own, so a machine that stops halfway loses at most one shard.

Nothing here is shipped with the app.  It is test tooling that imports the
existing ``build_corpus`` generators so the corpus and the factory can never
drift apart.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    # build_corpus.py lives at the repository root; the factory imports its
    # generators so the two can never drift apart.
    sys.path.insert(0, str(REPO_ROOT))

GENERATOR_VERSION = "1.0.0"
