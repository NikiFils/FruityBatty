# -*- coding: utf-8 -*-
r"""Тесты скрипта раскладки ассетов Заказчика (`tools\import_wrk_assets.py`).

Настоящие картинки Kandinsky живут в `_exchange\wrk` и `pic` и в репозиторий не
попадают, поэтому тесты сами рисуют PNG с такими же длинными именами во
временных папках. Проверяется: поиск файла по хэшу и по словам, роли
(аксессуар/тема/яблоко), 56×56 для яблок с сохранением относительных размеров,
режимы `--dry-run`/`--no-fit`, работа из мастер-архива и то, что исходники
остаются нетронутыми.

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
from tools.import_wrk_assets import (                    # noqa: E402
    KIND_FIT, RULES, fit_series, install, main, match_rule, normalize_name,
)

# Настоящие имена из `_exchange\wrk` (префикс сервиса + хэш в конце).
HAT_NAME = "Kandinsky_6.5_2D_мультяшная_маленькая_черная_26-12-10_28eb1a33.png"
BOW_NAME = "Kandinsky_6.5_2D_мультяшный_ярко-красный_бант_для_26-12-10_becaa3e4.png"
WEB_NAME = "Kandinsky_6.5_Белая_паутина_для_левого_верхнего_угла_26-12-10_30a253fc.png"
SPRUCE_NAME = "Kandinsky_6.5_Длинная_горизонтальная_еловая_ветвь_с_26-12-10_0e35dbe9.png"
GARLAND_NAME = "Kandinsky_6.5_Длинная_горизонтальная_полоса_с_26-12-10_e489e5df.png"
SLEEP_OPEN_NAME = ("Kandinsky_6.5_2D_мультяшная_летучая_мышь_спит_вверх_крылья открыты_"
                   "26-12-10_2f00cf76.png")
SLEEP_WRAPPED_NAME = ("Kandinsky_6.5_2D_мультяшная_летучая_мышь_спит_вверх_завернута "
                      "в крылья_26-12-10_15903066.png")
HEART_NAME = "Kandinsky_6.5_2D_мультяшное_красное_сердечко,_26-12-10_a3780859.png"
ECHO_NAME = ("Kandinsky_6.5_2D_полупрозрачная_звуковая_волна,_26-12-10_cb170347.png")
APPLE_WHOLE = "Kandinsky_6.5_2D_мультяшное_спелое_красное_яблоко_с_26-12-10_b1ea9879.png"
APPLE_ONE = ("Kandinsky_6.5_2D_мультяшное_красное_яблоко_с_зеленым_чуть откушенное_"
             "26-12-10_dbdeb06a.png")
APPLE_TWO = ("Kandinsky_6.5_2D_мультяшное_красное_яблоко_откушенное наполовину_от_"
             "26-12-10_319545ab.png")
APPLE_CORE = "Kandinsky_6.5_2D_мультяшный_огрызок_от_яблока_с_26-12-10_84256676.png"
# Задача 24: серия распускания цветка для темы «8 Марта»
FLOWER_CLOSED = ("Kandinsky_6.5_2D_мультяшная_векторная_иллюстрация_закрытый_"
                 "26-12-11_a4c21f59.png")
FLOWER_SLIGHT = ("Kandinsky_6.5_2D_мультяшный_плоский_розовый_цветок__немного открытый+"
                 "26-12-11_33551a5a.png")
FLOWER_HALF = ("Kandinsky_6.5_2D_мультяшный_плоский_розовый_цветок_открытый наполовину_"
               "26-12-11_4c52f39e.png")
FLOWER_OPEN = ("Kandinsky_6.5_2D_мультяшный_плоский_розовый_цветок_открытый_"
               "26-12-11_004d07c3.png")

ALL_SOURCES: dict[str, str] = {
    "accessories": HAT_NAME,
    "accessories/bow": BOW_NAME,
    "themes/web": WEB_NAME,
    "themes/spruce": SPRUCE_NAME,
    "themes/garland": GARLAND_NAME,
    # цветы темы «8 Марта» (задача 24)
    "themes/flower_00": FLOWER_CLOSED,
    "themes/flower_01": FLOWER_SLIGHT,
    "themes/flower_02": FLOWER_HALF,
    "themes/flower_03": FLOWER_OPEN,
    # корень `wrk` — две позы сна (задача 22)
    "": SLEEP_OPEN_NAME,
    "/sleep_01": SLEEP_WRAPPED_NAME,
    "reactions/heart": HEART_NAME,
    "reactions/echo": ECHO_NAME,
    "apple/whole": APPLE_WHOLE,
    "apple/one": APPLE_ONE,
    "apple/two": APPLE_TWO,
    "apple/core": APPLE_CORE,
}


def make_png(path: Path, box: tuple[int, int, int, int] = (300, 200, 700, 800),
             size: int = 1024,
             color: tuple[int, int, int, int] = (180, 70, 60, 255)) -> Path:
    """Рисует «картинку Заказчика»: прозрачное полотно и непрозрачный прямоугольник."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle(box, fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    return path


