# -*- coding: utf-8 -*-
"""Тесты физики: отскок от краёв экрана (задача 22).

Окна и настоящий курсор не нужны — проверяется математика `Body` и поведение
мыши у стен: она должна отлетать, а не «прилипать» к краю.
"""

from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                                # noqa: E402
from bat.cursor import CursorState                    # noqa: E402
from bat.entity_apple import AppleManager             # noqa: E402
from bat.entity_bat import Bat, BatState              # noqa: E402
from bat.physics import Body, normalize              # noqa: E402

BOUNDS = (0, 0, 1920, 1080)
MARGIN = config.BOUNDS_MARGIN
DT = 1.0 / 60.0
FAR_CURSOR = CursorState(1900, 1070, 0.0, 0.0, False)


class BounceMathTests(unittest.TestCase):
    """`Body.push_inside` — настоящий отскок, а не «смена знака»."""

    def test_left_edge_reflects_with_restitution(self) -> None:
        body = Body(-40.0, 500.0, vx=-300.0, vy=0.0)
        hit = body.push_inside(BOUNDS, MARGIN, restitution=0.5, min_speed=0.0)
        self.assertTrue(hit)
        self.assertAlmostEqual(body.x, MARGIN)
        self.assertGreater(body.vx, 0.0)
        self.assertAlmostEqual(body.vx, 150.0, delta=0.5)

    def test_right_edge_reflects(self) -> None:
        body = Body(1900.0, 500.0, vx=400.0)
        self.assertTrue(body.push_inside(BOUNDS, MARGIN, 0.5, 0.0))
        self.assertAlmostEqual(body.x, BOUNDS[2] - MARGIN)
        self.assertLess(body.vx, 0.0)

    def test_bottom_edge_reflects(self) -> None:
        body = Body(500.0, 1075.0, vx=0.0, vy=500.0)
        self.assertTrue(body.push_inside(BOUNDS, MARGIN, 0.5, 0.0))
        self.assertAlmostEqual(body.y, BOUNDS[3] - MARGIN)
        self.assertLess(body.vy, 0.0)

    def test_top_edge_reflects_too(self) -> None:
        body = Body(500.0, -10.0, vx=0.0, vy=-250.0)
        self.assertTrue(body.push_inside(BOUNDS, MARGIN, 0.5, 0.0))
        self.assertAlmostEqual(body.y, MARGIN)
        self.assertGreater(body.vy, 0.0)

    def test_slow_hit_still_gives_a_push(self) -> None:
        """Раньше при почти нулевой скорости мышь «вязла» в стене."""
        body = Body(MARGIN - 1.0, 500.0, vx=-0.5, vy=0.0)
        body.push_inside(BOUNDS, MARGIN, restitution=0.9, min_speed=120.0)
        self.assertGreaterEqual(body.vx, 120.0 - 0.001)

    def test_no_hit_in_the_middle(self) -> None:
        body = Body(900.0, 500.0, vx=10.0, vy=10.0)
        self.assertFalse(body.push_inside(BOUNDS, MARGIN, 0.9, 100.0))
        self.assertEqual((body.x, body.y), (900.0, 500.0))

    def test_old_call_keeps_old_behaviour(self) -> None:
        """Вызов без новых аргументов работает как раньше (совместимость)."""
        body = Body(1905.0, 500.0, vx=300.0)
        self.assertTrue(body.push_inside(BOUNDS, MARGIN))
        self.assertAlmostEqual(body.vx, -300.0)

    def test_at_edge_helper(self) -> None:
        self.assertTrue(Body(MARGIN, 500.0).at_edge(BOUNDS, MARGIN))
        self.assertFalse(Body(900.0, 500.0).at_edge(BOUNDS, MARGIN))

    def test_normalize_handles_zero(self) -> None:
        self.assertEqual(normalize(0.0, 0.0), (0.0, 0.0))


