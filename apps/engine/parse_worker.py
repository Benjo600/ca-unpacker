"""Parser worker: one document, one throwaway process.

Started by :mod:`apps.engine.parse_sandbox` with a JSON request file and a
result path. The parent applies the wall-clock and memory limits; this module
only performs the parse and reports a JSON-safe result.

Test hooks exist for the sandbox's own tests and are enabled only through
``CA_UNPACKER_PARSE_WORKER_TEST``: ``crash``, ``delay:<seconds>`` and ``huge``.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

MAX_ERROR = 500


def _result(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        return 2
    request_path, result_path = Path(args[0]), Path(args[1])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 2

    hook = os.environ.get("CA_UNPACKER_PARSE_WORKER_TEST", "")
    try:
        if hook == "crash":
            raise RuntimeError("worker test crash")
        if hook == "huge":
            _result(result_path, {"ok": True, "rows": [{"x": "y" * 1_000_000}] * 40,
                                  "meta": {}})
            return 0
        if hook.startswith("delay:"):
            import time

            time.sleep(float(hook.split(":", 1)[1]))

        workdir = Path(request["workdir"])
        workdir.mkdir(parents=True, exist_ok=True)
        os.chdir(workdir)

        from apps.engine.pipeline import _dispatch
        from apps.engine.pdf_extract import using_password

        sealed = request.get("password_sealed") or ""
        if sealed:
            from apps.engine.auth import decrypt_from_storage

            opened = decrypt_from_storage(sealed)
            if not opened:
                raise ValueError("The document password could not be read securely.")
            password = opened
        else:
            password = None
        if password:
            with using_password(password):
                rows, meta = _dispatch(
                    Path(request["path"]), request["kind"],
                    request["filename"], request.get("client_id"),
                )
        else:
            rows, meta = _dispatch(
                Path(request["path"]), request["kind"],
                request["filename"], request.get("client_id"),
            )
        _result(result_path, {"ok": True, "rows": rows, "meta": meta})
        return 0
    except BaseException as exc:  # report, never leak a traceback or path
        try:
            _result(
                result_path,
                {
                    "ok": False,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:MAX_ERROR],
                },
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
