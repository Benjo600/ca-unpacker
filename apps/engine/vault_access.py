"""Read access to an encrypted library file.

A document is decrypted only into app-private staging for the duration of the
operation, never to system temp, and the staging folder is removed afterwards.
A plaintext file is passed through unchanged, so a half-migrated or legacy
library keeps working.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from apps.engine import private_staging, vault


@contextmanager
def readable(path: Path) -> Iterator[Path]:
    source = Path(path)
    if not vault.is_encrypted(source):
        yield source
        return
    with private_staging.TemporaryDirectory("parse") as folder:
        # Keep the original suffix: renderers and sniffers use it, and the name
        # must not reveal the customer's file name.
        plain = Path(folder) / ("decrypted" + source.suffix)
        vault.decrypt_file(source, plain)
        try:
            yield plain
        finally:
            try:
                plain.unlink(missing_ok=True)
            except OSError:
                pass


__all__ = ["readable"]
