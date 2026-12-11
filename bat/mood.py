# -*- coding: utf-8 -*-
"""Настроение мыши: от «дикой» к «ручной» (фишка «приручение»).

Идея взята у десктопных питомцев с системой отношений (Desktop Mate, Bongo Cat,
Shimeji с «ручным» режимом): питомец не просто реагирует на курсор, а помнит,
как с ним обращались.

* кормишь (съела яблоко) и сидишь рядом спокойно — доверие растёт;
* пугаешь резкими движениями — доверие падает;
* без общения настроение медленно сползает к нейтральному.

Доверие влияет на поведение напрямую: чем мышь ручнее, тем меньше радиус
паники и тем больше радиус любопытства — она подпускает курсор ближе и чаще
подлетает знакомиться. Ничего не ломает в FSM: меняются только пороги.
"""

from __future__ import annotations

import json
from pathlib import Path

from bat import config
from bat.log import default_log_path, get_logger

log = get_logger()

MOOD_MIN = 0.0
MOOD_MAX = 100.0
MOOD_START = 50.0              # нейтральное настроение у новой мыши
MOOD_SAVE_NAME = "mood.json"

TRUST_FED = 5.0                # за съеденное яблоко
TRUST_CALM_RATE = 0.8          # за секунду спокойного «висения» рядом с курсором
TRUST_SCARED = -3.0            # за один испуг (мягко: один промах не портит всё)
DRIFT_RATE = 0.10              # за секунду: тянет к нейтральному состоянию
NEUTRAL = 50.0

# (порог, подпись) — от ручной к дикой; 50 (нейтраль) — «спокойная»
_LABELS: tuple[tuple[float, str], ...] = (
    (80.0, "ручная"),
    (50.0, "спокойная"),
    (25.0, "настороженная"),
    (0.0, "дикая"),
)


def mood_path() -> Path:
    """Файл настроения лежит рядом с логом: `%LOCALAPPDATA%\\BatWidget`."""
    return default_log_path().parent / MOOD_SAVE_NAME


def clamp_mood(value: float) -> float:
    return float(min(MOOD_MAX, max(MOOD_MIN, value)))


class Mood:
    """Доверие мыши к пользователю и его влияние на пороги поведения."""

    def __init__(self, value: float = MOOD_START, path: Path | None = None) -> None:
        self.value = clamp_mood(value)
        self.path = Path(path) if path else mood_path()
        self._saved_value = self.value

    # -- состояние ----------------------------------------------------------
    @property
    def level(self) -> int:
        """Настроение в процентах (для окна настроек и лога)."""
        return int(round(self.value))

    @property
    def label(self) -> str:
        for threshold, name in _LABELS:
            if self.value >= threshold:
                return name
        return "дикая"

    @property
    def tame(self) -> float:
        """Доверие в долях 0..1 — удобно для множителей."""
        return (self.value - MOOD_MIN) / (MOOD_MAX - MOOD_MIN)

    @property
    def panic_scale(self) -> float:
        """Множитель радиуса паники: дикая пугается издалека (1.4), ручная — 0.6.

        При нейтральном настроении множитель равен 1.0, поэтому «средняя» мышь
        ведёт себя ровно так, как задано в `config.py`.
        """
        return 1.4 - 0.8 * self.tame

    @property
    def curious_scale(self) -> float:
        """Множитель радиуса любопытства: дикая 0.6, ручная 1.4 (нейтраль — 1.0)."""
        return 0.6 + 0.8 * self.tame

    @property
    def flee_scale(self) -> float:
        """Скорость бегства: дикая убегает резвее (1.1), ручная — спокойнее (0.9)."""
        return 1.0 - 0.2 * (self.tame - 0.5)

    # -- события ------------------------------------------------------------
    def _change(self, delta: float) -> None:
        self.value = clamp_mood(self.value + delta)

    def note_fed(self) -> None:
        """Съела яблоко — доверие немного выросло."""
        self._change(TRUST_FED)

    def note_scared(self) -> None:
        """Испугалась курсора — доверие упало."""
        self._change(TRUST_SCARED)

    def note_calm(self, dt: float) -> None:
        """Спокойно висит рядом с курсором (состояние «любопытство»)."""
        self._change(TRUST_CALM_RATE * dt)

    def drift(self, dt: float) -> None:
        """Медленное возвращение к нейтральному настроению."""
        if self.value > NEUTRAL:
            self._change(-DRIFT_RATE * dt)
        elif self.value < NEUTRAL:
            self._change(DRIFT_RATE * dt)

    # -- файл ---------------------------------------------------------------
    def load(self) -> "Mood":
        """Читает сохранённое настроение; битый файл → умолчание."""
        if not self.path.is_file():
            return self
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.value = clamp_mood(float(data.get("value", MOOD_START)))
        except (OSError, ValueError, TypeError) as exc:
            log.warning("настроение не прочитано (%s) — начинаем с нейтрального", exc)
        self._saved_value = self.value
        return self

    def save(self, force: bool = False) -> None:
        """Пишет настроение на диск, если оно заметно изменилось."""
        if not force and abs(self.value - self._saved_value) < 1.0:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {"value": self.level, "label": self.label}, ensure_ascii=False
            )
            self.path.write_text(payload + "\n", encoding="utf-8")
            self._saved_value = self.value
        except OSError as exc:
            log.error("не удалось сохранить настроение %s: %s", self.path, exc)

    @classmethod
    def load_from(cls, path: Path | None = None) -> "Mood":
        return cls(path=path).load()

    def __repr__(self) -> str:  # для логов и отладки
        return f"Mood(value={self.value:.1f}, label={self.label!r})"


