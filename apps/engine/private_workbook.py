"""Write Excel exports without leaving worksheet XML in the system temp."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import __version__
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.writer.excel import ExcelWriter

from apps.engine.pack.export_identity import active_workbook_export
from apps.engine.private_staging import TemporaryDirectory

# WorksheetWriter.out and ExcelWriter.write_worksheet are private upstream
# hooks. Keep this in lockstep with requirements.txt and test before upgrading.
_SUPPORTED_OPENPYXL = "3.1.5"


class _PrivateExcelWriter(ExcelWriter):
    def __init__(self, workbook, archive, staging: Path):
        super().__init__(workbook, archive)
        self._staging = staging
        self._count = 0

    def write_worksheet(self, ws):
        # Follow openpyxl 3.1.5's ordinary sheet writer, supplying an explicit
        # output file instead of letting it allocate a global temp file.
        from openpyxl.drawing.spreadsheet_drawing import SpreadsheetDrawing

        self._count += 1
        ws._drawing = SpreadsheetDrawing()
        ws._drawing.charts = ws._charts
        ws._drawing.images = ws._images
        out = self._staging / f"worksheet-{self._count}.xml"
        writer = WorksheetWriter(ws, out=str(out))
        try:
            writer.write()
            ws._rels = writer._rels
            self._archive.write(out, ws.path[1:])
            self.manifest.append(ws)
        finally:
            writer.close()
            out.unlink(missing_ok=True)


def save_workbook(workbook, destination: Path) -> None:
    if __version__ != _SUPPORTED_OPENPYXL or workbook.write_only:
        raise RuntimeError("This workbook writer configuration is not supported.")
    scope = active_workbook_export(destination)
    if scope is not None:
        filename = Path(destination).name
        export_id = scope.workbook_id(filename)
        # Append rather than prepend: existing opening tabs and source
        # references must keep the same sheet names and cell positions.
        details = workbook.create_sheet("Export Details")
        details.append(["Workbook Export ID", export_id])
        details.append(["Pack Export ID", scope.pack_id.hex])
        details.column_dimensions["A"].width = 25
        details.column_dimensions["B"].width = 38
    workbook.properties.modified = datetime.now(timezone.utc).replace(tzinfo=None)
    with TemporaryDirectory("workbook") as raw:
        with ZipFile(destination, "w", ZIP_DEFLATED, allowZip64=True) as archive:
            _PrivateExcelWriter(workbook, archive, Path(raw)).write_data()
    if scope is not None:
        scope.emitted[filename] = export_id