class BatBounceTests(unittest.TestCase):
    """Мышь у края должна улетать внутрь экрана, а не сползать вдоль стены."""

    def _bat(self, start: tuple[float, float], seed: int = 31) -> Bat:
        return Bat(BOUNDS, start=start, rng=random.Random(seed),
                   satiety=config.SATIETY_MAX)

    def _run(self, bat: Bat, seconds: float,
             cursor: CursorState = FAR_CURSOR) -> None:
        apples = AppleManager(BOUNDS, random.Random(31))
        apples.apples = []
        for _ in range(int(seconds / DT)):
            bat.update(DT, cursor, apples)

    def _near_centre(self, point: tuple[float, float]) -> bool:
        """Лежит ли точка в центральной части экрана (после отскока)."""
        margin_x = BOUNDS[2] * config.BOUNCE_TARGET_MARGIN
        margin_y = BOUNDS[3] * config.BOUNCE_TARGET_MARGIN
        return (margin_x <= point[0] <= BOUNDS[2] - margin_x
                and margin_y <= point[1] <= BOUNDS[3] - margin_y)

    def test_bat_bounces_off_the_left_wall(self) -> None:
        bat = self._bat((MARGIN + 1.0, 500.0))
        bat.body.vx = -600.0
        self._run(bat, 0.6)
        self.assertGreater(bat.body.x, MARGIN + 20.0,
                           "мышь должна отлететь от левого края")
        self.assertGreater(bat.body.vx, 0.0)

    def test_wall_hit_simply_inverts_the_speed(self) -> None:
        """Задача 25: `vx = -vx`, без таймера `BOUNCE_TIME` и без потерь."""
        bat = self._bat((MARGIN + 1.0, 500.0))
        bat.body.vx, bat.body.vy = -400.0, 260.0
        before_vx = bat.body.vx
        self._run(bat, DT)
        self.assertGreater(bat.body.vx, 0.0,
                           "после удара о левую стену скорость — вправо")
        self.assertGreater(bat.body.vy, 0.0,
                           "касательная составляющая сохраняется")
        self.assertAlmostEqual(abs(bat.body.vx), abs(before_vx), delta=60.0,
                               msg="скорость именно инвертируется, а не гасится")
        self.assertFalse(hasattr(bat, "_bounce_timer"),
                         "таймера отскока больше нет")

    def test_bounce_gives_a_new_target_near_the_centre(self) -> None:
        """Сразу после отскока задаётся новая случайная цель ближе к центру."""
        bat = self._bat((MARGIN + 1.0, 500.0))
        bat.body.vx, bat.body.vy = -400.0, 0.0
        self._run(bat, DT)
        target = bat._bounce_target
        self.assertIsNotNone(target, "после отскока должна появиться цель")
        self.assertTrue(self._near_centre(target),
                        f"цель {target} должна быть ближе к центру экрана")

    def test_bottom_hit_reflects_the_vertical_speed_only(self) -> None:
        bat = self._bat((900.0, BOUNDS[3] - MARGIN - 1.0))
        bat.body.vx, bat.body.vy = 150.0, 500.0
        self._run(bat, DT)
        self.assertLess(bat.body.vy, 0.0, "от низа скорость по Y меняет знак")
        self.assertGreater(bat.body.vx, 0.0, "скорость по X не разворачивается")

    def test_corner_hit_pushes_the_bat_inside(self) -> None:
        """Из угла мышь уходит внутрь: скорость отражена, цель — ближе к центру."""
        bat = self._bat((MARGIN + 1.0, BOUNDS[3] - MARGIN - 1.0))
        bat.body.vx, bat.body.vy = -300.0, 300.0
        self._run(bat, DT)
        self.assertGreater(bat.body.vx, 0.0, "из левого нижнего угла — вправо")
        self.assertLess(bat.body.vy, 0.0, "и вверх, внутрь экрана")
        self.assertTrue(self._near_centre(bat._bounce_target))

    def test_bat_never_leaves_the_screen(self) -> None:
        bat = self._bat((1900.0, 1060.0))
        self._run(bat, 20.0)
        margin = config.BOUNDS_MARGIN - 1.0
        self.assertGreaterEqual(bat.body.x, margin)
        self.assertLessEqual(bat.body.x, BOUNDS[2] - margin)
        self.assertGreaterEqual(bat.body.y, margin)
        self.assertLessEqual(bat.body.y, BOUNDS[3] - margin)

    def test_stuck_at_the_wall_is_impossible(self) -> None:
        """Мышь не должна вечно тереться о край: цель уводит её внутрь."""
        bat = self._bat((MARGIN + 1.0, 500.0))
        bat.body.vx = -400.0
        distances = []
        apples = AppleManager(BOUNDS, random.Random(31))
        apples.apples = []
        for _ in range(int(4.0 / DT)):
            bat.update(DT, FAR_CURSOR, apples)
            distances.append(bat.body.x - MARGIN)
        self.assertGreater(max(distances), 50.0)

    def test_target_is_dropped_when_reached(self) -> None:
        """Долетела до цели — снова блуждает (цель сбрасывается)."""
        bat = self._bat((900.0, 500.0))
        bat._bounce_target = (bat.body.x + 5.0, bat.body.y + 5.0)
        self._run(bat, DT)
        self.assertIsNone(bat._bounce_target)

    def test_sleep_on_the_roost_is_not_interrupted_by_bounce(self) -> None:
        """Сверху мышь спит — отскок не должен её выдёргивать с насеста."""
        bat = self._bat((900.0, 500.0))
        bat._enter(BatState.ROOST)
        idle = CursorState(1900, 1070, 0.0, config.SLEEP_AFTER_IDLE + 1.0, False)
        apples = AppleManager(BOUNDS, random.Random(77))
        apples.apples = []
        for _ in range(int(20.0 / DT)):
            bat.update(DT, idle, apples)
            if bat.is_sleeping_hanging:
                break
        self.assertTrue(bat.is_sleeping_hanging, "должна прирасти к верхнему краю")
        bat._bounce_target = (900.0, 500.0)
        self._run(bat, 0.3, idle)
        self.assertIs(bat.state, BatState.SLEEP)


