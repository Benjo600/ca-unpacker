"""Write local catalog evidence in a workbook without external file paths."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from openpyxl.worksheet.hyperlink import Hyperlink

from apps.engine.pack.gstr_export_evidence import source_reference
from apps.engine.pack.style import LINK_FONT, append_row, set_widths, style_header

EVIDENCE_SHEET = "Evidence Sources"
EVIDENCE_DESCRIPTION = "Local IDs, intake digests and parser row positions (not spreadsheet line numbers)."
HEADERS = ("Workbook row", "Evidence status", "Workspace file ID", "Source SHA-256", "Extracted row ordinal")


MAX_EVIDENCE_DATA_ROWS = 1_048_575


def write_evidence_sheet(
    workbook,
    entries: Iterable[tuple[str, int, str, Mapping | None]],
    *,
    on_row_written: Callable[[int, str, int], None] | None = None,
) -> str:
    def new_sheet(page: int):
        title = EVIDENCE_SHEET if page == 1 else f"{EVIDENCE_SHEET} {page}"
        sheet = workbook.create_sheet(title)
        append_row(sheet, HEADERS)
        style_header(sheet, len(HEADERS))
        sheet.freeze_panes = "A2"
        set_widths(sheet, (32, 62, 21, 68, 25))
        return sheet

    page = 1
    sheet = new_sheet(page)
    first_title = sheet.title
    for sheet_name, workbook_row, status, source in entries:
        if sheet.max_row > MAX_EVIDENCE_DATA_ROWS:
            sheet.auto_filter.ref = f"A1:E{sheet.max_row}"
            page += 1
            sheet = new_sheet(page)

        known = None
        workbook_end = workbook_row
        source_ordinal = None
        if source is not None:
            file_id = source.get("workspace_file_id")
            ordinal = source.get("extracted_row_ordinal")
            if type(file_id) is int and file_id > 0:
                known = source_reference(
                    file_id,
                    source.get("source_content_sha256"),
                    ordinal if type(ordinal) is int and ordinal > 0 else None,
                )
                source_ordinal = known["extracted_row_ordinal"]
                end = source.get("workbook_row_end")
                ordinal_end = source.get("extracted_row_ordinal_end")
                # The compact range is valid only when it has a one-to-one
                # offset for every workbook row and source parser ordinal.
                if (type(end) is int and end > workbook_row and type(ordinal_end) is int
                        and source_ordinal is not None and end - workbook_row == ordinal_end - source_ordinal):
                    workbook_end = end
                    source_ordinal = f"{source_ordinal}–{ordinal_end}"
                elif (source.get("comparison_range") is True and type(ordinal_end) is int
                      and type(source_ordinal) is int and ordinal_end > source_ordinal):
                    # Several source rows can support one aggregate finding.
                    source_ordinal = f"{source_ordinal}–{ordinal_end}"
        if source is not None and known is None:
            status += " — file reference unavailable"
        elif known is not None and not known["source_content_sha256"]:
            status += " — local ID only"
        address = (
            f"{sheet_name} rows {workbook_row}–{workbook_end}"
            if workbook_end > workbook_row else f"{sheet_name} row {workbook_row}"
        )
        row = append_row(sheet, (
            address,
            status,
            known["workspace_file_id"] if known else None,
            known["source_content_sha256"] if known else None,
            source_ordinal,
        ))
        # Only a local workbook target, never a file:// link or a path supplied
        # by the source document.
        link = sheet.cell(row, 1)
        safe_name = sheet_name.replace("'", "''")
        link.hyperlink = Hyperlink(ref=link.coordinate, location=f"'{safe_name}'!A{workbook_row}")
        link.font = LINK_FONT
        if on_row_written is not None:
            on_row_written(workbook_row, sheet.title, row)
    sheet.auto_filter.ref = f"A1:E{sheet.max_row}"
    return first_title


def register_evidence_entries(
    sheet_name: str,
    row_count: int,
    row_sources: Iterable[Mapping | None],
    *,
    role: str = "Parser row",
):
    """Map data-sheet rows to exact parser rows, compacting contiguous one-to-one ranges."""
    references = iter(row_sources)
    run = None
    for workbook_row in range(2, row_count + 2):
        ref = next(references, None)
        file_id = ref.get("workspace_file_id") if ref else None
        ordinal = ref.get("extracted_row_ordinal") if ref else None
        if type(file_id) is not int or file_id <= 0 or type(ordinal) is not int or ordinal <= 0:
            if run:
                yield run
                run = None
            yield sheet_name, workbook_row, "Unresolved — exact parser row not recorded", None
            continue

        digest = ref.get("source_content_sha256")
        if (run and run[3]["workspace_file_id"] == file_id and run[3]["source_content_sha256"] == digest
                and ordinal == run[3]["extracted_row_ordinal_end"] + 1):
            run[3]["workbook_row_end"] = workbook_row
            run[3]["extracted_row_ordinal_end"] = ordinal
            continue
        if run:
            yield run
        source = source_reference(file_id, digest, ordinal)
        source.update(workbook_row_end=workbook_row, extracted_row_ordinal_end=ordinal)
        run = (sheet_name, workbook_row, role, source)
    if run:
        yield run
