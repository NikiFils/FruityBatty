# -*- coding: utf-8 -*-
"""Тесты «яблока под крылом»: подхват при столкновении, еда на лету, падение.

Win32, окна и настоящий курсор не нужны: курсор поддельный, яблоки — обычные
объекты, время двигается шагами по 1/60 с.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                            # noqa: E402
from bat.cursor import CursorState                # noqa: E402
from bat.entity_apple import Apple, AppleManager  # noqa: E402
from bat.entity_bat import CLIPS, Bat, BatState   # noqa: E402

BOUNDS = (0, 0, 1920, 1080)
DT = 1.0 / 60.0
FAR_CURSOR = CursorState(1900, 1070, 0.0, 0.0, False)
SCARED_CURSOR = CursorState(905, 505, 3000.0, 0.0, True)


def make_bat(satiety: int = config.SATIETY_MAX, start=(900.0, 500.0),
             seed: int = 21) -> Bat:
    return Bat(BOUNDS, start=start, rng=random.Random(seed), satiety=satiety)


def make_apples(*positions) -> AppleManager:
    """Менеджер с точно заданными яблоками (без случайного спавна)."""
    manager = AppleManager(BOUNDS, random.Random(21))
    manager.apples = [Apple(x, y) for x, y in positions]
    return manager


def step(bat: Bat, apples: AppleManager, cursor=FAR_CURSOR, seconds: float = DT,
         remove_eaten: bool = False) -> list[Apple]:
    """Гоняет поведение; возвращает яблоки, которые мышь доела."""
    eaten: list[Apple] = []
    for _ in range(max(1, int(round(seconds / DT)))):
        result = bat.update(DT, cursor, apples)
        if result is not None:
            if remove_eaten:
                apples.remove(result)
            eaten.append(result)
    return eaten


class PickupTests(unittest.TestCase):
    def test_touched_apple_goes_under_the_wing(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        step(bat, apples, seconds=2 * DT)
        self.assertIs(bat.carried, apples.apples[0])
        self.assertTrue(bat.is_carrying)
        self.assertIs(bat.state, BatState.CARRY)

    def test_carried_apple_flies_with_the_bat(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        step(bat, apples)
        apple = bat.carried
        step(bat, apples, seconds=1.0)
        self.assertIs(bat.carried, apple)
        self.assertAlmostEqual(apple.x, bat.body.x + config.APPLE_CARRY_OFFSET_X,
                               delta=1.0)
        self.assertAlmostEqual(apple.y, bat.body.y + config.APPLE_CARRY_OFFSET_Y,
                               delta=1.0)

    def test_pickup_is_blocked_while_eating(self) -> None:
        bat = make_bat(satiety=0)
        apples = make_apples((905.0, 505.0))
        apple = apples.apples[0]
        bat.state = BatState.EAT
        bat.target = apple
        bat._eat_timer = 5.0
        step(bat, apples)
        self.assertIsNone(bat.carried)
        self.assertIs(bat.state, BatState.EAT)

    def test_apple_far_away_is_not_picked_up(self) -> None:
        bat = make_bat()
        apples = make_apples(
            (bat.body.x + config.APPLE_CARRY_RADIUS + 40.0, bat.body.y)
        )
        step(bat, apples)
        self.assertIsNone(bat.carried)

    def test_cooldown_blocks_instant_regrab(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        step(bat, apples, seconds=2 * DT)
        bat._drop_carried("тест")
        step(bat, apples)
        self.assertIsNone(bat.carried, "сразу после падения яблоко не хватают")

    def test_nearest_can_skip_the_carried_apple(self) -> None:
        apples = make_apples((100.0, 100.0), (110.0, 100.0))
        skipped = apples.apples[0]
        nearest = apples.nearest(100.0, 100.0, exclude=skipped)
        self.assertIs(nearest, apples.apples[1])


class CarryEatingTests(unittest.TestCase):
    """Несёт яблоко: не ест, ищет место посадки (задача 22)."""

    def test_carrying_does_not_bite(self) -> None:
        """В состоянии CARRY мышь не грызёт добычу — только несёт."""
        bat = make_bat(satiety=0)
        apples = make_apples((940.0, 500.0))     # дальше EAT_RADIUS, но в зоне подхвата
        apple = apples.apples[0]
        step(bat, apples, seconds=2 * DT)
        self.assertIs(bat.carried, apple)
        step(bat, apples, seconds=1.5)
        self.assertEqual(apple.bites, 0, "в CARRY укусов быть не должно")
        self.assertIs(bat.state, BatState.CARRY)

    def test_hungry_bat_lands_and_eats(self) -> None:
        bat = make_bat(satiety=0)
        apples = make_apples((940.0, 500.0))
        apple = apples.apples[0]
        eaten = step(bat, apples, seconds=16.0, remove_eaten=True)
        self.assertEqual(eaten, [apple])
        self.assertEqual(apples.count, 0)
        self.assertIsNone(bat.carried)
        self.assertEqual(bat.satiety, 1)
        self.assertEqual(apple.bites, config.APPLE_BITES)

    def test_landing_spot_is_low_and_not_at_the_edge(self) -> None:
        bat = make_bat(satiety=0)
        bat._landing = None
        spot = bat._pick_landing_spot()
        self.assertGreater(spot[1], BOUNDS[3] / 2.0, "садится ниже середины экрана")
        self.assertLessEqual(spot[1], BOUNDS[3] - config.BOUNDS_MARGIN)
        self.assertGreater(spot[0], config.APPLE_CARRY_LAND_MARGIN)
        self.assertLess(spot[0], BOUNDS[2] - config.APPLE_CARRY_LAND_MARGIN)

    def test_sated_bat_carries_then_drops(self) -> None:
        bat = make_bat(satiety=config.SATIETY_MAX)
        apples = make_apples((905.0, 505.0))
        apple = apples.apples[0]
        step(bat, apples, seconds=2 * DT)
        self.assertIs(bat.carried, apple)
        step(bat, apples, seconds=config.APPLE_CARRY_HOLD + 0.5)
        self.assertIsNone(bat.carried, "сытая мышь роняет яблоко")
        self.assertIn(apple, apples.apples, "яблоко остаётся лежать на столе")
        self.assertEqual(apple.bites, 0, "сытая мышь не грызёт добычу")

    def test_fright_makes_the_bat_drop_the_apple(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        apple = apples.apples[0]
        step(bat, apples, seconds=2 * DT)
        self.assertIs(bat.carried, apple)
        step(bat, apples, cursor=SCARED_CURSOR, seconds=0.2)
        self.assertIsNone(bat.carried)
        self.assertIs(bat.state, BatState.FLEE)
        self.assertIn(apple, apples.apples)

    def test_other_apples_wait_while_carrying(self) -> None:
        bat = make_bat(satiety=config.SATIETY_MAX)
        apples = make_apples((905.0, 505.0), (1200.0, 800.0))
        other = apples.apples[1]
        step(bat, apples, seconds=2 * DT)
        self.assertIs(bat.carried, apples.apples[0])
        step(bat, apples, seconds=config.APPLE_CARRY_HOLD)
        self.assertEqual(other.bites, 0)
        self.assertIn(other, apples.apples)

    def test_apple_removed_from_the_world_frees_the_wing(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        step(bat, apples, seconds=2 * DT)
        apples.apples = []
        step(bat, apples)
        self.assertIsNone(bat.carried)


class CarryNoDiaryTests(unittest.TestCase):
    """Задача 26: дневника больше нет — подхват и падение только в лог."""

    def test_catch_and_drop_do_not_create_any_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            bat = make_bat()
            apples = make_apples((905.0, 505.0))
            step(bat, apples, seconds=2 * DT)
            self.assertIsNotNone(bat.carried)
            step(bat, apples, seconds=config.APPLE_CARRY_HOLD + 0.5)
            self.assertIsNone(bat.carried)
            created = [path.name for path in Path(folder).iterdir()]
        self.assertEqual(created, [], "никаких файлов событий не создаётся")
        self.assertFalse(hasattr(bat, "diary"), "у мыши нет дневника")


class CarryClipTests(unittest.TestCase):
    def test_carry_state_has_a_real_clip(self) -> None:
        bat = make_bat()
        apples = make_apples((905.0, 505.0))
        step(bat, apples, seconds=2 * DT)
        name, fps = bat.clip
        self.assertEqual(bat.clip, CLIPS[BatState.CARRY])
        self.assertIn(name, {"sleep", "glide", "fly", "scared"})
        self.assertGreater(fps, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
