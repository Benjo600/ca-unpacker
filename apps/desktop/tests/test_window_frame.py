"""The main window must open inside the usable part of the screen.

The bug this covers: a 1920x1080 screen with a 72px taskbar restored a
1662x1047 frame at (129, 12). Its bottom edge sat under the taskbar, so the
last row of a client page ("Open Document Workspace") could not be clicked
until the window was resized. Frames are logical pixels, matching what
``webview.create_window`` reads.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _fit(*args, **kwargs):
    from apps.desktop.app import _fit_frame_to_work_area

    return _fit_frame_to_work_area(*args, **kwargs)


def _work_area(screen):
    from apps.desktop.app import _work_area_rect

    return _work_area_rect(screen)


class _Rect:
    def __init__(self, x: int, y: int, width: int, height: int) -> None:
        self.X, self.Y, self.Width, self.Height = x, y, width, height


class _Screen:
    def __init__(self, width, height, *, work=None, scale=1.0, x=0, y=0) -> None:
        self.x, self.y, self.width, self.height = x, y, width, height
        self.scale = scale
        self.frame = work


class FitFrameTests(unittest.TestCase):
    """1920x1080 with a 72px taskbar, the machine the bug was reported on."""

    WORK_AREA = (0, 0, 1920, 1008)

    def test_a_frame_taller_than_the_work_area_is_shortened(self):
        x, y, width, height = _fit(129, 12, 1662, 1047, self.WORK_AREA)

        self.assertEqual(height, 1008)
        self.assertEqual(y + height, self.WORK_AREA[3])
        # The width fitted already, so it must not be touched.
        self.assertEqual((x, width), (129, 1662))

    def test_a_frame_wider_than_the_work_area_is_narrowed(self):
        x, y, width, height = _fit(100, 100, 2400, 700, self.WORK_AREA)

        self.assertEqual(width, 1920)
        self.assertEqual(x, 0)
        self.assertEqual((y, height), (100, 700))

    def test_a_frame_off_the_left_or_top_edge_is_pulled_back_in(self):
        self.assertEqual(_fit(-50, -30, 1120, 760, self.WORK_AREA)[:2], (0, 0))
        # A work area that starts after a left-docked taskbar keeps its offset.
        self.assertEqual(_fit(-50, -30, 1120, 760, (72, 0, 1848, 1008))[:2], (72, 0))

    def test_a_frame_that_already_fits_is_returned_unchanged(self):
        frame = (120, 80, 1000, 700)
        self.assertEqual(_fit(*frame, self.WORK_AREA), frame)

    def test_a_frame_smaller_than_the_minimum_grows_to_it(self):
        x, y, width, height = _fit(200, 200, 300, 200, self.WORK_AREA)

        self.assertEqual((width, height), (880, 580))
        self.assertEqual((x, y), (200, 200))

    def test_a_work_area_smaller_than_the_minimum_still_wins(self):
        # A window that fits beats a window that honours the minimum.
        self.assertEqual(_fit(0, 0, 1120, 760, (0, 0, 640, 480))[2:], (640, 480))

    def test_an_unusable_work_area_leaves_the_frame_alone(self):
        frame = (10, 10, 1120, 760)
        self.assertEqual(_fit(*frame, (0, 0, 0, 0)), frame)


class WorkAreaRectTests(unittest.TestCase):
    def test_the_working_area_is_used_instead_of_full_bounds(self):
        screen = _Screen(1920, 1080, work=_Rect(0, 0, 1920, 1008))

        self.assertEqual(_work_area(screen), (0, 0, 1920, 1008))

    def test_a_physical_work_area_is_converted_to_logical_pixels(self):
        # 1.5x DPI: the frame is logical, so a physical working area would be
        # larger than its own monitor and the clamp would grow the window.
        screen = _Screen(1920, 1080, work=_Rect(0, 0, 2880, 1512), scale=1.5)

        self.assertEqual(_work_area(screen), (0, 0, 1920, 1008))

    def test_a_screen_without_a_working_area_falls_back_to_its_bounds(self):
        self.assertEqual(_work_area(_Screen(1920, 1080)), (0, 0, 1920, 1080))


if __name__ == "__main__":
    unittest.main()
