# -*- coding: utf-8 -*-
"""Звук виджета: короткие эффекты и фоновая музыка через `pygame.mixer`.

Почему `pygame.mixer`, а не `winsound`: только он умеет **свою** громкость
(эффекты и музыка отдельно), несколько звуков одновременно и бесшовную петлю
музыки — `winsound` играет один файл за раз и не знает громкости.

Важные свойства модуля:

* `pygame` импортируется **лениво** и только здесь — если пакета нет или в
  системе нет звукового устройства, виджет работает молча, а в лог пишется
  одна понятная строка (то же поведение в CI и в `--self-test`);
* в тестах поддельный «pygame» подставляется в конструктор, поэтому звук
  проверяется без реального аудиоустройства;
* у каждого эффекта свой «отдых» (`COOLDOWNS`), иначе писк на каждом кадре
  превратился бы в треск;
* громкость берётся из `Settings` (`sound_effects_volume`, `music_volume`),
  выключатели — `sound_effects` и `music`; всё применяется на ходу.

Файлы звуков создаёт `tools\\make_sounds.py` в `assets\\audio\\` — обычные WAV
22 050 Гц/моно, синтезированные стандартной библиотекой (никаких скачанных mp3).
"""

from __future__ import annotations

import time
from pathlib import Path

from bat import config
from bat.log import get_logger

log = get_logger()

# имена звуков (они же — имена файлов без расширения)
EFFECT_FLAP = "squeak"        # тихий писк в полёте
EFFECT_SCARED = "scared"      # испуг
EFFECT_CRUNCH = "crunch"      # хруст яблока
EFFECT_CHIME = "chime"        # «поймала яблоко»
MUSIC_LOOP = "music"          # фоновая мелодия

EFFECTS: tuple[str, ...] = (EFFECT_FLAP, EFFECT_SCARED, EFFECT_CRUNCH, EFFECT_CHIME)

# сколько секунд звук «отдыхает» после проигрывания
COOLDOWNS: dict[str, float] = {
    EFFECT_FLAP: 6.0,
    EFFECT_SCARED: 1.2,
    EFFECT_CRUNCH: 0.18,
    EFFECT_CHIME: 1.2,
    MUSIC_LOOP: 0.0,
}

SAMPLE_RATE = 22_050
MUSIC_CHANNEL = 0             # канал 0 зарезервирован под музыку
CHANNELS = 8
DEFAULT_EFFECT_VOLUME = 0.6
DEFAULT_MUSIC_VOLUME = 0.35


def _import_pygame():
    """`pygame` или None, если пакета нет (в тестах подменяется)."""
    try:
        import pygame            # мягкий импорт: без звука виджет всё равно жив
    except Exception as exc:     # noqa: BLE001 - любой сбой пакета = тихий режим
        log.warning("pygame недоступен — работаю без звука: %s", exc)
        return None
    return pygame


