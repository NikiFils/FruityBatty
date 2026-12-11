# -*- coding: utf-8 -*-
"""Тесты отрисовки: направление спрайта и яблоко «в зубах» (задача 23).

Окна не создаются — проверяются чистые функции `bat\\renderer.py`, поэтому тест
не требует рабочего стола.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                                       # noqa: E402
from bat.renderer import (                                    # noqa: E402
    apple_draw_offset, compose_frames, compose_with_apple, sprite_mirror,
)
from bat.sprites import frame_from_image                      # noqa: E402
from PIL import Image                                        # noqa: E402


class CompositeEatTests(unittest.TestCase):
    """Задача 25: при еде мышь и яблоко рисуются ОДНИМ кадром (яблоко поверх)."""

    @staticmethod
    def _solid(size: tuple[int, int], color: tuple[int, int, int, int]):
        return frame_from_image(Image.new("RGBA", size, color))

    def _pixel(self, frame, x: int, y: int) -> tuple[int, int, int, int]:
        """Пиксель кадра в порядке B, G, R, A (так его ждёт DIB-секция)."""
        index = (y * frame.width + x) * 4
        blue, green, red, alpha = frame.pixels[index:index + 4]
        return (red, green, blue, alpha)

    def test_apple_is_drawn_over_the_bat(self) -> None:
        bat = self._solid((10, 10), (255, 0, 0, 255))
        apple = self._solid((4, 4), (0, 255, 0, 255))
        frame, dx, dy = compose_with_apple(bat, apple, (0.0, 0.0))
        self.assertEqual((frame.width, frame.height), (10, 10))
        self.assertEqual((dx, dy), (0.0, 0.0))
        self.assertEqual(self._pixel(frame, 5, 5), (0, 255, 0, 255),
                         "в центре яблоко перекрывает мышь")
        self.assertEqual(self._pixel(frame, 0, 0), (255, 0, 0, 255),
                         "по краям остаётся мышь")

    def test_offset_moves_the_apple_from_the_muzzle(self) -> None:
        bat = self._solid((10, 10), (255, 0, 0, 255))
        apple = self._solid((4, 4), (0, 255, 0, 255))
        frame, _dx, _dy = compose_with_apple(bat, apple, (2.0, 1.0))
        self.assertEqual(self._pixel(frame, 7, 6), (0, 255, 0, 255))
        self.assertEqual(self._pixel(frame, 0, 0), (255, 0, 0, 255))

    def test_canvas_grows_for_a_big_apple(self) -> None:
        """Яблоко больше спрайта — холст расширяется, картинка не обрезается."""
        bat = self._solid((10, 10), (255, 0, 0, 255))
        apple = self._solid((20, 20), (0, 255, 0, 255))
        frame, dx, dy = compose_with_apple(bat, apple, (0.0, 0.0))
        self.assertEqual((frame.width, frame.height), (20, 20))
        self.assertEqual((dx, dy), (0.0, 0.0), "центры совпадают")

    def test_transparent_apple_pixels_keep_the_bat(self) -> None:
        bat = self._solid((8, 8), (255, 0, 0, 255))
        apple = self._solid((4, 4), (0, 255, 0, 0))        # полностью прозрачное
        frame, _dx, _dy = compose_with_apple(bat, apple, (0.0, 0.0))
        self.assertEqual(self._pixel(frame, 4, 4), (255, 0, 0, 255),
                         "прозрачное яблоко мышь не закрывает")

    def test_compose_frames_keeps_the_drawing_order(self) -> None:
        lower = self._solid((4, 4), (10, 20, 30, 255))
        upper = self._solid((4, 4), (200, 100, 50, 255))
        frame = compose_frames(4, 4, ((lower, 0, 0), (upper, 0, 0)))
        self.assertEqual(self._pixel(frame, 1, 1), (200, 100, 50, 255),
                         "последний в списке — самый верхний")


class MirrorTests(unittest.TestCase):
    """Исходный спрайт смотрит ВЛЕВО: вправо летит — отражается (задача 23)."""

    def test_flying_right_is_mirrored(self) -> None:
        self.assertTrue(sprite_mirror(False),
                        "летит вправо — спрайт надо отразить по горизонтали")

    def test_flying_left_is_not_mirrored(self) -> None:
        self.assertFalse(sprite_mirror(True),
                         "летит влево — спрайт показываем как есть")

    def test_buffer_threshold_is_not_tiny(self) -> None:
        """Буфер по `vx`: при полёте вверх/вниз сторона не дёргается."""
        self.assertGreaterEqual(config.FACING_MIN_SPEED, 8.0)


class AppleOffsetTests(unittest.TestCase):
    """Яблоко при еде рисуется ниже и в сторону от мордочки (задача 23)."""

    def test_offset_lowers_the_apple(self) -> None:
        _x, y = apple_draw_offset(False)
        self.assertGreater(y, 0.0, "яблоко чуть ниже центра мыши")
        self.assertLessEqual(y, 40.0)

    def test_offset_moves_aside_from_the_muzzle(self) -> None:
        x_right, _y = apple_draw_offset(False)
        x_left, _y2 = apple_draw_offset(True)
        self.assertAlmostEqual(x_right, config.EAT_APPLE_OFFSET_X)
        self.assertAlmostEqual(x_left, -config.EAT_APPLE_OFFSET_X)

    def test_direction_does_not_change_vertical_offset(self) -> None:
        self.assertEqual(apple_draw_offset(False)[1], apple_draw_offset(True)[1])


class EatenAppleTests(unittest.TestCase):
    """Порядок отрисовки при еде: яблоко поверх мыши (задача 23).

    Окна не создаются — проверяется решение `App._eaten_apple()`: какое яблоко
    рисовать верхним слоем и с каким смещением.
    """

    BOUNDS = (0, 0, 800, 600)

    def setUp(self) -> None:
        import random

        from bat.entity_apple import Apple, AppleManager
        from bat.entity_bat import Bat, BatState
        from bat.loop import App

        self.random = random
        self.Apple, self.AppleManager = Apple, AppleManager
        self.Bat, self.BatState = Bat, BatState
        self.app = App(seed=1)
        self.app.apples = AppleManager(self.BOUNDS, random.Random(1))
        self.app.bat = Bat(self.BOUNDS, rng=random.Random(1))

    def make_apple(self):
        apple = self.Apple(120.0, 140.0)
        self.app.apples.apples = [apple]
        self.app.bat.target = apple
        return apple

    def test_not_eating_means_no_top_layer(self) -> None:
        apple = self.make_apple()
        self.assertIs(self.app.bat.state, self.BatState.PATROL)
        self.assertEqual(self.app._eaten_apple(), (None, (0.0, 0.0)))
        self.assertIsNotNone(apple)

    def test_eating_draws_the_apple_above_the_bat(self) -> None:
        apple = self.make_apple()
        self.app.bat.state = self.BatState.EAT
        top, offset = self.app._eaten_apple()
        self.assertIs(top, apple)
        self.assertEqual(offset, apple_draw_offset(self.app.bat.facing_left))

    def test_apple_missing_from_the_world_is_not_drawn(self) -> None:
        self.make_apple()
        self.app.bat.state = self.BatState.EAT
        self.app.apples.apples = []
        self.assertEqual(self.app._eaten_apple(), (None, (0.0, 0.0)))


class OverlayAppleTests(unittest.TestCase):
    """Задача 26: яблоки в рамке мыши рисуются ПОВЕРХ неё общим кадром.

    Окна не создаются — проверяется решение `App._overlay_apples()`: какие
    яблоки уходят в композит (`draw_bat_with_apples`) и с каким смещением, а
    какие остаются отдельными окнами.
    """

    BOUNDS = (0, 0, 800, 600)

    def setUp(self) -> None:
        import random

        from bat.entity_apple import Apple, AppleManager
        from bat.entity_bat import Bat, BatState
        from bat.loop import App

        self.Apple, self.AppleManager = Apple, AppleManager
        self.Bat, self.BatState = Bat, BatState
        self.app = App(seed=2)
        self.app.apples = AppleManager(self.BOUNDS, random.Random(2))
        self.app.bat = Bat(self.BOUNDS, start=(400.0, 300.0),
                           rng=random.Random(2))

    def _apple(self, x: float, y: float):
        apple = self.Apple(x, y)
        self.app.apples.apples = [apple]
        return apple

    def test_apple_under_the_bat_is_drawn_on_top(self) -> None:
        apple = self._apple(400.0, 300.0)
        items = self.app._overlay_apples()
        self.assertEqual(len(items), 1)
        self.assertIs(items[0][0], apple)
        self.assertEqual(items[0][1:], (0.0, 0.0))

    def test_far_apple_stays_a_separate_window(self) -> None:
        self._apple(700.0, 500.0)
        self.assertEqual(self.app._overlay_apples(), [])

    def test_bitten_apple_keeps_its_offset_from_the_muzzle(self) -> None:
        apple = self._apple(560.0, 520.0)      # далеко от мыши
        self.app.bat.target = apple
        self.app.bat.state = self.BatState.EAT
        items = self.app._overlay_apples()
        self.assertEqual(len(items), 1, "яблоко в зубах всегда в общем кадре")
        self.assertEqual(items[0][1:],
                         apple_draw_offset(self.app.bat.facing_left))

    def test_carried_apple_is_above_the_bat(self) -> None:
        """Яблоко «под крылом» видно: мышь его больше не закрывает."""
        apple = self._apple(400.0, 326.0)
        self.app.bat.carried = apple
        self.app.bat.state = self.BatState.CARRY
        items = self.app._overlay_apples()
        self.assertEqual([item[0] for item in items], [apple])
        self.assertGreater(items[0][2], 0.0, "яблоко ниже центра мыши")

    def test_several_apples_can_be_in_one_frame(self) -> None:
        first = self._apple(400.0, 300.0)
        second = self.Apple(430.0, 320.0)
        self.app.apples.apples = [first, second]
        items = self.app._overlay_apples()
        self.assertEqual([item[0] for item in items], [first, second])

    def test_apple_outside_the_frame_is_skipped(self) -> None:
        edge = self._apple(400.0 + config.BAT_SIZE, 300.0)
        self.assertEqual(self.app._overlay_apples(), [])
        self.assertIsNotNone(edge)


if __name__ == "__main__":
    unittest.main(verbosity=2)
