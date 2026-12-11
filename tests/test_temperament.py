# -*- coding: utf-8 -*-
"""Тесты характера (темперамента): множители, файл, влияние на `Bat`."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                            # noqa: E402
from bat.entity_bat import Bat                    # noqa: E402
from bat.settings import (                        # noqa: E402
    TEMPERAMENT_CALM, TEMPERAMENT_CHOICES, TEMPERAMENT_LABELS, TEMPERAMENT_NORMAL,
    TEMPERAMENT_PLAYFUL, TEMPERAMENTS, Settings, normalize_temperament,
)

BOUNDS = (0, 0, 1920, 1080)


class TemperamentValueTest(unittest.TestCase):
    def test_default_is_normal_and_neutral(self) -> None:
        settings = Settings()
        self.assertEqual(settings.temperament, TEMPERAMENT_NORMAL)
        self.assertAlmostEqual(settings.effective_panic_radius, settings.panic_radius)
        self.assertAlmostEqual(settings.effective_curious_radius,
                               settings.curious_radius)
        self.assertAlmostEqual(settings.effective_speed_multiplier,
                               settings.speed_multiplier)

    def test_calm_is_gentler_playful_is_sharper(self) -> None:
        calm = Settings(temperament=TEMPERAMENT_CALM)
        playful = Settings(temperament=TEMPERAMENT_PLAYFUL)
        self.assertLess(calm.effective_panic_radius, playful.effective_panic_radius)
        self.assertGreater(calm.effective_curious_radius,
                           playful.effective_curious_radius)
        self.assertLess(calm.effective_speed_multiplier,
                        playful.effective_speed_multiplier)

    def test_every_choice_has_label_and_profile(self) -> None:
        for key in TEMPERAMENT_CHOICES:
            self.assertIn(key, TEMPERAMENT_LABELS)
            profile = TEMPERAMENTS[key]
            self.assertGreater(profile.panic, 0.0)
            self.assertGreater(profile.curious, 0.0)
            self.assertGreater(profile.speed, 0.0)
            self.assertTrue(profile.hint)

    def test_normalization_accepts_key_label_and_garbage(self) -> None:
        self.assertEqual(normalize_temperament(TEMPERAMENT_PLAYFUL),
                         TEMPERAMENT_PLAYFUL)
        self.assertEqual(normalize_temperament("Игривый"), TEMPERAMENT_PLAYFUL)
        self.assertEqual(normalize_temperament("спокойный"), TEMPERAMENT_CALM)
        self.assertEqual(normalize_temperament("что-то ещё"), TEMPERAMENT_NORMAL)
        self.assertEqual(normalize_temperament(None), TEMPERAMENT_NORMAL)

    def test_sanitize_fixes_unknown_value(self) -> None:
        self.assertEqual(Settings(temperament="хаос").sanitize().temperament,
                         TEMPERAMENT_NORMAL)


class TemperamentFileTest(unittest.TestCase):
    def test_temperament_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings(temperament=TEMPERAMENT_PLAYFUL).save(path)
            loaded = Settings.load(path)
        self.assertEqual(loaded.temperament, TEMPERAMENT_PLAYFUL)

    def test_update_changes_temperament(self) -> None:
        settings = Settings()
        settings.update(temperament=TEMPERAMENT_CALM)
        self.assertEqual(settings.temperament, TEMPERAMENT_CALM)
        self.assertAlmostEqual(
            settings.effective_speed_multiplier,
            settings.speed_multiplier * TEMPERAMENTS[TEMPERAMENT_CALM].speed,
        )


class TemperamentAffectsBatTest(unittest.TestCase):
    def test_calm_bat_has_smaller_panic_and_slower_flight(self) -> None:
        normal = Bat(BOUNDS, settings=Settings())
        calm = Bat(BOUNDS, settings=Settings(temperament=TEMPERAMENT_CALM))
        playful = Bat(BOUNDS, settings=Settings(temperament=TEMPERAMENT_PLAYFUL))
        self.assertLess(calm.panic_radius, normal.panic_radius)
        self.assertGreater(playful.panic_radius, normal.panic_radius)
        self.assertGreater(calm.curious_radius, playful.curious_radius)
        self.assertLess(calm._speed(config.PATROL_SPEED),
                        playful._speed(config.PATROL_SPEED))

    def test_change_applies_without_restart(self) -> None:
        settings = Settings()
        bat = Bat(BOUNDS, settings=settings)
        before = bat.panic_radius
        settings.update(temperament=TEMPERAMENT_PLAYFUL)
        self.assertGreater(bat.panic_radius, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
