# -*- coding: utf-8 -*-
"""Пользовательские настройки виджета: чтение и запись `settings.json`.

Файл лежит рядом с проектом (запуск из исходников) или рядом с `.exe`. Значения
зажимаются в допустимый диапазон, поэтому испорченный или недописанный файл не
ломает запуск — берутся значения по умолчанию.

Настройки читаются «на лету»: ползунки в окне меняют объект `Settings`, а
поведение (`Bat`, `AppleManager`) берёт числа из него каждый кадр, поэтому
перезапуск не нужен.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from bat import config
from bat.log import get_logger

log = get_logger()

SETTINGS_NAME = "settings.json"

# --- допустимые диапазоны (ими же ограничены ползунки в окне настроек) ---
SPEED_MIN, SPEED_MAX = 0.5, 2.0
SPAWN_MIN, SPAWN_MAX = 10.0, 120.0
RADIUS_MIN, RADIUS_MAX = 100.0, 600.0
VOLUME_MIN, VOLUME_MAX = 0.0, 1.0
# «Масштаб декораций» (задачи 22, 24 и 27): ОДИН ползунок на все темы.
# 1.0 — «как нарисовано» (гирлянда 16 % высоты экрана, цветок 56×56, паутина
# 22 % короткой стороны), 0.1 — совсем мелко, 2.0 — вдвое крупнее.
# Задача 27: ползунок «Размер цветов» (`flower_scale`) убран — у каждой темы
# своё применение этого же значения (`bat\\themes.py`):
#   «Новый год»  — гирлянда и еловая ветвь;
#   «8 Марта»    — базовый размер цветка (1.0 → ровно 56×56);
#   «Хэллоуин»   — паутина в верхних углах.
DECOR_SCALE_MIN, DECOR_SCALE_MAX = 0.1, 2.0
SPAWN_JITTER = 0.25            # ±25 % от интервала: яблоки не сыпятся «по часам»

# --- праздничные темы рабочего стола (выпадающий список в окне настроек) ---
THEME_NONE = "none"
THEME_HALLOWEEN = "halloween"
THEME_NEWYEAR = "newyear"
THEME_MARCH8 = "march8"
THEME_CHOICES: tuple[str, ...] = (
    THEME_NONE, THEME_HALLOWEEN, THEME_NEWYEAR, THEME_MARCH8,
)
THEME_LABELS: dict[str, str] = {
    THEME_NONE: "Нет",
    THEME_HALLOWEEN: "Хэллоуин",
    THEME_NEWYEAR: "Новый год",
    THEME_MARCH8: "8 Марта",
}

# --- аксессуар на мыши (выпадающий список в окне настроек) ---
# Ключ — имя файла в `assets\custom\accessories\` без расширения (`hat.png` → `hat`).
ACCESSORY_NONE = "none"


# --- характер мыши (SegmentedButton в окне настроек) ---
TEMPERAMENT_CALM = "calm"
TEMPERAMENT_NORMAL = "normal"
TEMPERAMENT_PLAYFUL = "playful"
TEMPERAMENT_CHOICES: tuple[str, ...] = (
    TEMPERAMENT_CALM, TEMPERAMENT_NORMAL, TEMPERAMENT_PLAYFUL,
)
TEMPERAMENT_LABELS: dict[str, str] = {
    TEMPERAMENT_CALM: "Спокойный",
    TEMPERAMENT_NORMAL: "Обычный",
    TEMPERAMENT_PLAYFUL: "Игривый",
}


@dataclass(frozen=True)
class TemperamentProfile:
    """Во сколько раз характер множит пороги и скорость."""

    panic: float           # радиус паники
    curious: float         # радиус любопытства
    speed: float           # множитель скорости (поверх ползунка)
    hint: str              # подпись для окна настроек


TEMPERAMENTS: dict[str, TemperamentProfile] = {
    TEMPERAMENT_CALM: TemperamentProfile(
        0.80, 1.30, 0.85, "пугается позже, подпускает близко и летает неспешно",
    ),
    TEMPERAMENT_NORMAL: TemperamentProfile(
        1.00, 1.00, 1.00, "ведёт себя обычно: и пугается, и любопытничает в меру",
    ),
    TEMPERAMENT_PLAYFUL: TemperamentProfile(
        1.25, 0.85, 1.20, "шарахается издалека, быстрая и любопытная",
    ),
}


def normalize_temperament(value: object) -> str:
    """Приводит значение из файла к ключу характера (принимает и русскую подпись)."""
    if isinstance(value, str):
        text = value.strip()
        if text in TEMPERAMENTS:
            return text
        for key, label in TEMPERAMENT_LABELS.items():
            if text.lower() == label.lower():
                return key
    return TEMPERAMENT_NORMAL


def normalize_theme(value: object) -> str:
    """Приводит значение из файла к ключу темы (принимает и русскую подпись)."""
    if isinstance(value, str):
        text = value.strip()
        if text in THEME_CHOICES:
            return text
        for key, label in THEME_LABELS.items():
            if text.lower() == label.lower():
                return key
    return THEME_NONE


def normalize_accessory(value: object) -> str:
    """Приводит значение из файла к ключу аксессуара (`Hat` → `hat`).

    Ключ — имя файла в `assets\\custom\\accessories\\`, поэтому незнакомое имя не
    отбрасывается: аксессуар мог появиться позже (`hat.png`). Пустое значение —
    «никакой». Подпись для окна настроек даёт `bat\\accessories.py`.
    """
    if isinstance(value, str):
        text = value.strip().lower()
        if text:
            return text
    return ACCESSORY_NONE



def settings_path() -> Path:
    """Где лежит `settings.json`: рядом с `.exe` в сборке, иначе в корне проекта."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / SETTINGS_NAME
    return config.PROJECT_ROOT / SETTINGS_NAME