# ---------------------------------------------------------------------------
# Дружба (фишка «шкала дружбы»)
# ---------------------------------------------------------------------------

FRIENDSHIP_MIN = 0.0
FRIENDSHIP_MAX = 100.0
FRIENDSHIP_START = 20.0        # новая мышь — ещё не друг, но уже привыкла
FRIENDSHIP_SAVE_NAME = "friendship.json"

FRIEND_GROW_RATE = 1.5         # за секунду «сыта и курсор спокойно рядом»
FRIEND_HUNGRY_RATE = 0.8       # за секунду голода
FRIEND_CALM_CURSOR = 120.0     # px/с: медленнее — «без резких движений»
FRIEND_NEAR_RADIUS = 400.0     # px: «рядом» — если настройки не переданы

# (порог, подпись) — от лучших друзей к незнакомцам
_FRIEND_LABELS: tuple[tuple[float, str], ...] = (
    (80.0, "лучшие друзья"),
    (50.0, "друзья"),
    (25.0, "приятели"),
    (0.0, "незнакомцы"),
)


def friendship_path() -> Path:
    """Файл дружбы лежит рядом с логом: `%LOCALAPPDATA%\\\\BatWidget`."""
    return default_log_path().parent / FRIENDSHIP_SAVE_NAME


def clamp_friendship(value: float) -> float:
    return float(min(FRIENDSHIP_MAX, max(FRIENDSHIP_MIN, value)))


class Friendship:
    """Шкала дружбы 0..100 — отдельно от «настроения».

    `Mood` отвечает за то, насколько мышь ручная *сейчас* (и медленно дрейфует
    к нейтрали). `Friendship` — это накопленный стаж общения: растёт, когда мышь
    сыта и курсор рядом без резких движений, тает, когда мышь голодает.
    """

    def __init__(self, value: float = FRIENDSHIP_START,
                 path: Path | None = None) -> None:
        self.value = clamp_friendship(value)
        self.path = Path(path) if path else friendship_path()
        self._saved_value = self.value

    # -- состояние ----------------------------------------------------------
    @property
    def level(self) -> int:
        """Дружба в процентах 0..100 (для окна настроек и лога)."""
        return int(round(self.value))

    @property
    def progress(self) -> float:
        """Дружба в долях 0..1 — ровно то, что ждёт прогресс-бар."""
        return (self.value - FRIENDSHIP_MIN) / (FRIENDSHIP_MAX - FRIENDSHIP_MIN)

    @property
    def label(self) -> str:
        for threshold, name in _FRIEND_LABELS:
            if self.value >= threshold:
                return name
        return "незнакомцы"

    # -- события ------------------------------------------------------------
    def _change(self, delta: float) -> None:
        self.value = clamp_friendship(self.value + delta)

    def note_together(self, dt: float) -> None:
        """Сытая мышь и спокойный курсор рядом — дружба растёт."""
        self._change(FRIEND_GROW_RATE * dt)

    def note_hungry(self, dt: float) -> None:
        """Мышь голодает — дружба тает."""
        self._change(-FRIEND_HUNGRY_RATE * dt)

    def note_petted(self) -> None:
        """Мышку погладили кликом — дружба заметно подросла (задача 22)."""
        self._change(float(config.CLICK_FRIEND_BONUS))

    def tick(self, dt: float, *, satiety: int, cursor_speed: float,
             distance: float, notice_radius: float | None = None,
             hungry_at: int | None = None) -> str | None:
        """Один шаг дружбы по текущей ситуации.

        Возвращает `"выросла"`, `"упала"` или `None` — удобно для тестов и лога.
        """
        hungry_at = config.HUNT_AT_SATIETY if hungry_at is None else hungry_at
        if satiety <= hungry_at:
            self.note_hungry(dt)
            return "упала"

        radius = FRIEND_NEAR_RADIUS if notice_radius is None else notice_radius
        if distance <= radius and cursor_speed <= FRIEND_CALM_CURSOR:
            self.note_together(dt)
            return "выросла"
        return None

    # -- файл ---------------------------------------------------------------
    def load(self) -> "Friendship":
        """Читает сохранённую дружбу; битый файл → стартовое значение."""
        if not self.path.is_file():
            return self
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.value = clamp_friendship(float(data.get("value", FRIENDSHIP_START)))
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("дружба не прочитана (%s) — начинаем заново", exc)
        self._saved_value = self.value
        return self

    def save(self, force: bool = False) -> None:
        """Пишет дружбу на диск, если она заметно изменилась."""
        if not force and abs(self.value - self._saved_value) < 1.0:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {"value": self.level, "label": self.label}, ensure_ascii=False
            )
            self.path.write_text(payload + "\n", encoding="utf-8")
            self._saved_value = self.value
        except OSError as exc:
            log.error("не удалось сохранить дружбу %s: %s", self.path, exc)

    @classmethod
    def load_from(cls, path: Path | None = None) -> "Friendship":
        return cls(path=path).load()

    def __repr__(self) -> str:
        return f"Friendship(value={self.value:.1f}, label={self.label!r})"
