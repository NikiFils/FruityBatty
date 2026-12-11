# -*- coding: utf-8 -*-
"""Тесты меню трея (задача 23): состав пунктов и мгновенное применение.

`pystray` не нужен: состав меню — это чистые данные (`menu_entries`), а
обработчик проверяется с подменённым `_run_in_thread` (колбэк выполняется сразу,
без потока). Win32 и tkinter не трогаются.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import tray                                        # noqa: E402
from bat.settings import (                                  # noqa: E402
    TEMPERAMENT_CALM, TEMPERAMENT_CHOICES, TEMPERAMENT_LABELS, THEME_CHOICES,
    THEME_LABELS, THEME_NEWYEAR, THEME_NONE, Settings,
)
from bat.tray import (                                      # noqa: E402
    KIND_CHECK, KIND_RADIO, KIND_SEPARATOR, KIND_SUBMENU, MenuEntry, TRAY_TITLE,
    Tray, menu_entries,
)

ACCESSORY_PAIRS = [("none", "Без аксессуара"), ("hat", "Шляпа"), ("bow", "Бантик")]


def entries(settings: Settings | None = None, visible: bool = True):
    return menu_entries(settings or Settings(), visible=visible,
                        accessory_pairs=ACCESSORY_PAIRS)


def by_text(items, text: str) -> MenuEntry:
    """Пункт по началу подписи (падает, если его нет)."""
    for entry in items:
        if entry.text.startswith(text):
            return entry
    raise AssertionError(f"в меню нет пункта «{text}»")


class TitleTests(unittest.TestCase):
    def test_tray_tooltip_has_new_name_and_version(self) -> None:
        self.assertIn("FruityBatty", TRAY_TITLE)
        self.assertIn("1.0", TRAY_TITLE)


class MenuStructureTests(unittest.TestCase):
    """Все пункты из задачи 23 на месте."""

    def test_top_level_items_exist(self) -> None:
        items = entries()
        for text in ("Настройки", "Статус мыши", "Показать/Скрыть мышь",
                     "Звуковые эффекты", "Музыка", "Гладить мышку",
                     "Характер", "Декорации (Темы)", "Аксессуары",
                     "Справка", "О программе", "Выход"):
            self.assertIsInstance(by_text(items, text), MenuEntry)

    def test_status_opens_settings_window(self) -> None:
        status = by_text(entries(), "Статус мыши")
        self.assertEqual(status.action, tray.ACTION_STATUS)

    def test_separators_are_present(self) -> None:
        kinds = [entry.kind for entry in entries()]
        self.assertGreaterEqual(kinds.count(KIND_SEPARATOR), 1)

    def test_sound_and_click_switches_are_checkboxes(self) -> None:
        items = entries()
        for text, key in (("Звуковые эффекты", "sound_effects"),
                          ("Музыка", "music"),
                          ("Гладить мышку", "clickable")):
            entry = by_text(items, text)
            self.assertEqual(entry.kind, KIND_CHECK)
            self.assertEqual(entry.key, key)

    def test_checkboxes_reflect_the_settings(self) -> None:
        settings = Settings(sound_effects=False, music=True, clickable=True)
        items = entries(settings)
        self.assertFalse(by_text(items, "Звуковые эффекты").checked)
        self.assertTrue(by_text(items, "Музыка").checked)
        self.assertTrue(by_text(items, "Гладить мышку").checked)

    def test_visibility_checkbox_follows_the_widget(self) -> None:
        self.assertTrue(by_text(entries(visible=True), "Показать/Скрыть").checked)
        self.assertFalse(by_text(entries(visible=False), "Показать/Скрыть").checked)

    def test_temperament_submenu_lists_every_choice(self) -> None:
        submenu = by_text(entries(), "Характер")
        self.assertEqual(submenu.kind, KIND_SUBMENU)
        self.assertEqual(len(submenu.children), len(TEMPERAMENT_CHOICES))
        for entry, key in zip(submenu.children, TEMPERAMENT_CHOICES):
            self.assertEqual(entry.kind, KIND_RADIO)
            self.assertEqual(entry.text, TEMPERAMENT_LABELS[key])
            self.assertEqual(entry.value, key)
            self.assertEqual(entry.key, "temperament")

    def test_theme_submenu_lists_every_theme(self) -> None:
        submenu = by_text(entries(), "Декорации")
        self.assertEqual(len(submenu.children), len(THEME_CHOICES))
        labels = [entry.text for entry in submenu.children]
        self.assertEqual(labels[0], THEME_LABELS[THEME_NONE])
        self.assertIn(THEME_LABELS[THEME_NEWYEAR], labels)

    def test_accessory_submenu_starts_with_none(self) -> None:
        submenu = by_text(entries(), "Аксессуары")
        self.assertEqual([entry.value for entry in submenu.children],
                         ["none", "hat", "bow"])
        self.assertEqual([entry.text for entry in submenu.children],
                         [label for _key, label in ACCESSORY_PAIRS])

    def test_selected_values_are_checked(self) -> None:
        settings = Settings(temperament=TEMPERAMENT_CALM, theme=THEME_NEWYEAR,
                            accessory="hat")
        items = entries(settings)
        calm = by_text(by_text(items, "Характер").children, "Спокойный")
        theme = by_text(by_text(items, "Декорации").children, "Новый год")
        hat = by_text(by_text(items, "Аксессуары").children, "Шляпа")
        self.assertTrue(calm.checked)
        self.assertTrue(theme.checked)
        self.assertTrue(hat.checked)
        self.assertFalse(by_text(by_text(items, "Аксессуары").children,
                                 "Бантик").checked)


class ApplyTests(unittest.TestCase):
    """Пункты-настройки применяются сразу (без окна настроек)."""

    def make_tray(self, settings: Settings) -> tuple[Tray, list[tuple[str, object]]]:
        applied: list[tuple[str, object]] = []

        def on_apply(key: str, value) -> bool:
            applied.append((key, value))
            return True

        tray_ = Tray(
            on_settings=lambda: None,
            on_toggle=lambda: None,
            on_quit=lambda: None,
            settings=settings,
            on_apply=on_apply,
            accessory_pairs=ACCESSORY_PAIRS,
        )
        # колбэки выполняем в том же потоке — иначе тест гонялся бы с потоком
        tray_._run_in_thread = lambda callback, name: callback()  # noqa: SLF001
        return tray_, applied

    def test_checkbox_inverts_the_current_value(self) -> None:
        settings = Settings(sound_effects=True)
        tray_, applied = self.make_tray(settings)
        entry = by_text(tray_.entries(), "Звуковые эффекты")
        tray_._action_setting(entry)          # noqa: SLF001
        self.assertEqual(applied, [("sound_effects", False)])

    def test_radio_writes_its_own_value(self) -> None:
        tray_, applied = self.make_tray(Settings())
        theme = by_text(by_text(tray_.entries(), "Декорации").children, "Новый год")
        tray_._action_setting(theme)          # noqa: SLF001
        self.assertEqual(applied, [("theme", THEME_NEWYEAR)])

    def test_toggle_item_does_not_touch_settings(self) -> None:
        tray_, applied = self.make_tray(Settings())
        tray_._action_toggle()                # noqa: SLF001 - колбэк из трея
        self.assertEqual(applied, [])

    def test_apply_without_settings_is_silent(self) -> None:
        """Без объекта настроек трей просто ничего не делает (не падает)."""
        tray_ = Tray(on_settings=lambda: None, on_toggle=lambda: None,
                     on_quit=lambda: None)
        tray_._run_in_thread = lambda callback, name: callback()  # noqa: SLF001
        tray_._action_setting(MenuEntry(KIND_RADIO, "Шляпа", key="accessory",
                                        value="hat"))             # noqa: SLF001
        self.assertIsNone(tray_.settings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
