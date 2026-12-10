"""Write local catalog evidence in a workbook without external file paths."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from openpyxl.worksheet.hyperlink import Hyperlink

from apps.engine.pack.gstr_export_evidence import source_reference
from apps.engine.pack.style import LINK_FONT, append_row, set_widths, style_header

EVIDENCE_SHEET = "Evidence Sources"
EVIDENCE_DESCRIPTION = "Local file IDs and source digests for the supported workbook rows."
HEADERS = ("Workbook row", "Evidence status", "Workspace file ID", "Source SHA-256", "Extracted row ordinal")


def write_evidence_sheet(
    workbook,
    entries: Iterable[tuple[str, int, str, Mapping | None]],
) -> None:
    sheet = workbook.create_sheet(EVIDENCE_SHEET)
    append_row(sheet, HEADERS)
    style_header(sheet, len(HEADERS))
    for sheet_name, workbook_row, status, source in entries:
        known = None
        if source is not None:
            file_id = source.get("workspace_file_id")
            ordinal = source.get("extracted_row_ordinal")
            if type(file_id) is int and file_id > 0:
                known = source_reference(
                    file_id,
                    source.get("source_content_sha256"),
                    ordinal if type(ordinal) is int and ordinal > 0 else None,
                )
        if source is not None and known is None:
            status += " — file reference unavailable"
        elif known is not None and not known["source_content_sha256"]:
            status += " — local ID only"
        row = append_row(sheet, (
            f"{sheet_name} row {workbook_row}",
            status,
            known["workspace_file_id"] if known else None,
            known["source_content_sha256"] if known else None,
            known["extracted_row_ordinal"] if known else None,
        ))
        # Only a local workbook target, never a file:// link or a path supplied
        # by the source document.
        link = sheet.cell(row, 1)
        safe_name = sheet_name.replace("'", "''")
        link.hyperlink = Hyperlink(ref=link.coordinate, location=f"'{safe_name}'!A{workbook_row}")
        link.font = LINK_FONT
    set_widths(sheet, (27, 58, 21, 68, 25))
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:E{sheet.max_row}"