def make_wrk(folder: Path) -> Path:
    r"""Раскладывает картинки по подпапкам, как у Заказчика в `wrk`."""
    sizes = {
        "themes/web": (260, 220, 760, 720),
        "themes/spruce": (10, 100, 1500, 500),
        "themes/garland": (10, 60, 1500, 300),
        # цветок: бутон меньше раскрытого цветка (один масштаб на серию)
        "themes/flower_00": (400, 300, 1100, 1000),
        "themes/flower_01": (300, 280, 1200, 1050),
        "themes/flower_02": (200, 200, 1350, 1200),
        "themes/flower_03": (100, 150, 1500, 1350),
        "reactions/heart": (248, 288, 776, 753),
        "reactions/echo": (58, 53, 967, 968),
        "": (109, 92, 872, 879),                   # сон: крылья открыты
        "/sleep_01": (288, 90, 694, 881),          # сон: завернулась
        "apple/whole": (259, 214, 766, 789),
        "apple/one": (257, 214, 767, 791),
        "apple/two": (259, 213, 760, 791),
        "apple/core": (315, 204, 711, 811),        # огрызок уже́ и выше
    }
    for role, name in ALL_SOURCES.items():
        folder_name, _sep, _key = role.partition("/")
        canvas = 1568 if folder_name == "themes" else 1024
        make_png(folder / folder_name / name,
                 box=sizes.get(role, (200, 200, 700, 700)), size=canvas)
    return folder


class NormalizeTests(unittest.TestCase):
    """Имена Kandinsky и «человеческие» имена сравниваются одинаково."""

    def test_underscores_become_spaces(self) -> None:
        self.assertEqual(normalize_name("Длинная_горизонтальная_полоса"),
                         "длинная горизонтальная полоса")

    def test_dashes_and_yo_are_normalized(self) -> None:
        self.assertEqual(normalize_name("ёлка — ветвь"), "елка-ветвь")

    def test_register_does_not_matter(self) -> None:
        self.assertEqual(normalize_name("БАНТ"), normalize_name("бант"))


