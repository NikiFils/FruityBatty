# -*- coding: utf-8 -*-
r"""Процедурные аксессуары для мыши: `hat.png` и `bow.png`.

Кладёт картинки в `assets\custom\accessories\` — оттуда их берёт
`bat\accessories.py` и окно настроек («Аксессуар»). Заказчик может заменить эти
файлы своими: имя без расширения — ключ аксессуара (`hat.png` → «Шляпа»).
Умный импорт (`bat\importer.py`) сам положит сюда картинку с именем
`hat`/`шляпа`/`шарф`/`очки`/`бант` из `_exchange\wrk`.

Запуск:
    py -3.15 tools\make_accessories.py
    py -3.15 tools\make_accessories.py --only bow --out _tmp_hats
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw          # noqa: E402

SCALE = 4                                  # рисуем крупнее и уменьшаем — края гладкие
DEFAULT_OUT = PROJECT_ROOT / "assets" / "custom" / "accessories"

HAT_FELT = (28, 26, 38, 255)               # тёмный фетр
HAT_BAND = (124, 92, 240, 255)             # акцент проекта
HAT_SHINE = (92, 88, 112, 255)
BOW_COLOR = (236, 72, 153, 255)            # розовый
BOW_KNOT = (190, 40, 120, 255)


def _blank(size: tuple[int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Полотно, увеличенное в `SCALE` раз, и «кисть» по нему."""
    big = (int(size[0]) * SCALE, int(size[1]) * SCALE)
    image = Image.new("RGBA", big, (0, 0, 0, 0))
    return image, ImageDraw.Draw(image)


def _finish(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Уменьшает полотно до нужного размера (LANCZOS — гладкие края)."""
    return image.resize((int(size[0]), int(size[1])),
                        Image.Resampling.LANCZOS)


def make_hat(size: tuple[int, int] = (128, 96)) -> Image.Image:
    """Цилиндр: поля, тулья, лента и блик. Фон прозрачный."""
    width, height = size
    image, draw = _blank(size)
    s = SCALE
    # поля шляпы — широкий овал
    draw.ellipse((6 * s, int(height * 0.60) * s,
                  (width - 6) * s, (height - 5) * s), fill=HAT_FELT)
    # тулья
    draw.rounded_rectangle(
        (int(width * 0.28) * s, 4 * s,
         int(width * 0.72) * s, int(height * 0.72) * s),
        radius=8 * s, fill=HAT_FELT,
    )
    # лента
    draw.rectangle(
        (int(width * 0.28) * s, int(height * 0.50) * s,
         int(width * 0.72) * s, int(height * 0.66) * s),
        fill=HAT_BAND,
    )
    # блик
    draw.rounded_rectangle(
        (int(width * 0.32) * s, 9 * s,
         int(width * 0.37) * s, int(height * 0.44) * s),
        radius=2 * s, fill=HAT_SHINE,
    )
    return _finish(image, size)


def make_bow(size: tuple[int, int] = (96, 64)) -> Image.Image:
    """Бантик: два «крыла» и узел посередине."""
    width, height = size
    image, draw = _blank(size)
    s = SCALE
    middle_y = int(height * 0.5)
    draw.polygon(
        [(int(width * 0.08) * s, int(height * 0.18) * s),
         (int(width * 0.46) * s, middle_y * s),
         (int(width * 0.08) * s, int(height * 0.82) * s)],
        fill=BOW_COLOR,
    )
    draw.polygon(
        [(int(width * 0.92) * s, int(height * 0.18) * s),
         (int(width * 0.54) * s, middle_y * s),
         (int(width * 0.92) * s, int(height * 0.82) * s)],
        fill=BOW_COLOR,
    )
    draw.ellipse(
        (int(width * 0.40) * s, int(height * 0.30) * s,
         int(width * 0.60) * s, int(height * 0.70) * s),
        fill=BOW_KNOT,
    )
    return _finish(image, size)


ACCESSORIES = {
    "hat": make_hat,
    "bow": make_bow,
}


def save_accessories(out: Path = DEFAULT_OUT,
                     only: str | None = None) -> list[Path]:
    """Сохраняет PNG аксессуаров в `out` и возвращает список файлов."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for name, maker in ACCESSORIES.items():
        if only and name != only:
            continue
        target = out / f"{name}.png"
        maker().save(target, "PNG")
        saved.append(target)
    return saved


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Нарисовать аксессуары (шляпа, бантик) для виджета.",
    )
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="куда сохранить PNG (по умолчанию assets\\custom\\accessories)")
    parser.add_argument("--only", default=None, choices=sorted(ACCESSORIES),
                        help="нарисовать только один аксессуар")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    saved = save_accessories(Path(args.out), args.only)
    for path in saved:
        print(f"сохранено: {path}")
    if not saved:
        print("ничего не нарисовано: проверьте --only")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
