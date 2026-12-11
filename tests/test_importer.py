# -*- coding: utf-8 -*-
"""Тесты умного импорта: роли по имени, проверки картинок, раскладка по папкам.

Всё на временных папках и обычных PIL-картинках: окна, виджет и реальные
`assets\\custom\\` не нужны.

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

from bat import config                            # noqa: E402
from bat.importer import (                        # noqa: E402
    FLOWER_OPEN_KEY, IGNORED_DIR, PROCESSED_DIR, REJECTED_DIR, ROLE_ACCESSORY,
    ROLE_SERIES, ROLE_SKIN, ROLE_THEME, ROLE_UNKNOWN, STATUS_IGNORED,
    STATUS_IMPORTED, STATUS_REJECTED, SmartImporter, chroma_key, frame_index,
    has_alpha, opaque_ratio, role_for_name, series_for_name,
)
from bat.sprites import SpriteLibrary             # noqa: E402


def make_sprite(path: Path, size: int = 128, color=(200, 60, 90, 255)) -> Path:
    """PNG с настоящей прозрачностью: круг на пустом фоне."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(1, size // 16)
    draw.ellipse((margin, margin, size - margin, size - margin), fill=color)
    image.save(path, "PNG")
    return path


def make_wide(path: Path, size=(300, 60)) -> Path:
    """Широкая картинка на белом фоне — «гирлянда» из wrk Заказчика."""
    image = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 10, size[0] - 20, size[1] - 10), fill=(30, 120, 220))
    image.save(path, "PNG")
    return path


def load(path: Path) -> Image.Image:
    """Читает картинку и отпускает файл (иначе Windows не даст удалить папку)."""
    with Image.open(path) as raw:
        return raw.convert("RGBA")


def make_flat_background(path: Path, size: int = 128) -> Path:
    """Картинка без альфы, но с однотонным белым фоном (должна пройти)."""
    image = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((16, 16, size - 16, size - 16), fill=(30, 90, 200))
    image.save(path, "PNG")
    return path


def make_gradient(path: Path, size: int = 128) -> Path:
    """Разные углы — «фон» не однотонный, вырезать нечего."""
    image = Image.new("RGB", (size, size))
    for y in range(size):
        for x in range(size):
            image.putpixel((x, y), (x % 256, y % 256, (x + y) % 256))
    image.save(path, "PNG")
    return path


def make_empty(path: Path, size: int = 64) -> Path:
    """Полностью прозрачный PNG — импортировать нечего."""
    Image.new("RGBA", (size, size), (0, 0, 0, 0)).save(path, "PNG")
    return path


