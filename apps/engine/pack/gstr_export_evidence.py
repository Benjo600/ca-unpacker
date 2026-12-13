"""Local provenance for GSTR upload JSON. Never add these fields to the upload."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

EVIDENCE_NAME = "GSTR_Export_Evidence.json"
_SHA256 = re.compile(r"[a-fA-F0-9]{64}")


def source_reference(file_id: int, fingerprint: str | None, parsed_row: int | None) -> dict:
    """Use a workspace file ID and, where available, its portable intake digest."""
    digest = (
        fingerprint.lower()
        if isinstance(fingerprint, str) and _SHA256.fullmatch(fingerprint)
        else None
    )
    return {
        "workspace_file_id": file_id,
        "source_content_sha256": digest,
        "extracted_row_ordinal": parsed_row,
    }


def write_evidence(
    destination: Path,
    prepared: list[tuple[str, Path, dict[str, list[int]]]],
    source_refs: list[dict],
) -> tuple[str, dict[str, str]]:
    """Write to pack staging and return the persisted evidence and per-form IDs."""
    exports = []
    for key, payload, trace in prepared:
        indices = sorted({index for contributors in trace.values() for index in contributors})
        records = {}
        for index in indices:
            # Include only allowlisted reference fields and only for rows used
            # by this payload. Do not serialize parser metadata or source paths.
            ref = source_refs[index] if 0 <= index < len(source_refs) else None
            file_id = ref.get("workspace_file_id") if isinstance(ref, dict) else None
            ordinal = ref.get("extracted_row_ordinal") if isinstance(ref, dict) else None
            records[str(index + 1)] = (
                source_reference(file_id, ref.get("source_content_sha256"), ordinal)
                if type(file_id) is int and file_id > 0 and type(ordinal) is int and ordinal > 0
                else None
            )

        with payload.open("rb") as stream:
            payload_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        exports.append({
            "format": key,
            "upload_file": payload.name,
            "export_id": str(uuid4()),
            "payload_sha256": payload_digest,
            "source_records": records,
            "payload_pointers": {
                pointer: [index + 1 for index in contributors]
                for pointer, contributors in trace.items()
            },
        })

    result = {
        "schema": "ca-unpacker.gstr-export-evidence.v1",
        "evidence_id": str(uuid4()),
        "do_not_upload": True,
        "notes": [
            "This evidence is for local review. Submit only a separate upload file to the portal.",
            "Payload pointers are JSON Pointers. IDs in each list refer to source_records.",
            "Mappings identify contributing rows, not lineage for root metadata or constants.",
            "An extracted row ordinal is 1-based output from that file's parser for this run, not a physical spreadsheet row.",
            "A null digest indicates a local-only file reference; a null source record means its source is unavailable.",
        ],
        "exports": exports,
    }
    destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result["evidence_id"], {entry["format"]: entry["export_id"] for entry in exports}
