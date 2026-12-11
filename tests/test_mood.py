# -*- coding: utf-8 -*-
"""Тесты настроения/приручения: доверие, подписи, влияние на пороги, файл."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bat.entity_bat import Bat
from bat.mood import (
    MOOD_MAX, MOOD_MIN, MOOD_START, NEUTRAL, Mood,
)

BOUNDS = (0, 0, 1920, 1080)


class MoodValueTest(unittest.TestCase):
    def test_starts_neutral_and_balanced(self) -> None:
        mood = Mood(path=Path(tempfile.gettempdir()) / "нет-такого-файла.json")
        self.assertAlmostEqual(mood.value, MOOD_START)
        self.assertAlmostEqual(mood.tame, 0.5)
        self.assertEqual(mood.label, "спокойная")
        # при нейтральном настроении поведение ровно как в config.py
        self.assertAlmostEqual(mood.panic_scale, 1.0)
        self.assertAlmostEqual(mood.curious_scale, 1.0)
        self.assertAlmostEqual(mood.flee_scale, 1.0)

    def test_fed_increases_and_scared_decreases(self) -> None:
        mood = Mood(50.0)
        mood.note_fed()
        self.assertGreater(mood.value, 50.0)
        before = mood.value
        mood.note_scared()
        self.assertLess(mood.value, before)

    def test_value_is_clamped(self) -> None:
        wild = Mood(MOOD_MIN)
        for _ in range(30):
            wild.note_scared()
        self.assertAlmostEqual(wild.value, MOOD_MIN)

        tame = Mood(MOOD_MAX)
        for _ in range(30):
            tame.note_fed()
        self.assertAlmostEqual(tame.value, MOOD_MAX)

    def test_labels_and_extremes(self) -> None:
        self.assertEqual(Mood(95.0).label, "ручная")
        self.assertEqual(Mood(60.0).label, "спокойная")
        self.assertEqual(Mood(30.0).label, "настороженная")
        self.assertEqual(Mood(5.0).label, "дикая")

    def test_wild_bat_panics_further_and_tame_bat_comes_closer(self) -> None:
        wild, tame = Mood(MOOD_MIN), Mood(MOOD_MAX)
        self.assertGreater(wild.panic_scale, 1.0)
        self.assertLess(tame.panic_scale, 1.0)
        self.assertLess(wild.curious_scale, 1.0)
        self.assertGreater(tame.curious_scale, 1.0)

    def test_drift_returns_to_neutral(self) -> None:
        mood = Mood(90.0)
        for _ in range(600):
            mood.drift(0.5)          # 5 минут «без общения»
        self.assertLess(mood.value, 90.0)
        self.assertGreater(mood.value, NEUTRAL - 0.001)

        mood = Mood(10.0)
        for _ in range(600):
            mood.drift(0.5)
        self.assertLessEqual(mood.value, NEUTRAL + 0.001)

    def test_calm_hanging_raises_trust(self) -> None:
        mood = Mood(50.0)
        for _ in range(60):
            mood.note_calm(1.0 / 60.0)
        self.assertGreater(mood.value, 50.0)


class MoodFileTest(unittest.TestCase):
    def test_save_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mood.json"
            mood = Mood(72.0, path=path)
            mood.save(force=True)
            self.assertTrue(path.is_file())
            restored = Mood.load_from(path)
        self.assertAlmostEqual(restored.value, 72.0)
        self.assertEqual(restored.label, "спокойная")

    def test_broken_file_falls_back_to_neutral(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mood.json"
            path.write_text("не json", encoding="utf-8")
            mood = Mood.load_from(path)
        self.assertAlmostEqual(mood.value, MOOD_START)


class MoodAffectsBatTest(unittest.TestCase):
    """Настроение меняет пороги поведения через `Bat`, не ломая FSM."""

    def test_panic_radius_depends_on_mood(self) -> None:
        wild = Bat(BOUNDS, mood=Mood(MOOD_MIN))
        tame = Bat(BOUNDS, mood=Mood(MOOD_MAX))
        self.assertGreater(wild.panic_radius, tame.panic_radius)
        self.assertLess(wild.curious_radius, tame.curious_radius)

    def test_feeding_raises_bat_mood(self) -> None:
        mood = Mood(50.0)
        bat = Bat(BOUNDS, mood=mood)
        before = mood.value
        bat.mood.note_fed()          # тот же вызов, что делает _hunt при поедании
        self.assertGreater(mood.value, before)
        self.assertIs(bat.mood, mood)


if __name__ == "__main__":
    unittest.main()
