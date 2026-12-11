# -*- coding: utf-8 -*-
"""Тесты звука: загрузка WAV, «отдых» эффектов, громкости, выключение музыки.

`pygame` не нужен: поддельный модуль подставляется в конструктор `Audio`,
поэтому тесты идут и в CI без звукового устройства.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import audio as audio_module            # noqa: E402
from bat.audio import (                          # noqa: E402
    COOLDOWNS, EFFECT_CRUNCH, EFFECT_FLAP, EFFECT_SCARED, EFFECTS, MUSIC_LOOP, Audio,
)
from bat.settings import Settings                # noqa: E402


class FakeSound:
    """Вместо `pygame.mixer.Sound`: запоминает громкость и число проигрываний."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.volume = 1.0
        self.plays = 0

    def set_volume(self, value: float) -> None:
        self.volume = float(value)

    def play(self):
        self.plays += 1
        return FakeChannel()


class FakeChannel:
    """Канал: помнит, что на нём играли, и умеет глохнуть."""

    def __init__(self) -> None:
        self.played: list[tuple[str, int]] = []
        self.volume = 1.0
        self.stopped = False

    def play(self, sound, loops: int = 0) -> "FakeChannel":
        self.played.append((getattr(sound, "path", "?"), loops))
        self.stopped = False
        return self

    def stop(self) -> None:
        self.stopped = True

    def set_volume(self, value: float) -> None:
        self.volume = float(value)


class FakeMixer:
    """Подделка `pygame.mixer`: всё то, что зовёт `bat/audio.py`."""

    def __init__(self) -> None:
        self.initialized = False
        self.quit_called = False
        self.stopped = False
        self.num_channels = 0
        self.reserved = 0
        self.sounds: list[FakeSound] = []
        self.channels: dict[int, FakeChannel] = {}

    def init(self, **kwargs) -> None:
        self.initialized = True
        self.init_kwargs = kwargs

    def set_num_channels(self, count: int) -> None:
        self.num_channels = count

    def set_reserved(self, count: int) -> None:
        self.reserved = count

    def Sound(self, path: str) -> FakeSound:          # noqa: N802 - как в pygame
        sound = FakeSound(path)
        self.sounds.append(sound)
        return sound

    def Channel(self, index: int) -> FakeChannel:     # noqa: N802 - как в pygame
        channel = FakeChannel()
        self.channels[index] = channel
        return channel

    def stop(self) -> None:
        self.stopped = True

    def quit(self) -> None:
        self.quit_called = True


class FakePygame:
    """Минимальный «pygame» с одним mixer-ом."""

    def __init__(self) -> None:
        self.mixer = FakeMixer()


def make_audio_dir(folder: Path, names=EFFECTS + (MUSIC_LOOP,)) -> Path:
    """Кладёт в папку файлы-заглушки с нужными именами (содержимое не читается)."""
    for name in names:
        (folder / f"{name}.wav").write_bytes(b"RIFF....WAVE")
    return folder


