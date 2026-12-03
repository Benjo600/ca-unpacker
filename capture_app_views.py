"""Capture additional real app views (dashboard, reconciliation) by seeding
the reopen location and letting the actual window boot into that pane."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from capture_app_seeded import capture, find_app_window, OUT


def seed_for_pane(pane: str, **extra) -> Path:
    sandbox = Path(tempfile.mkdtemp(prefix="caunpacker_shots_"))
    os.environ["LOCALAPPDATA"] = str(sandbox)
    os.environ["CA_UNPACKER_DEV"] = "1"
    from apps.desktop.app import DesktopApi

    api = DesktopApi()
    api.save_firm("Mehta & Associates")
    created = api.create_client("Sharma Trading Co", gstin="29ABCDE1234F1Z5")
    period = api.create_period(created["client"]["id"], "Jul 2026")
    paths = sorted(
        str(p) for p in (ROOT / "test-dump" / "07-mixed-client-month").rglob("*") if p.is_file()
    )
    started = api.start_dump(period["period"]["id"], paths)
    while True:
        job = (api.get_job(started["job_id"]) or {}).get("job")
        if job["status"] not in {"queued", "routing", "parsing"}:
            break
        time.sleep(0.4)
    output_root = sandbox / "output"
    output_root.mkdir(parents=True, exist_ok=True)
    api.set_output_folder(str(output_root))
    entry = {"pane": pane, **extra}
    api.save_ui_location(entry)
    from apps.engine.library import release_library_lock

    release_library_lock()
    return sandbox


def launch_and_capture(sandbox: Path, name: str, settle: int = 9) -> None:
    env = {**os.environ, "LOCALAPPDATA": str(sandbox), "CA_UNPACKER_DEV": "1"}
    process = subprocess.Popen(
        [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-X", "utf8", "-m", "apps.desktop"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    hwnd = 0
    for _ in range(120):
        time.sleep(1)
        hwnd = find_app_window()
        if hwnd:
            break
    if not hwnd:
        print("window never appeared for", name)
        process.terminate()
        return
    time.sleep(settle)
    ok = capture(hwnd, OUT / f"{name}.png")
    print("captured" if ok else "FAILED", name)
    time.sleep(2)
    process.terminate()


def main() -> int:
    pane = sys.argv[1] if len(sys.argv) > 1 else "dashboard"
    name = sys.argv[2] if len(sys.argv) > 2 else f"view_{pane}"
    sandbox = seed_for_pane(pane)
    launch_and_capture(sandbox, name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
