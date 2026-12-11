# -*- coding: utf-8 -*-
"""Тесты аниматора: смена клипа, цикл, один кадр (фикс мерцания скина).

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat.animator import Animator          # noqa: E402


class LoopTests(unittest.TestCase):
    def test_frames_advance_by_time(self) -> None:
        animator = Animator("fly", fps=10.0, frames=3)
        self.assertEqual(animator.advance(0.05), 0)
        self.assertEqual(animator.advance(0.06), 1)
        self.assertEqual(animator.advance(0.10), 2)

    def test_loop_wraps_around(self) -> None:
        animator = Animator("fly", fps=10.0, frames=2)
        indexes = [animator.advance(0.1) for _ in range(4)]
        self.assertEqual(indexes, [1, 0, 1, 0])

    def test_non_loop_stops_on_last_frame(self) -> None:
        animator = Animator("sleep", fps=10.0, frames=2, loop=False)
        animator.advance(0.5)
        self.assertTrue(animator.finished)
        self.assertEqual(animator.index, 1)


class SingleFrameTests(unittest.TestCase):
    """Один кадр — не анимация: цикл стоит, окно не перерисовывается зря."""

    def test_single_frame_never_advances(self) -> None:
        animator = Animator("fly", fps=12.0, frames=1)
        self.assertTrue(animator.finished)
        self.assertFalse(animator.loop)
        for _ in range(10):
            self.assertEqual(animator.advance(0.2), 0)

    def test_switch_to_single_frame_stops_the_loop(self) -> None:
        animator = Animator("fly", fps=12.0, frames=3)
        animator.advance(0.2)
        self.assertNotEqual(animator.index, 0)
        self.assertTrue(animator.set_clip("glide", 12.0, 1))
        self.assertEqual(animator.index, 0)
        self.assertTrue(animator.finished)
        self.assertEqual(animator.advance(1.0), 0)

    def test_zero_frames_is_treated_as_one(self) -> None:
        animator = Animator("apple", fps=8.0, frames=0)
        self.assertEqual(animator.frames, 1)
        self.assertEqual(animator.advance(1.0), 0)


class SetClipTests(unittest.TestCase):
    def test_same_clip_is_not_reset(self) -> None:
        animator = Animator("fly", fps=10.0, frames=3)
        animator.advance(0.25)
        index = animator.index
        self.assertFalse(animator.set_clip("fly", 10.0, 3))
        self.assertEqual(animator.index, index)

    def test_new_clip_starts_from_the_first_frame(self) -> None:
        animator = Animator("fly", fps=10.0, frames=3)
        animator.advance(0.25)
        self.assertTrue(animator.set_clip("scared", 10.0, 4))
        self.assertEqual(animator.index, 0)
        self.assertFalse(animator.finished)


class HoldFrameTests(unittest.TestCase):
    """Случайная поза сна держится, а не перелистывается (задача 22)."""

    def test_hold_keeps_the_chosen_frame(self) -> None:
        animator = Animator("sleep", fps=1.0, frames=2)
        self.assertEqual(animator.hold(1), 1)
        self.assertTrue(animator.finished)
        for _ in range(10):
            self.assertEqual(animator.advance(0.5), 1)

    def test_hold_wraps_around(self) -> None:
        animator = Animator("sleep", fps=1.0, frames=2)
        self.assertEqual(animator.hold(3), 1)

    def test_new_clip_drops_the_hold(self) -> None:
        animator = Animator("sleep", fps=1.0, frames=2)
        animator.hold(1)
        self.assertTrue(animator.set_clip("fly", 9.0, 4))
        self.assertEqual(animator.index, 0)
        self.assertFalse(animator.finished)


if __name__ == "__main__":
    unittest.main(verbosity=2)
