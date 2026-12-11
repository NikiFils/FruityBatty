# -*- coding: utf-8 -*-
"""Простая физика полёта: тело с инерцией, «иди к цели», «беги от курсора», блуждание.

Без сторонних движков: скорость плавно подтягивается к желаемой, поэтому манёвры
выглядят живыми, но предсказуемыми.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

Bounds = tuple[int, int, int, int]  # left, top, right, bottom


@dataclass
class Body:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    @property
    def heading(self) -> float:
        return math.atan2(self.vy, self.vx)

    def distance_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - x, self.y - y)

    def _approach(self, want_vx: float, want_vy: float, agility: float, dt: float) -> None:
        k = min(1.0, max(0.0, agility * dt))
        self.vx += (want_vx - self.vx) * k
        self.vy += (want_vy - self.vy) * k

    def steer_direction(self, dx: float, dy: float, speed: float,
                        agility: float, dt: float) -> None:
        """Тянет тело в направлении (dx, dy) с желаемой скоростью."""
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return
        self._approach(dx / length * speed, dy / length * speed, agility, dt)

    def steer_towards(self, tx: float, ty: float, speed: float,
                      agility: float, dt: float) -> float:
        """Летит к точке; возвращает дистанцию до неё."""
        dx, dy = tx - self.x, ty - self.y
        distance = math.hypot(dx, dy)
        self.steer_direction(dx, dy, speed, agility, dt)
        return distance

    def steer_away(self, tx: float, ty: float, speed: float,
                   agility: float, dt: float) -> None:
        """Убегает от точки (испуг от курсора)."""
        self.steer_direction(self.x - tx, self.y - ty, speed, agility, dt)

    def brake(self, agility: float, dt: float) -> None:
        """Гасит скорость (парение на месте)."""
        self._approach(0.0, 0.0, agility, dt)

    def integrate(self, dt: float) -> None:
        self.x += self.vx * dt
        self.y += self.vy * dt

    # -- столкновение с краями экрана (задача 22) ---------------------------
    def push_inside(self, bounds: Bounds, margin: float,
                    restitution: float = 1.0, min_speed: float = 0.0) -> bool:
        """Держит тело на рабочем столе; возвращает True, если был удар о край.

        Задача 22: раньше здесь скорость просто меняла знак. Этого мало —
        желаемая скорость каждый кадр снова смотрела в стену, поэтому мышь
        «прилипала» к краю и сползала вдоль него. Теперь удар считается как
        настоящий отскок: скорость отражается с потерей энергии
        (`restitution`), нормальная составляющая не может стать меньше
        `min_speed` (иначе мышь вязнет), а вызывающая сторона по `True`
        узнаёт, что надо увести курс внутрь экрана.

        `restitution = 1.0` и `min_speed = 0.0` дают прежнее поведение —
        поэтому старые вызовы работают как раньше.
        """
        left, top, right, bottom = bounds
        hit = False
        inner_left, inner_right = left + margin, right - margin
        inner_top, inner_bottom = top + margin, bottom - margin

        if self.x < inner_left:
            self.x = inner_left
            self.vx = self._bounce_speed(self.vx, restitution, min_speed)
            hit = True
        elif self.x > inner_right:
            self.x = inner_right
            self.vx = -self._bounce_speed(self.vx, restitution, min_speed)
            hit = True

        if self.y < inner_top:
            self.y = inner_top
            self.vy = self._bounce_speed(self.vy, restitution, min_speed)
            hit = True
        elif self.y > inner_bottom:
            self.y = inner_bottom
            self.vy = -self._bounce_speed(self.vy, restitution, min_speed)
            hit = True
        return hit

    @staticmethod
    def _bounce_speed(speed: float, restitution: float, min_speed: float) -> float:
        """Модуль скорости после отскока: гасим энергию, но не даём «зависнуть».

        Знак ставит вызывающая сторона (наружу от стены), поэтому здесь работаем
        с модулем: слишком медленный отскок поднимаем до `min_speed`, слишком
        быстрый — умножаем на `restitution`.
        """
        bounced = abs(speed) * max(0.0, float(restitution))
        return max(bounced, abs(float(min_speed)))

    def at_edge(self, bounds: Bounds, margin: float) -> bool:
        """Стоит ли тело вплотную к какому-нибудь краю (тесты и лог)."""
        left, top, right, bottom = bounds
        return (self.x <= left + margin + 0.5 or self.x >= right - margin - 0.5
                or self.y <= top + margin + 0.5 or self.y >= bottom - margin - 0.5)

    def edge_normal(self, bounds: Bounds, margin: float,
                    soft_top: bool = False) -> tuple[int, int]:
        """Куда уходить от стен, к которым тело прижалось: (-1, 0, 1) по осям.

        `(1, 0)` — надо двигаться вправо (упёрлась в левую стену), `(0, 1)` —
        вниз (упёрлась в верхнюю), `(1, 1)` — угол, надо внутрь по диагонали.
        `(0, 0)` — тело не у стены.

        Задача 24: по этому вектору в углу добавляется небольшой случайный
        доворот внутрь — иначе мышь «застревает» между двумя стенами.
        `soft_top` — верхнюю границу не считаем (там насест и сон).
        """
        left, top, right, bottom = bounds
        normal_x = normal_y = 0
        if self.x <= left + margin + 0.5:
            normal_x = 1
        elif self.x >= right - margin - 0.5:
            normal_x = -1
        if self.y <= top + margin + 0.5:
            normal_y = 0 if soft_top else 1
        elif self.y >= bottom - margin - 0.5:
            normal_y = -1
        return normal_x, normal_y


def wander_direction(angle: float, rate: float, dt: float) -> tuple[float, float, float]:
    """Случайное блуждание: возвращает (dx, dy, новый_угол)."""
    import random

    angle += random.uniform(-rate, rate) * dt
    return math.cos(angle), math.sin(angle), angle


def normalize(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return (0.0, 0.0)
    return (dx / length, dy / length)
