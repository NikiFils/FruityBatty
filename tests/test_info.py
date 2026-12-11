# -*- coding: utf-8 -*-
"""Тесты текстов окон «О программе» и «Справка» (`bat\\info.py`).

Виджеты не нужны: проверяются только данные — версия, автор, ссылка, фишки,
горячие клавиши, меню трея. Отдельно проверяется, что в справке **нет
технической информации** (путей, логов, стека): по задаче № 11 справка — только
для пользователя.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat.info import (                               # noqa: E402
    APP_NAME, AUTHOR, FEATURES, HOTKEYS, InfoBlock, KIND_ABOUT, KIND_HELP,
    LICENSE_NAME, Section, STATS, TRAY_MENU, VERSION, about_block, help_block,
)

# то, чего в пользовательских текстах быть не должно
TECHNICAL_MARKERS = (
    "C:\\", ".json", ".log", "diary.txt", "requirements.txt", "stack",
    "traceback", "Python 3", "ctypes", "Win32", "UpdateLayeredWindow",
    "pystray", "pygame", "customtkinter", "pip ",
)


class AboutTests(unittest.TestCase):
    def test_version_looks_like_a_release(self) -> None:
        """Задача 23: версия 1.0 — две или три цифры через точку."""
        self.assertTrue(VERSION.startswith("v"), VERSION)
        parts = VERSION.lstrip("v").split(".")
        self.assertIn(len(parts), (2, 3), VERSION)
        for part in parts:
            self.assertTrue(part.isdigit(), VERSION)

    def test_name_is_fruitybatty(self) -> None:
        self.assertEqual(APP_NAME, "FruityBatty")
        self.assertIn("FruityBatty", about_block().heading)

    def test_about_has_name_version_and_author(self) -> None:
        block = about_block()
        self.assertEqual(block.kind, KIND_ABOUT)
        self.assertIn(APP_NAME, block.heading)
        self.assertIn(VERSION, block.heading)
        text = "\n".join(block.all_lines())
        self.assertIn(AUTHOR, text)

    def test_about_has_no_github_links(self) -> None:
        """Задача 23: из «О программе» убраны все ссылки на GitHub."""
        block = about_block()
        text = "\n".join(block.all_lines() + [block.subtitle, block.footer])
        self.assertEqual(block.link_url, "")
        self.assertEqual(block.link_title, "")
        self.assertNotIn("github", text.lower())
        self.assertNotIn("http", text.lower())

    def test_about_shows_the_license(self) -> None:
        titles = [section.title for section in about_block().sections]
        self.assertIn("Лицензия", titles)
        text = "\n".join(about_block().all_lines())
        self.assertIn(LICENSE_NAME, text)

    def test_about_lists_the_features(self) -> None:
        block = about_block()
        text = "\n".join(block.all_lines())
        self.assertGreaterEqual(len(FEATURES), 10)
        for feature in FEATURES:
            self.assertIn(feature, text)
        self.assertTrue(any("под крыло" in line for line in FEATURES),
                        "фишка «яблоко под крылом» должна быть в списке")

    def test_about_has_footer(self) -> None:
        block = about_block()
        self.assertIn(AUTHOR, block.footer)

    def test_about_has_no_stack_section(self) -> None:
        titles = [section.title for section in about_block().sections]
        self.assertNotIn("Сделано на", titles)
        text = "\n".join(about_block().all_lines())
        self.assertNotIn("Pillow", text)


class HelpTests(unittest.TestCase):
    def test_help_keeps_every_hotkey(self) -> None:
        block = help_block()
        text = "\n".join(block.all_lines())
        for combo, action in HOTKEYS:
            self.assertIn(combo, text)
            self.assertIn(action, text)

    def test_help_explains_feeding_and_petting(self) -> None:
        block = help_block()
        titles = [section.title for section in block.sections]
        self.assertIn("Как кормить", titles)
        self.assertIn("Как гладить", titles)
        self.assertIn("Горячие клавиши", titles)
        text = "\n".join(block.all_lines())
        self.assertIn("клик", text.lower())
        self.assertIn("дружба", text.lower())

    def test_help_explains_friendship_and_satiety(self) -> None:
        """Задача 23: в справке объяснено, зачем нужны «Дружба» и «Сытость»."""
        block = help_block()
        titles = [section.title for section in block.sections]
        self.assertIn("Дружба и сытость", titles)
        text = "\n".join(block.all_lines())
        for line in STATS:
            self.assertIn(line, text)
        self.assertIn("Сытость", text)
        self.assertIn("подарок", text.lower())

    def test_help_describes_the_tray_menu(self) -> None:
        block = help_block()
        titles = [section.title for section in block.sections]
        self.assertIn("Меню иконки в трее", titles)
        text = "\n".join(block.all_lines())
        for item in TRAY_MENU:
            self.assertIn(item, text)
        self.assertTrue(any("Выход" in item for item in TRAY_MENU))

    def test_help_has_no_diary_button(self) -> None:
        """Задача 26: дневник удалён — кнопки «Открыть дневник» нет нигде."""
        self.assertEqual(help_block().kind, KIND_HELP)
        for block in (help_block(), about_block()):
            self.assertFalse(hasattr(block, "with_diary_button"),
                             "поля кнопки дневника больше нет")
        text = "\n".join(help_block().all_lines() + [help_block().footer])
        self.assertNotIn("дневник", text.lower())


class NoTechnicalInfoTests(unittest.TestCase):
    """Справка и «О программе» — только для пользователя."""

    def test_no_paths_logs_or_stack(self) -> None:
        for block in (about_block(), help_block()):
            text = "\n".join(block.all_lines() + [block.footer, block.subtitle])
            for marker in TECHNICAL_MARKERS:
                self.assertNotIn(marker.lower(), text.lower(),
                                 f"в «{block.heading}» осталась тех. информация:"
                                 f" {marker}")

    def test_help_block_takes_no_paths(self) -> None:
        """Пути в справку больше не передаются — API намеренно без аргументов."""
        with self.assertRaises(TypeError):
            help_block(diary_path=r"D:\tmp\diary.txt")  # type: ignore[call-arg]


class BlockStructureTests(unittest.TestCase):
    def test_every_section_has_title_and_lines(self) -> None:
        for block in (about_block(), help_block()):
            self.assertTrue(block.window_title)
            self.assertTrue(block.sections)
            for section in block.sections:
                self.assertTrue(section.title, section)
                self.assertTrue(section.lines, section)

    def test_bullets_prefix_lines(self) -> None:
        section = Section("Раздел", ("первая", "вторая"))
        self.assertEqual(section.bullets(), ("• первая", "• вторая"))

    def test_all_lines_collects_sections(self) -> None:
        block = InfoBlock(
            kind="test", window_title="t", heading="h", subtitle="s",
            sections=(Section("a", ("1", "2")), Section("b", ("3",))),
        )
        self.assertEqual(block.all_lines(), ["1", "2", "3"])
        self.assertEqual(block.all_lines(bullets=True), ["• 1", "• 2", "• 3"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
