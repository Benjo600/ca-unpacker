"""Bound data read into the current process from imported text documents."""
from __future__ import annotations

import json
from pathlib import Path

MAX_GSTR_JSON_BYTES = 32 * 1024 * 1024


class ImportTooLarge(ValueError):
    """A document exceeded an explicit import budget."""


def load_gstr_json(path: Path):
    with path.open("rb") as stream:
        data = stream.read(MAX_GSTR_JSON_BYTES + 1)
    if len(data) > MAX_GSTR_JSON_BYTES:
        raise ImportTooLarge("JSON exceeds the import size limit. Split the export and try again.")
    return json.loads(data.decode("utf-8-sig"))
