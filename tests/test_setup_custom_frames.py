# -*- coding: utf-8 -*-
"""Тесты раскладки кадров Заказчика (`tools\\setup_custom_frames.py`).

Настоящих файлов Kandinsky в проекте нет (они живут в `_exchange\\wrk` и в
репозиторий не попадают), поэтому тесты сами рисуют PNG с такими же длинными
именами во временной папке. Проверяется: поиск по части названия, выравнивание
кадров одним масштабом, полотно 96×96, режимы `--no-fit`/`--dry-run` и то, что
исходники Заказчика остаются на месте.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw                        # noqa: E402

from bat import config                                  # noqa: E402
from tools.setup_custom_frames import (                  # noqa: E402
    FRAMES, fit_aligned, install, main, match_rule, normalize_name,
    opaque_bbox, resize_premultiplied,
)

# Настоящие имена из `_exchange\wrk\Мышь` (префикс сервиса + хэш в конце).
SOURCE_NAMES = (
    "Kandinsky_6.5_Кадр_1_(Крылья_вверх)_2D_мультяшная_26-12-10_8a94536b.png",
    "Kandinsky_6.5_Кадр_2_(Промежуточный_—_опускаются)_2D_26-12-10_84eb41f7.png",
    "Kandinsky_6.5_Кадр_2_(Крылья_вниз)_2D_мультяшная_26-12-10_02decc2c.png",
    "Kandinsky_6.5_Кадр_4_(Промежуточный_—_поднимаются)_2D_26-12-10_e6c67606.png",
    "Kandinsky_6.5_Кадр_3_(Парение)_2D_мультяшная_летучая_26-12-10_97537fa3.png",
)


def make_frame(path: Path, box: tuple[int, int, int, int] = (300, 200, 700, 800),
               size: int = 1024,
               color: tuple[int, int, int, int] = (180, 70, 60, 255)) -> Path:
    """Рисует «кадр»: прозрачное полотно и непрозрачный прямоугольник."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle(box, fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    return path


def make_source(folder: Path, names: tuple[str, ...] = SOURCE_NAMES) -> Path:
    r"""Складывает кадры в подпапку `Мышь` — как у Заказчика в `_exchange\wrk`."""
    for index, name in enumerate(names):
        offset = index * 24
        make_frame(folder / "Мышь" / name,
                   box=(200 + offset, 200, 600 + offset, 800))
    return folder


class NormalizeTests(unittest.TestCase):
    """Имена Kandinsky и «человеческие» имена сравниваются одинаково."""

    def test_underscores_become_spaces(self) -> None:
        self.assertEqual(normalize_name("Кадр_1_(Крылья_вверх)"),
                         "кадр 1 (крылья вверх)")

    def test_any_dash_is_the_same_dash(self) -> None:
        long_dash = normalize_name("Кадр_2_(Промежуточный_—_опускаются)")
        hyphen = normalize_name("Кадр 2 (Промежуточный - опускаются)")
        self.assertEqual(long_dash, hyphen)

    def test_register_is_ignored(self) -> None:
        self.assertEqual(normalize_name("КАДР_3_(ПАРЕНИЕ)"),
                         normalize_name("кадр_3_(парение)"))


class MatchRuleTests(unittest.TestCase):
    """Поиск по части названия: в конце имени может быть любой хэш."""

    def test_all_five_frames_are_recognized(self) -> None:
        expected = {
            SOURCE_NAMES[0]: "bat_fly_00.png",
            SOURCE_NAMES[1]: "bat_fly_01.png",
            SOURCE_NAMES[2]: "bat_fly_02.png",
            SOURCE_NAMES[3]: "bat_fly_03.png",
            SOURCE_NAMES[4]: "bat_glide_00.png",
        }
        for name, target in expected.items():
            rule = match_rule(name)
            self.assertIsNotNone(rule, name)
            self.assertEqual(rule.file_name, target)
        self.assertEqual(len(expected), len(FRAMES))

    def test_wings_down_is_not_the_intermediate_frame(self) -> None:
        """У обоих кадров общее начало `Кадр_2` — побеждает точное название."""
        down = match_rule("Кадр_2_(Крылья_вниз).png")
        middle = match_rule("Кадр_2_(Промежуточный_—_опускаются).png")
        self.assertEqual(down.file_name, "bat_fly_02.png")
        self.assertEqual(middle.file_name, "bat_fly_01.png")

    def test_other_pictures_are_not_frames(self) -> None:
        for name in ("Мышь.png", "гирлянда провисание.png", "apple.png",
                     "рабочий стол с гирляндой.png"):
            self.assertIsNone(match_rule(name), name)

    def test_frames_go_to_two_series(self) -> None:
        series = {rule.series for rule in FRAMES}
        self.assertEqual(series, {"fly", "glide"})
        self.assertEqual(sum(1 for rule in FRAMES if rule.series == "fly"), 4)