class MatchRuleTests(unittest.TestCase):
    """Какой файл какую роль получает."""

    def test_marker_hash_is_enough(self) -> None:
        for name, code in ((HAT_NAME, "hat"), (BOW_NAME, "bow"),
                           (WEB_NAME, "web"), (SPRUCE_NAME, "spruce"),
                           (GARLAND_NAME, "garland"), (APPLE_WHOLE, "apple_00"),
                           (APPLE_ONE, "apple_01"), (APPLE_TWO, "apple_02"),
                           (APPLE_CORE, "apple_03"),
                           (SLEEP_OPEN_NAME, "sleep_00"),
                           (SLEEP_WRAPPED_NAME, "sleep_01"),
                           (HEART_NAME, "heart"), (ECHO_NAME, "echo")):
            self.assertEqual(match_rule(name).code, code, name)

    def test_words_are_used_when_the_hash_changed(self) -> None:
        """Перегенерированная картинка получает новый хэш — узнаём по словам."""
        self.assertEqual(
            match_rule("Kandinsky_2D_мультяшный_красный_бант_01-01-11_abcdef12.png").code,
            "bow",
        )
        self.assertEqual(
            match_rule("Kandinsky_Белая_паутина_на_угол_01-01-11_abcdef12.png").code,
            "web",
        )
        self.assertEqual(
            match_rule("Kandinsky_мышь_спит_вверх_завернута_в_крылья_01-01-11_x.png").code,
            "sleep_01",
        )
        self.assertEqual(
            match_rule("Kandinsky_красное_сердечко_в_стиле_2D_01-01-11_x.png").code,
            "heart",
        )
        self.assertEqual(
            match_rule("Kandinsky_полупрозрачная_звуковая_волна_01-01-11_x.png").code,
            "echo",
        )

    def test_two_sleep_poses_are_not_confused(self) -> None:
        """«крылья открыты» и «завернута в крылья» — разные позы сна."""
        self.assertEqual(match_rule(SLEEP_OPEN_NAME).code, "sleep_00")
        self.assertEqual(match_rule(SLEEP_WRAPPED_NAME).code, "sleep_01")

    def test_bitten_apples_are_not_confused(self) -> None:
        """«чуть откушенное» и «наполовину» — разные стадии, хэши тоже разные."""
        self.assertEqual(match_rule(APPLE_ONE).code, "apple_01")
        self.assertEqual(match_rule(APPLE_TWO).code, "apple_02")

    def test_unrelated_names_are_ignored(self) -> None:
        for name in ("рабочий стол с гирляндой и еловыми ветвями.png",
                     "часть экрана гирлянды сверху.png",
                     "photo_2026_001.png", "logo.png"):
            self.assertIsNone(match_rule(name), name)

    def test_every_rule_has_a_unique_target(self) -> None:
        targets = [(rule.place, rule.file_name) for rule in RULES]
        self.assertEqual(len(targets), len(set(targets)))

    def test_flower_frame_is_recognized_by_hash(self) -> None:
        """Четыре кадра распускания — четыре разных правила (задача 24)."""
        for name, code in ((FLOWER_CLOSED, "flower_00"),
                           (FLOWER_SLIGHT, "flower_01"),
                           (FLOWER_HALF, "flower_02"),
                           (FLOWER_OPEN, "flower_03")):
            self.assertEqual(match_rule(name).code, code, name)

    def test_flower_frames_are_not_confused_without_hash(self) -> None:
        """Перегенерированные картинки узнаются по словам: «немного» раньше «открытый»."""
        self.assertEqual(
            match_rule("Kandinsky_иллюстрация_закрытый_бутон_01-01-11_x.png").code,
            "flower_00",
        )
        self.assertEqual(
            match_rule("Kandinsky_плоский_цветок_немного_открытый_01-01-11_x.png").code,
            "flower_01",
        )
        self.assertEqual(
            match_rule("Kandinsky_плоский_цветок_открытый_наполовину_01-01-11_x.png").code,
            "flower_02",
        )
        self.assertEqual(
            match_rule("Kandinsky_плоский_цветок_открытый_01-01-11_x.png").code,
            "flower_03",
        )


