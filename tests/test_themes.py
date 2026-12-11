# -*- coding: utf-8 -*-
"""Тесты праздничных тем: PNG-ресурсы, заглушки, полосы декора, кадр оверлея.

Окна не нужны: проверяется картинка, которую собирает Pillow, и кадр, который
получает `UpdateLayeredWindow`. PNG-ресурсы подкладываются во временную папку,
поэтому тесты не зависят от того, положил ли Заказчик свои картинки.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import themes                                    # noqa: E402
from bat.settings import (                                # noqa: E402
    THEME_CHOICES, THEME_HALLOWEEN, THEME_LABELS, THEME_MARCH8, THEME_NEWYEAR,
    THEME_NONE, Settings, normalize_theme,
)
from bat.sprites import frame_from_image                   # noqa: E402
from bat.themes import (                                  # noqa: E402
    FLOWER_FILES, FLOWER_SIZE, FlowerGarden, GARLAND_FILE, SNOW_FILE,
    SPRUCE_FILE, WEB_FILE, band_tile, band_tile_width, build_frame, draw_halloween,
    draw_march8, draw_newyear, draw_theme, hue_shift, load_flower_frames,
    load_resource, make_garden, missing_resources, placeholder_garland,
    placeholder_spruce, placeholder_web, theme_keys, theme_label, tint_frames,
)

WIDTH, HEIGHT = 480, 320


def alpha_at(image, x: int, y: int) -> int:
    return image.convert("RGBA").getpixel((x, y))[3]


def count_visible(image, box=None) -> int:
    """Сколько пикселей в области вообще что-то рисуют (альфа > 8)."""
    alpha = image.convert("RGBA").getchannel("A")
    if box is not None:
        alpha = alpha.crop(box)
    histogram = alpha.histogram()
    return sum(histogram[9:])


def count_pixels(image, box=None, predicate=None) -> int:
    """Сколько пикселей в области подходят под условие.

    Считается через `Image.getcolors`, а не `getdata`: в Pillow 13 `getdata`
    объявлен устаревшим (удалят в Pillow 14).
    """
    rgba = image.convert("RGBA")
    if box is not None:
        rgba = rgba.crop(box)
    colors = rgba.getcolors(maxcolors=1 << 24) or []
    if predicate is None:
        return sum(count for count, _color in colors)
    return sum(count for count, color in colors if predicate(color))


class ThemeRegistryTests(unittest.TestCase):
    def test_keys_match_settings(self) -> None:
        self.assertEqual(theme_keys(), THEME_CHOICES)

    def test_labels(self) -> None:
        self.assertEqual(theme_label(THEME_HALLOWEEN), THEME_LABELS[THEME_HALLOWEEN])
        self.assertEqual(theme_label("Хэллоуин"), "Хэллоуин")
        self.assertEqual(theme_label("8 Марта"), "8 Марта")
        self.assertEqual(theme_label("что-то ещё"), THEME_LABELS[THEME_NONE])

    def test_march8_theme_is_available(self) -> None:
        self.assertIn(THEME_MARCH8, THEME_CHOICES)
        self.assertEqual(THEME_LABELS[THEME_MARCH8], "8 Марта")

    def test_theme_setting_is_normalized(self) -> None:
        self.assertEqual(Settings(theme="Новый год").sanitize().theme, THEME_NEWYEAR)
        self.assertEqual(Settings(theme="8 Марта").sanitize().theme, THEME_MARCH8)
        self.assertEqual(Settings(theme="хаос").sanitize().theme, THEME_NONE)
        self.assertEqual(Settings().theme, THEME_NONE)

    def test_theme_roundtrip_in_file(self) -> None:
        settings = Settings(theme=THEME_MARCH8)
        self.assertEqual(Settings.from_dict(settings.to_dict()).theme, THEME_MARCH8)


class ResourceTests(unittest.TestCase):
    """Папка `assets\themes`: чтение PNG и подсказка, чего не хватает."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, name: str, size: tuple[int, int],
             color: tuple[int, int, int, int]) -> Path:
        path = self.dir / name
        Image.new("RGBA", size, color).save(path)
        return path

    def test_no_resources_means_all_names_missing(self) -> None:
        self.assertEqual(missing_resources(THEME_HALLOWEEN, self.dir), (WEB_FILE,))
        self.assertEqual(missing_resources(THEME_NEWYEAR, self.dir),
                         (GARLAND_FILE, SPRUCE_FILE, SNOW_FILE))
        self.assertEqual(missing_resources(THEME_MARCH8, self.dir), FLOWER_FILES)
        self.assertEqual(missing_resources(THEME_NONE, self.dir), ())

    def test_resources_found_after_adding_files(self) -> None:
        self._png(WEB_FILE, (64, 64), (255, 0, 0, 255))
        self._png(GARLAND_FILE, (128, 32), (0, 255, 0, 255))
        self.assertEqual(missing_resources(THEME_HALLOWEEN, self.dir), ())
        self.assertEqual(missing_resources(THEME_NEWYEAR, self.dir),
                         (SPRUCE_FILE, SNOW_FILE))

    def test_load_resource_reads_png_and_ignores_absent(self) -> None:
        self._png(WEB_FILE, (40, 60), (10, 20, 30, 255))
        image = load_resource(WEB_FILE, self.dir)
        self.assertIsNotNone(image)
        self.assertEqual(image.size, (40, 60))
        self.assertEqual(image.mode, "RGBA")
        self.assertIsNone(load_resource(SNOW_FILE, self.dir))

    def test_broken_png_falls_back_to_placeholder(self) -> None:
        (self.dir / WEB_FILE).write_bytes(b"not a png")
        image = draw_halloween(WIDTH, HEIGHT, path=self.dir)
        self.assertEqual(image.size, (WIDTH, HEIGHT))
        self.assertGreater(count_visible(image), 500, "заглушка должна рисоваться")


