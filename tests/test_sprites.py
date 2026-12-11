# -*- coding: utf-8 -*-
"""Тесты спрайтов: серии кадров, размеры и премультипликация BGRA.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config          # noqa: E402
from bat.sprites import (       # noqa: E402
    PLACEHOLDER_SERIES, SpriteLibrary, custom_series_name, fit_to_canvas,
    placeholder_sheet,
)


class SpriteTests(unittest.TestCase):
    """Настоящая папка `assets\\`: свои картинки из `active` + сгенерированные яблоки.

    Задача 21: папка `assets\\bat` удалена, поэтому серии `fly` и `glide` берутся
    из `assets\\custom\\active\\` (кадры Заказчика), а `scared`/`sleep` своей серии
    не имеют — для них библиотека отдаёт свою же серию мыши (абсолютный
    приоритет `active`), а не сгенерированные кадры.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.library = SpriteLibrary.load(config.ASSETS_DIR)

    def test_custom_series_present(self) -> None:
        for name in ("fly", "glide", "apple"):
            self.assertIn(name, self.library.names)

    def test_bat_series_share_one_size(self) -> None:
        sizes = {self.library[name].size for name in ("fly", "glide")}
        self.assertEqual(len(sizes), 1, "у всех серий мыши должен быть один размер")
        width, height = sizes.pop()
        self.assertEqual(width, height)

    def test_bat_size_matches_config(self) -> None:
        self.assertEqual(self.library["fly"].size, (config.BAT_SIZE, config.BAT_SIZE))

    def test_state_without_own_series_uses_custom_bat(self) -> None:
        """`scared`/`sleep` своей серии не имеют — берётся своя серия из `active`."""
        self.assertIn("fly", self.library.custom)
        for state in ("scared", "sleep"):
            sheet = self.library.sheet_for_state(state)
            self.assertIn(sheet.name, self.library.custom, state)
            self.assertFalse(sheet.placeholder, state)

    def test_apple_size_matches_config(self) -> None:
        self.assertEqual(
            self.library["apple"].size, (config.APPLE_SIZE, config.APPLE_SIZE)
        )

    def test_frame_is_premultiplied_bgra(self) -> None:
        frame = self.library["fly"].frame(0)
        self.assertEqual(len(frame.pixels), frame.width * frame.height * 4)
        # полностью прозрачный пиксель в premultiplied BGRA — четыре нуля
        self.assertEqual(frame.pixels[0:4], b"\x00\x00\x00\x00")

    def test_mirrored_frame_differs(self) -> None:
        sheet = self.library["fly"]
        self.assertNotEqual(sheet.frame(0).pixels, sheet.frame(0, mirror=True).pixels)

    def test_frame_index_wraps(self) -> None:
        sheet = self.library["fly"]
        self.assertIs(sheet.frame(len(sheet)), sheet.frame(0))

    def test_removed_generated_folder_is_not_required(self) -> None:
        """`assets\\bat` удалена — библиотека всё равно собирается."""
        self.assertFalse((Path(config.ASSETS_DIR) / "bat").is_dir())
        self.assertFalse(self.library.placeholder)