class AlignTests(unittest.TestCase):
    """Кадры приводятся к одному размеру — тело мыши не «пульсирует»."""

    def test_empty_frames_have_no_bbox(self) -> None:
        blank = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        self.assertIsNone(opaque_bbox(blank))
        with self.assertRaises(ValueError):
            fit_aligned([blank])

    def test_aligned_frames_have_canvas_size(self) -> None:
        frames = []
        for x in (10, 60):
            image = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
            ImageDraw.Draw(image).rectangle((x, 30, x + 40, 90),
                                            fill=(200, 60, 60, 255))
            frames.append(image)
        aligned = fit_aligned(frames)
        self.assertEqual([image.size for image in aligned],
                         [(config.BAT_SIZE, config.BAT_SIZE)] * 2)

    def test_pose_sizes_are_equalized(self) -> None:
        """Мелкая поза подтягивается до крупной: мышь одного размера."""
        big = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
        ImageDraw.Draw(big).rectangle((50, 40, 350, 360), fill=(255, 0, 0, 255))
        small = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
        ImageDraw.Draw(small).rectangle((150, 160, 250, 260), fill=(255, 0, 0, 255))
        first, second = fit_aligned([big, small])
        first_box = opaque_bbox(first)
        second_box = opaque_bbox(second)
        self.assertEqual(first_box[3] - first_box[1], second_box[3] - second_box[1])

    def test_keep_scale_option_keeps_relative_sizes(self) -> None:
        """`normalize_size=False` — позы остаются такими, как их нарисовали."""
        big = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
        ImageDraw.Draw(big).rectangle((50, 40, 350, 360), fill=(255, 0, 0, 255))
        small = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
        ImageDraw.Draw(small).rectangle((150, 160, 250, 260), fill=(255, 0, 0, 255))
        first, second = fit_aligned([big, small], normalize_size=False)
        first_box = opaque_bbox(first)
        second_box = opaque_bbox(second)
        self.assertGreater(first_box[3] - first_box[1],
                           second_box[3] - second_box[1])

    def test_poses_are_centered_on_canvas(self) -> None:
        """Поза стоит по центру полотна — окно мыши её не обрезает."""
        image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(image).rectangle((20, 80, 120, 140), fill=(0, 0, 255, 255))
        aligned = fit_aligned([image])[0]
        left, top, right, bottom = opaque_bbox(aligned)
        self.assertLessEqual(abs((left + right) / 2 - config.BAT_SIZE / 2), 1)
        self.assertLessEqual(abs((top + bottom) / 2 - config.BAT_SIZE / 2), 1)

    def test_transparent_border_stays_transparent(self) -> None:
        """Премультиплицированное уменьшение не оставляет светлой каймы."""
        image = Image.new("RGBA", (400, 400), (255, 255, 255, 0))
        ImageDraw.Draw(image).rectangle((150, 150, 250, 250),
                                        fill=(200, 40, 40, 255))
        small = resize_premultiplied(image, (96, 96))
        self.assertEqual(small.size, (96, 96))
        self.assertEqual(small.getpixel((0, 0))[3], 0)
        self.assertEqual(small.getpixel((95, 95))[3], 0)


class InstallTests(unittest.TestCase):
    """Раскладка: файлы легли в `active`, исходники Заказчика целы."""

    def test_all_frames_are_installed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            out = root / "active"
            report = install(source, out)
            self.assertTrue(report.ok)
            self.assertEqual(report.missing, [])
            names = sorted(path.name for path in out.glob("*.png"))
            self.assertEqual(names, sorted(rule.file_name for rule in FRAMES))
            for frame in report.installed:
                self.assertEqual(frame.size, (config.BAT_SIZE, config.BAT_SIZE))

    def test_frames_are_ready_for_the_loader(self) -> None:
        """Готовые кадры — 96×96 RGBA, загрузчику остаётся только склеить серию."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            out = root / "active"
            install(source, out)
            with Image.open(out / "bat_fly_00.png") as image:
                self.assertEqual(image.size, (config.BAT_SIZE, config.BAT_SIZE))
                self.assertEqual(image.mode, "RGBA")
            with Image.open(out / "bat_glide_00.png") as image:
                self.assertEqual(image.size, (config.BAT_SIZE, config.BAT_SIZE))

    def test_sources_are_not_moved_or_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            install(source, root / "active")
            for name in SOURCE_NAMES:
                self.assertTrue((source / "Мышь" / name).is_file(), name)

    def test_no_fit_keeps_the_original_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            out = root / "active"
            install(source, out, fit=False)
            with Image.open(out / "bat_fly_02.png") as image:
                self.assertEqual(image.size, (1024, 1024))

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            out = root / "active"
            report = install(source, out, dry_run=True)
            self.assertEqual(len(report.installed), 5)
            self.assertFalse(out.exists())

    def test_missing_frames_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk", SOURCE_NAMES[:2])
            out = root / "active"
            report = install(source, out)
            self.assertFalse(report.ok)
            self.assertEqual(sorted(rule.file_name for rule in report.missing),
                             ["bat_fly_02.png", "bat_fly_03.png", "bat_glide_00.png"])

    def test_command_line_returns_error_for_incomplete_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk", SOURCE_NAMES[:1])
            out = root / "active"
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(["--source", str(source), "--out", str(out)])
            self.assertEqual(code, 1)
            self.assertIn("не найден кадр", buffer.getvalue())

    def test_command_line_installs_the_whole_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = make_source(root / "wrk")
            out = root / "active"
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(["--source", str(source), "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertIn("готово: 5 из 5 кадров", buffer.getvalue())
            self.assertTrue((out / "bat_glide_00.png").is_file())

    def test_empty_source_reports_every_frame_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "wrk").mkdir()
            report = install(root / "wrk", root / "active")
            self.assertFalse(report.ok)
            self.assertEqual(len(report.missing), len(FRAMES))
            self.assertEqual(report.installed, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)


