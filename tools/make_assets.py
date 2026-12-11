# -*- coding: utf-8 -*-
"""Генератор спрайтов: летучая мышь (4 серии кадров) и яблоко (4 стадии).

Запуск один раз (или после правки рисунка):
    py -3.15 tools\\make_assets.py

Рисуем в 4 раза крупнее и уменьшаем с LANCZOS — так у спрайтов получаются
мягкие края, которые видны благодаря истинному альфа-каналу окна.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS = PROJECT_ROOT / "assets"

BAT = 96
APPLE = 56
S = 4  # суперсэмплинг

BODY = (46, 40, 60, 255)
WING = (68, 60, 88, 255)
WING_DARK = (46, 39, 60, 255)
EAR = (58, 50, 76, 255)
EYE = (255, 214, 92, 255)
MOUTH = (128, 40, 62, 255)

RED = (206, 52, 58, 255)
RED_DARK = (162, 32, 42, 255)
FLESH = (247, 233, 200, 255)
STEM = (110, 74, 46, 255)
LEAF = (78, 156, 74, 255)


def _scaled(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [(x * S, y * S) for x, y in points]


def _ellipse(d: ImageDraw.ImageDraw, box: tuple[float, float, float, float], fill) -> None:
    d.ellipse([box[0] * S, box[1] * S, box[2] * S, box[3] * S], fill=fill)


def _wing(cx: float, cy: float, side: int, lift: float, drop: float):
    """Точки крыла: side=+1 — левое, -1 — правое."""
    return _scaled([
        (cx - 4 * side, cy - 10),
        (cx - 20 * side, cy - 18 + lift * 0.25),
        (cx - 34 * side, cy - 22 + lift),
        (cx - 24 * side, cy - 6 + lift * 0.7),
        (cx - 40 * side, cy + 2 + drop * 0.6),
        (cx - 26 * side, cy + 4 + drop * 0.4),
        (cx - 34 * side, cy + 16 + drop),
        (cx - 14 * side, cy + 12),
    ])


def draw_bat(phase: float, scared: bool = False, glide: bool = False) -> Image.Image:
    img = Image.new("RGBA", (BAT * S, BAT * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = 48.0, 50.0
    spread = 0.45 if glide else 1.0
    amp = math.sin(phase * math.tau) * spread

    for side in (1, -1):
        d.polygon(
            _wing(cx, cy, side, -22.0 * amp, 14.0 * amp),
            fill=WING, outline=WING_DARK,
        )

    _ellipse(d, (cx - 11, cy - 14, cx + 11, cy + 16), BODY)          # тело
    _ellipse(d, (cx - 8, cy - 24, cx + 8, cy - 8), BODY)            # голова
    d.polygon(_scaled([
        (cx - 7, cy - 20), (cx - 10, cy - 32), (cx - 2, cy - 23),
    ]), fill=EAR)
    d.polygon(_scaled([
        (cx + 7, cy - 20), (cx + 10, cy - 32), (cx + 2, cy - 23),
    ]), fill=EAR)

    eye_r = 3.0 if scared else 2.2
    for sign in (-1, 1):
        ex = cx + sign * 3.6
        ey = cy - 16.5
        _ellipse(d, (ex - eye_r, ey - eye_r, ex + eye_r, ey + eye_r), EYE)

    if scared:  # открытый рот
        d.polygon(_scaled([
            (cx - 2.5, cy - 11.5), (cx + 2.5, cy - 11.5), (cx, cy - 7.5),
        ]), fill=MOUTH)
    return img


def draw_bat_sleep() -> Image.Image:
    """Спит: висит вниз головой, крылья сложены."""
    img = Image.new("RGBA", (BAT * S, BAT * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = 48.0
    _ellipse(d, (cx - 17, 20, cx + 17, 58), WING)      # сложенные крылья
    _ellipse(d, (cx - 9, 22, cx + 9, 62), BODY)        # тело
    _ellipse(d, (cx - 7, 58, cx + 7, 72), BODY)        # голова внизу
    d.polygon(_scaled([(cx - 6, 68), (cx - 8, 80), (cx - 1, 71)]), fill=EAR)
    d.polygon(_scaled([(cx + 6, 68), (cx + 8, 80), (cx + 1, 71)]), fill=EAR)
    for sign in (-1, 1):  # закрытые глаза — чёрточки
        x = cx + sign * 3.2
        d.line(_scaled([(x - 2, 64), (x + 2, 64)]), fill=EYE, width=2 * S)
    return img


def draw_apple(bites: int = 0, core: bool = False) -> Image.Image:
    img = Image.new("RGBA", (APPLE * S, APPLE * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if not core:
        _ellipse(d, (9, 12, 47, 50), RED)
        _ellipse(d, (9, 40, 47, 50), RED_DARK)
        _ellipse(d, (16, 18, 26, 28), (255, 255, 255, 90))       # блик
        d.line(_scaled([(28, 13), (29, 5)]), fill=STEM, width=3 * S)
        d.polygon(_scaled([(29, 9), (38, 4), (33, 12)]), fill=LEAF)
    else:
        d.polygon(_scaled([
            (22, 16), (34, 16), (32, 46), (24, 46),
        ]), fill=FLESH)
        _ellipse(d, (25, 24, 31, 30), (90, 60, 40, 255))         # семечко
        d.line(_scaled([(28, 16), (29, 8)]), fill=STEM, width=3 * S)

    for index in range(bites):  # укусы — вырезаем прозрачным
        top = 14 + index * 11
        box = [40 - index * 3, top, 56, top + 20]
        d.ellipse([box[0] * S, box[1] * S, box[2] * S, box[3] * S], fill=(0, 0, 0, 0))
    return img


def save(image: Image.Image, folder: str, name: str) -> Path:
    target_dir = ASSETS / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{name}.png"
    image.resize((image.width // S, image.height // S), Image.LANCZOS).save(target)
    return target


def main() -> int:
    written: list[Path] = []

    plan = [
        ("bat", "fly", [(i / 6.0, False, False) for i in range(6)]),
        ("bat", "glide", [(i / 4.0, False, True) for i in range(4)]),
        ("bat", "scared", [(i / 4.0, True, False) for i in range(4)]),
    ]
    for folder, name, frames in plan:
        for index, (phase, scared, glide) in enumerate(frames):
            written.append(
                save(draw_bat(phase, scared, glide), folder, f"{name}_{index:02d}")
            )
    written.append(save(draw_bat_sleep(), "bat", "sleep_00"))

    written.append(save(draw_apple(0), "apple", "apple_00"))
    written.append(save(draw_apple(1), "apple", "apple_01"))
    written.append(save(draw_apple(2), "apple", "apple_02"))
    written.append(save(draw_apple(0, core=True), "apple", "apple_03"))

    for path in written:
        print(f"OK {path.relative_to(PROJECT_ROOT)}")
    print(f"всего кадров: {len(written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
