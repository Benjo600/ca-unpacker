"""Durable continuous grading queue for the ANTARDOC document factory.

    python grade_queue.py --ensure    # start the queue runner if it is not alive
    python grade_queue.py --run       # grade batches until the backlog is empty
    python grade_queue.py --status    # print the recorded runner state

One runner at a time owns a lock file in the factory root.  Each round grades
the next ungraded shards in batches of 12 with two workers, validates every
result file, folds the batch into the baseline and publishes the checkpoint,
then immediately starts the next batch.  Progress, heartbeats and per-batch
records are written durably after every batch.  A dead runner is replaced by
the next ``--ensure``; a fresh result CSV is never graded again because the
pending list excludes every shard already present in 07_RESULTS or
08_REGRESSION.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import grade_parallel  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
CHECKPOINTS = "12_CHECKPOINTS"
REPORTS = "11_REPORTS"
STATE_NAME = "GRADING-RUNNER.json"
LOCK_NAME = "GRADING-QUEUE.lock"
BATCH_LOG = "GRADING-BATCHES.jsonl"
RUNNER_LOG = "grading-runner.log"
HEARTBEAT_SECONDS = 15
BATCH_SHARDS = 12
WORKERS = 2
SHARD_TIMEOUT = 900.0
MAX_SHARD_ATTEMPTS = 2
# The main grading machine ran with about 1 GB free before; when other apps
# hold more, the queue still proceeds down to this floor and pauses below it.
MIN_FREE_RAM_MB = 50
MIN_FREE_DISK_GB = 5.0


def default_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "CAUnpackerTestFactory"


def _now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return code.value == 259  # STILL_ACTIVE
        return False
    finally:
        kernel32.CloseHandle(handle)


def memory_stats() -> dict:
    if os.name != "nt":
        return {"total_mb": None, "available_mb": None, "used_percent": None}
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    except Exception:
        return {"total_mb": None, "available_mb": None, "used_percent": None}
    mb = 1024 * 1024
    return {
        "total_mb": round(status.ullTotalPhys / mb, 1),
        "available_mb": round(status.ullAvailPhys / mb, 1),
        "used_percent": round(status.dwMemoryLoad, 1),
    }


def disk_stats(path: Path | None = None) -> dict:
    target = path or Path(os.environ.get("SystemDrive", "C:") + os.sep)
    try:
        usage = shutil.disk_usage(str(target))
    except OSError:
        return {"free_gb": None, "total_gb": None, "used_percent": None}
    gb = 1024 ** 3
    return {
        "free_gb": round(usage.free / gb, 1),
        "total_gb": round(usage.total / gb, 1),
        "used_percent": round(usage.used / usage.total * 100, 1) if usage.total else None,
    }


def _lock_path(root: Path) -> Path:
    return root / CHECKPOINTS / LOCK_NAME


def _state_path(root: Path) -> Path:
    return root / CHECKPOINTS / STATE_NAME


def read_state(root: Path) -> dict:
    try:
        return json.loads(_state_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def read_lock(root: Path) -> dict:
    try:
        return json.loads(_lock_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _log(root: Path, message: str) -> None:
    line = f"{_now()} {message}"
    try:
        path = root / CHECKPOINTS / RUNNER_LOG
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
    print(line, flush=True)


class Runner:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock_handle = None
        self.stop = threading.Event()
        self.state: dict = {
            "pid": os.getpid(),
            "started_at": _now(),
            "heartbeat_at": _now(),
            "stage": "starting",
            "workers": WORKERS,
            "batch_size": BATCH_SHARDS,
        }
        self._state_lock = threading.Lock()

    # -- state / heartbeat -------------------------------------------------
    def update(self, **fields) -> None:
        with self._state_lock:
            self.state.update(fields)
            self.state["heartbeat_at"] = _now()
            _atomic_write(_state_path(self.root), json.dumps(self.state, indent=2) + "\n")

    def _heartbeat(self) -> None:
        while not self.stop.wait(HEARTBEAT_SECONDS):
            with self._state_lock:
                self.state["heartbeat_at"] = _now()
                try:
                    _atomic_write(_state_path(self.root), json.dumps(self.state, indent=2) + "\n")
                except OSError:
                    pass

    # -- lock --------------------------------------------------------------
    def acquire(self) -> bool:
        path = _lock_path(self.root)
        path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                handle = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    json.dump({"pid": os.getpid(), "started_at": _now()}, stream)
                self.lock_handle = path
                return True
            except FileExistsError:
                info = read_lock(self.root)
                pid = int(info.get("pid") or 0)
                if pid and _pid_alive(pid):
                    return False
                # dead pid or unreadable lock: move it aside, never delete evidence
                stale = path.with_name(path.name + f".stale-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
                try:
                    os.replace(path, stale)
                except OSError:
                    return False
        return False

    def release(self) -> None:
        try:
            if self.lock_handle and self.lock_handle.exists():
                info = read_lock(self.root)
                if int(info.get("pid") or 0) == os.getpid():
                    self.lock_handle.unlink()
        except OSError:
            pass

    # -- resources ---------------------------------------------------------
    def resources_ok(self) -> tuple[bool, dict]:
        memory = memory_stats()
        disk = disk_stats(self.root)
        ok = True
        if memory.get("available_mb") is not None and memory["available_mb"] < MIN_FREE_RAM_MB:
            ok = False
        if disk.get("free_gb") is not None and disk["free_gb"] < MIN_FREE_DISK_GB:
            ok = False
        return ok, {"memory": memory, "disk": disk}

    # -- one batch ---------------------------------------------------------
    def _existing_shards(self) -> set[str]:
        names: set[str] = set()
        for folder in ("07_RESULTS", "08_REGRESSION"):
            directory = self.root / folder
            if directory.exists():
                names.update(p.stem for p in directory.glob("shard-*.csv"))
        return names

    def pending(self) -> list[Path]:
        # Read the completed shard folders directly instead of asking the
        # 200,000-shard plan: on this disk planning cost minutes per batch.
        quarantine = set((self.state.get("quarantined") or {}).keys())
        generated = self.root / "02_GENERATED_DOCUMENTS"
        graded = self._existing_shards()
        chosen: list[Path] = []
        if generated.exists():
            for entry in sorted(generated.iterdir()):
                if (
                    entry.is_dir()
                    and entry.name.startswith("shard-")
                    and entry.name not in graded
                    and entry.name not in quarantine
                    and (entry / "_factory.json").is_file()
                ):
                    chosen.append(entry)
        return chosen

    def _validate_csv(self, name: str) -> tuple[bool, int, int, int]:
        path = self.root / "07_RESULTS" / f"{name}.csv"
        if not path.exists():
            return False, 0, 0, 0
        try:
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
        except (OSError, csv.Error):
            return False, 0, 0, 0
        if not rows or "result" not in rows[0] or len(rows) != 100:
            quarantine = self.root / CHECKPOINTS / "quarantine"
            quarantine.mkdir(parents=True, exist_ok=True)
            os.replace(path, quarantine / f"{name}-invalid-{datetime.now():%Y%m%d-%H%M%S}.csv")
            return False, 0, 0, 0
        passed = sum(1 for row in rows if row.get("result") == "pass")
        failed = sum(1 for row in rows if row.get("result") == "fail")
        return True, len(rows), passed, failed

    def run_batch(self, batch_number: int, batch: list[Path]) -> dict:
        started = time.perf_counter()
        started_at = _now()
        names = [d.name for d in batch]
        self.update(stage="grading", batch=batch_number, current_shards=names,
                    batch_started_at=started_at)
        _log(self.root, f"batch {batch_number}: grading {len(batch)} shards with {WORKERS} workers: {names[0]}..{names[-1]}")
        results: dict[str, tuple[int, str]] = {}
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {pool.submit(grade_parallel._grade_one, d, SHARD_TIMEOUT): d for d in batch}
            for future in as_completed(futures):
                directory = futures[future]
                try:
                    name, code, tail = future.result()
                except Exception as exc:  # noqa: BLE001
                    name, code, tail = directory.name, -1, f"{type(exc).__name__}: {exc}"
                results[name] = (code, tail)
                _log(self.root, f"  {name}: exit {code} {tail}".rstrip())

        accepted: list[str] = []
        docs = passed = failed = 0
        attempts: dict = dict(self.state.get("attempts") or {})
        quarantined: dict = dict(self.state.get("quarantined") or {})
        failed_shards: list[str] = []
        for name in names:
            ok, rows, p, f = self._validate_csv(name)
            if ok:
                accepted.append(name)
                docs += rows
                passed += p
                failed += f
                attempts.pop(name, None)
            else:
                failed_shards.append(name)
                attempts[name] = int(attempts.get(name) or 0) + 1
                if attempts[name] >= MAX_SHARD_ATTEMPTS:
                    quarantined[name] = {
                        "attempts": attempts[name],
                        "reason": results.get(name, (None, ""))[1] or "no valid result file",
                        "at": _now(),
                    }
                    _log(self.root, f"  QUARANTINED {name} after {attempts[name]} attempts")
                else:
                    _log(self.root, f"  no valid result for {name}; will retry (attempt {attempts[name]})")

        elapsed = max(0.0, time.perf_counter() - started)
        record = {
            "batch": batch_number,
            "started_at": started_at,
            "finished_at": _now(),
            "shards_requested": names,
            "shards_graded": accepted,
            "documents": docs,
            "pass": passed,
            "fail": failed,
            "seconds": round(elapsed, 1),
            "docs_per_hour": round(docs / elapsed * 3600, 0) if elapsed > 0 and docs else 0,
            "failed_shards": failed_shards,
            "folded": False,
            "publish_verified": False,
        }
        self.update(stage="folding", attempts=attempts, quarantined=quarantined,
                    last_batch=record)
        _log(self.root, f"batch {batch_number}: {len(accepted)}/{len(names)} shards valid, "
                        f"{docs} docs ({passed} pass, {failed} fail) in {elapsed:.0f}s "
                        f"({record['docs_per_hour']:.0f} docs/h)")

        if accepted:
            fold = subprocess.run(
                [sys.executable, str(ROOT / "factory_report.py"), "--root", str(self.root)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=1800,
            )
            tail = ((fold.stdout or "") + (fold.stderr or "")).strip().splitlines()
            for line in tail[-6:]:
                _log(self.root, f"  fold: {line}")
            record["fold_exit"] = fold.returncode
            record["folded"] = fold.returncode in (0, 1)
            try:
                status = json.loads((self.root / CHECKPOINTS / "BACKUP-STATUS.json").read_text(encoding="utf-8"))
                record["publish_verified"] = bool(status.get("remote_verified"))
                record["local_sha"] = status.get("local_sha")
                record["remote_sha"] = status.get("remote_sha")
                if not status.get("remote_verified"):
                    _log(self.root, f"  publish not yet verified: {status.get('last_push_error')}")
            except (OSError, ValueError):
                pass
            try:
                baseline = json.loads((self.root / "08_REGRESSION" / "baseline.json").read_text(encoding="utf-8"))
                self.update(cumulative={
                    "documents": baseline.get("documents"),
                    "pass": baseline.get("pass"),
                    "fail": baseline.get("fail"),
                })
            except (OSError, ValueError):
                pass

        record["accepted_shards"] = accepted
        with open(self.root / CHECKPOINTS / BATCH_LOG, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
        self.update(last_batch=record, stage="between_batches")
        return record

    # -- loop --------------------------------------------------------------
    def run(self) -> int:
        if not self.acquire():
            print("another grading runner is alive; nothing started")
            return 0
        lock_info = read_lock(self.root)
        if lock_info.get("pid") != os.getpid():
            self.release()
            return 0
        stop_heartbeat = threading.Event()
        thread = threading.Thread(target=self._heartbeat, daemon=True)
        thread.start()
        try:
            existing_batches = 0
            batch_log = self.root / CHECKPOINTS / BATCH_LOG
            if batch_log.exists():
                existing_batches = sum(1 for line in batch_log.read_text(encoding="utf-8").splitlines() if line.strip())
            batch_number = existing_batches
            self.update(stage="scanning", complete=False,
                        resources={"memory": memory_stats(), "disk": disk_stats(self.root)})
            while True:
                ok, resources = self.resources_ok()
                if not ok:
                    self.update(stage="paused_low_resources", resources=resources)
                    _log(self.root, f"pausing: resources below safety floor: {resources}")
                    time.sleep(120)
                    continue
                pending = self.pending()
                if not pending:
                    self.update(stage="complete", complete=True, pending_shards=0,
                                current_shards=[], resources=resources)
                    _log(self.root, "queue complete: no ungraded shards remain")
                    break
                batch = pending[:BATCH_SHARDS]
                batch_number += 1
                record = self.run_batch(batch_number, batch)
                self.update(resources={"memory": memory_stats(), "disk": disk_stats(self.root)},
                            pending_shards=max(len(pending) - len(record["accepted_shards"]), 0))
            return 0
        finally:
            self.stop.set()
            thread.join(timeout=5)
            self.release()


def _alive_status(root: Path) -> dict:
    lock = read_lock(root)
    pid = int(lock.get("pid") or 0)
    state = read_state(root)
    alive = bool(pid and _pid_alive(pid))
    age = None
    try:
        beat = datetime.fromisoformat(state.get("heartbeat_at", ""))
        age = round((datetime.now(IST) - beat).total_seconds(), 1)
    except ValueError:
        pass
    return {"pid": pid, "alive": alive, "heartbeat_age_s": age, "state": state}


def ensure(root: Path) -> int:
    status = _alive_status(root)
    if status["alive"] and (status["heartbeat_age_s"] is None or status["heartbeat_age_s"] < 180):
        print(f"grading runner alive: pid {status['pid']}, heartbeat {status['heartbeat_age_s']}s ago, "
              f"stage {status['state'].get('stage')}")
        return 0
    if status["alive"] and status["heartbeat_age_s"] is not None and status["heartbeat_age_s"] >= 180:
        # hung runner: kill its whole tree so recovery cannot double-grade
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(status["pid"])], capture_output=True)
        time.sleep(2)
    if status["state"].get("complete") and not status["alive"]:
        print("grading queue already complete; nothing to start")
        return 0
    lock = _lock_path(root)
    if lock.exists():
        info = read_lock(root)
        pid = int(info.get("pid") or 0)
        if not (pid and pid != os.getpid() and _pid_alive(pid)):
            stale = lock.with_name(lock.name + f".stale-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
            try:
                os.replace(lock, stale)
            except OSError:
                pass
    out_path = root / CHECKPOINTS / "grading-runner.out.log"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
        except AttributeError:
            pass
    handle = open(out_path, "a", encoding="utf-8")
    try:
        try:
            proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "--run", "--root", str(root)],
                cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=handle, stderr=handle,
                creationflags=flags, close_fds=True,
            )
        except OSError:
            if os.name == "nt":
                flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            proc = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "--run", "--root", str(root)],
                cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=handle, stderr=handle,
                creationflags=flags, close_fds=True,
            )
    finally:
        handle.close()
    deadline = time.monotonic() + 20
    after = _alive_status(root)
    while time.monotonic() < deadline:
        after = _alive_status(root)
        if after["alive"] and after["heartbeat_age_s"] is not None:
            break
        time.sleep(1)
    print(f"started grading runner process pid {proc.pid}; alive={after['alive']} "
          f"pid={after['pid']} heartbeat={after['heartbeat_age_s']}s")
    return 0 if after["alive"] else 1


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ensure", action="store_true", help="start the runner if not alive")
    group.add_argument("--run", action="store_true", help="run the grading loop in this process")
    group.add_argument("--status", action="store_true", help="print recorded runner status")
    parser.add_argument("--root", help="factory root (default: %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve() if args.root else default_root().resolve()
    if args.status:
        status = _alive_status(root)
        status["resources"] = {"memory": memory_stats(), "disk": disk_stats(root)}
        print(json.dumps(status, indent=2))
        return 0
    if args.ensure:
        return ensure(root)
    return Runner(root).run()


if __name__ == "__main__":
    raise SystemExit(main())
