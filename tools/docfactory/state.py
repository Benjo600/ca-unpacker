"""Checkpoints, the single-writer lock and the master shard index.

Everything a resumed run needs lives on disk, never in memory: a completed
shard leaves a ``_factory.json`` marker, the master index gains one line, and
``state.json`` keeps the counters.  A crash therefore costs one shard, not the
run, and a second process cannot corrupt the tree while the first is writing.
"""

from __future__ import annotations

import json
import os
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MARKER_NAME = "_factory.json"
INDEX_PATH = "04_MASTER_MANIFEST/shards.jsonl"
STATE_PATH = "12_CHECKPOINTS/state.json"
LOCK_PATH = "12_CHECKPOINTS/factory.lock"
DOCUMENTS_INDEX = "04_MASTER_MANIFEST/documents.jsonl"


class FactoryBusy(RuntimeError):
    """Another factory process owns this root."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class FactoryLock:
    root: Path
    stale_after: float = 6 * 3600
    path: Path | None = None

    def acquire(self) -> "FactoryLock":
        target = Path(self.root) / LOCK_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "created": utc_now(),
                "created_epoch": time.time(),
            }
        )
        for _attempt in range(2):
            try:
                handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._stale(target):
                    target.unlink(missing_ok=True)
                    continue
                holder = self._holder(target)
                raise FactoryBusy(
                    f"{target} is held by another factory process ({holder}). "
                    "Wait for it to finish or remove the lock if it is dead."
                )
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
            self.path = target
            return self
        raise FactoryBusy(f"could not acquire {target}")

    def _holder(self, target: Path) -> str:
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "unreadable lock file"
        return f"pid {data.get('pid')} on {data.get('host')} since {data.get('created')}"

    def _stale(self, target: Path) -> bool:
        try:
            age = time.time() - target.stat().st_mtime
        except OSError:
            return False
        return age > self.stale_after

    def release(self) -> None:
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            self.path = None

    def __enter__(self) -> "FactoryLock":
        return self.acquire()

    def __exit__(self, *exc_info: object) -> None:
        self.release()


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def marker_path(shard_dir: Path) -> Path:
    return Path(shard_dir) / MARKER_NAME


def shard_marker(shard_dir: Path) -> dict | None:
    path = marker_path(shard_dir)
    if not path.exists():
        return None
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def append_index(root: Path, record: dict) -> None:
    path = Path(root) / INDEX_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def read_index(root: Path) -> list[dict]:
    path = Path(root) / INDEX_PATH
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def initial_state(*, seed: int, shard_size: int, target: int, root: Path) -> dict:
    return {
        "factory": "ca-unpacker-synthetic-documents",
        "generator_version": _version(),
        "root": str(root),
        "seed": seed,
        "shard_size": shard_size,
        "target": target,
        "created": utc_now(),
        "updated": utc_now(),
        "documents": 0,
        "bytes": 0,
        "shards_done": 0,
        "shards_failed": 0,
        "last_shard": None,
        "failures": [],
        "history": [],
    }


def _version() -> str:
    from . import GENERATOR_VERSION

    return GENERATOR_VERSION


def load_state(root: Path) -> dict | None:
    path = Path(root) / STATE_PATH
    if not path.exists():
        return None
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def save_state(root: Path, state: dict, *, history_limit: int = 50) -> None:
    state["updated"] = utc_now()
    history = state.get("history") or []
    if len(history) > history_limit:
        state["history"] = history[-history_limit:]
    write_json(Path(root) / STATE_PATH, state)


def record_shard(root: Path, state: dict, marker: dict, *, history: dict | None = None) -> None:
    state["documents"] = int(state.get("documents") or 0) + int(marker.get("count") or 0)
    state["bytes"] = int(state.get("bytes") or 0) + int(marker.get("bytes") or 0)
    state["shards_done"] = int(state.get("shards_done") or 0) + 1
    state["last_shard"] = marker.get("shard")
    if history:
        state.setdefault("history", []).append(history)
    save_state(root, state)
    append_index(root, marker)


def record_failure(root: Path, state: dict, *, shard: str, error: str) -> None:
    state["shards_failed"] = int(state.get("shards_failed") or 0) + 1
    failures = state.setdefault("failures", [])
    failures.append({"shard": shard, "error": error, "at": utc_now()})
    state["failures"] = failures[-100:]
    save_state(root, state)
