# -*- coding: utf-8 -*-
"""Покадровая анимация: время → индекс кадра, со сменой «клипа» (серии).

Серия **из одного кадра** — это не анимация: скин Заказчика часто состоит из
одного PNG (`assets\\custom\\bat_fly_00.png`), и раньше аниматор гонял индекс
по копиям одного и того же кадра. Каждая смена кадра — это новый
`UpdateLayeredWindow`, поэтому одинаковые картинки, мигающие 6 раз в секунду,
давали заметное мерцание. Теперь такая серия просто стоит на месте
(`frames == 1` → `finished=True`, `advance()` ничего не пересчитывает).
"""

from __future__ import annotations


class Animator:
    """Играет одну серию кадров; при смене клипа начинает с первого кадра."""

    def __init__(self, clip: str, fps: float, frames: int, loop: bool = True) -> None:
        self.clip = clip
        self.fps = max(fps, 0.1)
        self.frames = max(frames, 1)
        # один кадр — играть нечего: цикл выключен, кадр уже «отыгран»
        self.loop = False if self.frames == 1 else loop
        self.index = 0
        self.finished = self.frames == 1
        self._elapsed = 0.0

    def set_clip(self, clip: str, fps: float, frames: int, loop: bool = True) -> bool:
        """Меняет клип. Возвращает True, если клип действительно сменился."""
        if (clip, fps, frames) == (self.clip, self.fps, self.frames):
            return False
        self.clip = clip
        self.fps = max(fps, 0.1)
        self.frames = max(frames, 1)
        self.loop = False if self.frames == 1 else loop
        self.index = 0
        self.finished = self.frames == 1
        self._elapsed = 0.0
        return True

    def hold(self, index: int) -> int:
        """Держит кадр `index`, не перелистывая (случайная поза сна — задача 22).

        Если кадров сна два (`bat_sleep_00.png`, `bat_sleep_01.png`), мышь должна
        стоять в выбранной позе, а не мигать между ними.
        """
        self.index = int(index) % self.frames
        self.finished = True
        self._elapsed = 0.0
        return self.index

    def advance(self, dt: float) -> int:
        """Сдвигает время и возвращает актуальный индекс кадра."""
        if self.finished or self.frames == 1:
            return self.index
        self._elapsed += dt
        frame_time = 1.0 / self.fps
        while self._elapsed >= frame_time:
            self._elapsed -= frame_time
            self.index += 1
            if self.index >= self.frames:
                if self.loop:
                    self.index = 0
                else:
                    self.index = self.frames - 1
                    self.finished = True
                    break
        return self.index
