KINDS = (
    "bank",
    "invoice",
    "gstr_1",
    "gstr_2a",
    "gstr_2b",
    "gstr_3b",
    "tally",
    "zoho",
    "sap",
    "vendor_statement",
    "unknown",
)

KIND_LABELS = {
    "bank": "Bank statement",
    "invoice": "Invoice",
    "gstr_1": "GSTR-1",
    "gstr_2a": "GSTR-2A",
    "gstr_2b": "GSTR-2B",
    "gstr_3b": "GSTR-3B",
    "tally": "Tally",
    "zoho": "Zoho",
    "sap": "SAP report",
    "vendor_statement": "Vendor statement",
    "unknown": "Unknown",
}

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
SPREADSHEET_SUFFIXES = {".csv", ".xlsx"}
TALLY_SUFFIXES = {".xml", ".txt"}