class CustomSpriteTests(unittest.TestCase):
    """Пайплайн скинов: `assets\\custom\\` заменяет серии и масштабирует LANCZOS."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.custom = Path(self._tmp.name) / "custom"
        self.custom.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, name: str, size: tuple[int, int],
             color: tuple[int, int, int, int] = (200, 60, 90, 255)) -> Path:
        path = self.custom / name
        Image.new("RGBA", size, color).save(path)
        return path

    def _load(self) -> SpriteLibrary:
        return SpriteLibrary.load(config.ASSETS_DIR, custom_dir=self.custom)

    def test_custom_bat_frame_replaces_series_and_is_resized(self) -> None:
        self._png("bat_fly.png", (512, 512))
        library = self._load()
        self.assertIn("fly", library.custom)
        sheet = library["fly"]
        self.assertEqual(len(sheet), 1)
        self.assertEqual(sheet.size, (config.BAT_SIZE, config.BAT_SIZE))
        self.assertEqual(len(sheet.frame(0).pixels),
                         config.BAT_SIZE * config.BAT_SIZE * 4)

    def test_custom_apple_uses_apple_canvas(self) -> None:
        self._png("apple.png", (128, 64))          # не квадрат — вписываем
        library = self._load()
        self.assertEqual(library["apple"].size,
                         (config.APPLE_SIZE, config.APPLE_SIZE))
        self.assertIn("apple", library.custom)

    def test_numbered_custom_frames_make_a_series(self) -> None:
        self._png("bat_glide_00.png", (256, 256), (10, 10, 10, 255))
        self._png("bat_glide_01.png", (256, 256), (240, 240, 240, 255))
        library = self._load()
        self.assertEqual(len(library["glide"]), 2)
        self.assertNotEqual(library["glide"].frame(0).pixels,
                            library["glide"].frame(1).pixels)

    def test_generated_series_stay_when_custom_is_partial(self) -> None:
        """Свои картинки добавляются к сгенерированным, а не стирают их."""
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets"
            (assets / "apple").mkdir(parents=True)
            Image.new("RGBA", (56, 56), (200, 40, 40, 255)).save(
                assets / "apple" / "apple_00.png"
            )
            custom = assets / "custom" / "active"
            custom.mkdir(parents=True)
            Image.new("RGBA", (300, 300), (10, 20, 30, 255)).save(
                custom / "bat_sleep.png"
            )
            library = SpriteLibrary.load(assets)
            self.assertIn("apple", library.names)      # сгенерированная осталась
            self.assertEqual(library.custom, ("sleep",))
            self.assertEqual(library["apple"].size,
                             (config.APPLE_SIZE, config.APPLE_SIZE))

    def test_unknown_file_is_ignored(self) -> None:
        self._png("logo.png", (64, 64))
        library = self._load()
        self.assertEqual(library.custom, ())
        self.assertIn("apple", library.names)          # сгенерированные яблоки на месте
        self.assertNotIn("glide", library.names,
                         "сгенерированных кадров мыши больше нет (assets\\bat удалена)")

    def test_empty_custom_dir_changes_nothing(self) -> None:
        library = self._load()
        self.assertEqual(library.custom, ())

    def test_series_name_parsing(self) -> None:
        self.assertEqual(custom_series_name("bat_fly"), "fly")
        self.assertEqual(custom_series_name("bat_fly_00"), "fly")
        self.assertEqual(custom_series_name("BAT_Scared"), "scared")
        self.assertEqual(custom_series_name("apple"), "apple")
        self.assertIsNone(custom_series_name("logo"))
        self.assertIsNone(custom_series_name("bat_"))

    def test_fit_to_canvas_keeps_canvas_and_transparency(self) -> None:
        image = Image.new("RGBA", (400, 200), (255, 0, 0, 255))
        fitted = fit_to_canvas(image, (96, 96))
        self.assertEqual(fitted.size, (96, 96))
        self.assertEqual(fitted.mode, "RGBA")
        self.assertEqual(fitted.getpixel((0, 0))[3], 0)       # поля прозрачные


class DuplicateFrameTests(unittest.TestCase):
    """Три копии одного PNG — это одна картинка: серия становится однокадровой."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.assets = Path(self._tmp.name) / "assets"
        (self.assets / "bat").mkdir(parents=True)
        (self.assets / "custom" / "active").mkdir(parents=True)
        (self.assets / "themes").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, folder: Path, name: str,
             color: tuple[int, int, int, int]) -> None:
        Image.new("RGBA", (96, 96), color).save(folder / name)

    def _load(self) -> SpriteLibrary:
        return SpriteLibrary.load(self.assets)

    def test_identical_frames_are_collapsed(self) -> None:
        for index in range(3):
            self._png(self.assets / "bat", f"fly_{index:02d}.png", (200, 60, 90, 255))
        library = self._load()
        self.assertEqual(len(library["fly"]), 1,
                         "одинаковые кадры не должны мигать")

    def test_different_frames_are_kept(self) -> None:
        colors = ((200, 60, 90, 255), (10, 200, 90, 255), (30, 60, 240, 255))
        for index, color in enumerate(colors):
            self._png(self.assets / "bat", f"fly_{index:02d}.png", color)
        self.assertEqual(len(self._load()["fly"]), 3)

    def test_themes_png_is_not_a_sprite_series(self) -> None:
        self._png(self.assets / "bat", "fly_00.png", (200, 60, 90, 255))
        Image.new("RGBA", (64, 64), (0, 0, 0, 255)).save(
            self.assets / "themes" / "web.png"
        )
        library = self._load()
        self.assertNotIn("web", library.names,
                         "PNG темы не должен становиться серией кадров")
        self.assertIn("fly", library.names)


