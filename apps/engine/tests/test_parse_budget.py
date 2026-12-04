import pytest
from apps.engine import parse_budget as budget


def test_page_budget_is_excluded_and_reset():
    with pytest.raises(budget.BudgetExceeded):
        with budget.parsing_budget():
            budget.checkpoint(budget.MAX_PDF_PAGES + 1)
    budget.checkpoint(budget.MAX_PDF_PAGES + 1)


def test_cancel_between_pages(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(budget, "monotonic", lambda: now[0])
    cancelled = [False]
    with pytest.raises(budget.ParseCancelled):
        with budget.parsing_budget(lambda: cancelled[0]):
            budget.checkpoint(1)
            now[0] = 0.5
            cancelled[0] = True
            budget.checkpoint(2)


def test_inaccessible_child_does_not_hide_other_files(monkeypatch, tmp_path):
    import os
    from apps.engine.dump import _intake_candidates

    locked = tmp_path / "locked"
    locked.mkdir()
    good = tmp_path / "GST.json"
    good.write_text("{}")
    original = os.scandir

    def scandir(path):
        if path == locked:
            raise PermissionError("fixture")
        return original(path)

    monkeypatch.setattr(os, "scandir", scandir)
    assert set(_intake_candidates([str(tmp_path)], allow_missing=True)) == {good, locked}
