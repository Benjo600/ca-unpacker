"""Launch the real desktop app and capture window screenshots.

The app runs with a sandboxed %LOCALAPPDATA% so the user's real library is
never touched.  Screenshots are captured from the actual window (PrintWindow)
into screenshots/ for the verification report.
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
OUT = ROOT / "screenshots"
OUT.mkdir(exist_ok=True)


def find_window(title_substring: str) -> int:
    user32 = ctypes.windll.user32
    result = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value
            # Exact title match: the desktop app window is titled "CA Unpacker".
            # A workspace named like the repo must not hijack the capture.
            if title.strip() == title_substring and user32.IsWindowVisible(hwnd):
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
    hdc_window = user32.GetWindowDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_window)
    bitmap = gdi32.CreateCompatibleBitmap(hdc_window, width, height)
    gdi32.SelectObject(hdc_mem, bitmap)
    # PW_RENDERFULLCONTENT captures WebView2 content.
    ok = user32.PrintWindow(hwnd, hdc_mem, 2)
    if not ok:
        ok = user32.PrintWindow(hwnd, hdc_mem, 0)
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
    bmi.biHeight = -height  # top-down
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0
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
    sandbox = tempfile.mkdtemp(prefix="caunpacker_shots_")
    env = {**os.environ, "LOCALAPPDATA": sandbox}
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
        hwnd = find_window("CA Unpacker")
        if hwnd:
            break
    if not hwnd:
        print("window never appeared; process returncode:", process.poll())
        return 1
    print(f"window found (hwnd={hwnd}); letting the app settle…")
    time.sleep(6)
    path = OUT / "01_app_window.png"
    print("captured" if capture(hwnd, path) else "FAILED", path)
    # Leave the app open briefly for visual inspection, then close it.
    time.sleep(2)
    process.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