class BandTests(unittest.TestCase):
    """Полосы декора: масштаб без растягивания и тайлинг стык в стык (задача 21)."""

    def test_band_tile_keeps_proportions(self) -> None:
        source = Image.new("RGBA", (200, 40), (255, 0, 0, 255))
        tile = band_tile(source, 100)
        self.assertEqual(tile.size, (500, 100))
        self.assertAlmostEqual(tile.width / tile.height, 200 / 40, delta=0.01)

    def test_band_tile_width_keeps_proportions(self) -> None:
        source = Image.new("RGBA", (100, 200), (0, 255, 0, 255))
        tile = band_tile_width(source, 50)
        self.assertEqual(tile.size, (50, 100))

    def test_band_side_is_limited(self) -> None:
        self.assertEqual(themes.band_side(1080, 0.16), 173)
        self.assertGreaterEqual(themes.band_side(120, 0.16), themes.BAND_MIN)
        self.assertLessEqual(themes.band_side(10000, 0.9),
                             int(10000 * themes.BAND_MAX_FRACTION))

    def test_tile_band_repeats_edge_to_edge(self) -> None:
        """Копии идут ровно вплотную: шаг равен ширине тайла, швов нет."""
        canvas = Image.new("RGBA", (300, 60), (0, 0, 0, 0))
        tile = Image.new("RGBA", (100, 40), (255, 0, 0, 255))
        copies = themes.tile_band(canvas, tile, base_y=10)
        self.assertEqual(copies, 3)
        for x in (0, 100, 200):
            self.assertEqual(alpha_at(canvas, x, 20), 255)
        # выше и ниже тайла полотно прозрачное — значит полоса не «поехала»
        self.assertEqual(alpha_at(canvas, 50, 5), 0)
        self.assertEqual(alpha_at(canvas, 50, 55), 0)

    def test_tile_band_crops_wide_tile_instead_of_stretching(self) -> None:
        canvas = Image.new("RGBA", (120, 40), (0, 0, 0, 0))
        tile = Image.new("RGBA", (200, 40), (0, 255, 0, 255))
        copies = themes.tile_band(canvas, tile, base_y=0)
        self.assertEqual(copies, 1, "широкий тайл просто обрезается")
        self.assertEqual(alpha_at(canvas, 119, 10), 255)


