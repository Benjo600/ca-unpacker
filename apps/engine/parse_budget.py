"""Cooperative per-document parsing bounds. This is not process isolation."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic
from typing import Callable

MAX_PDF_PAGES = 500
DEFAULT_SECONDS = 180.0


class BudgetExceeded(BaseException):
    pass


class ParseCancelled(BaseException):
    pass


@dataclass
class Budget:
    end: float
    cancelled: Callable[[], bool] | None
    last_check: float = float("-inf")


_current: ContextVar[Budget | None] = ContextVar("parse_budget", default=None)


@contextmanager
def parsing_budget(cancelled=None, *, seconds=DEFAULT_SECONDS):
    token = _current.set(Budget(monotonic() + seconds, cancelled))
    try:
        checkpoint()
        yield
        checkpoint()
    finally:
        _current.reset(token)


def checkpoint(page_count: int | None = None):
    budget = _current.get()
    if budget is None:
        return
    now = monotonic()
    if now >= budget.end or (page_count is not None and page_count > MAX_PDF_PAGES):
        raise BudgetExceeded()
    if budget.cancelled and now - budget.last_check >= 0.25:
        budget.last_check = now
        if budget.cancelled():
            raise ParseCancelled()