class FallbackSeriesTests(unittest.TestCase):
    """Нет серии (удалили свои кадры) — виджет рисует запасную, а не падает."""

    def test_missing_series_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets"
            (assets / "bat").mkdir(parents=True)
            Image.new("RGBA", (96, 96), (10, 20, 30, 255)).save(
                assets / "bat" / "glide_00.png"
            )
            library = SpriteLibrary.load(assets)
            self.assertNotIn("fly", library.names)
            sheet = library.sheet_or_default("fly")
            self.assertEqual(sheet.name, "glide")

    def test_existing_series_is_returned_as_is(self) -> None:
        library = SpriteLibrary.load(config.ASSETS_DIR)
        self.assertIs(library.sheet_or_default("apple"), library["apple"])


class SkinTests(unittest.TestCase):
    """Скин `bat_fly.png` — запасной кадр; своя серия кадров важнее (задача 17).

    Скин читается только из `assets\\custom\\active\\` (задача 19).
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.assets = Path(self._tmp.name) / "assets"
        (self.assets / "bat").mkdir(parents=True)
        self.active = self.assets / "custom" / "active"
        self.active.mkdir(parents=True)
        (self.assets / "themes").mkdir()
        self._png(self.assets / "bat", "glide_00.png", (10, 20, 30, 255))
        self._png(self.assets / "bat", "sleep_00.png", (10, 20, 30, 255))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, folder: Path, name: str,
             color: tuple[int, int, int, int]) -> None:
        Image.new("RGBA", (96, 96), color).save(folder / name)

    def test_skin_used_for_states_without_own_series(self) -> None:
        """Своей серии у состояния нет — рисуется скин, а не «круги и овалы»."""
        self._png(self.active, "bat_fly.png", (200, 60, 90, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertIsNotNone(library.skin)
        for state in ("glide", "sleep", "scared"):
            self.assertIs(library.sheet_for_state(state), library.skin, state)

    def test_skin_alone_is_the_fly_series(self) -> None:
        self._png(self.active, "bat_fly.png", (200, 60, 90, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertEqual(library.sheet_for_state("fly").name, "fly")
        self.assertIs(library.sheet_for_state("fly"), library.skin)

    def test_without_skin_states_use_their_own_series(self) -> None:
        library = SpriteLibrary.load(self.assets)
        self.assertIsNone(library.skin)
        self.assertEqual(library.sheet_for_state("glide").name, "glide")
        self.assertEqual(library.sheet_for_state("sleep").name, "sleep")

    def test_numbered_frames_beat_the_skin(self) -> None:
        """И скин, и серия: аниматор берёт серию, скин остаётся запасным."""
        self._png(self.active, "bat_fly.png", (200, 60, 90, 255))
        self._png(self.active, "bat_fly_00.png", (10, 200, 90, 255))
        self._png(self.active, "bat_fly_01.png", (30, 60, 240, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertIsNotNone(library.skin)
        self.assertEqual(len(library.skin), 1, "скин — один кадр")
        self.assertEqual(len(library["fly"]), 2, "серия — из номерных кадров")
        self.assertIs(library.sheet_for_state("fly"), library["fly"])
        self.assertIsNot(library.sheet_for_state("fly"), library.skin)

    def test_custom_state_series_beats_the_skin(self) -> None:
        """Своя серия парения показывается, остальные состояния — скин."""
        self._png(self.active, "bat_fly.png", (200, 60, 90, 255))
        self._png(self.active, "bat_glide_00.png", (10, 200, 90, 255))
        self._png(self.active, "bat_glide_01.png", (30, 60, 240, 255))
        library = SpriteLibrary.load(self.assets)
        glide = library.sheet_for_state("glide")
        self.assertEqual(glide.name, "glide")
        self.assertEqual(len(glide), 2)
        self.assertIs(library.sheet_for_state("sleep"), library.skin)

    def test_numbered_frames_still_animate_without_canonical(self) -> None:
        self._png(self.active, "bat_fly_00.png", (10, 200, 90, 255))
        self._png(self.active, "bat_fly_01.png", (30, 60, 240, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertEqual(len(library["fly"]), 2)
        self.assertIsNone(library.skin, "номерные файлы — не скин")

class PlaceholderTests(unittest.TestCase):
    """Задача 21: своих картинок нет — рисуется заглушка, виджет не падает.

    Папка `assets\\bat` удалена, поэтому «последний рубеж» — кадры, нарисованные
    кодом (`placeholder_sheet`). Пустой `active` не должен валить запуск.
    """

    def _empty_assets(self, root: Path) -> Path:
        assets = root / "assets"
        (assets / "custom" / "active").mkdir(parents=True)
        (assets / "themes").mkdir()
        return assets

    def test_empty_assets_dir_is_placeholder_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            library = SpriteLibrary.load(self._empty_assets(Path(tmp)))
            self.assertTrue(library.placeholder)
            self.assertTrue(library.procedural)
            self.assertIsNone(library.skin)
            for state, count in PLACEHOLDER_SERIES.items():
                sheet = library[state]
                self.assertTrue(sheet.placeholder, state)
                self.assertEqual(len(sheet), count, state)
                self.assertEqual(sheet.size, (config.BAT_SIZE, config.BAT_SIZE))

    def test_missing_assets_dir_does_not_raise(self) -> None:
        """Нет папки ассетов вовсе — библиотека всё равно собирается."""
        with tempfile.TemporaryDirectory() as tmp:
            library = SpriteLibrary.load(Path(tmp) / "нет такой папки")
            self.assertTrue(library.placeholder)
            self.assertEqual(library.sheet_or_default("fly").size,
                             (config.BAT_SIZE, config.BAT_SIZE))

    def test_placeholder_frames_differ_and_are_visible(self) -> None:
        sheet = placeholder_sheet("fly")
        self.assertEqual(len(sheet), PLACEHOLDER_SERIES["fly"])
        self.assertNotEqual(sheet.frame(0).pixels, sheet.frame(2).pixels,
                            "у заглушки должны быть разные позы крыльев")
        frame = sheet.frame(0)
        visible = sum(1 for index in range(0, len(frame.pixels), 4)
                      if frame.pixels[index + 3])
        self.assertGreater(visible, 200, "заглушку должно быть видно на экране")
        self.assertEqual(frame.pixels[0:4], b"\x00\x00\x00\x00")

    def test_last_resort_placeholder_for_unknown_series(self) -> None:
        """Серий нет вообще: любое имя состояния получает свою заглушку."""
        library = SpriteLibrary({}, ())
        sheet = library.sheet_or_default("scared")
        self.assertTrue(sheet.placeholder)
        self.assertEqual(sheet.name, "scared")

    def test_single_frame_placeholder_does_not_animate(self) -> None:
        sheet = placeholder_sheet("sleep")
        self.assertEqual(len(sheet), 1, "сон — одна поза")


class ActivePriorityTests(unittest.TestCase):
    """Задача 21: у папки `assets\\custom\\active` абсолютный приоритет."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.assets = self.root / "assets"
        self.active = self.assets / "custom" / "active"
        self.active.mkdir(parents=True)
        (self.assets / "themes").mkdir()
        # «сгенерированные» кадры (как раньше лежали в assets\bat)
        (self.assets / "bat").mkdir()
        for name, color in (("fly_00.png", (10, 20, 30, 255)),
                            ("glide_00.png", (10, 20, 30, 255)),
                            ("scared_00.png", (10, 20, 30, 255)),
                            ("sleep_00.png", (10, 20, 30, 255))):
            self._png(self.assets / "bat", name, color)
        self._png(self.active, "bat_fly_00.png", (200, 60, 90, 255))
        self._png(self.active, "bat_fly_01.png", (30, 60, 240, 255))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, folder: Path, name: str,
             color: tuple[int, int, int, int]) -> None:
        Image.new("RGBA", (96, 96), color).save(folder / name)

    def test_generated_series_are_dropped_when_active_has_pictures(self) -> None:
        library = SpriteLibrary.load(self.assets)
        self.assertEqual(library.custom, ("fly",))
        for name in ("glide", "scared", "sleep"):
            self.assertNotIn(name, library.names,
                             "сгенерированная серия не должна подмешиваться")

    def test_every_state_uses_custom_pictures(self) -> None:
        library = SpriteLibrary.load(self.assets)
        for state in ("fly", "glide", "scared", "sleep"):
            sheet = library.sheet_for_state(state)
            self.assertEqual(sheet.name, "fly", state)
            self.assertFalse(sheet.placeholder, state)
            self.assertEqual(len(sheet), 2, state)

    def test_empty_active_keeps_generated_series(self) -> None:
        """Своих картинок нет — сгенерированные (если их вернули) работают."""
        (self.active / "bat_fly_00.png").unlink()
        (self.active / "bat_fly_01.png").unlink()
        library = SpriteLibrary.load(self.assets)
        self.assertEqual(library.custom, ())
        self.assertTrue(library.procedural)
        for name in ("fly", "glide", "scared", "sleep"):
            self.assertIn(name, library.names)