class InstallTests(unittest.TestCase):
    """Раскладка по папкам виджета: имена, размеры, целость исходников."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = make_wrk(self.root / "wrk")
        self.accessories = self.root / "assets" / "custom" / "accessories"
        self.themes = self.root / "assets" / "themes"
        self.active = self.root / "assets" / "custom" / "active"
        self.reactions = self.root / "assets" / "custom" / "reactions"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _install(self, **kwargs):
        kwargs.setdefault("archive", None)
        return install(self.source, accessories_dir=self.accessories,
                       themes_dir=self.themes, active_dir=self.active,
                       reactions_dir=self.reactions, **kwargs)

    def test_all_files_land_in_place(self) -> None:
        report = self._install()
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.installed), len(RULES))
        self.assertEqual(sorted(path.name for path in self.accessories.glob("*.png")),
                         ["bow.png", "hat.png"])
        self.assertEqual(sorted(path.name for path in self.themes.glob("*.png")),
                         ["garland.png", "spruce.png", "web.png"])
        self.assertEqual(sorted(path.name for path in self.reactions.glob("*.png")),
                         ["echo.png", "heart.png"])
        self.assertEqual(
            sorted(path.name for path in self.active.glob("*.png")),
            ["apple_00.png", "apple_01.png", "apple_02.png", "apple_03.png",
             "bat_sleep_00.png", "bat_sleep_01.png"],
        )
        # серия цветов — в подпапке темы (задача 24)
        self.assertEqual(
            sorted(path.name for path in (self.themes / "flowers").glob("*.png")),
            ["flower_00.png", "flower_01.png", "flower_02.png", "flower_03.png"],
        )

    def test_flower_frames_are_theme_sized(self) -> None:
        """Кадры цветка вписываются в 56×56 (задача 24)."""
        self._install()
        for name in ("flower_00.png", "flower_01.png",
                     "flower_02.png", "flower_03.png"):
            with Image.open(self.themes / "flowers" / name) as image:
                self.assertEqual(image.size, (config.FLOWER_SIZE, config.FLOWER_SIZE),
                                 name)
                self.assertEqual(image.mode, "RGBA")

    def test_closed_bud_stays_smaller_than_the_open_flower(self) -> None:
        """Один масштаб на серию: бутон меньше раскрытого цветка."""
        self._install()

        def visible(name: str) -> int:
            path = self.themes / "flowers" / name
            with Image.open(path) as image:
                return sum(image.convert("RGBA").getchannel("A").histogram()[9:])

        self.assertLess(visible("flower_00.png"), visible("flower_03.png"))

    def test_flower_series_has_its_own_scale(self) -> None:
        """У яблок и цветов одно полотно 56×56, но масштаб считается отдельно.

        Если бы серии группировались только по полотну, самое крупное яблоко
        задавало бы масштаб и цветку — он стал бы крошечным.
        """
        self._install()
        with Image.open(self.themes / "flowers" / "flower_03.png") as flower:
            open_alpha = sum(flower.convert("RGBA").getchannel("A").histogram()[9:])
        self.assertGreater(open_alpha, 0)

        def visible_box(image: Image.Image):
            alpha = image.convert("RGBA").getchannel("A")
            return alpha.point(lambda value: 255 if value > 8 else 0).getbbox()

        with Image.open(self.themes / "flowers" / "flower_03.png") as flower:
            box = visible_box(flower)
            self.assertGreaterEqual(box[2] - box[0], int(config.FLOWER_SIZE * 0.6),
                                    "раскрытый цветок должен занимать полотно")

    def test_sleep_frames_are_bat_sized(self) -> None:
        """Кадры сна вписываются в полотно мыши 96×96 (задача 22)."""
        self._install()
        for name in ("bat_sleep_00.png", "bat_sleep_01.png"):
            with Image.open(self.active / name) as image:
                self.assertEqual(image.size, (config.BAT_SIZE, config.BAT_SIZE), name)
                self.assertEqual(image.mode, "RGBA")

    def test_reactions_are_copied_byte_to_byte(self) -> None:
        """Сердечко и эхо программа масштабирует сама — копия байт в байт."""
        self._install()
        for source, target in ((HEART_NAME, "heart.png"), (ECHO_NAME, "echo.png")):
            self.assertEqual((self.source / "reactions" / source).read_bytes(),
                             (self.reactions / target).read_bytes(), target)

    def test_themes_and_accessories_are_copied_byte_to_byte(self) -> None:
        self._install()
        pairs = ((self.source / "accessories" / HAT_NAME, self.accessories / "hat.png"),
                 (self.source / "themes" / GARLAND_NAME, self.themes / "garland.png"))
        for original, copy in pairs:
            self.assertEqual(original.read_bytes(), copy.read_bytes(), copy.name)

    def test_apples_become_small_canvas(self) -> None:
        self._install()
        for name in ("apple_00.png", "apple_01.png", "apple_02.png", "apple_03.png"):
            with Image.open(self.active / name) as image:
                self.assertEqual(image.size,
                                 (config.APPLE_SIZE, config.APPLE_SIZE), name)
                self.assertEqual(image.mode, "RGBA")

    def test_apple_core_stays_smaller_than_the_whole_apple(self) -> None:
        """Один масштаб на серию: огрызок остаётся меньше целого яблока."""
        self._install()

        def visible(name: str) -> int:
            with Image.open(self.active / name) as image:
                return sum(image.convert("RGBA").getchannel("A").histogram()[9:])

        self.assertLess(visible("apple_03.png"), visible("apple_00.png"))

    def test_sources_are_never_modified(self) -> None:
        before = {path: path.read_bytes() for path in self.source.rglob("*.png")}
        self._install()
        for path, data in before.items():
            self.assertTrue(path.is_file(), f"исходник пропал: {path}")
            self.assertEqual(path.read_bytes(), data, path.name)

    def test_dry_run_writes_nothing(self) -> None:
        report = self._install(dry_run=True)
        self.assertEqual(len(report.installed), len(RULES))
        self.assertFalse(self.accessories.exists())
        self.assertFalse(self.themes.exists())
        self.assertFalse(self.active.exists())

    def test_no_fit_keeps_the_big_canvas(self) -> None:
        self._install(fit=False)
        with Image.open(self.active / "apple_00.png") as image:
            self.assertEqual(image.size, (1024, 1024))

    def test_archive_is_used_when_the_source_is_empty(self) -> None:
        """Нет файла в `wrk` — берём из мастер-архива `pic` (только чтение)."""
        empty = self.root / "empty"
        empty.mkdir()
        archive = make_wrk(self.root / "pic")
        report = install(empty, archive, accessories_dir=self.accessories,
                         themes_dir=self.themes, active_dir=self.active,
                         reactions_dir=self.reactions)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.installed), len(RULES))
        self.assertTrue(any("мастер-архива" in text for text in report.warnings))
        for path in archive.rglob("*.png"):        # архив цел
            self.assertTrue(path.is_file())

    def test_missing_file_is_reported(self) -> None:
        (self.source / "themes" / WEB_NAME).unlink()
        report = self._install()
        self.assertFalse(report.ok)
        self.assertEqual([rule.code for rule in report.missing], ["web"])

    def test_broken_png_is_an_error_not_a_crash(self) -> None:
        (self.source / "themes" / WEB_NAME).write_bytes(b"not a png")
        report = self._install()
        self.assertFalse(report.ok)
        self.assertTrue(any("не открылся" in text for text in report.errors))

    def test_root_sources_are_archived_only_when_asked(self) -> None:
        """Кадры сна из корня `wrk` уезжают в `wrk\\processed` (задача 22).

        Иначе умный импорт виджета разобрал бы их второй раз: он следит именно
        за корнем `wrk`.
        """
        report = self._install(archive_sources=True)
        self.assertTrue(report.ok, report.errors)
        processed = self.source / "processed"
        self.assertTrue(processed.is_dir())
        self.assertTrue((processed / SLEEP_OPEN_NAME).is_file())
        self.assertTrue((processed / SLEEP_WRAPPED_NAME).is_file())
        self.assertFalse((self.source / SLEEP_OPEN_NAME).exists())
        # файлы из подпапок остаются на месте
        self.assertTrue((self.source / "themes" / WEB_NAME).is_file())
        self.assertTrue((self.source / "reactions" / HEART_NAME).is_file())

    def test_sources_stay_when_archiving_is_off(self) -> None:
        self._install()
        self.assertTrue((self.source / SLEEP_OPEN_NAME).is_file())
        self.assertFalse((self.source / "processed").exists())


class CommandLineTests(unittest.TestCase):
    """`--dry-run`, коды возврата и строка отчёта."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = make_wrk(self.root / "wrk")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, *args: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(list(args))
        return code, buffer.getvalue()

    def test_dry_run_reports_all_files(self) -> None:
        code, output = self._run("--source", str(self.source), "--dry-run",
                                 "--no-archive")
        self.assertEqual(code, 0, output)
        self.assertIn(f"готово: {len(RULES)} из {len(RULES)}", output)
        self.assertIn("режим проверки", output)
        self.assertIn("heart.png", output)
        self.assertIn("bat_sleep_00.png", output)
        self.assertIn("flower_03.png", output)

    def test_missing_files_give_exit_code_one(self) -> None:
        (self.source / "apple" / APPLE_CORE).unlink()
        code, output = self._run("--source", str(self.source), "--dry-run",
                                 "--no-archive")
        self.assertEqual(code, 1, output)
        self.assertIn("не найден: apple_03.png", output)