def clamp(value: float, low: float, high: float) -> float:
    """Зажимает число в диапазон [low, high]; нечисло даёт low."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(low)
    return float(min(high, max(low, number)))


@dataclass
class Settings:
    """Настройки, которые пользователь крутит в окне (и может править руками)."""

    speed_multiplier: float = 1.0                         # 0.5 .. 2.0
    apple_spawn_interval: float = 40.0                    # 10 .. 120 с
    reaction_radius: float = float(config.NOTICE_RADIUS)  # 100 .. 600 px
    hide_in_fullscreen: bool = True                       # тише в игре/видео
    temperament: str = TEMPERAMENT_NORMAL                 # calm / normal / playful
    # -- звук (задача 7): эффекты и музыка настраиваются отдельно --
    sound_effects: bool = True                            # писк, хруст, колокольчик
    sound_effects_volume: float = 0.6                     # 0.0 .. 1.0
    music: bool = True                                    # фоновая мелодия
    music_volume: float = 0.35                            # 0.0 .. 1.0
    # -- праздничная тема рабочего стола (оверлей) --
    theme: str = THEME_NONE                               # none / halloween / newyear / march8
    # -- размер декораций: ЕДИНСТВЕННЫЙ ползунок масштаба (задачи 22, 24, 27).
    #    Влияет по-разному: гирлянда и ветвь (Новый год), паутина (Хэллоуин),
    #    базовый размер цветка (8 Марта). 1.0 — «как нарисовано».
    decor_scale: float = 1.0                              # 0.1 .. 2.0
    # -- аксессуар на мыши: `hat`, `scarf`… (имя файла в assets\custom\accessories) --
    accessory: str = ACCESSORY_NONE
    # -- «погладить кликом»: клик по мыши → сердечко и +дружба (задача 22) --
    clickable: bool = False
    # -- всплывающие подсказки в окне настроек: вкл/выкл (задача 23) --
    show_tooltips: bool = True

    # -- производные величины ----------------------------------------------
    @property
    def panic_radius(self) -> float:
        """Радиус паники: та же доля от «радиуса реакции», что и в config."""
        return self.reaction_radius * (config.PANIC_RADIUS / config.NOTICE_RADIUS)

    @property
    def curious_radius(self) -> float:
        """Радиус любопытства: та же доля от «радиуса реакции», что и в config."""
        return self.reaction_radius * (config.CURIOUS_RADIUS / config.NOTICE_RADIUS)

    @property
    def temperament_profile(self) -> TemperamentProfile:
        """Множители выбранного характера (неизвестное значение → «обычный»)."""
        return TEMPERAMENTS[normalize_temperament(self.temperament)]

    @property
    def effective_panic_radius(self) -> float:
        """Радиус паники с поправкой на характер мыши."""
        return self.panic_radius * self.temperament_profile.panic

    @property
    def effective_curious_radius(self) -> float:
        """Радиус любопытства с поправкой на характер мыши."""
        return self.curious_radius * self.temperament_profile.curious

    @property
    def effective_speed_multiplier(self) -> float:
        """Скорость: ползунок × характер (в файл пишется только ползунок)."""
        return self.speed_multiplier * self.temperament_profile.speed

    @property
    def spawn_interval_high(self) -> float:
        """Верхняя граница таймера спавна (с учётом разброса)."""
        return self.apple_spawn_interval * (1.0 + SPAWN_JITTER)

    def spawn_interval(self, rng) -> float:
        """Интервал до следующего яблока с разбросом ±25 %."""
        base = self.apple_spawn_interval
        return rng.uniform(base * (1.0 - SPAWN_JITTER), base * (1.0 + SPAWN_JITTER))

    # -- изменение и проверка ----------------------------------------------
    def sanitize(self) -> "Settings":
        """Приводит все значения к допустимым (после ручной правки файла)."""
        self.speed_multiplier = clamp(self.speed_multiplier, SPEED_MIN, SPEED_MAX)
        self.apple_spawn_interval = clamp(
            self.apple_spawn_interval, SPAWN_MIN, SPAWN_MAX
        )
        self.reaction_radius = clamp(self.reaction_radius, RADIUS_MIN, RADIUS_MAX)
        self.hide_in_fullscreen = bool(self.hide_in_fullscreen)
        self.temperament = normalize_temperament(self.temperament)
        self.sound_effects = bool(self.sound_effects)
        self.sound_effects_volume = clamp(
            self.sound_effects_volume, VOLUME_MIN, VOLUME_MAX
        )
        self.music = bool(self.music)
        self.music_volume = clamp(self.music_volume, VOLUME_MIN, VOLUME_MAX)
        self.theme = normalize_theme(self.theme)
        self.decor_scale = clamp(
            self.decor_scale, DECOR_SCALE_MIN, DECOR_SCALE_MAX
        )
        self.accessory = normalize_accessory(self.accessory)
        self.clickable = bool(self.clickable)
        self.show_tooltips = bool(self.show_tooltips)
        return self

    def update(self, *, speed_multiplier: float | None = None,
               apple_spawn_interval: float | None = None,
               reaction_radius: float | None = None,
               hide_in_fullscreen: bool | None = None,
               temperament: str | None = None,
               sound_effects: bool | None = None,
               sound_effects_volume: float | None = None,
               music: bool | None = None,
               music_volume: float | None = None,
               theme: str | None = None,
               decor_scale: float | None = None,
               accessory: str | None = None,
               clickable: bool | None = None,
               show_tooltips: bool | None = None) -> "Settings":
        """Меняет ту часть настроек, что пришла не `None`, затем проверяет."""
        if speed_multiplier is not None:
            self.speed_multiplier = speed_multiplier
        if apple_spawn_interval is not None:
            self.apple_spawn_interval = apple_spawn_interval
        if reaction_radius is not None:
            self.reaction_radius = reaction_radius
        if hide_in_fullscreen is not None:
            self.hide_in_fullscreen = hide_in_fullscreen
        if temperament is not None:
            self.temperament = temperament
        if sound_effects is not None:
            self.sound_effects = sound_effects
        if sound_effects_volume is not None:
            self.sound_effects_volume = sound_effects_volume
        if music is not None:
            self.music = music
        if music_volume is not None:
            self.music_volume = music_volume
        if theme is not None:
            self.theme = theme
        if decor_scale is not None:
            self.decor_scale = decor_scale
        if accessory is not None:
            self.accessory = accessory
        if clickable is not None:
            self.clickable = clickable
        if show_tooltips is not None:
            self.show_tooltips = show_tooltips
        return self.sanitize()

    # -- файл ---------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "speed_multiplier": round(self.speed_multiplier, 3),
            "apple_spawn_interval": round(self.apple_spawn_interval, 1),
            "reaction_radius": round(self.reaction_radius, 1),
            "hide_in_fullscreen": self.hide_in_fullscreen,
            "temperament": self.temperament,
            "sound_effects": self.sound_effects,
            "sound_effects_volume": round(self.sound_effects_volume, 2),
            "music": self.music,
            "music_volume": round(self.music_volume, 2),
            "theme": self.theme,
            "decor_scale": round(self.decor_scale, 2),
            "accessory": self.accessory,
            "clickable": self.clickable,
            "show_tooltips": self.show_tooltips,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        defaults = cls()
        if not isinstance(data, dict):
            return defaults
        return cls(
            speed_multiplier=data.get("speed_multiplier", defaults.speed_multiplier),
            apple_spawn_interval=data.get(
                "apple_spawn_interval", defaults.apple_spawn_interval
            ),
            reaction_radius=data.get("reaction_radius", defaults.reaction_radius),
            hide_in_fullscreen=data.get(
                "hide_in_fullscreen", defaults.hide_in_fullscreen
            ),
            temperament=data.get("temperament", defaults.temperament),
            sound_effects=data.get("sound_effects", defaults.sound_effects),
            sound_effects_volume=data.get(
                "sound_effects_volume", defaults.sound_effects_volume
            ),
            music=data.get("music", defaults.music),
            music_volume=data.get("music_volume", defaults.music_volume),
            theme=data.get("theme", defaults.theme),
            decor_scale=data.get("decor_scale", defaults.decor_scale),
            accessory=data.get("accessory", defaults.accessory),
            clickable=data.get("clickable", defaults.clickable),
            show_tooltips=data.get("show_tooltips", defaults.show_tooltips),
        ).sanitize()

    def save(self, path: Path | None = None) -> Path:
        """Записывает настройки в файл (создаёт его при необходимости)."""
        target = Path(path) if path else settings_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        try:
            target.write_text(payload + "\n", encoding="utf-8")
            log.info("настройки сохранены: %s", target)
        except OSError as exc:
            log.error("не удалось сохранить настройки %s: %s", target, exc)
        return target

    @classmethod
    def load(cls, path: Path | None = None, create: bool = True) -> "Settings":
        """Читает настройки; битый файл → значения по умолчанию.

        Если файла нет и `create=True`, он создаётся с умолчаниями — так
        пользователь видит, что вообще можно настраивать.
        """
        target = Path(path) if path else settings_path()
        if not target.is_file():
            settings = cls()
            if create:
                settings.save(target)
            return settings
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("settings.json не прочитан (%s) — беру умолчания", exc)
            return cls()
        settings = cls.from_dict(data)
        log.info(
            "настройки: скорость x%.2f, яблоко каждые %.0f с, реакция %.0f px, "
            "скрывать в полный экран: %s, характер: %s, звук: эффекты %s %.0f %%, "
            "музыка %s %.0f %%, тема: %s (масштаб декораций x%.2f), "
            "аксессуар: %s, клики по мыши: %s, подсказки: %s",
            settings.speed_multiplier, settings.apple_spawn_interval,
            settings.reaction_radius, "да" if settings.hide_in_fullscreen else "нет",
            TEMPERAMENT_LABELS[settings.temperament],
            "вкл" if settings.sound_effects else "выкл",
            settings.sound_effects_volume * 100,
            "вкл" if settings.music else "выкл",
            settings.music_volume * 100,
            THEME_LABELS[settings.theme], settings.decor_scale,
            settings.accessory,
            "вкл" if settings.clickable else "выкл",
            "вкл" if settings.show_tooltips else "выкл",
        )
        return settings
