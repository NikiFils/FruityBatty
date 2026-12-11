# -*- coding: utf-8 -*-
"""Тесты аксессуаров: список файлов, загрузка картинки, посадка на голову.

Окна не нужны — проверяется Pillow-картинка и правило позиции.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw                  # noqa: E402

from bat import accessories, config                # noqa: E402
from bat.accessories import (                      # noqa: E402
    ACCESSORY_LABELS, ACCESSORY_NONE, ANCHOR_HEAD, ANCHOR_NECK, AccessorySkin,
    anchor_position, available, choices, label_for, load, metrics_from_image,
    placement_for, placement_offset,
)


def make_hat(path: Path, size=(96, 96), box=(16, 24, 80, 72)) -> Path:
    """PNG с прозрачными полями — как настоящая картинка шляпы."""
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle(box, fill=(40, 40, 60, 255))
    image.save(path, "PNG")
    return path


class ChoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_empty_folder_has_only_none(self) -> None:
        self.assertEqual(choices(self.dir),
                         [(ACCESSORY_NONE, ACCESSORY_LABELS[ACCESSORY_NONE])])
        self.assertEqual(available(self.dir), [])

    def test_png_files_become_choices(self) -> None:
        make_hat(self.dir / "hat.png")
        make_hat(self.dir / "scarf.png")
        (self.dir / "README.txt").write_text("инструкция", encoding="utf-8")
        self.assertEqual(available(self.dir), ["hat", "scarf"])
        pairs = choices(self.dir)
        self.assertEqual(pairs[0][0], ACCESSORY_NONE)
        self.assertEqual(dict(pairs)["hat"], "Шляпа")
        self.assertEqual(dict(pairs)["scarf"], "Шарф")

    def test_unknown_file_gets_readable_label(self) -> None:
        self.assertEqual(label_for("hat"), "Шляпа")
        self.assertEqual(label_for("моя_шапка"), "Моя шапка")
        self.assertEqual(label_for(""), ACCESSORY_LABELS[ACCESSORY_NONE])
        self.assertEqual(label_for(None), ACCESSORY_LABELS[ACCESSORY_NONE])


class LoadTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_none_means_no_accessory(self) -> None:
        self.assertIsNone(load(ACCESSORY_NONE, self.dir))
        self.assertIsNone(load("", self.dir))

    def test_missing_file_gives_none(self) -> None:
        self.assertIsNone(load("hat", self.dir))

    def test_transparent_margins_are_trimmed(self) -> None:
        make_hat(self.dir / "hat.png", size=(96, 96), box=(16, 24, 80, 72))
        skin = load("hat", self.dir, max_size=(200, 200))
        self.assertIsNotNone(skin)
        # рамка 65x49 из (16, 24) — draw.rectangle включает границы, поля обрезаны
        self.assertEqual(skin.size, (65, 49))

    def test_proportions_are_kept(self) -> None:
        """Вписывание в предел — оба размера делятся на один и тот же множитель."""
        make_hat(self.dir / "hat.png", size=(400, 400), box=(0, 0, 400, 100))
        skin = load("hat", self.dir, max_size=(52, 40))
        width, height = skin.size
        self.assertLessEqual(max(skin.size), 100)
        self.assertAlmostEqual(width / height, 400 / 100, delta=0.15)

    def test_frames_and_mirror(self) -> None:
        image = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 10, 40), fill=(40, 40, 60, 255))     # слева
        draw.rectangle((30, 0, 40, 16), fill=(40, 40, 60, 255))    # справа, ниже
        image.save(self.dir / "hat.png", "PNG")
        skin = load("hat", self.dir)
        self.assertEqual(skin.frame.pixels, skin.frame_for(False).pixels)
        self.assertEqual(skin.mirrored.pixels, skin.frame_for(True).pixels)
        self.assertNotEqual(skin.frame.pixels, skin.mirrored.pixels,
                            "зеркальная копия должна отличаться")

    def test_broken_png_gives_none(self) -> None:
        (self.dir / "hat.png").write_bytes("не картинка".encode("utf-8"))
        self.assertIsNone(load("hat", self.dir))


class AnchorTests(unittest.TestCase):
    """Низ аксессуара сидит на макушке мыши, независимо от направления полёта."""

    def test_bottom_sits_on_head(self) -> None:
        center_x, center_y = 400.0, 300.0
        size = (40, 20)
        x, y = anchor_position(center_x, center_y, size)
        self.assertAlmostEqual(x, 400.0)
        bottom = y + size[1] / 2.0
        self.assertAlmostEqual(bottom, center_y - config.ACCESSORY_HEAD_TOP)

    def test_direction_does_not_move_it(self) -> None:
        right = anchor_position(100.0, 100.0, (30, 30), facing_left=False)
        left = anchor_position(100.0, 100.0, (30, 30), facing_left=True)
        self.assertEqual(right, left)

    def test_skin_anchor_uses_its_offset(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        make_hat(path / "hat.png")
        skin = load("hat", path)
        self.assertIsInstance(skin, AccessorySkin)
        center_x, center_y = skin.anchor(200.0, 150.0)
        self.assertAlmostEqual(center_x, 200.0)
        self.assertAlmostEqual(center_y, 150.0 + skin.offset_y)


def make_noisy_hat(path: Path, size=(120, 120), box=(30, 40, 90, 100)) -> Path:
    """PNG, у которого весь холст залит альфой 4 — как у картинок Заказчика."""
    image = Image.new("RGBA", size, (0, 0, 0, 4))
    ImageDraw.Draw(image).rectangle(box, fill=(40, 40, 60, 255))
    image.save(path, "PNG")
    return path


class NoiseTrimTests(unittest.TestCase):
    """Задача 23: прозрачные поля считаются по видимой альфе.

    У PNG Заказчика весь холст 1024×1024 залит альфой 4, поэтому старый
    `getbbox()` считал поля содержимым: шляпа висела над макушкой, а бант
    садился на голову вместо шеи.
    """

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_faint_background_is_trimmed(self) -> None:
        make_noisy_hat(self.dir / "hat.png", size=(120, 120),
                       box=(30, 40, 90, 100))
        skin = load("hat", self.dir, max_size=(200, 200))
        # видимая часть 61×61 из (30, 40)
        self.assertEqual(skin.size, (61, 61))

    def test_hat_sits_exactly_on_the_head(self) -> None:
        make_noisy_hat(self.dir / "hat.png", size=(120, 120),
                       box=(30, 40, 90, 100))
        metrics = metrics_from_image(make_bat_sprite())
        skin = load("hat", self.dir, max_size=(200, 200), metrics=metrics)
        bottom = skin.offset_y + skin.size[1] / 2.0
        expected = -(metrics.head_above - config.ACCESSORY_HAT_OVERLAP)
        self.assertAlmostEqual(bottom, expected, places=3,
                               msg="низ шляпы должен касаться макушки")

    def test_noise_does_not_inflate_the_picture(self) -> None:
        """Еле заметный фон не должен растягивать картинку до всего холста."""
        make_noisy_hat(self.dir / "noisy.png", size=(120, 120),
                       box=(30, 40, 90, 100))
        make_hat(self.dir / "plain.png", size=(120, 120),
                 box=(30, 40, 90, 100))
        noisy = load("noisy", self.dir, max_size=(200, 200))
        plain = load("plain", self.dir, max_size=(200, 200))
        self.assertEqual(noisy.size, plain.size)
        self.assertEqual(noisy.size, (61, 61))


def make_bat_sprite() -> Image.Image:
    """Спрайт «мышь с поднятыми крыльями»: кончики крыльев выше головы."""
    image = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.polygon([(4, 20), (12, 8), (20, 30)], fill=(60, 40, 90, 255))
    draw.polygon([(92, 20), (84, 8), (76, 30)], fill=(60, 40, 90, 255))
    draw.ellipse((36, 24, 60, 56), fill=(40, 32, 60, 255))
    return image


class MetricsTests(unittest.TestCase):
    """Посадка по bounding box спрайта мыши (задача 22)."""

    def setUp(self) -> None:
        self.metrics = metrics_from_image(make_bat_sprite())

    def test_metrics_find_bbox_and_head(self) -> None:
        metrics = self.metrics
        self.assertIsNotNone(metrics)
        self.assertEqual(metrics.size, (96, 96))
        self.assertEqual(metrics.bbox[1], 8, "bbox начинается с кончика крыла")
        self.assertGreaterEqual(metrics.head_top, 24,
                                "макушка — голова в центральной полосе, не крыло")
        self.assertGreater(metrics.neck, metrics.head_top)
        self.assertGreater(metrics.head_above, 0.0)

    def test_head_top_ignores_raised_wings(self) -> None:
        """Если крылья опустить, макушка не меняется (ищем в центре bbox)."""
        without_wings = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ImageDraw.Draw(without_wings).ellipse((36, 24, 60, 56),
                                              fill=(40, 32, 60, 255))
        flat = metrics_from_image(without_wings)
        self.assertAlmostEqual(flat.head_top, self.metrics.head_top)

    def test_hat_sits_on_the_head_not_on_the_wing_tips(self) -> None:
        size = (40, 16)
        offset = placement_offset(size, ANCHOR_HEAD, self.metrics)
        bottom = offset + size[1] / 2.0
        expected = -(self.metrics.head_above - config.ACCESSORY_HAT_OVERLAP)
        self.assertAlmostEqual(bottom, expected, places=3)
        # низ шляпы ниже кончика крыла (по картинке), иначе шляпа «в воздухе»
        self.assertGreater(bottom, -self.metrics.center_y + self.metrics.bbox[1])

    def test_bow_sits_on_the_neck(self) -> None:
        offset = placement_offset((30, 20), ANCHOR_NECK, self.metrics)
        self.assertAlmostEqual(offset, -self.metrics.neck_above, places=3)
        # шея ниже макушки: смещение меньше по модулю, то есть ниже на экране
        self.assertGreater(offset, -self.metrics.head_above)

    def test_without_metrics_the_old_rule_works(self) -> None:
        offset = placement_offset((40, 20), ANCHOR_HEAD, None)
        self.assertAlmostEqual(offset, -config.ACCESSORY_HEAD_TOP - 10.0)

    def test_placement_comes_from_the_file_name(self) -> None:
        self.assertEqual(placement_for("hat"), ANCHOR_HEAD)
        self.assertEqual(placement_for("crown"), ANCHOR_HEAD)
        self.assertEqual(placement_for("bow"), ANCHOR_NECK)
        self.assertEqual(placement_for("scarf"), ANCHOR_NECK)
        self.assertEqual(placement_for("моя_шапка"), ANCHOR_HEAD)
        self.assertEqual(placement_for(None), ANCHOR_HEAD)

    def test_load_uses_metrics_when_they_are_given(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        make_hat(path / "hat.png", size=(200, 200), box=(20, 20, 180, 120))
        make_hat(path / "bow.png", size=(200, 200), box=(20, 20, 180, 120))
        plain = load("hat", path)
        fitted = load("hat", path, metrics=self.metrics)
        self.assertGreater(fitted.offset_y, plain.offset_y,
                           "с геометрией спрайта шляпа садится ниже «в воздухе»")
        bow = load("bow", path, metrics=self.metrics)
        self.assertEqual(bow.placement, ANCHOR_NECK)
        self.assertAlmostEqual(bow.anchor(10.0, 20.0)[1],
                               20.0 - self.metrics.neck_above)

    def test_random_picture_still_gives_metrics(self) -> None:
        """Даже простой квадрат даёт осмысленную геометрию."""
        square = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        ImageDraw.Draw(square).rectangle((5, 5, 34, 34), fill=(1, 2, 3, 255))
        metrics = metrics_from_image(square)
        self.assertEqual(metrics.bbox, (5, 5, 35, 35))
        self.assertAlmostEqual(metrics.head_top, 5.0, places=3)

    def test_empty_picture_has_no_metrics(self) -> None:
        blank = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        self.assertIsNone(metrics_from_image(blank))
        self.assertIsNone(accessories.bat_metrics(None))


class AccessorySizeTests(unittest.TestCase):
    """Задача 24: аксессуар не больше 35 % ширины мыши и садится по голове."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.metrics = metrics_from_image(make_bat_sprite())

    def test_limit_is_thirty_five_percent_of_the_visible_width(self) -> None:
        width = self.metrics.bbox[2] - self.metrics.bbox[0]
        allowed = width * config.ACCESSORY_MAX_WIDTH_FRACTION
        self.assertLessEqual(accessories.size_limit(self.metrics)[0],
                             allowed + 0.5)

    def test_limit_without_metrics_is_the_old_constant(self) -> None:
        self.assertEqual(accessories.size_limit(None), config.ACCESSORY_MAX_SIZE)

    def test_explicit_max_size_wins(self) -> None:
        self.assertEqual(accessories.size_limit(self.metrics, (12, 9)), (12, 9))

    def test_loaded_hat_is_small_enough(self) -> None:
        """Шляпа на мыши 96×96 выходит ~31×24, а не 52×40."""
        make_hat(self.dir / "hat.png", size=(300, 300), box=(10, 10, 290, 200))
        skin = load("hat", self.dir, metrics=self.metrics)
        width = self.metrics.bbox[2] - self.metrics.bbox[0]
        self.assertLessEqual(skin.size[0], width * config.ACCESSORY_MAX_WIDTH_FRACTION + 0.5)
        self.assertLess(skin.size[0], config.ACCESSORY_MAX_SIZE[0])

    def test_head_center_is_measured_by_bbox(self) -> None:
        """Голова сдвинута влево — середина головы тоже слева."""
        shifted = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ImageDraw.Draw(shifted).ellipse((10, 20, 40, 60), fill=(40, 32, 60, 255))
        metrics = metrics_from_image(shifted)
        self.assertLess(metrics.head_center_x, metrics.center_x)
        self.assertLess(metrics.head_shift_x, 0.0)

    def test_hat_follows_the_head_horizontally(self) -> None:
        make_hat(self.dir / "hat.png", size=(120, 120), box=(30, 40, 90, 100))
        shifted = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ImageDraw.Draw(shifted).ellipse((10, 20, 40, 60), fill=(40, 32, 60, 255))
        metrics = metrics_from_image(shifted)
        skin = load("hat", self.dir, metrics=metrics)
        self.assertLess(skin.offset_x, 0.0, "шляпа должна сдвинуться к голове")
        center_x, _y = skin.anchor(100.0, 100.0, facing_left=True)
        self.assertLess(center_x, 100.0)

    def test_horizontal_offset_mirrors_with_the_sprite(self) -> None:
        make_hat(self.dir / "hat.png", size=(120, 120), box=(30, 40, 90, 100))
        shifted = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ImageDraw.Draw(shifted).ellipse((10, 20, 40, 60), fill=(40, 32, 60, 255))
        skin = load("hat", self.dir, metrics=metrics_from_image(shifted))
        left_side, _y = skin.anchor(100.0, 100.0, facing_left=True)
        right_side, _y = skin.anchor(100.0, 100.0, facing_left=False)
        self.assertAlmostEqual(left_side - 100.0, -(right_side - 100.0), places=3)


