"""Associate newly written client-period workbooks with their published pack."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4, uuid5


@dataclass
class WorkbookExportScope:
    directory: Path
    pack_id: UUID = field(default_factory=uuid4)
    emitted: dict[str, str] = field(default_factory=dict)

    def workbook_id(self, filename: str) -> str:
        return uuid5(self.pack_id, filename).hex


_active_scope: ContextVar[WorkbookExportScope | None] = ContextVar("workbook_export_scope", default=None)


@contextmanager
def workbook_export_scope(staging_directory: Path):
    scope = WorkbookExportScope(Path(staging_directory).resolve())
    token = _active_scope.set(scope)
    try:
        yield scope
    finally:
        _active_scope.reset(token)


def active_workbook_export(destination: Path) -> WorkbookExportScope | None:
    scope = _active_scope.get()
    path = Path(destination)
    if scope and path.suffix.lower() == ".xlsx" and path.parent.resolve() == scope.directory:
        return scope
    return None
