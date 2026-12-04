"""Screenshot the real app over a seeded sandbox library.

1. Seed a sandbox %LOCALAPPDATA% library through the real engine (a mixed
   client month: bank + invoices + GSTR + Tally, parsed and packed).
2. Launch the actual desktop window with dev auth (CA_UNPACKER_DEV=1).
3. Capture the real UI as it reopens where the user left off.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

OUT = ROOT / "screenshots"
OUT.mkdir(exist_ok=True)


def seed(sandbox: Path) -> None:
    os.environ["LOCALAPPDATA"] = str(sandbox)
    os.environ["CA_UNPACKER_DEV"] = "1"
    from apps.desktop.app import DesktopApi

    api = DesktopApi()
    api.save_firm("Mehta & Associates")
    created = api.create_client("Sharma Trading Co", gstin="29ABCDE1234F1Z5")
    period = api.create_period(created["client"]["id"], "Jul 2026")
    paths = sorted(
        str(p)
        for p in (ROOT / "test-dump" / "07-mixed-client-month").rglob("*")
        if p.is_file()
    )
    started = api.start_dump(period["period"]["id"], paths)
    while True:
        job = (api.get_job(started["job_id"]) or {}).get("job")
        if job["status"] not in {"queued", "routing", "parsing"}:
            break
        time.sleep(0.4)
    print("seeded:", job["status"], job["outcome_counts"])
    # Complete setup the way the UI would: output folder + reopen location so
    # the real window boots straight into the period desk.
    output_root = sandbox / "output"
    output_root.mkdir(parents=True, exist_ok=True)
    api.set_output_folder(str(output_root))
    api.save_ui_location(
        {"pane": "dump", "clientId": created["client"]["id"], "periodId": period["period"]["id"]}
    )
    # The seeding process is not a window: hand the single-writer lock to the
    # real app process that starts next.
    from apps.engine.library import release_library_lock

    release_library_lock()


def find_app_window() -> int:
    user32 = ctypes.windll.user32
    result = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value.strip() == "CA Unpacker" and user32.IsWindowVisible(hwnd):
                result.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return result[0] if result else 0


def capture(hwnd: int, path: Path) -> bool:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    rect = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return False
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    hdc_window = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_window)
    bitmap = gdi32.CreateCompatibleBitmap(hdc_window, width, height)
    gdi32.SelectObject(hdc_mem, bitmap)
    ok = user32.PrintWindow(hwnd, hdc_mem, 2) or user32.PrintWindow(hwnd, hdc_mem, 0)

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = width
    bmi.biHeight = -height
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(hdc_mem, bitmap, 0, height, buffer, ctypes.byref(bmi), 0)
    from PIL import Image

    image = Image.frombuffer("RGBX", (width, height), buffer.raw, "raw", "RGBX", 0, 1)
    image.convert("RGB").save(path, "PNG")
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_window)
    return bool(ok)


def main() -> int:
    sandbox = Path(tempfile.mkdtemp(prefix="caunpacker_shots_"))
    seed(sandbox)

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
        print("window never appeared; returncode:", process.poll())
        return 1
    time.sleep(8)
    capture(hwnd, OUT / "02_workspace.png")
    time.sleep(4)
    capture(hwnd, OUT / "03_workspace_settled.png")
    time.sleep(2)
    process.terminate()
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
