# -*- coding: utf-8 -*-
"""Тесты реакций вокруг мыши: сердечко по клику и эхолокация (задача 22).

Окна не нужны: проверяются картинки-кадры (Pillow), затухание и геометрия.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw                        # noqa: E402

from bat import config, reactions                       # noqa: E402
from bat.reactions import (                             # noqa: E402
    ECHO, HEART, REACTION_FILES, load, load_all, reaction_path,
)


def make_png(path: Path, size=(200, 200), color=(230, 40, 70, 255)) -> Path:
    """Картинка реакции: прозрачное полотно и непрозрачный кружок."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((20, 20, size[0] - 20, size[1] - 20),
                                  fill=color)
    image.save(path, "PNG")
    return path


def alpha_sum(frame) -> int:
    """Суммарная альфа кадра (по премультиплицированным байтам BGRA)."""
    return sum(frame.pixels[3::4])


class ReactionFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_files_are_heart_and_echo(self) -> None:
        self.assertEqual(REACTION_FILES[HEART], "heart.png")
        self.assertEqual(REACTION_FILES[ECHO], "echo.png")

    def test_paths_point_into_the_reactions_folder(self) -> None:
        self.assertEqual(reaction_path(HEART, self.dir).name, "heart.png")
        self.assertEqual(reaction_path(HEART, self.dir).parent, self.dir)

    def test_missing_file_is_not_an_error(self) -> None:
        self.assertIsNone(load(HEART, self.dir))
        self.assertEqual(load_all(self.dir), {})

    def test_broken_file_is_skipped(self) -> None:
        (self.dir / "heart.png").write_bytes(b"not a png")
        self.assertIsNone(load(HEART, self.dir))

    def test_available_lists_existing_pictures(self) -> None:
        make_png(reaction_path(HEART, self.dir))
        self.assertEqual(reactions.available(self.dir), [HEART])


class ReactionFrameTests(unittest.TestCase):
    """Кадры затухания: яркость падает, размер как задумано."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        make_png(reaction_path(HEART, self.dir))
        make_png(reaction_path(ECHO, self.dir))
        self.heart = load(HEART, self.dir)
        self.echo = load(ECHO, self.dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_heart_is_small_and_above_the_bat(self) -> None:
        self.assertIsNotNone(self.heart)
        self.assertEqual(len(self.heart), config.REACTION_STEPS)
        self.assertLessEqual(self.heart.size[0], config.BAT_SIZE)
        self.assertGreater(self.heart.above, 0.0)

    def test_echo_is_bigger_than_the_bat(self) -> None:
        self.assertIsNotNone(self.echo)
        self.assertGreater(self.echo.size[0], config.BAT_SIZE)
        self.assertTrue(self.echo.behind, "эхо рисуется под мышью")
        self.assertFalse(self.heart.behind)

    def test_frames_fade_out(self) -> None:
        sums = [alpha_sum(frame) for frame in self.echo.frames]
        self.assertEqual(sums, sorted(sums, reverse=True),
                         "каждый следующий кадр должен быть прозрачнее")
        self.assertGreater(sums[0], sums[-1] * 4)

    def test_frame_for_progress(self) -> None:
        first = self.heart.frame_for(0.0)
        last = self.heart.frame_for(1.0)
        self.assertIs(first, self.heart.frames[0])
        self.assertIs(last, self.heart.frames[-1])
        self.assertIs(self.heart.frame_for(0.5), self.heart.frames[4])

    def test_center_is_above_the_bat_and_rises(self) -> None:
        x, y = self.heart.center(500.0, 400.0, 0.0)
        self.assertAlmostEqual(x, 500.0)
        self.assertAlmostEqual(y, 400.0 - self.heart.above)
        _, top = self.heart.center(500.0, 400.0, 1.0)
        self.assertLess(top, y, "сердечко должно всплывать")

    def test_echo_stays_centered_on_the_bat(self) -> None:
        self.assertEqual(self.echo.center(300.0, 200.0, 0.0), (300.0, 200.0))
        self.assertEqual(self.echo.center(300.0, 200.0, 0.7), (300.0, 200.0))

    def test_durations_come_from_config(self) -> None:
        self.assertAlmostEqual(self.heart.duration, config.HEART_TIME)
        self.assertAlmostEqual(self.echo.duration, config.ECHO_TIME)
        self.assertAlmostEqual(config.HEART_TIME, 1.0)

    def test_echo_interval_is_ten_to_fifteen_seconds(self) -> None:
        self.assertAlmostEqual(config.ECHO_INTERVAL_MIN, 10.0)
        self.assertAlmostEqual(config.ECHO_INTERVAL_MAX, 15.0)

    def test_load_all_finds_both(self) -> None:
        loaded = load_all(self.dir)
        self.assertEqual(sorted(loaded), [ECHO, HEART])


if __name__ == "__main__":
    unittest.main(verbosity=2)