class HelperTests(unittest.TestCase):
    def test_series_from_file_name(self) -> None:
        self.assertEqual(series_for_name("bat_sleep"), "sleep")
        self.assertEqual(series_for_name("my_apple_photo"), "apple")
        self.assertEqual(series_for_name("scared_bat"), "scared")
        self.assertEqual(series_for_name("glide_01"), "glide")
        self.assertEqual(series_for_name("какая_то_картинка"), "fly")

    def test_skin_names_are_recognized(self) -> None:
        for name in ("Мышь", "мышка", "mouse", "bat", "my_bat", "летучая мышь",
                     "skin_1"):
            role = role_for_name(name)
            self.assertEqual(role.kind, ROLE_SKIN, name)
            self.assertEqual(role.key, "fly", name)

    def test_theme_names_are_recognized(self) -> None:
        self.assertEqual(role_for_name("гирлянда провисание"),
                         role_for_name("garland"))
        self.assertEqual(role_for_name("гирлянда провисание").key, "garland.png")
        self.assertEqual(role_for_name("ёлка").key, "spruce.png")
        self.assertEqual(role_for_name("еловая ветвь").key, "spruce.png")
        self.assertEqual(role_for_name("8 Марта").key, FLOWER_OPEN_KEY)
        self.assertEqual(role_for_name("8marta").key, FLOWER_OPEN_KEY)
        self.assertEqual(role_for_name("flowers").key, FLOWER_OPEN_KEY)
        self.assertEqual(role_for_name("паутина").key, "web.png")
        for name in ("гирлянда", "ёлка", "flowers"):
            self.assertEqual(role_for_name(name).kind, ROLE_THEME, name)

    def test_accessory_names_are_recognized(self) -> None:
        self.assertEqual(role_for_name("hat").kind, ROLE_ACCESSORY)
        self.assertEqual(role_for_name("hat").key, "hat")
        self.assertEqual(role_for_name("Шляпа").key, "hat")
        self.assertEqual(role_for_name("шарф").key, "scarf")
        self.assertEqual(role_for_name("очки").key, "glasses")
        self.assertEqual(role_for_name("бантик").key, "bow")

    def test_series_wins_over_skin(self) -> None:
        """`bat_sleep.png` — серия сна, а не скин, хотя в имени есть «bat»."""
        role = role_for_name("bat_sleep")
        self.assertEqual(role.kind, ROLE_SERIES)
        self.assertEqual(role.key, "sleep")
        self.assertEqual(role_for_name("my_apple").kind, ROLE_SERIES)

    def test_numbered_frame_is_a_series_not_a_skin(self) -> None:
        """`bat_fly_00.png` — кадр серии, скином считается только `bat_fly.png`."""
        role = role_for_name("bat_fly_00")
        self.assertEqual(role.kind, ROLE_SERIES)
        self.assertEqual(role.key, "fly")
        self.assertEqual(role_for_name("bat_glide_01").key, "glide")
        self.assertEqual(role_for_name("apple_02").key, "apple")
        self.assertEqual(role_for_name("Мышь_03").kind, ROLE_SERIES)
        self.assertEqual(role_for_name("Мышь").kind, ROLE_SKIN)

    def test_frame_index_from_name(self) -> None:
        self.assertIsNone(frame_index("bat_fly"))
        self.assertEqual(frame_index("bat_fly_00"), 0)
        self.assertEqual(frame_index("bat_fly_12"), 12)
        self.assertIsNone(frame_index("bat_fly_финал"))

    def test_numbered_photo_is_not_a_frame(self) -> None:
        """Номер у фотоаппарата (`photo_2026`, `IMG_1234`) — не кадр анимации."""
        self.assertEqual(role_for_name("photo_2026").kind, ROLE_UNKNOWN)
        self.assertEqual(role_for_name("IMG_1234").kind, ROLE_UNKNOWN)
        self.assertEqual(role_for_name("skin_1").kind, ROLE_SKIN)

    def test_unknown_name_has_no_role(self) -> None:
        self.assertEqual(role_for_name("photo_2026").kind, ROLE_UNKNOWN)
        self.assertEqual(role_for_name("").kind, ROLE_UNKNOWN)

    def test_alpha_detection(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            self.assertTrue(has_alpha(load(make_sprite(folder / "a.png"))))
            self.assertFalse(
                has_alpha(load(make_flat_background(folder / "b.png")))
            )

    def test_opaque_ratio(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            sprite = load(make_sprite(folder / "a.png"))
            empty = load(make_empty(folder / "c.png"))
        self.assertGreater(opaque_ratio(sprite), 0.5)
        self.assertLess(opaque_ratio(empty), 0.01)

    def test_chroma_key_cuts_flat_background(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = load(make_flat_background(Path(folder) / "b.png"))
            keyed, cut = chroma_key(image)
        self.assertTrue(cut)
        self.assertTrue(has_alpha(keyed))
        self.assertLess(opaque_ratio(keyed), 0.9)

    def test_chroma_key_leaves_gradient_alone(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = load(make_gradient(Path(folder) / "g.png"))
            keyed, cut = chroma_key(image)
        self.assertFalse(cut)
        self.assertFalse(has_alpha(keyed))


class ImportTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.inbox = self.root / "inbox"
        self.custom = self.root / "custom"
        self.themes = self.root / "themes"
        self.accessories = self.root / "accessories"
        self.state = self.root / "images.json"
        self.importer = self._make_importer()
        self.importer.ensure_dirs()

    def _make_importer(self, **kwargs) -> SmartImporter:
        return SmartImporter(
            self.inbox, self.custom, state_path=self.state,
            themes_dir=self.themes, accessories_dir=self.accessories, **kwargs,
        )

    # -- скин ---------------------------------------------------------------
    def test_skin_goes_to_one_file(self) -> None:
        source = make_sprite(self.inbox / "Мышь.png", size=256)
        result = self.importer.process(source)
        self.assertEqual(result.status, STATUS_IMPORTED)
        self.assertEqual(result.role, ROLE_SKIN)
        target = self.custom / "bat_fly.png"
        self.assertTrue(target.is_file())
        with Image.open(target) as image:
            self.assertEqual(image.size, (config.BAT_SIZE, config.BAT_SIZE))
        self.assertFalse(source.exists())
        moved = [path.name for path in (self.inbox / PROCESSED_DIR).iterdir()]
        self.assertIn(source.name, moved)

    def test_skin_removes_identical_stale_copies(self) -> None:
        """Одинаковые копии от прежних импортов — не анимация, их убираем."""
        self.custom.mkdir(parents=True, exist_ok=True)
        for index in range(3):
            make_sprite(self.custom / f"bat_fly_{index:02d}.png")
        self.importer.process(make_sprite(self.inbox / "Мышь.png"))
        names = sorted(path.name for path in self.custom.iterdir()
                       if path.suffix == ".png")
        self.assertEqual(names, ["bat_fly.png"])

    def test_skin_keeps_real_animation_frames(self) -> None:
        """Присланные кадры анимации скин не удаляет: серия важнее (задача 17)."""
        self.custom.mkdir(parents=True, exist_ok=True)
        colors = ((10, 200, 90, 255), (30, 60, 240, 255))
        for index, color in enumerate(colors):
            make_sprite(self.custom / f"bat_fly_{index:02d}.png", color=color)
        result = self.importer.process(make_sprite(self.inbox / "Мышь.png"))
        self.assertEqual(result.role, ROLE_SKIN)
        names = sorted(path.name for path in self.custom.iterdir()
                       if path.suffix == ".png")
        self.assertEqual(names, ["bat_fly.png", "bat_fly_00.png",
                                 "bat_fly_01.png"])

    def test_numbered_frame_does_not_overwrite_skin(self) -> None:
        """`bat_fly_00.png` — кадр серии: скин `bat_fly.png` остаётся запасным."""
        self.importer.process(make_sprite(self.inbox / "Мышь.png"))
        result = self.importer.process(make_sprite(self.inbox / "bat_fly_00.png"))
        self.assertEqual(result.role, ROLE_SERIES)
        self.assertTrue((self.custom / "bat_fly.png").is_file(), "скин на месте")
        self.assertTrue((self.custom / "bat_fly_00.png").is_file())
        self.assertIn("серия «fly»", result.message)

    def test_numbered_frames_make_a_series(self) -> None:
        colors = ((10, 200, 90, 255), (30, 60, 240, 255))
        for index, color in enumerate(colors):
            self.importer.process(
                make_sprite(self.inbox / f"bat_fly_{index:02d}.png", color=color)
            )
        names = sorted(path.name for path in self.custom.iterdir())
        self.assertEqual(names, ["bat_fly_00.png", "bat_fly_01.png"])
        self.assertFalse((self.custom / "bat_fly.png").exists(),
                         "номерные кадры — серия, а не скин")

    def test_numbered_frame_replaces_itself(self) -> None:
        """Исправленный кадр занимает свой номер, а не добавляет новый."""
        target = self.custom / "bat_fly_01.png"
        self.importer.process(make_sprite(self.inbox / "bat_fly_01.png",
                                         color=(10, 200, 90, 255)))
        before = target.read_bytes()
        self.importer.process(make_sprite(self.inbox / "bat_fly_01.png",
                                         color=(240, 200, 30, 255)))
        names = sorted(path.name for path in self.custom.iterdir())
        self.assertEqual(names, ["bat_fly_01.png"])
        self.assertNotEqual(before, target.read_bytes(), "кадр должен обновиться")

    def test_apple_frame_keeps_its_number(self) -> None:
        self.importer.process(make_sprite(self.inbox / "apple_02.png"))
        names = sorted(path.name for path in self.custom.iterdir())
        self.assertEqual(names, ["apple_02.png"])

    def test_apple_goes_to_apple_series(self) -> None:
        self.importer.process(make_sprite(self.inbox / "my_apple.png"))
        target = self.custom / "apple_00.png"
        self.assertTrue(target.is_file())
        with Image.open(target) as image:
            self.assertEqual(image.size, (config.APPLE_SIZE, config.APPLE_SIZE))

    def test_series_frames_are_numbered(self) -> None:
        """Файл без номера получает свободный номер, с номером — сохраняет свой."""
        self.importer.process(make_sprite(self.inbox / "bat_glide.png"))
        self.importer.process(make_sprite(self.inbox / "bat_glide_2.png"))
        names = sorted(path.name for path in self.custom.iterdir())
        self.assertEqual(names, ["bat_glide_00.png", "bat_glide_02.png"])

    def test_flat_background_is_cut_and_imported(self) -> None:
        result = self.importer.process(
            make_flat_background(self.inbox / "bat_glide.png")
        )
        self.assertTrue(result.imported)
        self.assertIn("фон вырезан", result.message)
        self.assertTrue((self.custom / "bat_glide_00.png").is_file())

    def test_default_custom_dir_is_the_active_folder(self) -> None:
        """Задача 19: новые картинки ложатся в `assets\\custom\\active`."""
        importer = SmartImporter(
            self.inbox, state_path=self.state, themes_dir=self.themes,
            accessories_dir=self.accessories,
        )
        self.assertEqual(importer.custom_dir, config.CUSTOM_ACTIVE_DIR)
        self.assertEqual(importer.custom_dir.name, "active")
        self.assertNotEqual(importer.custom_dir, config.CUSTOM_STORAGE_DIR)

    # -- темы и аксессуары --------------------------------------------------
    def test_garland_goes_to_theme_folder_without_stretching(self) -> None:
        source = make_wide(self.inbox / "гирлянда провисание.png")
        result = self.importer.process(source)
        self.assertTrue(result.imported, result.message)
        self.assertEqual(result.role, ROLE_THEME)
        target = self.themes / "garland.png"
        self.assertTrue(target.is_file())
        with Image.open(target) as image:
            self.assertEqual(image.size, (300, 60), "тема не должна растягиваться")
        self.assertFalse((self.custom / "bat_fly.png").exists(),
                         "гирлянда не должна попасть в скин")

    def test_hat_goes_to_accessories(self) -> None:
        result = self.importer.process(make_sprite(self.inbox / "hat.png"))
        self.assertTrue(result.imported, result.message)
        self.assertEqual(result.role, ROLE_ACCESSORY)
        self.assertEqual(result.target, self.accessories / "hat.png")
        self.assertTrue((self.accessories / "hat.png").is_file())

    def test_flowers_png_becomes_the_open_frame(self) -> None:
        """Одиночный цветок ложится кадром «раскрытый» в серию (задача 24)."""
        result = self.importer.process(make_sprite(self.inbox / "flowers.png"))
        self.assertTrue(result.imported, result.message)
        target = self.themes / "flowers" / "flower_03.png"
        self.assertTrue(target.is_file())
        self.assertEqual(result.target, target)

    # -- отказы и непонятные имена -----------------------------------------
    def test_gradient_without_alpha_is_rejected(self) -> None:
        source = make_gradient(self.inbox / "photo.png")
        result = self.importer.process(source)
        self.assertEqual(result.status, STATUS_REJECTED)
        self.assertIn("нет прозрачного фона", result.message)
        self.assertTrue((self.inbox / REJECTED_DIR / source.name).is_file())

    def test_fully_transparent_is_rejected(self) -> None:
        result = self.importer.process(make_empty(self.inbox / "empty.png"))
        self.assertFalse(result.imported)
        self.assertIn("пустая", result.message)

    def test_too_small_is_rejected(self) -> None:
        result = self.importer.process(make_sprite(self.inbox / "tiny.png", size=10))
        self.assertIn("маленькая", result.message)

    def test_not_an_image_is_rejected(self) -> None:
        broken = self.inbox / "fake.png"
        broken.write_bytes("это не картинка".encode("utf-8"))
        result = self.importer.process(broken)
        self.assertEqual(result.status, STATUS_REJECTED)
        self.assertIn("не открывается", result.message)

    def test_unknown_name_is_ignored_with_hint(self) -> None:
        source = make_sprite(self.inbox / "photo_2026.png")
        result = self.importer.process(source)
        self.assertEqual(result.status, STATUS_IGNORED)
        self.assertIn("имя не понято", result.message)
        self.assertTrue((self.inbox / IGNORED_DIR / source.name).is_file())


class PollTests(unittest.TestCase):
    """Слежение за папками: что разбирается, что нет и что помнится."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.inbox = self.root / "inbox"
        self.custom = self.root / "custom"
        self.state = self.root / "images.json"
        self.importer = SmartImporter(self.inbox, self.custom,
                                      state_path=self.state)
        self.importer.ensure_dirs()

    def test_poll_processes_only_images(self) -> None:
        make_sprite(self.inbox / "bat.png")
        (self.inbox / "notes.txt").write_text("текст", encoding="utf-8")
        results = self.importer.poll(force=True)
        self.assertEqual(len(results), 1)
        self.assertTrue((self.inbox / "notes.txt").is_file(), "текст не трогаем")

    def test_disabled_importer_does_nothing(self) -> None:
        importer = SmartImporter(self.inbox, self.custom, enabled=False,
                                 state_path=self.state)
        make_sprite(self.inbox / "bat.png")
        self.assertEqual(importer.poll(force=True), [])
        self.assertFalse(self.custom.is_dir())

    def test_extra_folder_keeps_the_source(self) -> None:
        """Картинка из корня `wrk` импортируется, но сам файл остаётся на месте."""
        source = make_sprite(self.inbox.parent / "Мышь.png")
        results = self.importer.poll(force=True)
        self.assertTrue(any(result.imported for result in results))
        self.assertTrue(source.is_file(), "чужой файл не переносим")
        self.assertTrue((self.custom / "bat_fly.png").is_file())

    def test_extra_folder_is_not_reprocessed(self) -> None:
        make_sprite(self.inbox.parent / "Мышь.png")
        self.assertTrue(self.importer.poll(force=True))
        self.assertEqual(self.importer.poll(force=True), [],
                         "второй раз тот же файл не разбираем")

    def test_state_survives_restart(self) -> None:
        """Память в `images.json`: после перезапуска файл не разбирается снова."""
        make_sprite(self.inbox.parent / "Мышь.png")
        self.assertTrue(self.importer.poll(force=True))
        self.assertTrue(self.state.is_file(), "память импорта должна сохраниться")
        again = SmartImporter(self.inbox, self.custom, state_path=self.state)
        self.assertEqual(again.poll(force=True), [])

    def test_changed_file_is_imported_again(self) -> None:
        """Поменяли картинку — импорт срабатывает заново (дата и размер другие)."""
        source = make_sprite(self.inbox.parent / "Мышь.png", size=128)
        self.importer.poll(force=True)
        make_sprite(source, size=160)
        results = self.importer.poll(force=True)
        self.assertTrue(any(result.imported for result in results))

    def test_poll_is_throttled(self) -> None:
        class Clock:
            def __init__(self) -> None:
                self.now = 0.0

            def __call__(self) -> float:
                return self.now

        clock = Clock()
        self.importer._clock = clock
        self.importer._last_poll = float("-inf")
        make_sprite(self.inbox / "bat.png")
        self.assertEqual(len(self.importer.poll()), 1)
        make_sprite(self.inbox / "later.png")
        self.assertEqual(self.importer.poll(), [], "второй раз — слишком рано")
        clock.now += self.importer.interval + 0.1
        self.assertEqual(len(self.importer.poll()), 1)


class ImportThenLoadTests(unittest.TestCase):
    """Импорт + загрузчик вместе: серия кадров важнее скина (задача 17).

    Импорт пишет в `assets\\custom\\active`, загрузчик читает оттуда же (задача 19).
    """

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.assets = root / "assets"
        self.custom = self.assets / "custom" / "active"
        self.inbox = root / "inbox"
        self.inbox.mkdir(parents=True)
        (self.assets / "bat").mkdir(parents=True)
        Image.new("RGBA", (96, 96), (10, 20, 30, 255)).save(
            self.assets / "bat" / "glide_00.png"
        )
        self.importer = SmartImporter(
            self.inbox, self.custom, state_path=root / "images.json",
            themes_dir=root / "themes", accessories_dir=root / "accessories",
        )

    def test_imported_frames_become_an_animation(self) -> None:
        self.importer.process(make_sprite(self.inbox / "Мышь.png"))
        library = SpriteLibrary.load(self.assets)
        self.assertIsNotNone(library.skin, "скин остаётся запасным вариантом")
        self.assertEqual(len(library.sheet_for_state("fly")), 1)

        colors = ((10, 200, 90, 255), (30, 60, 240, 255), (240, 200, 30, 255))
        for index, color in enumerate(colors):
            result = self.importer.process(
                make_sprite(self.inbox / f"bat_fly_0{index}.png", color=color)
            )
            self.assertEqual(result.role, ROLE_SERIES, result.message)

        library = SpriteLibrary.load(self.assets)
        sheet = library.sheet_for_state("fly")
        self.assertEqual(len(sheet), 3, "три разных кадра — анимация из трёх")
        self.assertIsNot(sheet, library.skin)
        # у состояний без своей серии остаётся скин
        self.assertIs(library.sheet_for_state("sleep"), library.skin)
        self.assertIs(library.sheet_for_state("scared"), library.skin)


if __name__ == "__main__":
    unittest.main(verbosity=2)
