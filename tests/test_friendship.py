# -*- coding: utf-8 -*-
"""Тесты шкалы дружбы: рост/падение, подписи, файл, влияние на `Bat`.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                            # noqa: E402
from bat.cursor import CursorState                # noqa: E402
from bat.entity_apple import Apple, AppleManager  # noqa: E402
from bat.entity_bat import Bat                    # noqa: E402
from bat.mood import (                            # noqa: E402
    FRIEND_CALM_CURSOR, FRIENDSHIP_MAX, FRIENDSHIP_MIN, FRIENDSHIP_START,
    Friendship, friendship_path,
)

BOUNDS = (0, 0, 1920, 1080)
DT = 1.0 / 60.0


def calm_cursor(x: int = 960, y: int = 540) -> CursorState:
    """Курсор стоит рядом с мышью."""
    return CursorState(x, y, 0.0, 3.0, False)


class FriendshipValueTest(unittest.TestCase):
    def test_starts_low_and_empty_bar(self) -> None:
        friendship = Friendship(path=Path(tempfile.gettempdir()) / "нет.json")
        self.assertAlmostEqual(friendship.value, FRIENDSHIP_START)
        self.assertAlmostEqual(friendship.progress, FRIENDSHIP_START / 100.0)
        self.assertEqual(friendship.label, "незнакомцы")

    def test_together_grows_hungry_falls(self) -> None:
        friendship = Friendship(50.0)
        self.assertEqual(
            friendship.tick(DT, satiety=5, cursor_speed=0.0, distance=100.0),
            "выросла",
        )
        self.assertGreater(friendship.value, 50.0)
        before = friendship.value
        self.assertEqual(
            friendship.tick(DT, satiety=0, cursor_speed=0.0, distance=100.0),
            "упала",
        )
        self.assertLess(friendship.value, before)

    def test_far_or_fast_cursor_changes_nothing(self) -> None:
        friendship = Friendship(50.0)
        self.assertIsNone(
            friendship.tick(DT, satiety=5, cursor_speed=0.0, distance=5000.0)
        )
        self.assertIsNone(
            friendship.tick(DT, satiety=5, cursor_speed=FRIEND_CALM_CURSOR + 500.0,
                            distance=10.0)
        )
        self.assertAlmostEqual(friendship.value, 50.0)

    def test_value_is_clamped(self) -> None:
        wild = Friendship(FRIENDSHIP_MIN)
        for _ in range(50):
            wild.note_hungry(10.0)
        self.assertAlmostEqual(wild.value, FRIENDSHIP_MIN)
        self.assertAlmostEqual(wild.progress, 0.0)

        best = Friendship(FRIENDSHIP_MAX)
        for _ in range(50):
            best.note_together(10.0)
        self.assertAlmostEqual(best.value, FRIENDSHIP_MAX)
        self.assertAlmostEqual(best.progress, 1.0)

    def test_labels(self) -> None:
        self.assertEqual(Friendship(90.0).label, "лучшие друзья")
        self.assertEqual(Friendship(60.0).label, "друзья")
        self.assertEqual(Friendship(30.0).label, "приятели")
        self.assertEqual(Friendship(5.0).label, "незнакомцы")


class FriendshipFileTest(unittest.TestCase):
    def test_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "friendship.json"
            diary = Friendship(64.0, path=path)
            diary.save(force=True)
            restored = Friendship.load_from(path)
        self.assertAlmostEqual(restored.value, 64.0)
        self.assertEqual(restored.label, "друзья")

    def test_broken_file_falls_back_to_start(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "friendship.json"
            path.write_text("не json", encoding="utf-8")
            restored = Friendship.load_from(path)
        self.assertAlmostEqual(restored.value, FRIENDSHIP_START)

    def test_path_next_to_log(self) -> None:
        self.assertEqual(friendship_path().name, "friendship.json")


class FriendshipAffectsBatTest(unittest.TestCase):
    """Дружба растёт у сытой мыши и тает от голода — через `Bat.update`."""

    def _bat(self, satiety: int) -> tuple[Bat, Friendship]:
        friendship = Friendship(50.0)
        bat = Bat(BOUNDS, start=(960.0, 540.0), rng=random.Random(1),
                  satiety=satiety, friendship=friendship)
        return bat, friendship

    def test_sated_bat_grows_friendship_with_calm_cursor(self) -> None:
        bat, friendship = self._bat(config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(2))
        cursor = calm_cursor()
        for _ in range(120):                       # 2 секунды рядом
            bat.update(DT, cursor, apples)
        self.assertGreater(friendship.value, 50.0)
        self.assertIs(bat.friendship, friendship)

    def test_hungry_bat_loses_friendship(self) -> None:
        bat, friendship = self._bat(0)
        apples = AppleManager(BOUNDS, random.Random(3))
        cursor = CursorState(1900, 1070, 1500.0, 0.0, True)
        for _ in range(120):
            bat.update(DT, cursor, apples)
        self.assertLess(friendship.value, 50.0)


class FriendshipKindnessTests(unittest.TestCase):
    """Задача 23: дружба > 70 % делает мышь ручной и щедрой."""

    def _bat(self, value: float, satiety: int = 0) -> Bat:
        return Bat(BOUNDS, start=(960.0, 540.0), rng=random.Random(3),
                   satiety=satiety, friendship=Friendship(value))

    def test_stranger_panics_at_the_usual_distance(self) -> None:
        bat = self._bat(20.0)
        self.assertAlmostEqual(bat.friendship_panic_scale, 1.0)
        reference = Bat(BOUNDS, rng=random.Random(3))
        self.assertAlmostEqual(bat.panic_radius, reference.panic_radius)

    def test_friend_lets_the_cursor_come_close(self) -> None:
        friend = self._bat(90.0)
        stranger = self._bat(20.0)
        self.assertLess(friend.panic_radius, stranger.panic_radius)
        self.assertAlmostEqual(
            friend.panic_radius, stranger.panic_radius * config.FRIENDLY_PANIC_SCALE,
        )

    def test_threshold_is_seventy_percent(self) -> None:
        self.assertAlmostEqual(self._bat(70.0).friendship_panic_scale, 1.0)
        self.assertAlmostEqual(self._bat(72.0).friendship_panic_scale,
                               config.FRIENDLY_PANIC_SCALE)

    def test_friend_brings_an_apple_as_a_gift(self) -> None:
        bat = self._bat(90.0)
        apples = AppleManager(BOUNDS, random.Random(4))
        apples.apples = []
        with mock.patch.object(config, "GIFT_CHANCE", 1.0):
            self.assertTrue(bat.may_bring_gift())
            apple = bat.bring_gift(apples)
        self.assertIsNotNone(apple)
        self.assertIs(bat.carried, apple)
        self.assertTrue(bat.is_carrying)
        self.assertIn(apple, apples.apples)

    def test_gift_comes_from_the_table_when_possible(self) -> None:
        bat = self._bat(90.0)
        apples = AppleManager(BOUNDS, random.Random(5))
        apples.apples = [Apple(1000.0, 560.0)]
        with mock.patch.object(config, "GIFT_CHANCE", 1.0):
            apple = bat.bring_gift(apples)
        self.assertIs(apple, apples.apples[0])

    def test_stranger_and_sated_bat_bring_nothing(self) -> None:
        apples = AppleManager(BOUNDS, random.Random(6))
        with mock.patch.object(config, "GIFT_CHANCE", 1.0):
            self.assertFalse(self._bat(20.0).may_bring_gift())
            self.assertFalse(
                self._bat(90.0, satiety=config.SATIETY_MAX).may_bring_gift()
            )
        self.assertIsNone(self._bat(20.0).bring_gift(apples))


if __name__ == "__main__":
    unittest.main(verbosity=2)
