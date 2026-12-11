# -*- coding: utf-8 -*-
r"""Реакции вокруг мыши: сердечко по клику и эхолокация (задача 22).

Картинки лежат в `assets\custom\reactions\`:

| Файл | Что это | Когда показывается |
|---|---|---|
| `heart.png` | красное сердечко | клик по мыши (если включена кликабельность) — `HEART_TIME` секунд |
| `echo.png` | звуковая волна | эхолокация: раз в 10–15 с в полёте, плавно растворяясь |

Обе реакции — **отдельное прозрачное окно поверх мыши** (как аксессуар), поэтому
они не мешают анимации и не «вклеиваются» в спрайт. Кадры затухания готовятся
заранее: `REACTION_STEPS` копий картинки с уменьшающейся альфой. Так в цикле
остаётся только взять готовый кадр (`Frame` уже premultiplied BGRA) — никакой
работы с Pillow на каждом кадре.

Нет картинки — реакции просто не показываются (в лог идёт одна строка), виджет
работает как раньше.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from bat import config
from bat.log import get_logger
from bat.sprites import Frame, frame_from_image

log = get_logger()

HEART = "heart"
ECHO = "echo"
REACTION_FILES: dict[str, str] = {HEART: config.HEART_FILE, ECHO: config.ECHO_FILE}
# как выглядит реакция: (доля размера спрайта, выше центра, всплытие, время)
REACTION_LAYOUT: dict[str, tuple[float, float, float, float]] = {
    HEART: (config.HEART_SIZE_FRACTION, config.HEART_ABOVE, config.HEART_RISE,
            config.HEART_TIME),
    ECHO: (config.ECHO_SIZE_FRACTION, 0.0, 0.0, config.ECHO_TIME),
}
# эхо рисуется ПОД мышью: волна должна расходиться вокруг неё, а не закрывать её
BEHIND_REACTIONS: tuple[str, ...] = (ECHO,)


@dataclass(frozen=True)
class Reaction:
    """Готовая реакция: кадры затухания и правило, где её рисовать."""

    name: str
    frames: tuple[Frame, ...]
    size: tuple[int, int]
    above: float = 0.0          # насколько выше центра мыши, px
    rise: float = 0.0           # насколько всплывает за время жизни, px
    duration: float = 1.0       # сколько секунд живёт, с
    behind: bool = False        # True — рисовать ПОД мышью (эхо), иначе поверх

    def __len__(self) -> int:
        return len(self.frames)

    def frame_for(self, progress: float) -> Frame:
        """Кадр по прогрессу 0..1 (0 — самый яркий, 1 — почти прозрачный)."""
        if not self.frames:
            raise ValueError(f"у реакции «{self.name}» нет кадров")
        share = min(0.999, max(0.0, float(progress)))
        index = int(share * len(self.frames))
        return self.frames[min(index, len(self.frames) - 1)]

    def center(self, bat_x: float, bat_y: float,
               progress: float) -> tuple[float, float]:
        """Центр кадра реакции относительно мыши в точке (`bat_x`, `bat_y`)."""
        share = min(1.0, max(0.0, float(progress)))
        return (float(bat_x), float(bat_y) - self.above - self.rise * share)


def reactions_dir(path: str | Path | None = None) -> Path:
    r"""Папка картинок реакций (`assets\custom\reactions` по умолчанию)."""
    return Path(path) if path is not None else config.REACTIONS_DIR


def reaction_path(name: str, path: str | Path | None = None) -> Path:
    """Полный путь к картинке реакции (файл может и не существовать)."""
    return reactions_dir(path) / REACTION_FILES.get(name, f"{name}.png")


def available(path: str | Path | None = None) -> list[str]:
    """Какие реакции вообще есть на диске (для лога и проверок)."""
    return [name for name in REACTION_FILES if reaction_path(name, path).is_file()]


def _scaled(image: Image.Image, size: int) -> Image.Image:
    """Вписывает картинку в квадрат `size` без искажений (LANCZOS)."""
    rgba = image.convert("RGBA")
    box = rgba.getchannel("A").getbbox()
    if box:
        rgba = rgba.crop(box)
    side = max(8, int(size))
    rgba = rgba.copy()
    rgba.thumbnail((side, side), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(rgba, ((side - rgba.width) // 2,
                                  (side - rgba.height) // 2))
    return canvas


def _fade_frames(image: Image.Image, steps: int) -> list[Frame]:
    """Готовит кадры затухания: от полной непрозрачности до почти нуля."""
    total = max(2, int(steps))
    alpha = image.getchannel("A")
    frames: list[Frame] = []
    for index in range(total):
        share = index / (total - 1)
        factor = 1.0 - share * (1.0 - config.REACTION_ALPHA_MIN)
        faded = image.copy()
        faded.putalpha(alpha.point(lambda value, f=factor: int(value * f)))
        frames.append(frame_from_image(faded))
    return frames


def load(name: str, path: str | Path | None = None,
         base_size: int = config.BAT_SIZE,
         steps: int | None = None) -> Reaction | None:
    """Читает реакцию; `None` — файла нет или он битый (это не ошибка)."""
    file_path = reaction_path(name, path)
    if not file_path.is_file():
        log.info("реакция «%s»: нет файла %s — не показываю", name, file_path.name)
        return None
    try:
        with Image.open(file_path) as raw:
            image = raw.convert("RGBA")
    except (OSError, ValueError) as exc:
        log.warning("реакция «%s» не открылась (%s)", file_path.name, exc)
        return None

    fraction, above, rise, duration = REACTION_LAYOUT.get(
        name, (1.0, 0.0, 0.0, 1.0)
    )
    side = max(8, int(round(int(base_size) * fraction)))
    scaled = _scaled(image, side)
    frames = _fade_frames(scaled, config.REACTION_STEPS if steps is None else steps)
    log.info(
        "реакция «%s»: %dx%d из %s, кадров затухания %d, живёт %.1f с",
        name, scaled.width, scaled.height, file_path.name, len(frames), duration,
    )
    return Reaction(
        name=name,
        frames=tuple(frames),
        size=scaled.size,
        above=above,
        rise=rise,
        duration=duration,
        behind=name in BEHIND_REACTIONS,
    )


def load_all(path: str | Path | None = None,
             base_size: int = config.BAT_SIZE) -> dict[str, Reaction]:
    """Все готовые реакции из папки (чего нет — того нет)."""
    result: dict[str, Reaction] = {}
    for name in REACTION_FILES:
        reaction = load(name, path, base_size)
        if reaction is not None:
            result[name] = reaction
    return result