class SkinFoldersTests(unittest.TestCase):
    """Задача 19: папки `active` / `storage` включают и выключают скин.

    `active` читается, `storage` — нет; пусто в `active` — играет
    сгенерированная процедурная анимация (мышь машет крыльями).
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.assets = Path(self._tmp.name) / "assets"
        (self.assets / "bat").mkdir(parents=True)
        self.active = self.assets / "custom" / "active"
        self.storage = self.assets / "custom" / "storage"
        self.active.mkdir(parents=True)
        self.storage.mkdir(parents=True)
        (self.assets / "themes").mkdir()
        # сгенерированная серия «полёт» — два разных кадра, как в assets\bat
        self._png(self.assets / "bat", "fly_00.png", (10, 20, 30, 255))
        self._png(self.assets / "bat", "fly_01.png", (240, 240, 240, 255))
        self._png(self.assets / "bat", "glide_00.png", (10, 20, 30, 255))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _png(self, folder: Path, name: str,
             color: tuple[int, int, int, int]) -> None:
        Image.new("RGBA", (96, 96), color).save(folder / name)

    def test_empty_active_plays_procedural_animation(self) -> None:
        library = SpriteLibrary.load(self.assets)
        self.assertTrue(library.procedural)
        self.assertIsNone(library.skin)
        self.assertEqual(library.custom, ())
        self.assertEqual(len(library.sheet_for_state("fly")), 2)

    def test_readme_only_in_active_plays_procedural_animation(self) -> None:
        """`README.txt` в `active` — не картинка и переключению не мешает."""
        (self.active / "README.txt").write_text("инструкция", encoding="utf-8")
        library = SpriteLibrary.load(self.assets)
        self.assertTrue(library.procedural)
        self.assertIsNone(library.skin)

    def test_skin_in_active_is_used(self) -> None:
        self._png(self.active, "bat_fly.png", (200, 60, 90, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertFalse(library.procedural)
        self.assertIsNotNone(library.skin)
        self.assertIs(library.sheet_for_state("fly"), library.skin)
        self.assertIs(library.sheet_for_state("glide"), library.skin)

    def test_skin_in_storage_is_ignored(self) -> None:
        """Скин на складе не читается: на экране снова машущие крылья."""
        self._png(self.storage, "bat_fly.png", (200, 60, 90, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertIsNone(library.skin, "скин из storage не должен подхватиться")
        self.assertTrue(library.procedural)
        self.assertNotIn("fly", library.custom)
        self.assertEqual(len(library.sheet_for_state("fly")), 2,
                         "взята сгенерированная серия, а не картинка со склада")

    def test_storage_png_does_not_become_generated_series(self) -> None:
        """Файл со склада не должен попасть в общий обход PNG как серия."""
        self._png(self.storage, "bat_scared_00.png", (200, 60, 90, 255))
        library = SpriteLibrary.load(self.assets)
        self.assertNotIn("scared", library.names)



if __name__ == "__main__":
    unittest.main(verbosity=2)

