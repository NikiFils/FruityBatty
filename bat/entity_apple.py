# -*- coding: utf-8 -*-
"""Яблоки на рабочем столе: появление, укусы, исчезновение."""

from __future__ import annotations

import random
from dataclasses import dataclass

from bat import config
from bat.log import get_logger
from bat.physics import Bounds

log = get_logger()


@dataclass
class Apple:
    x: float
    y: float
    bites: int = 0

    @property
    def frame_index(self) -> int:
        return min(self.bites, config.APPLE_FRAMES - 1)

    @property
    def eaten(self) -> bool:
        return self.bites >= config.APPLE_BITES

    def distance_to(self, x: float, y: float) -> float:
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5


class AppleManager:
    """Держит на столе 2–4 яблока и подкладывает новое по таймеру.

    Интервал берётся из настроек (ползунок «частота появления яблок»), поэтому
    изменение в окне настроек действует сразу: слишком длинный таймер
    пересчитывается на ближайшем кадре.
    """

    def __init__(self, bounds: Bounds, rng: random.Random | None = None,
                 settings=None) -> None:
        self.bounds = bounds
        self.rng = rng or random.Random()
        self.settings = settings
        self.apples: list[Apple] = []
        self._spawn_timer = self._next_interval()
        for _ in range(min(config.APPLE_INITIAL, config.APPLE_MAX)):
            self.spawn()

    # -- появление ----------------------------------------------------------
    def _next_interval(self) -> float:
        if self.settings is not None:
            return self.settings.spawn_interval(self.rng)
        return self.rng.uniform(config.APPLE_SPAWN_MIN, config.APPLE_SPAWN_MAX)

    def spawn(self) -> Apple | None:
        if len(self.apples) >= config.APPLE_MAX:
            return None
        left, top, right, bottom = self.bounds
        margin = config.APPLE_SPAWN_MARGIN
        for _ in range(24):
            x = self.rng.uniform(left + margin, right - margin)
            y = self.rng.uniform(top + margin, bottom - margin)
            if all(
                apple.distance_to(x, y) >= config.APPLE_SPAWN_MIN_DIST
                for apple in self.apples
            ):
                apple = Apple(x, y)
                self.apples.append(apple)
                log.info("яблоко появилось: (%.0f, %.0f), всего %d", x, y, len(self.apples))
                return apple
        return None

    def update(self, dt: float) -> None:
        if len(self.apples) >= config.APPLE_GOAL:
            return
        if self.settings is not None:
            limit = self.settings.spawn_interval_high
            if self._spawn_timer > limit:
                self._spawn_timer = self._next_interval()  # укоротили ползунком
        self._spawn_timer -= dt
        if self._spawn_timer <= 0.0:
            self.spawn()
            self._spawn_timer = self._next_interval()

    # -- поиск и удаление ---------------------------------------------------
    def nearest(self, x: float, y: float, max_distance: float | None = None,
                exclude: Apple | None = None) -> Apple | None:
        """Ближайшее яблоко; `exclude` — пропустить (например, то, что под крылом)."""
        best: Apple | None = None
        best_distance = float("inf")
        for apple in self.apples:
            if apple is exclude:
                continue
            distance = apple.distance_to(x, y)
            if max_distance is not None and distance > max_distance:
                continue
            if distance < best_distance:
                best, best_distance = apple, distance
        return best

    def remove(self, apple: Apple) -> None:
        if apple in self.apples:
            self.apples.remove(apple)
            log.info("яблоко съедено, осталось %d", len(self.apples))

    @property
    def count(self) -> int:
        return len(self.apples)

    @property
    def spawn_timer(self) -> float:
        """Сколько секунд осталось до следующего яблока (тесты и лог)."""
        return self._spawn_timer
