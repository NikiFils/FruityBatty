# -*- coding: utf-8 -*-
"""Тесты детектора полноэкранного режима (без реального Win32)."""

from __future__ import annotations

import unittest
from unittest import mock

from bat import foreground
from bat.foreground import FullscreenWatcher, covers_monitor

MONITOR = (0, 0, 1920, 1080)


class CoversMonitorTest(unittest.TestCase):
    def test_exact_monitor_is_fullscreen(self) -> None:
        self.assertTrue(covers_monitor(MONITOR, MONITOR))

    def test_maximized_window_with_taskbar_is_not(self) -> None:
        # развёрнутое окно: снизу остаётся панель задач
        self.assertFalse(covers_monitor((0, 0, 1920, 1040), MONITOR))

    def test_small_window_is_not(self) -> None:
        self.assertFalse(covers_monitor((200, 150, 1200, 900), MONITOR))

    def test_one_pixel_gap_is_tolerated(self) -> None:
        self.assertTrue(covers_monitor((1, 1, 1919, 1079), MONITOR))
        self.assertFalse(covers_monitor((6, 6, 1914, 1074), MONITOR))

    def test_zero_size_is_not(self) -> None:
        self.assertFalse(covers_monitor((0, 0, 0, 0), MONITOR))

    def test_second_monitor_uses_its_own_rect(self) -> None:
        right_monitor = (1920, 0, 3840, 1080)
        self.assertTrue(covers_monitor((1920, 0, 3840, 1080), right_monitor))
        self.assertFalse(covers_monitor(MONITOR, right_monitor))

    def test_null_window_is_not_fullscreen(self) -> None:
        self.assertFalse(foreground.is_fullscreen_window(0))


class FullscreenWatcherTest(unittest.TestCase):
    def test_initial_state_is_false(self) -> None:
        self.assertFalse(FullscreenWatcher().state)

    def test_polls_not_more_often_than_interval(self) -> None:
        watcher = FullscreenWatcher(interval=0.5)
        with mock.patch.object(foreground, "foreground_window", return_value=42) as hwnd:
            with mock.patch.object(
                foreground, "is_fullscreen_window", return_value=True
            ) as check:
                self.assertTrue(watcher.poll(now=100.0))
                self.assertEqual(hwnd.call_count, 1)

                # внутри интервала Win32 не трогаем — отдаём кэш
                self.assertTrue(watcher.poll(now=100.2))
                self.assertEqual(hwnd.call_count, 1)

                # интервал прошёл — опрашиваем снова
                watcher.poll(now=100.7)
                self.assertEqual(hwnd.call_count, 2)
                self.assertEqual(check.call_count, 2)

    def test_state_flips_back_when_window_closes(self) -> None:
        watcher = FullscreenWatcher(interval=0.5)
        with mock.patch.object(foreground, "foreground_window", return_value=42):
            with mock.patch.object(
                foreground, "is_fullscreen_window", return_value=True
            ):
                self.assertTrue(watcher.poll(now=1.0))
            with mock.patch.object(
                foreground, "is_fullscreen_window", return_value=False
            ):
                self.assertFalse(watcher.poll(now=2.0))
        self.assertFalse(watcher.state)

    def test_win32_error_means_no_fullscreen(self) -> None:
        watcher = FullscreenWatcher(interval=0.1)
        with mock.patch.object(
            foreground, "foreground_window", side_effect=OSError("нет Win32")
        ):
            self.assertFalse(watcher.poll(now=5.0))

    def test_reset_forces_next_poll(self) -> None:
        watcher = FullscreenWatcher(interval=10.0)
        with mock.patch.object(
            foreground, "foreground_window", return_value=0
        ) as hwnd:
            watcher.poll(now=1.0)
            self.assertEqual(hwnd.call_count, 1)
            watcher.reset()
            watcher.poll(now=1.1)
            self.assertEqual(hwnd.call_count, 2)


if __name__ == "__main__":
    unittest.main()