class FitSeriesTests(unittest.TestCase):
    """Вписывание яблок в полотно одним масштабом."""

    def test_frames_are_centered_and_kept_apart(self) -> None:
        big = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        ImageDraw.Draw(big).rectangle((10, 10, 90, 90), fill=(200, 40, 40, 255))
        small = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        ImageDraw.Draw(small).rectangle((35, 35, 65, 65), fill=(200, 40, 40, 255))
        first, second = fit_series([big, small], (56, 56))
        self.assertEqual(first.size, (56, 56))
        self.assertEqual(second.size, (56, 56))

        def visible(image: Image.Image) -> int:
            return sum(image.getchannel("A").histogram()[9:])

        self.assertLess(visible(second), visible(first),
                        "меньшая фигура должна остаться меньшей")
        self.assertEqual(first.getpixel((0, 0))[3], 0, "угол полотна прозрачный")

    def test_empty_series_is_an_error(self) -> None:
        blank = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        with self.assertRaises(ValueError):
            fit_series([blank], (56, 56))

    def test_apple_rules_fit_the_apple_canvas(self) -> None:
        apples = [rule for rule in RULES if rule.kind == KIND_FIT
                  and rule.file_name.startswith("apple_")]
        self.assertEqual(len(apples), 4)
        for rule in apples:
            self.assertEqual(rule.canvas,
                             (config.APPLE_SIZE, config.APPLE_SIZE))

    def test_sleep_rules_fit_the_bat_canvas(self) -> None:
        """Две позы сна вписываются в полотно мыши, а не яблока (задача 22)."""
        sleep = [rule for rule in RULES if rule.file_name.startswith("bat_sleep_")]
        self.assertEqual([rule.code for rule in sleep], ["sleep_00", "sleep_01"])
        for rule in sleep:
            self.assertEqual(rule.kind, KIND_FIT)
            self.assertEqual(rule.canvas, (config.BAT_SIZE, config.BAT_SIZE))


if __name__ == "__main__":
    unittest.main(verbosity=2)