class BowSizeTests(unittest.TestCase):
    """Задача 25: бант — жёстко не больше 20×20 px, без процентов."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.metrics = metrics_from_image(make_bat_sprite())

    def test_bow_limit_is_twenty_pixels(self) -> None:
        self.assertEqual(accessories.size_limit(self.metrics, name="bow"), (20, 20))
        self.assertEqual(config.ACCESSORY_MAX_SIZES["bow"], (20, 20))

    def test_bow_limit_does_not_depend_on_the_sprite(self) -> None:
        """Не проценты: и без метрик мыши предел тот же — 20×20."""
        self.assertEqual(accessories.size_limit(None, name="bow"), (20, 20))

    def test_explicit_max_size_still_wins(self) -> None:
        self.assertEqual(accessories.size_limit(self.metrics, (12, 9), "bow"),
                         (12, 9))

    def test_hat_is_not_limited_by_the_bow_rule(self) -> None:
        self.assertGreater(accessories.size_limit(self.metrics, name="hat")[0], 20)

    def test_loaded_bow_is_not_bigger_than_twenty(self) -> None:
        make_hat(self.dir / "bow.png", size=(300, 300), box=(10, 10, 290, 290))
        skin = load("bow", self.dir, metrics=self.metrics)
        self.assertIsNotNone(skin)
        self.assertLessEqual(max(skin.size), 20)
        self.assertEqual(skin.size, (20, 20), "квадратный бант вписан целиком")

    def test_bow_keeps_its_proportions(self) -> None:
        make_hat(self.dir / "bow.png", size=(400, 400), box=(0, 0, 400, 100))
        skin = load("bow", self.dir, metrics=self.metrics)
        width, height = skin.size
        self.assertLessEqual(max(skin.size), 20)
        self.assertAlmostEqual(width / height, 4.0, delta=0.4)

    def test_bow_hint_mentions_the_hard_limit(self) -> None:
        self.assertIn("20x20", accessories.limit_hint("bow"))
        self.assertIn("35", accessories.limit_hint("hat"))


class BowOnTheMuzzleBottomTests(unittest.TestCase):
    """Задача 26: бант привязан к НИЗУ рамки мордочки, а не «к шее в воздухе».

    Заказчик писал, что «бант всё ещё не на месте»: прежняя доля 0.30 от высоты
    bbox ставила его на уровень рта (на саму мордочку).
    """

    def setUp(self) -> None:
        self.metrics = metrics_from_image(make_bat_sprite())

    def test_metrics_expose_the_muzzle_bottom(self) -> None:
        self.assertAlmostEqual(self.metrics.muzzle_bottom, self.metrics.neck)
        self.assertGreater(self.metrics.muzzle_bottom, self.metrics.head_top)
        top, bottom = self.metrics.head_box
        self.assertAlmostEqual(top, self.metrics.head_top)
        self.assertAlmostEqual(bottom, self.metrics.muzzle_bottom)

    def test_bow_center_sits_on_the_bottom_of_the_muzzle(self) -> None:
        size = (20, 20)
        offset = placement_offset(size, ANCHOR_NECK, self.metrics)
        center_y = self.metrics.center_y + offset
        self.assertAlmostEqual(center_y, self.metrics.muzzle_bottom, places=3,
                               msg="центр банта — низ рамки мордочки")

    def test_bow_is_lower_than_the_old_neck_rule(self) -> None:
        old_neck = (self.metrics.head_top
                    + 0.30 * (self.metrics.bbox[3] - self.metrics.bbox[1]))
        self.assertGreater(self.metrics.muzzle_bottom, old_neck,
                           "бант больше не лежит на самой мордочке")

    def test_wings_above_the_head_do_not_move_the_muzzle(self) -> None:
        """Считаем от макушки: кончики крыльев над головой не сдвигают бант."""
        without_wings = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        ImageDraw.Draw(without_wings).ellipse((36, 24, 60, 56),
                                              fill=(40, 32, 60, 255))
        flat = metrics_from_image(without_wings)
        self.assertAlmostEqual(flat.muzzle_bottom, self.metrics.muzzle_bottom,
                               places=3)

    def test_bow_frame_uses_the_muzzle_bottom(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        make_hat(path / "bow.png", size=(120, 120), box=(30, 40, 90, 100))
        skin = load("bow", path, metrics=self.metrics)
        center_y = skin.anchor(200.0, 150.0)[1]
        self.assertAlmostEqual(center_y, 150.0 - self.metrics.neck_above, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
