"""Create bounded diagnostic text without exception arguments or file paths."""
from __future__ import annotations

import re
from types import TracebackType

_EVENTS = frozenset({"main", "worker", "job", "startup"})
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,63}")
_SAFE_MODULE = re.compile(r"apps\.(?:desktop|engine)(?:\.[A-Za-z_][A-Za-z_0-9]{0,63}){0,6}")
_MAX_FRAMES = 40
_MAX_CHAIN = 4


def _exception_type(error: BaseException) -> str:
    name = type(error).__name__
    return name if _IDENTIFIER.fullmatch(name) else "Exception"


def diagnostic(
    event: str, error: BaseException, trace: TracebackType | None = None,
) -> str:
    """Describe where a failure occurred, without rendering its contents."""
    lines = [f"event={event if event in _EVENTS else 'unknown'}"]
    seen: set[int] = set()
    for _ in range(_MAX_CHAIN):
        if id(error) in seen:
            break
        seen.add(id(error))
        lines.append(f"exception={_exception_type(error)}")
        tb = trace if trace is not None else error.__traceback__
        for _ in range(_MAX_FRAMES):
            if tb is None:
                break
            module = tb.tb_frame.f_globals.get("__name__")
            if isinstance(module, str) and _SAFE_MODULE.fullmatch(module):
                fn = tb.tb_frame.f_code.co_name
                function = fn if _IDENTIFIER.fullmatch(fn) else "frame"
                lines.append(f"  {module}:{tb.tb_lineno} in {function}")
            tb = tb.tb_next
        cause = error.__cause__
        if cause is None and not error.__suppress_context__:
            cause = error.__context__
        if cause is None:
            break
        error = cause
        trace = None
    return "\n".join(lines)
