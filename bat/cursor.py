# -*- coding: utf-8 -*-
"""Слежение за курсором: позиция, скорость, «сколько стоит без движения».

Задача 25: простой считается по **точке последней активности**, а не по
предыдущему кадру. Раньше любой сдвиг на 1 px (джиттер беспроводной мыши,
дрожание руки на коврике) обнулял счётчик, поэтому «60 секунд бездействия» не
наступали никогда — и мышь ни разу не засыпала. Теперь активностью считается
сдвиг больше `config.IDLE_MOVE_EPSILON` (2 px) от точки последней активности,
а клик по мышке — тем более активность (`note_activity()`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bat import config, win_overlay

MOVE_EPSILON = 0.6          # px: меньше — считаем, что курсор стоит
SPEED_SMOOTHING = 0.35      # доля нового замера в сглаженной скорости
SPEED_DECAY = 3500.0        # px/с² — как быстро гаснет скорость, когда курсор стоит


@dataclass(frozen=True)
class CursorState:
    x: int
    y: int
    speed: float            # px/с, сглаженная
    idle_seconds: float     # сколько секунд курсор не двигается
    moved: bool             # сдвинулся ли на этом кадре

    def distance_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - x, self.y - y)


class CursorTracker:
    """Опрос `GetCursorPos` — без хуков и без подписки на события мыши."""

    def __init__(self) -> None:
        self._last: tuple[int, int] | None = None
        self._activity_at: tuple[int, int] | None = None   # точка последней активности
        self._speed = 0.0
        self._idle = 0.0
        self._clicked = False
        self.state = CursorState(*win_overlay.cursor_position(), 0.0, 0.0, False)

    def note_activity(self) -> None:
        """Пользователь кликнул — это активность: таймер простоя начинается с нуля."""
        self._clicked = True
        self._idle = 0.0

    def update(self, dt: float) -> CursorState:
        x, y = win_overlay.cursor_position()
        dt = max(dt, 1e-3)

        if self._last is None:
            self._last = (x, y)
            self._activity_at = (x, y)
            self.state = CursorState(x, y, 0.0, 0.0, False)
            return self.state

        last_x, last_y = self._last
        distance = math.hypot(x - last_x, y - last_y)
        moved = distance > MOVE_EPSILON

        if moved:
            instant = distance / dt
            self._speed += (instant - self._speed) * SPEED_SMOOTHING
        else:
            self._speed = max(0.0, self._speed - SPEED_DECAY * dt)

        # Задача 25: активность — заметный сдвиг от точки последней активности
        # или клик. Джиттер в 1 px таймер простоя не сбрасывает.
        if self._is_active(x, y):
            self._idle = 0.0
            self._activity_at = (x, y)
            self._clicked = False
        else:
            self._idle += dt

        self._last = (x, y)
        self.state = CursorState(x, y, self._speed, self._idle, moved)
        return self.state

    def _is_active(self, x: int, y: int) -> bool:
        """Сдвинулся ли курсор достаточно далеко, чтобы считать это активностью."""
        if self._clicked:
            return True
        if self._activity_at is None:
            return True
        anchor_x, anchor_y = self._activity_at
        return (abs(x - anchor_x) > config.IDLE_MOVE_EPSILON
                or abs(y - anchor_y) > config.IDLE_MOVE_EPSILON)

