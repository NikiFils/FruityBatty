# -*- coding: utf-8 -*-
"""Тесты настроек: умолчания, зажим диапазонов, файл, влияние на поведение."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from bat import config
from bat.entity_apple import AppleManager
from bat.entity_bat import Bat
from bat.settings import (
    ACCESSORY_NONE, DECOR_SCALE_MAX, DECOR_SCALE_MIN, RADIUS_MAX, RADIUS_MIN,
    SPAWN_MAX, SPAWN_MIN, SPEED_MAX, SPEED_MIN, THEME_HALLOWEEN, VOLUME_MAX,
    VOLUME_MIN, Settings, normalize_accessory,
)

BOUNDS = (0, 0, 1920, 1080)


class SettingsDefaultsTest(unittest.TestCase):
    """Умолчания должны совпадать с числами в `config.py`."""

    def test_defaults_match_config(self) -> None:
        settings = Settings()
        self.assertAlmostEqual(settings.speed_multiplier, 1.0)
        self.assertAlmostEqual(settings.reaction_radius, config.NOTICE_RADIUS)
        self.assertAlmostEqual(settings.panic_radius, config.PANIC_RADIUS)
        self.assertAlmostEqual(settings.curious_radius, config.CURIOUS_RADIUS)
        self.assertTrue(settings.hide_in_fullscreen)

    def test_clamps_out_of_range(self) -> None:
        settings = Settings(
            speed_multiplier=5.0, apple_spawn_interval=1.0, reaction_radius=9000.0
        ).sanitize()
        self.assertAlmostEqual(settings.speed_multiplier, SPEED_MAX)
        self.assertAlmostEqual(settings.apple_spawn_interval, SPAWN_MIN)
        self.assertAlmostEqual(settings.reaction_radius, RADIUS_MAX)

        settings.update(
            speed_multiplier=0.1, apple_spawn_interval=500.0, reaction_radius=0.0
        )
        self.assertAlmostEqual(settings.speed_multiplier, SPEED_MIN)
        self.assertAlmostEqual(settings.apple_spawn_interval, SPAWN_MAX)
        self.assertAlmostEqual(settings.reaction_radius, RADIUS_MIN)

    def test_spawn_interval_has_jitter(self) -> None:
        settings = Settings(apple_spawn_interval=60.0)
        rng = random.Random(1)
        values = [settings.spawn_interval(rng) for _ in range(50)]
        self.assertTrue(all(45.0 <= value <= 75.0 for value in values))
        self.assertGreater(max(values) - min(values), 1.0)

    def test_sound_defaults_are_on_and_audible(self) -> None:
        settings = Settings()
        self.assertTrue(settings.sound_effects)
        self.assertTrue(settings.music)
        self.assertGreater(settings.sound_effects_volume, VOLUME_MIN)
        self.assertLessEqual(settings.music_volume, VOLUME_MAX)

    def test_volume_is_clamped(self) -> None:
        settings = Settings(sound_effects_volume=5.0, music_volume=-2.0).sanitize()
        self.assertAlmostEqual(settings.sound_effects_volume, VOLUME_MAX)
        self.assertAlmostEqual(settings.music_volume, VOLUME_MIN)

    def test_sound_and_theme_survive_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(
                sound_effects=False, sound_effects_volume=0.25,
                music=False, music_volume=0.75, theme=THEME_HALLOWEEN,
            ).save(path)
            loaded = Settings.load(path)
        self.assertFalse(loaded.sound_effects)
        self.assertAlmostEqual(loaded.sound_effects_volume, 0.25)
        self.assertFalse(loaded.music)
        self.assertAlmostEqual(loaded.music_volume, 0.75)
        self.assertEqual(loaded.theme, THEME_HALLOWEEN)

    def test_accessory_defaults_to_none(self) -> None:
        self.assertEqual(Settings().accessory, ACCESSORY_NONE)

    def test_accessory_is_normalized(self) -> None:
        self.assertEqual(normalize_accessory("Hat"), "hat")
        self.assertEqual(normalize_accessory("  шляпа "), "шляпа")
        self.assertEqual(normalize_accessory(None), ACCESSORY_NONE)
        self.assertEqual(normalize_accessory(""), ACCESSORY_NONE)

    def test_accessory_survives_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            settings = Settings()
            settings.update(accessory="hat")
            settings.save(path)
            loaded = Settings.load(path)
        self.assertEqual(loaded.accessory, "hat")
        # снять аксессуар тоже можно — значение пишется в файл
        loaded.update(accessory=ACCESSORY_NONE)
        self.assertEqual(loaded.accessory, ACCESSORY_NONE)


class SettingsFileTest(unittest.TestCase):
    """Файл читается и пишется; битый или неполный не ломает запуск."""

    def test_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(
                speed_multiplier=1.5, apple_spawn_interval=15.0,
                reaction_radius=250.0, hide_in_fullscreen=False,
            ).save(path)
            loaded = Settings.load(path)
        self.assertAlmostEqual(loaded.speed_multiplier, 1.5)
        self.assertAlmostEqual(loaded.apple_spawn_interval, 15.0)
        self.assertAlmostEqual(loaded.reaction_radius, 250.0)
        self.assertFalse(loaded.hide_in_fullscreen)

    def test_missing_file_is_created(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            settings = Settings.load(path)
            self.assertTrue(path.is_file())
        self.assertAlmostEqual(settings.speed_multiplier, 1.0)

    def test_broken_file_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text("{не json", encoding="utf-8")
            settings = Settings.load(path)
        self.assertAlmostEqual(settings.speed_multiplier, 1.0)

    def test_partial_file_keeps_other_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(
                json.dumps({"speed_multiplier": 0.75, "лишний_ключ": 1}),
                encoding="utf-8",
            )
            settings = Settings.load(path)
        self.assertAlmostEqual(settings.speed_multiplier, 0.75)
        self.assertAlmostEqual(settings.reaction_radius, config.NOTICE_RADIUS)


class SettingsAffectBehaviorTest(unittest.TestCase):
    """Ползунки действительно меняют поведение, причём без перезапуска."""

    def test_reaction_radius_scales_panic_and_curious(self) -> None:
        settings = Settings(reaction_radius=600.0)
        bat = Bat(BOUNDS, settings=settings)
        self.assertAlmostEqual(bat.panic_radius, 600.0 * 150.0 / 400.0)
        self.assertAlmostEqual(bat.curious_radius, 600.0 * 100.0 / 400.0)

        settings.update(reaction_radius=200.0)  # ползунок подвинули на ходу
        self.assertAlmostEqual(bat.panic_radius, 75.0)
        self.assertAlmostEqual(bat.curious_radius, 50.0)

    def test_speed_multiplier_scales_speed(self) -> None:
        settings = Settings(speed_multiplier=2.0)
        bat = Bat(BOUNDS, settings=settings)
        self.assertAlmostEqual(bat._speed(config.PATROL_SPEED),
                               config.PATROL_SPEED * 2.0)
        settings.update(speed_multiplier=0.5)
        self.assertAlmostEqual(bat._speed(config.HUNT_SPEED),
                               config.HUNT_SPEED * 0.5)

    def test_lowered_apple_interval_shortens_timer(self) -> None:
        settings = Settings(apple_spawn_interval=120.0)
        manager = AppleManager(BOUNDS, random.Random(7), settings)
        self.assertGreater(manager.spawn_timer, 60.0)

        settings.update(apple_spawn_interval=10.0)
        manager.update(1.0 / 60.0)
        self.assertLessEqual(manager.spawn_timer, 12.5)


class DecorAndClickSettingsTests(unittest.TestCase):
    """«Масштаб декораций» и «гладить кликом» (задачи 22 и 24)."""

    def test_defaults(self) -> None:
        settings = Settings()
        self.assertAlmostEqual(settings.decor_scale, 1.0)
        self.assertFalse(settings.clickable)

    def test_scale_range_is_a_tenth_to_two(self) -> None:
        """Задача 27: единственный ползунок — 0.1…2.0 (1.0 = «как нарисовано»)."""
        self.assertAlmostEqual(DECOR_SCALE_MIN, 0.1)
        self.assertAlmostEqual(DECOR_SCALE_MAX, 2.0)

    def test_decor_scale_is_clamped(self) -> None:
        self.assertAlmostEqual(
            Settings(decor_scale=9.0).sanitize().decor_scale, DECOR_SCALE_MAX
        )
        self.assertAlmostEqual(
            Settings(decor_scale=0.01).sanitize().decor_scale, DECOR_SCALE_MIN
        )

    def test_decor_scale_and_clickable_change_through_update(self) -> None:
        settings = Settings()
        settings.update(decor_scale=0.65, clickable=True)
        self.assertAlmostEqual(settings.decor_scale, 0.65)
        self.assertTrue(settings.clickable)

    def test_roundtrip_in_file(self) -> None:
        settings = Settings(decor_scale=0.75, clickable=True)
        data = settings.to_dict()
        self.assertAlmostEqual(data["decor_scale"], 0.75)
        self.assertTrue(data["clickable"])
        restored = Settings.from_dict(data)
        self.assertAlmostEqual(restored.decor_scale, 0.75)
        self.assertTrue(restored.clickable)

    def test_old_file_without_new_keys_uses_defaults(self) -> None:
        restored = Settings.from_dict({"speed_multiplier": 1.2})
        self.assertAlmostEqual(restored.decor_scale, 1.0)
        self.assertFalse(restored.clickable)

    def test_file_is_written_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(decor_scale=0.35, clickable=True).save(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertAlmostEqual(data["decor_scale"], 0.35)
            restored = Settings.load(path, create=False)
        self.assertAlmostEqual(restored.decor_scale, 0.35)
        self.assertTrue(restored.clickable)


class TooltipSettingsTests(unittest.TestCase):
    """Задача 23: подсказки в окне настроек можно выключить (вкл по умолчанию)."""

    def test_tooltips_are_on_by_default(self) -> None:
        self.assertTrue(Settings().show_tooltips)

    def test_tooltips_change_through_update(self) -> None:
        settings = Settings()
        settings.update(show_tooltips=False)
        self.assertFalse(settings.show_tooltips)

    def test_tooltips_survive_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(show_tooltips=False).save(path)
            restored = Settings.load(path, create=False)
        self.assertFalse(restored.show_tooltips)
        self.assertIn("show_tooltips", Settings().to_dict())

    def test_old_file_without_the_key_keeps_tooltips_on(self) -> None:
        self.assertTrue(Settings.from_dict({"speed_multiplier": 1.2}).show_tooltips)


class SingleScaleSliderTests(unittest.TestCase):
    """Задача 27: ползунок масштаба ОДИН — «Масштаб декораций» 0.1…2.0.

    Ползунок «Размер цветов» (`flower_scale`) удалён и из настроек, и из
    `settings.json`: значение `decor_scale` теперь применяется к каждой теме
    по-своему (гирлянда и ветвь, паутина, размер цветка).
    """

    def test_flower_scale_is_gone_from_the_file(self) -> None:
        self.assertNotIn("flower_scale", Settings().to_dict())

    def test_settings_has_no_flower_scale_field(self) -> None:
        with self.assertRaises(TypeError):
            Settings(flower_scale=1.5)      # noqa - такого поля больше нет

    def test_old_file_with_flower_scale_is_read_without_error(self) -> None:
        """Старый `settings.json` с `flower_scale` не ломает запуск."""
        restored = Settings.from_dict({"decor_scale": 0.4, "flower_scale": 1.75})
        self.assertAlmostEqual(restored.decor_scale, 0.4)
        self.assertFalse(hasattr(restored, "flower_scale"))

    def test_decor_scale_reaches_every_theme(self) -> None:
        """Одно значение — и гирлянда, и паутина, и цветок считаются от него."""
        from bat import themes

        small = Settings(decor_scale=0.5)
        large = Settings(decor_scale=2.0)
        self.assertLess(themes.flower_size(small.decor_scale),
                        themes.flower_size(large.decor_scale))
        self.assertLess(
            themes.band_side(1080, themes.GARLAND_BAND_FRACTION, small.decor_scale),
            themes.band_side(1080, themes.GARLAND_BAND_FRACTION, large.decor_scale),
        )
        self.assertEqual(themes.flower_size(Settings().decor_scale),
                         themes.flower_size(1.0),
                         "по умолчанию цветок нормальный, 56×56")


if __name__ == "__main__":
    unittest.main()