class AudioStartTests(unittest.TestCase):
    def test_without_pygame_sound_is_silent(self) -> None:
        audio = Audio(pygame_module=None)
        with mock.patch.object(audio_module, "_import_pygame", return_value=None):
            self.assertFalse(audio.start())
        self.assertFalse(audio.available)
        self.assertFalse(audio.play(EFFECT_FLAP))

    def test_loads_all_wav_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = make_audio_dir(Path(folder))
            fake = FakePygame()
            audio = Audio(audio_dir=path, settings=Settings(), pygame_module=fake)
            self.assertTrue(audio.start())
            self.assertTrue(fake.mixer.initialized)
            self.assertEqual(set(audio.loaded), set(EFFECTS) | {MUSIC_LOOP})
            self.assertEqual(fake.mixer.init_kwargs["frequency"], 22050)
            self.assertEqual(fake.mixer.reserved, 1)

    def test_missing_files_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = make_audio_dir(Path(folder), names=(EFFECT_FLAP,))
            fake = FakePygame()
            audio = Audio(audio_dir=path, settings=Settings(), pygame_module=fake)
            self.assertTrue(audio.start())
            self.assertEqual(audio.loaded, (EFFECT_FLAP,))
            self.assertFalse(audio.music_playing)

    def test_broken_mixer_means_no_sound(self) -> None:
        fake = FakePygame()

        def boom(**kwargs):
            raise RuntimeError("нет устройства")

        fake.mixer.init = boom
        audio = Audio(settings=Settings(), pygame_module=fake)
        self.assertFalse(audio.start())
        self.assertFalse(audio.available)

    def test_stop_quits_mixer(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = make_audio_dir(Path(folder))
            fake = FakePygame()
            audio = Audio(audio_dir=path, settings=Settings(), pygame_module=fake)
            audio.start()
            audio.stop()
            self.assertTrue(fake.mixer.quit_called)
            self.assertFalse(audio.available)


class Clock:
    """Управляемое время, чтобы проверять «отдых» эффектов без sleep."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class AudioBehaviourTests(unittest.TestCase):
    def make(self, settings: Settings | None = None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = make_audio_dir(Path(folder.name))
        fake = FakePygame()
        clock = Clock()
        audio = Audio(audio_dir=path, settings=settings or Settings(),
                      clock=clock, pygame_module=fake)
        self.assertTrue(audio.start())
        return audio, fake, clock

    def test_effect_plays_once_per_cooldown(self) -> None:
        audio, fake, clock = self.make()
        self.assertTrue(audio.play(EFFECT_FLAP))
        self.assertFalse(audio.play(EFFECT_FLAP), "второй писк слишком рано")
        clock.advance(COOLDOWNS[EFFECT_FLAP] + 0.1)
        self.assertTrue(audio.play(EFFECT_FLAP))

    def test_different_effects_do_not_block_each_other(self) -> None:
        audio, _, _ = self.make()
        self.assertTrue(audio.play(EFFECT_FLAP))
        self.assertTrue(audio.play(EFFECT_CRUNCH))
        self.assertTrue(audio.play(EFFECT_SCARED))

    def test_mute_stops_effects(self) -> None:
        settings = Settings(sound_effects=False)
        audio, fake, _ = self.make(settings)
        sound = next(item for item in fake.mixer.sounds if item.path.endswith("squeak.wav"))
        self.assertAlmostEqual(sound.volume, 0.0)
        self.assertFalse(audio.play(EFFECT_FLAP))
        self.assertTrue(audio.play(EFFECT_FLAP, force=True), "force играет и при выкл.")

    def test_effect_volume_comes_from_settings(self) -> None:
        settings = Settings(sound_effects=True, sound_effects_volume=0.4)
        audio, fake, _ = self.make(settings)
        crunch = next(item for item in fake.mixer.sounds if item.path.endswith("crunch.wav"))
        self.assertAlmostEqual(crunch.volume, 0.4)

    def test_music_starts_on_its_own_channel(self) -> None:
        audio, fake, _ = self.make(Settings(music=True, music_volume=0.3))
        self.assertTrue(audio.music_playing)
        channel = fake.mixer.channels[audio_module.MUSIC_CHANNEL]
        self.assertEqual(len(channel.played), 1)
        self.assertEqual(channel.played[0][1], -1, "музыка должна зацикливаться")
        self.assertAlmostEqual(channel.volume, 0.3)

    def test_music_switch_off_stops_the_loop(self) -> None:
        settings = Settings(music=True)
        audio, fake, _ = self.make(settings)
        channel = fake.mixer.channels[audio_module.MUSIC_CHANNEL]
        settings.update(music=False)
        audio.apply_settings()
        self.assertTrue(channel.stopped)
        self.assertFalse(audio.music_playing)
        self.assertAlmostEqual(channel.volume, 0.0)

    def test_unknown_sound_is_ignored(self) -> None:
        audio, _, _ = self.make()
        self.assertFalse(audio.play("нет-такого-звука"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