class PlaceholderTests(unittest.TestCase):
    def test_placeholder_web_is_transparent_and_drawn(self) -> None:
        image = placeholder_web()
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(alpha_at(image, image.width - 1, image.height - 1), 0)
        self.assertGreater(count_visible(image), 100)

    def test_placeholder_garland_has_lamps(self) -> None:
        image = placeholder_garland()
        self.assertEqual(image.mode, "RGBA")
        self.assertGreater(count_visible(image), 100)
        colors = image.convert("RGB").getcolors(maxcolors=1 << 20) or []
        self.assertGreater(len(colors), 1, "в заглушке должны быть цветные лампочки")

    def test_placeholder_spruce_is_green(self) -> None:
        image = placeholder_spruce()
        self.assertEqual(image.mode, "RGBA")
        self.assertGreater(count_visible(image), 100)
        green = count_pixels(
            image, predicate=lambda color: color[3] > 100 and color[1] > color[0]
        )
        self.assertGreater(green, 500, "ветвь должна быть зелёной")


class HalloweenTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_webs_sit_in_the_top_corners(self) -> None:
        """Задача 21: паутина в двух верхних углах, нижние остаются пустыми."""
        image = draw_halloween(WIDTH, HEIGHT, path=self.dir)
        self.assertEqual(image.size, (WIDTH, HEIGHT))
        quadrants = {
            "верх-лево": (0, 0, WIDTH // 2, HEIGHT // 2),
            "верх-право": (WIDTH // 2, 0, WIDTH, HEIGHT // 2),
        }
        for name, box in quadrants.items():
            self.assertGreater(count_visible(image, box=box), 100,
                               f"паутины нет в углу: {name}")
        for name, box in {"низ-лево": (0, HEIGHT // 2, WIDTH // 2, HEIGHT),
                          "низ-право": (WIDTH // 2, HEIGHT // 2, WIDTH, HEIGHT)}.items():
            self.assertEqual(count_visible(image, box=box), 0,
                             f"в нижнем углу паутины быть не должно: {name}")
        self.assertEqual(alpha_at(image, WIDTH // 2, HEIGHT // 2), 0,
                         "в центре паутины быть не должно")

    def test_custom_web_png_is_used(self) -> None:
        Image.new("RGBA", (100, 100), (255, 0, 0, 255)).save(self.dir / WEB_FILE)
        image = draw_halloween(WIDTH, HEIGHT, path=self.dir)
        corner = image.convert("RGBA").getpixel((5, 5))
        self.assertGreater(corner[3], 200, "угол должен быть взят из web.png")
        self.assertGreater(corner[0], 200)


class NewYearTests(unittest.TestCase):
    """Гирлянда сверху, еловая ветвь снизу (тайлинг стык в стык), панель задач цела."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.image = draw_newyear(WIDTH, HEIGHT, path=self.dir)
        self.band = themes.band_side(HEIGHT, themes.GARLAND_BAND_FRACTION)
        self.spruce_band = themes.band_side(HEIGHT, themes.SPRUCE_BAND_FRACTION)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_garland_hangs_on_top(self) -> None:
        top = count_visible(self.image,
                            box=(0, 0, WIDTH, self.band + int(self.band * 0.5)))
        self.assertGreater(top, 200, "гирлянда должна быть сверху")

    def test_spruce_is_at_the_bottom(self) -> None:
        reserve = themes.TASKBAR_RESERVE
        bottom = count_visible(
            self.image,
            box=(0, HEIGHT - reserve - 2 * self.spruce_band, WIDTH, HEIGHT - reserve),
        )
        self.assertGreater(bottom, 200, "еловая ветвь должна быть снизу")

    def test_middle_stays_empty(self) -> None:
        """Ни гирлянда, ни ветвь не залезают в середину экрана."""
        middle = count_visible(
            self.image,
            box=(0, self.band * 2 + 10, WIDTH, HEIGHT - themes.TASKBAR_RESERVE
                 - 3 * self.spruce_band),
        )
        self.assertEqual(middle, 0)

    def test_taskbar_area_stays_clear(self) -> None:
        reserve = themes.TASKBAR_RESERVE
        self.assertEqual(
            count_visible(self.image, box=(0, HEIGHT - reserve, WIDTH, HEIGHT)), 0,
            "низ не должен закрывать панель задач",
        )

    def test_custom_garland_png_is_used(self) -> None:
        Image.new("RGBA", (200, 40), (255, 40, 40, 255)).save(self.dir / GARLAND_FILE)
        image = draw_newyear(WIDTH, HEIGHT, path=self.dir)
        red = count_pixels(
            image, box=(0, 0, WIDTH, self.band * 2),
            predicate=lambda color: (color[3] > 100 and color[0] > 200
                                     and color[1] < 90),
        )
        self.assertGreater(red, 500, "сверху должна быть картинка Заказчика")

    def test_custom_spruce_png_is_used(self) -> None:
        Image.new("RGBA", (160, 40), (20, 200, 40, 255)).save(self.dir / SPRUCE_FILE)
        image = draw_newyear(WIDTH, HEIGHT, path=self.dir)
        box = (0, HEIGHT - themes.TASKBAR_RESERVE - 2 * self.spruce_band,
               WIDTH, HEIGHT - themes.TASKBAR_RESERVE)
        green = count_pixels(
            image, box=box,
            predicate=lambda color: (color[3] > 100 and color[1] > 150
                                     and color[0] < 90),
        )
        self.assertGreater(green, 500, "снизу должна быть картинка Заказчика")

    def test_garland_is_tiled_across_the_whole_width(self) -> None:
        """Узкая полоса повторяется стык в стык — от левого края до правого."""
        Image.new("RGBA", (60, 40), (255, 40, 40, 255)).save(self.dir / GARLAND_FILE)
        image = draw_newyear(WIDTH, HEIGHT, path=self.dir)
        for x in (0, WIDTH // 2, WIDTH - 1):
            self.assertGreater(alpha_at(image, x, 2), 200,
                               f"полосы нет в точке x={x}: тайлинг не закрыл ширину")

    def test_garland_is_not_stretched(self) -> None:
        """Широкая картинка остаётся широкой: масштаб одинаковый по обеим осям."""
        source = Image.new("RGBA", (600, 30), (0, 255, 0, 255))
        tile = band_tile(source, self.band)
        self.assertAlmostEqual(tile.width / tile.height, 600 / 30, delta=0.2)
        self.assertLessEqual(tile.height, themes.band_side(HEIGHT, 1.0))

    def test_snow_png_is_scattered(self) -> None:
        Image.new("RGBA", (32, 32), (255, 255, 255, 255)).save(self.dir / SNOW_FILE)
        with_snow = draw_newyear(WIDTH, HEIGHT, path=self.dir)
        self.assertGreater(
            count_visible(with_snow, box=(0, 80, WIDTH, HEIGHT - 200)), 0,
            "снежинки должны быть и в середине экрана",
        )

    def test_drawing_is_deterministic(self) -> None:
        Image.new("RGBA", (32, 32), (255, 255, 255, 255)).save(self.dir / SNOW_FILE)
        first = draw_newyear(WIDTH, HEIGHT, path=self.dir).tobytes()
        second = draw_newyear(WIDTH, HEIGHT, path=self.dir).tobytes()
        self.assertEqual(first, second)


def make_flower_png(path: Path, box: tuple[int, int, int, int],
                    size: int = 60) -> Path:
    """Кадр «цветка»: непрозрачный эллипс на прозрачном полотне."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse(box, fill=(240, 90, 140, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    return path


def make_flower_series(folder: Path) -> Path:
    """Кладёт четыре кадра распускания в `themes\\flowers` (бутон меньше цветка)."""
    boxes = ((20, 22, 40, 46), (16, 18, 44, 48), (10, 12, 50, 52), (4, 6, 56, 58))
    for name, box in zip(FLOWER_FILES, boxes):
        make_flower_png(folder / name, box)
    return folder


class March8FlowerTests(unittest.TestCase):
    """Тема «8 Марта»: цветок распускается сам (задача 24).

    Статичного полотна у темы нет: `draw_march8` возвращает `None`, а цветы
    рисуются отдельными маленькими окнами. Здесь проверяются серия кадров,
    оттенок и поведение сада.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        make_flower_series(self.dir)

    def test_series_is_loaded_into_the_flower_canvas(self) -> None:
        frames = load_flower_frames(self.dir)
        self.assertEqual(len(frames), len(FLOWER_FILES))
        for image in frames:
            self.assertEqual(image.size, (FLOWER_SIZE, FLOWER_SIZE))
            self.assertEqual(image.mode, "RGBA")
            self.assertGreater(count_visible(image), 10)

    def test_closed_bud_is_smaller_than_the_open_flower(self) -> None:
        frames = load_flower_frames(self.dir)
        self.assertLess(count_visible(frames[0]), count_visible(frames[3]))

    def test_missing_series_gives_empty_list_and_no_crash(self) -> None:
        empty = self.dir / "empty"
        self.assertEqual(load_flower_frames(empty), [])
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=empty)
        self.assertFalse(garden.available)
        garden.tick(30.0)
        self.assertEqual(garden.count, 0, "без картинок цветы не появляются")

    def test_theme_has_no_static_canvas(self) -> None:
        """Задача 24: статичного декора у «8 Марта» больше нет."""
        self.assertIsNone(draw_march8(WIDTH, HEIGHT, path=self.dir))
        self.assertIsNone(draw_theme(THEME_MARCH8, WIDTH, HEIGHT, path=self.dir))

    def test_hue_shift_keeps_alpha_and_zero_shift_changes_nothing(self) -> None:
        source = Image.new("RGBA", (20, 20), (240, 90, 140, 200))
        same = hue_shift(source, 0.0)
        self.assertEqual(same.tobytes(), source.tobytes())
        shifted = hue_shift(source, 0.5)
        self.assertEqual(shifted.getchannel("A").tobytes(),
                         source.getchannel("A").tobytes(), "альфа не меняется")
        self.assertNotEqual(shifted.convert("RGB").tobytes(),
                            source.convert("RGB").tobytes(),
                            "оттенок должен измениться")

    def test_all_four_frames_get_the_same_tint(self) -> None:
        """Цветок не меняет цвет в процессе распускания (00 → 03)."""
        frames = load_flower_frames(self.dir)
        tinted = tint_frames(frames, 0.5)
        for original, colored in zip(frames, tinted):
            expected = hue_shift(original, 0.5)
            self.assertEqual(colored.tobytes(), expected.tobytes())

    def test_garden_flowers_frames_match_their_hue(self) -> None:
        """У одного цветка все кадры покрашены ОДНИМ оттенком."""
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(3))
        flower = garden.spawn()
        self.assertIsNotNone(flower)
        expected = tint_frames(garden.frames, flower.hue)
        for frame, image in zip(flower.frames, expected):
            self.assertEqual(frame.pixels, frame_from_image(image).pixels)

    def test_flower_is_spawned_already_colored(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(4))
        flower = garden.spawn()
        plain = frame_from_image(load_flower_frames(self.dir)[0])
        self.assertNotEqual(flower.frames[0].pixels, plain.pixels,
                            "цветок появляется уже окрашенным")

    def test_frame_index_goes_from_bud_to_open(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(5))
        flower = garden.spawn()
        seen = []
        for _ in range(int((flower.bloom_time + 0.05) / 0.1)):
            seen.append(flower.frame_index())
            flower.elapsed += 0.1
        self.assertEqual(seen[0], 0, "сначала закрытый бутон")
        self.assertIn(3, seen, "цветок должен раскрыться до конца")
        self.assertEqual(seen, sorted(seen), "кадры идут по порядку")

    def test_flowers_appear_every_five_to_ten_seconds(self) -> None:
        """Между появлениями цветов проходит 5–10 секунд (задание Заказчика)."""
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(6))
        moments: list[float] = []
        clock = [0.0]
        original = garden.spawn

        def spy():
            flower = original()
            if flower is not None:
                moments.append(round(clock[0], 1))
            return flower

        garden.spawn = spy
        step = 0.1
        while clock[0] < 120.0:
            garden.tick(step)
            clock[0] += step
        gaps = [round(b - a, 1) for a, b in zip(moments, moments[1:])]
        self.assertGreaterEqual(len(gaps), 5)
        for gap in gaps:
            self.assertGreaterEqual(gap, themes.FLOWER_SPAWN_MIN - 1.0)
            self.assertLessEqual(gap, themes.FLOWER_SPAWN_MAX + 1.0)

    def test_spawn_interval_is_between_five_and_ten_seconds(self) -> None:
        """Таймер сада настраивается на 5–10 секунд (задание Заказчика)."""
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(13))
        for _ in range(20):
            garden.timer = 0.0
            garden.tick(0.01)
            self.assertGreaterEqual(garden.timer, themes.FLOWER_SPAWN_MIN)
            self.assertLessEqual(garden.timer, themes.FLOWER_SPAWN_MAX)
            garden.clear()

    def test_flower_appears_inside_the_screen(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(7))
        for _ in range(6):
            garden.clear()                     # иначе упрёмся в FLOWER_MAX
            flower = garden.spawn()
            self.assertIsNotNone(flower)
            self.assertGreater(flower.x, FLOWER_SIZE / 2)
            self.assertLess(flower.x, WIDTH - FLOWER_SIZE / 2)
            self.assertGreater(flower.y, FLOWER_SIZE / 2)
            self.assertLess(flower.y, HEIGHT - FLOWER_SIZE / 2)

    def test_flowers_disappear_after_their_life(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(8))
        flower = garden.spawn()
        self.assertEqual(garden.count, 1)
        garden.tick(flower.life + 0.1)
        self.assertNotIn(flower, garden.flowers, "отцветший цветок убирается")

    def test_garden_keeps_at_most_four_flowers(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(9))
        for _ in range(themes.FLOWER_MAX + 3):
            garden.spawn()
        self.assertEqual(garden.count, themes.FLOWER_MAX)

    def test_placements_give_a_frame_and_a_centre(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(10))
        flower = garden.spawn()
        items = garden.placements()
        self.assertEqual(len(items), 1)
        frame, x, y = items[0]
        self.assertEqual((x, y), (flower.x, flower.y))
        self.assertEqual((frame.width, frame.height), (FLOWER_SIZE, FLOWER_SIZE))

    def test_clear_removes_everything(self) -> None:
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(11))
        garden.spawn()
        garden.clear()
        self.assertEqual(garden.count, 0)
        self.assertEqual(garden.placements(), [])

    def test_garden_is_deterministic_for_the_same_seed(self) -> None:
        spots = []
        for _ in range(2):
            garden = FlowerGarden(bounds=(0, 0, WIDTH, HEIGHT),
                                  rng=random.Random(12),
                                  frames=load_flower_frames(self.dir),
                                  size=FLOWER_SIZE)
            garden.tick(themes.FLOWER_FIRST_DELAY + 0.1)
            spots.append([(round(f.x), round(f.y), round(f.hue, 3))
                          for f in garden.flowers])
        self.assertEqual(spots[0], spots[1])


class FlowerScaleTests(unittest.TestCase):
    """Задача 27: размер цветка считает ЕДИНСТВЕННЫЙ ползунок «Масштаб декораций».

    1.0 — нормальный цветок 56×56 (а не микроскопический, как было до задачи 26),
    0.5 — вдвое мельче, 2.0 — вдвое крупнее, ниже 16 px не опускаемся.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        make_flower_series(self.dir)

    def test_full_scale_is_the_native_size(self) -> None:
        self.assertEqual(themes.flower_size(1.0), FLOWER_SIZE)

    def test_half_scale_is_half_the_canvas(self) -> None:
        self.assertEqual(themes.flower_size(0.5), FLOWER_SIZE // 2)

    def test_double_scale_is_twice_the_canvas(self) -> None:
        self.assertEqual(themes.flower_size(2.0), FLOWER_SIZE * 2)

    def test_smaller_scale_gives_a_smaller_canvas(self) -> None:
        self.assertLess(themes.flower_size(0.5), themes.flower_size(1.0))
        self.assertLess(themes.flower_size(0.1), themes.flower_size(0.5))

    def test_scale_is_never_zero_or_huge(self) -> None:
        self.assertGreaterEqual(themes.flower_size(0.0), themes.FLOWER_MIN_PIXELS)
        self.assertLessEqual(themes.flower_size(5.0), themes.FLOWER_MAX_PIXELS)

    def test_broken_scale_falls_back_to_the_native_size(self) -> None:
        self.assertEqual(themes.flower_size("чепуха"), FLOWER_SIZE)
        self.assertEqual(themes.flower_size(None), FLOWER_SIZE)

    def test_garden_frames_follow_the_scale(self) -> None:
        size = themes.flower_size(0.5)
        garden = make_garden((0, 0, WIDTH, HEIGHT), path=self.dir,
                             rng=random.Random(21), size=size)
        self.assertTrue(garden.available)
        for image in garden.frames:
            self.assertEqual(image.size, (size, size))
        flower = garden.spawn()
        frame, _x, _y = garden.placements()[0]
        self.assertEqual((frame.width, frame.height), (size, size))
        self.assertEqual(flower.frames[0].width, size)

    def test_settings_scale_flows_into_the_flower_size(self) -> None:
        """`settings.decor_scale` (0.1…2.0) даёт размер полотна цветка."""
        small = Settings(decor_scale=0.5)
        large = Settings(decor_scale=2.0)
        self.assertLess(themes.flower_size(small.decor_scale),
                        themes.flower_size(large.decor_scale))
        self.assertEqual(themes.flower_size(small.decor_scale), FLOWER_SIZE // 2)
        self.assertEqual(themes.flower_size(large.decor_scale), FLOWER_SIZE * 2)

    def test_default_settings_give_a_normal_flower(self) -> None:
        """Задача 27: при ползунке 1.0 цветок нормальный 56×56, не микроскоп."""
        settings = Settings()
        self.assertAlmostEqual(settings.decor_scale, 1.0)
        self.assertEqual(themes.flower_size(settings.decor_scale), FLOWER_SIZE)

    def test_smallest_scale_is_still_visible(self) -> None:
        """Даже на самом мелком масштабе цветок не превращается в точку."""
        self.assertEqual(themes.flower_size(0.1), themes.FLOWER_MIN_PIXELS)
        self.assertGreaterEqual(themes.flower_size(0.1), 16)

class FrameTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_none_theme_has_no_frame(self) -> None:
        self.assertIsNone(draw_theme(THEME_NONE, WIDTH, HEIGHT))
        self.assertIsNone(build_frame(THEME_NONE, WIDTH, HEIGHT))
        self.assertIsNone(draw_theme("чепуха", WIDTH, HEIGHT))

    def test_zero_size_is_ignored(self) -> None:
        self.assertIsNone(draw_theme(THEME_HALLOWEEN, 0, HEIGHT))

    def test_frame_size_matches_screen(self) -> None:
        frame = build_frame(THEME_NEWYEAR, WIDTH, HEIGHT, path=self.dir)
        self.assertIsNotNone(frame)
        self.assertEqual((frame.width, frame.height), (WIDTH, HEIGHT))
        self.assertEqual(len(frame.pixels), WIDTH * HEIGHT * 4)

    def test_frame_is_premultiplied(self) -> None:
        """Прозрачный пиксель обязан быть (0, 0, 0, 0) — иначе окно покажет мусор."""
        frame = build_frame(THEME_HALLOWEEN, WIDTH, HEIGHT, path=self.dir)
        pixels = frame.pixels
        checked = 0
        for index in range(0, len(pixels), 4):
            blue, green, red, alpha = pixels[index:index + 4]
            if alpha == 0:
                self.assertEqual((blue, green, red), (0, 0, 0))
                checked += 1
        self.assertGreater(checked, 1000, "в кадре должны быть прозрачные области")

    def test_all_themes_draw_something(self) -> None:
        """У «Хэллоуина» и «Нового года» есть полотно, у «8 Марта» — живые цветы."""
        for theme in (THEME_HALLOWEEN, THEME_NEWYEAR):
            image = draw_theme(theme, WIDTH, HEIGHT, path=self.dir)
            self.assertIsNotNone(image, theme)
            self.assertGreater(count_visible(image), 100, theme)
        self.assertIsNone(draw_theme(THEME_MARCH8, WIDTH, HEIGHT, path=self.dir),
                          "у «8 Марта» статичного полотна больше нет")


class SettingsThemeTests(unittest.TestCase):
    def test_normalize_accepts_key_and_label(self) -> None:
        self.assertEqual(normalize_theme("halloween"), THEME_HALLOWEEN)
        self.assertEqual(normalize_theme("Новый год"), THEME_NEWYEAR)
        self.assertEqual(normalize_theme("8 Марта"), THEME_MARCH8)
        self.assertEqual(normalize_theme(None), THEME_NONE)

    def test_theme_change_through_update(self) -> None:
        settings = Settings()
        settings.update(theme=THEME_MARCH8)
        self.assertEqual(settings.theme, THEME_MARCH8)
        self.assertEqual(themes.theme_label(settings.theme), "8 Марта")


class DecorScaleAndTaskbarTests(unittest.TestCase):
    """Масштаб декораций и ветвь впритык к панели задач (задача 22)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_band_side_grows_with_scale(self) -> None:
        base = themes.band_side(1080, themes.GARLAND_BAND_FRACTION)
        small = themes.band_side(1080, themes.GARLAND_BAND_FRACTION, 0.5)
        big = themes.band_side(1080, themes.GARLAND_BAND_FRACTION, 1.0)
        self.assertLess(small, base)
        self.assertEqual(big, base, "1.0 — это «как нарисовано»")

    def test_scale_changes_the_picture(self) -> None:
        small = draw_newyear(WIDTH, HEIGHT, path=self.dir, scale=0.2).tobytes()
        big = draw_newyear(WIDTH, HEIGHT, path=self.dir, scale=1.0).tobytes()
        self.assertNotEqual(small, big, "ползунок масштаба должен менять декор")

    def test_spruce_touches_the_taskbar_without_gap(self) -> None:
        """Низ ветви — ровно на границе панели задач: ни зазора, ни накрытия."""
        Image.new("RGBA", (160, 40), (20, 200, 40, 255)).save(self.dir / SPRUCE_FILE)
        taskbar = 40
        image = draw_newyear(WIDTH, HEIGHT, path=self.dir, taskbar=taskbar)
        above = count_visible(image, box=(0, HEIGHT - taskbar - 1, WIDTH, HEIGHT - taskbar))
        self.assertGreater(above, 0, "ветвь должна доходить до панели задач")
        self.assertEqual(
            count_visible(image, box=(0, HEIGHT - taskbar, WIDTH, HEIGHT)), 0,
            "саму панель задач закрывать нельзя",
        )

    def test_transparent_margins_are_trimmed(self) -> None:
        """У PNG с полями полоса берётся по содержимому, а не по полотну."""
        source = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
        ImageDraw.Draw(source).rectangle((0, 30, 199, 69), fill=(0, 255, 0, 255))
        trimmed = themes.trim_alpha(source)
        self.assertEqual(trimmed.size, (200, 40))
        tile = themes.band_tile(trimmed, 40)
        self.assertEqual(tile.height, 40)

    def test_empty_picture_is_returned_as_is(self) -> None:
        blank = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        self.assertEqual(themes.trim_alpha(blank).size, (20, 20))

    def test_default_taskbar_is_the_reserve_constant(self) -> None:
        """Без явной высоты панели работает прежняя константа (тесты, консоль)."""
        default = draw_newyear(WIDTH, HEIGHT, path=self.dir).tobytes()
        explicit = draw_newyear(WIDTH, HEIGHT, path=self.dir,
                                taskbar=themes.TASKBAR_RESERVE).tobytes()
        self.assertEqual(default, explicit)


class DynamicSpruceTests(unittest.TestCase):
    """Задача 23: позиция ветви зависит от `taskbar_height()` и размера экрана."""

    def test_base_y_puts_the_tile_right_on_the_taskbar(self) -> None:
        for height in (320, 720, 1080, 1440):
            for taskbar in (0, 30, 48, 64, 96):
                base = themes.spruce_base_y(height, 120, taskbar)
                self.assertAlmostEqual(base + 120, height - taskbar, places=6)

    def test_base_y_never_goes_negative(self) -> None:
        """Очень большая панель задач не уводит ветвь за верхний край."""
        self.assertEqual(themes.spruce_base_y(200, 150, 300), 0.0)

    def test_default_is_the_reserve_constant(self) -> None:
        self.assertEqual(themes.spruce_base_y(1080, 200),
                         themes.spruce_base_y(1080, 200, themes.TASKBAR_RESERVE))

    def test_different_taskbar_moves_the_branch(self) -> None:
        """Ветвь стоит впритык при ЛЮБОМ размере панели — картинки разные."""
        top = draw_newyear(WIDTH, HEIGHT, taskbar=20)
        tall = draw_newyear(WIDTH, HEIGHT, taskbar=80)
        self.assertNotEqual(top.tobytes(), tall.tobytes())
        self.assertEqual(count_visible(top, box=(0, HEIGHT - 20, WIDTH, HEIGHT)), 0)
        self.assertEqual(count_visible(tall, box=(0, HEIGHT - 80, WIDTH, HEIGHT)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
