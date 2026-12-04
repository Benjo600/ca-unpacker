from openpyxl import Workbook, load_workbook

from apps.engine.recon_report import _write_header, _write_kv


def test_user_text_in_reconciliation_report_is_not_an_excel_formula(tmp_path):
    book = Workbook()
    literal = "=1+2"
    _write_header(book.active, 1, [literal])
    _write_kv(book.active, 2, "Source", literal)
    output = tmp_path / "review.xlsx"
    book.save(output)
    sheet = load_workbook(output).active
    for coordinate in ("A1", "B2"):
        assert sheet[coordinate].value == literal
        assert sheet[coordinate].data_type == "s"
