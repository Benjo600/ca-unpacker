"""The names a pack folder holds, in one place.

Two things need the same answer: the pipeline, which only ever opens a file it
wrote into its own folder, and the folder-naming rule in ``settings.py``, which
must not adopt a folder that belongs to someone else. Keeping the list here
means neither can drift from the writers in :mod:`apps.engine.pack`.
"""

from __future__ import annotations

from pathlib import Path

#: The summary every finished pack carries, and the marker that says which
#: period a folder belongs to.
PACK_SUMMARY = "pack_summary.json"

#: One output key from ``pack_summary.json`` -> the file it is written to.
PACK_OUTPUT_NAMES = {
    "bank": "Bank_Statement_Cleaned.xlsx",
    "purchase": "Purchase_Register_Extracted.xlsx",
    "needs_review": "Needs_Review.xlsx",
    "sales": "Sales_Register_Extracted.xlsx",
    "gstr_2b": "GSTR_2B_Formatted.xlsx",
    "gstr_2a": "GSTR_2A_Provisional.xlsx",
    "gstr_1": "GSTR_1_Formatted.xlsx",
    "gstr_3b": "GSTR_3B_Formatted.xlsx",
    "books": "Books_Register_Extracted.xlsx",
    "sap": "SAP_Reports_Extracted.xlsx",
    "master": "Master_Reconciliation_Grid.xlsx",
    "preflight": "Preflight_Report.xlsx",
    "treatment": "Treatment_Review.xlsx",
    "file_review": "File_Review.xlsx",
    "gstr_1_json": "GSTR_1_Upload.json",
    "gstr_3b_json": "GSTR_3B_Upload.json",
    #: The portal-export evidence manifest written beside the two upload files.
    "gstr_export_evidence": "GSTR_Export_Evidence.json",
    "gstr_cannot_include": "GSTR_Upload_Cannot_Include.xlsx",
}

ARTEFACT_NAMES = frozenset(PACK_OUTPUT_NAMES.values()) | {PACK_SUMMARY}


def holds_only_pack_outputs(folder: Path) -> bool:
    """True when every entry in *folder* is a file this app writes there.

    An interrupted run can leave a folder with a workbook and no summary yet;
    that folder is ours to reuse. Anything else in it - another period's pack,
    or a file the CA put there - means the folder is not ours to take over, and
    the period is given a numbered folder instead.
    """
    try:
        entries = list(folder.iterdir())
    except OSError:
        return False
    for entry in entries:
        if not entry.is_file() or entry.name not in ARTEFACT_NAMES:
            return False
    return True