class SleepIsStaticTests(unittest.TestCase):
    """Задача 24: сон — статичное состояние, а не «полёт на месте»."""

    IDLE = CursorState(1900, 1070, 0.0, config.SLEEP_AFTER_IDLE + 1.0, False)

    def _sleeping_bat(self, start=(900.0, 500.0)) -> Bat:
        bat = Bat(BOUNDS, start=start, rng=random.Random(77),
                  satiety=config.SATIETY_MAX)
        bat._enter(BatState.SLEEP)
        return bat

    def _fly_until_roost(self, bat: Bat, limit: float = 30.0) -> bool:
        """Гоняет кадры, пока мышь не прирастёт к верхнему краю."""
        apples = AppleManager(BOUNDS, random.Random(77))
        apples.apples = []
        for _ in range(int(limit / DT)):
            bat.update(DT, self.IDLE, apples)
            if bat.is_sleeping_hanging:
                return True
        return False

    def _run(self, bat: Bat, seconds: float, cursor: CursorState) -> None:
        apples = AppleManager(BOUNDS, random.Random(77))
        apples.apples = []
        for _ in range(int(seconds / DT)):
            bat.update(DT, cursor, apples)

    def test_bat_hangs_on_the_top_edge(self) -> None:
        """Прирастает к верхнему краю: верх спрайта совпадает с Y=0."""
        bat = self._sleeping_bat()
        self.assertTrue(self._fly_until_roost(bat), "мышь должна прирасти к краю")
        self.assertIs(bat.state, BatState.SLEEP)
        self.assertAlmostEqual(bat.body.y, BOUNDS[1] + config.BOUNDS_MARGIN,
                               delta=0.5,
                               msg="центр спрайта стоит так, что верх — на Y=0")

    def test_velocity_is_zero_while_sleeping(self) -> None:
        bat = self._sleeping_bat()
        self.assertTrue(self._fly_until_roost(bat))
        self.assertEqual((bat.body.vx, bat.body.vy), (0.0, 0.0))

    def test_position_does_not_change(self) -> None:
        """Физика полёта в состоянии сна не применяется: мышь просто висит."""
        bat = self._sleeping_bat()
        self.assertTrue(self._fly_until_roost(bat))
        resting = (bat.body.x, bat.body.y)
        apples = AppleManager(BOUNDS, random.Random(77))
        apples.apples = []
        for _ in range(int(2.0 / DT)):
            bat.update(DT, self.IDLE, apples)
            self.assertEqual((bat.body.x, bat.body.y), resting)
            self.assertEqual((bat.body.vx, bat.body.vy), (0.0, 0.0))

    def test_waking_up_lets_the_bat_fly_again(self) -> None:
        bat = self._sleeping_bat()
        self.assertTrue(self._fly_until_roost(bat))
        bat._enter(BatState.PATROL)
        self.assertFalse(bat.is_sleeping_hanging)
        self._run(bat, 1.0, FAR_CURSOR)
        self.assertGreater(bat.body.speed, 0.0, "проснулась — снова летает")


if __name__ == "__main__":
    unittest.main(verbosity=2)