class Audio:
    """Звуки виджета: `play()` для эффектов, музыка отдельным каналом.

    Объект создаётся всегда (даже без звуковой карты): `start()` возвращает
    `False`, если звук недоступен, а `play()` просто ничего не делает.
    """

    def __init__(self, audio_dir: Path | None = None, settings=None,
                 clock=None, pygame_module=None) -> None:
        self.audio_dir = Path(audio_dir) if audio_dir else config.AUDIO_DIR
        self.settings = settings
        self._clock = clock or time.monotonic
        self._pygame_module = pygame_module
        self._mixer = None
        self._failed = False
        self._sounds: dict[str, object] = {}
        self._music_channel = None
        self._music_playing = False
        self._last_played: dict[str, float] = {}
        self._applied: tuple | None = None
        self._missing_warned: set[str] = set()

    # -- состояние -----------------------------------------------------------
    @property
    def available(self) -> bool:
        """Инициализирован ли микшер (True — звук реально может играть)."""
        return self._mixer is not None

    @property
    def music_playing(self) -> bool:
        return self._music_playing

    @property
    def loaded(self) -> tuple[str, ...]:
        """Какие звуки загрузились (для лога и тестов)."""
        return tuple(sorted(self._sounds))

    def path_for(self, name: str) -> Path:
        return self.audio_dir / f"{name}.wav"

    # -- запуск и остановка --------------------------------------------------
    def start(self) -> bool:
        """Инициализирует микшер и грузит WAV; False — звука не будет."""
        if self._mixer is not None:
            return True
        if self._failed:
            return False

        pygame = self._pygame_module or _import_pygame()
        if pygame is None:
            self._failed = True
            return False

        try:
            pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1, buffer=512)
            pygame.mixer.set_num_channels(CHANNELS)
            pygame.mixer.set_reserved(1)          # канал 0 — только музыка
        except Exception as exc:  # noqa: BLE001 - нет устройства/драйвера
            log.warning("звук недоступен (микшер не запустился): %s", exc)
            self._failed = True
            return False

        self._mixer = pygame.mixer
        self._load_sounds(pygame)
        self.apply_settings(force=True)
        log.info(
            "звук: загружено %d из %d (%s)",
            len(self._sounds), len(EFFECTS) + 1, ", ".join(self.loaded) or "—",
        )
        return True

    def _load_sounds(self, pygame) -> None:
        """Грузит WAV-файлы; отсутствующие просто пропускает."""
        for name in (*EFFECTS, MUSIC_LOOP):
            path = self.path_for(name)
            if not path.is_file():
                if name not in self._missing_warned:
                    self._missing_warned.add(name)
                    log.warning(
                        "нет файла звука %s — создайте его: "
                        "py -3.15 tools\\make_sounds.py", path,
                    )
                continue
            try:
                self._sounds[name] = pygame.mixer.Sound(str(path))
            except Exception:  # noqa: BLE001 - битый файл не должен ронять виджет
                log.warning("звук %s не загрузился", path.name, exc_info=True)

    def stop(self) -> None:
        """Гасит музыку и закрывает микшер (вызывается при выходе)."""
        mixer, self._mixer = self._mixer, None
        self._music_playing = False
        self._music_channel = None
        self._sounds.clear()
        self._applied = None
        if mixer is None:
            return
        try:
            mixer.stop()
            mixer.quit()
            log.info("звук выключен")
        except Exception:  # noqa: BLE001 - при выходе важнее не упасть
            log.debug("ошибка при остановке звука", exc_info=True)

    # -- настройки -----------------------------------------------------------
    def _settings_values(self) -> tuple[bool, float, bool, float]:
        """(эффекты вкл, их громкость, музыка вкл, её громкость) из настроек."""
        settings = self.settings
        if settings is None:
            return True, DEFAULT_EFFECT_VOLUME, True, DEFAULT_MUSIC_VOLUME
        return (
            bool(getattr(settings, "sound_effects", True)),
            float(getattr(settings, "sound_effects_volume", DEFAULT_EFFECT_VOLUME)),
            bool(getattr(settings, "music", True)),
            float(getattr(settings, "music_volume", DEFAULT_MUSIC_VOLUME)),
        )

    def apply_settings(self, force: bool = False) -> None:
        """Применяет громкости и вкл/выкл из настроек (каждый кадр — бесплатно)."""
        values = self._settings_values()
        if not force and values == self._applied:
            return
        self._applied = values
        effects_on, effects_volume, music_on, music_volume = values
        if not self.available:
            return

        for name in EFFECTS:
            sound = self._sounds.get(name)
            if sound is not None:
                sound.set_volume(effects_volume if effects_on else 0.0)
        self._apply_music(music_on, music_volume)

    def _apply_music(self, enabled: bool, volume: float) -> None:
        """Включает/выключает петлю музыки и её громкость."""
        if not self.available:
            return
        mixer = self._mixer
        if self._music_channel is None:
            try:
                self._music_channel = mixer.Channel(MUSIC_CHANNEL)
            except Exception:  # noqa: BLE001
                log.debug("канал музыки недоступен", exc_info=True)
                return
        music = self._sounds.get(MUSIC_LOOP)
        if music is None:
            return
        try:
            if enabled and not self._music_playing:
                self._music_channel.play(music, loops=-1)
                self._music_playing = True
                log.info("музыка: играет (громкость %.0f %%)", volume * 100)
            elif not enabled and self._music_playing:
                self._music_channel.stop()
                self._music_playing = False
                log.info("музыка: выключена")
            self._music_channel.set_volume(volume if enabled else 0.0)
        except Exception:  # noqa: BLE001
            log.debug("не удалось переключить музыку", exc_info=True)

    # -- воспроизведение -----------------------------------------------------
    def play(self, name: str, force: bool = False) -> bool:
        """Играет эффект, если он есть, включён и не «отдыхает»; True — сыграли."""
        if not self.available or name not in EFFECTS:
            return False
        effects_on, _, _, _ = self._settings_values()
        if not effects_on and not force:
            return False
        sound = self._sounds.get(name)
        if sound is None:
            return False

        now = self._clock()
        cooldown = COOLDOWNS.get(name, 0.0)
        last = self._last_played.get(name)
        if last is not None and now - last < cooldown and not force:
            return False
        try:
            sound.play()
        except Exception:  # noqa: BLE001 - канал занят/микшер упал
            log.debug("звук %s не сыграл", name, exc_info=True)
            return False
        self._last_played[name] = now
        return True
