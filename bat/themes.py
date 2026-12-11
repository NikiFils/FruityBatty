# -*- coding: utf-8 -*-
r"""Праздничные темы рабочего стола: готовые PNG из папки `assets\themes\`.

Тема — статичная картинка на весь виртуальный экран: `bat\renderer.py` держит
одно прозрачное окно **под** мышью и яблоками, клики оно не перехватывает.

| Файл | Что это | Куда ставится |
|---|---|---|
| `web.png`     | паутина (прозрачный фон, нарисована от левого верхнего угла) | левый верхний и правый верхний углы (правый — зеркально) |
| `garland.png` | длинная горизонтальная полоса с гирляндой | сверху: повторяется **стык в стык** по всей ширине |
| `spruce.png`  | длинная горизонтальная еловая ветвь | снизу, чуть выше панели задач, тоже стык в стык |
| `flowers\\flower_00..03.png` | серия распускания цветка (закрытый → раскрытый) | никуда: цветы появляются сами (см. ниже) |
| `snow.png`    | снежинка/сугроб (необязательно) | рассыпается по всему столу |

**Никакого растягивания.** Тайл полосы масштабируется одним коэффициентом по
обеим осям (пропорции сохраняются), а дальше просто повторяется по горизонтали:
соседние копии стыкуются край в край (`tile_band`), поэтому длинная полоса
Заказчика закрывает всю ширину экрана, ничего не растягивая. Полоса снизу
встаёт **впритык к панели задач** (задача 22): её высоту даёт
`win_overlay.taskbar_height()`, а прозрачные поля PNG обрезаются (`trim_alpha`) —
иконки остаются доступными, клики проходят насквозь (`WS_EX_TRANSPARENT`).
Размер декораций регулируется **одним** ползунком «Масштаб декораций»
(`settings.decor_scale`, 0.1…2.0, задача 27), и каждая тема применяет его
по-своему: «Новый год» — к гирлянде и еловой ветви (`band_side(..., scale)`),
«Хэллоуин» — к паутине (`_paste_web`), «8 Марта» — к базовому размеру цветка
(`flower_size(scale)`, 1.0 → 56×56).
Если тайл шире экрана, лишнее просто обрезается — картинка всё равно не тянется.

Если файла нет — рисуется **простая заглушка** (`placeholder_web`,
`placeholder_garland`, `placeholder_spruce`), чтобы тема не пропадала совсем;
в лог пишется, какого файла не хватает.

**Тема «8 Марта» — живая (задача 24).** Своих статичных декораций у неё нет:
`FlowerGarden` раз в 5–10 секунд «сажает» цветок в случайном месте экрана, и он
на глазах распускается — кадры `flower_00 → 01 → 02 → 03`, потом стоит и снова
закрывается. Оттенок (`hue shift`) выбирается **один раз при появлении** и
применяется сразу ко всем четырём кадрам, поэтому цветок не меняет цвет в
процессе распускания. Рисуются цветы отдельными маленькими окнами (56×56), а не
на полноэкранном полотне: пересобирать полотно 3840×1200 каждые 0.35 с — это
~80 мс на кадр, то есть половина бюджета 60 fps.

Кадр собирается детерминированно (`THEME_SEED`): при каждом включении тема
выглядит одинаково, а не «перетасовывается».
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from bat import config
from bat.log import get_logger
from bat.settings import (
    THEME_CHOICES, THEME_HALLOWEEN, THEME_LABELS, THEME_MARCH8, THEME_NEWYEAR,
    THEME_NONE, normalize_theme,
)

log = get_logger()

THEME_SEED = 2026

# имена ресурсов (лежат в `assets\themes\`)
WEB_FILE = "web.png"
GARLAND_FILE = "garland.png"
SPRUCE_FILE = "spruce.png"
SNOW_FILE = "snow.png"

# --- цветы темы «8 Марта» (задача 24) ---------------------------------------
# Кадры лежат в `assets\themes\flowers\` и называются `flower_00..03.png`:
# 00 — закрытый бутон, 01 — чуть открытый, 02 — открытый наполовину, 03 — раскрытый.
# На полотне темы цветов нет: они распускаются сами (`FlowerGarden`).
FLOWER_DIR_NAME = "flowers"
FLOWER_STAGES: tuple[str, ...] = (
    "закрытый бутон", "чуть открытый", "открытый наполовину", "раскрытый",
)
FLOWER_FILES: tuple[str, ...] = tuple(
    f"{FLOWER_DIR_NAME}/flower_{index:02d}.png"
    for index in range(len(FLOWER_STAGES))
)
FLOWER_SIZE = config.FLOWER_SIZE
FLOWER_CANVAS_MARGIN = 2      # пустой край полотна, чтобы LANCZOS не срезал контур
FLOWER_SPAWN_MIN, FLOWER_SPAWN_MAX = 5.0, 10.0   # новый цветок раз в 5–10 с
FLOWER_FIRST_DELAY = 2.0      # первый цветок — почти сразу, чтобы тема «ожила»
FLOWER_FRAME_TIME = 0.35      # столько держится каждый кадр распускания, с
FLOWER_CLOSE_RATE = 1.35      # закрывается чуть медленнее, чем распускается
FLOWER_HOLD_MIN, FLOWER_HOLD_MAX = 3.5, 6.5      # сколько стоит раскрытым, с
FLOWER_MAX = 4                # больше четырёх цветов на столе не держим
FLOWER_MARGIN = 24            # цветок не вплотную к краям экрана, px
FLOWER_MIN_PIXELS = 16        # меньше этого цветок не разглядеть
FLOWER_MAX_PIXELS = 224       # больше — цветок закроет пол-экрана
# Допустимый «сырой» масштаб: ползунок «Масштаб декораций» даёт 0.1…2.0
# (задача 27), запасные границы нужны только для испорченного `settings.json`.
FLOWER_SCALE_RAW_MIN, FLOWER_SCALE_RAW_MAX = 0.1, 2.0


def flower_size(scale: float = 1.0) -> int:
    """Сторона полотна цветка по ползунку «Масштаб декораций» (задача 27).

    `scale` — значение `settings.decor_scale` (0.1…2.0). Формула простая и
    «честная»: полотно = `config.FLOWER_SIZE` × масштаб, поэтому

    * 1.0 → 56×56 — цветок ровно как нарисован (нормальный, не микроскопический);
    * 0.5 → 28×28 — вдвое мельче;
    * 2.0 → 112×112 — вдвое крупнее;
    * 0.1 → упирается в `FLOWER_MIN_PIXELS` (16 px), чтобы не стал точкой.

    Размер полотна одинаковый для всех четырёх кадров, поэтому бутон остаётся
    меньше раскрытого цветка, а на экране цветы меняют размер сразу после
    «Сохранить» (сад пересобирается под новый кадр — `App._ensure_garden`).

    Задача 27: ползунок «Размер цветов» убран, масштаб декораций снова общий,
    но теперь 1.0 — это нормальный цветок, а не 5.6 px, как было до задачи 26.
    """
    try:
        value = float(scale)
    except (TypeError, ValueError):
        value = 1.0
    value = min(FLOWER_SCALE_RAW_MAX, max(FLOWER_SCALE_RAW_MIN, value))
    pixels = int(round(FLOWER_SIZE * value))
    return max(FLOWER_MIN_PIXELS, min(FLOWER_MAX_PIXELS, pixels))


RESOURCE_FILES: dict[str, tuple[str, ...]] = {
    THEME_HALLOWEEN: (WEB_FILE,),
    THEME_NEWYEAR: (GARLAND_FILE, SPRUCE_FILE, SNOW_FILE),
    THEME_MARCH8: FLOWER_FILES,
}

CORNER_FRACTION = 0.22        # паутина занимает столько короткой стороны экрана
CORNER_MIN = 90               # …но не меньше, px
TASKBAR_RESERVE = 52          # столько пикселей снизу не трогаем (панель задач)
SNOW_MIN, SNOW_MAX = 18, 46   # сторона снежинки, px
SNOW_PER_MEGAPIXEL = 26       # сколько снежинок на мегапиксель экрана

# --- полосы декора по краям экрана (гирлянда, ветвь) ---
BAND_MIN = 40                 # полоса не ниже/не уже этого, px
BAND_MAX_FRACTION = 0.22      # …и не больше этой доли экрана
GARLAND_BAND_FRACTION = 0.16  # высота полосы гирлянды (доля высоты экрана)
SPRUCE_BAND_FRACTION = 0.13   # высота полосы еловой ветви

# цвета заглушек (настоящие картинки приносит Заказчик)
WEB_COLOR = (232, 238, 255)
GARLAND_COLORS = (
    (255, 92, 92),      # красный
    (255, 205, 96),     # золотой
    (120, 230, 150),    # зелёный
    (120, 180, 255),    # голубой
    (255, 140, 220),    # розовый
)
SPRUCE_DARK = (30, 84, 52)
SPRUCE_LIGHT = (56, 126, 74)
SPRUCE_TRUNK = (108, 74, 46)
PLACEHOLDER_WEB_SIDE = 220
PLACEHOLDER_GARLAND_SIZE = (512, 96)
PLACEHOLDER_SPRUCE_SIZE = (320, 88)


def theme_label(key: str) -> str:
    """Подпись темы для окна настроек («Нет» / «Хэллоуин» / «Новый год»)."""
    return THEME_LABELS[normalize_theme(key)]


def theme_keys() -> tuple[str, ...]:
    """Все ключи тем в порядке показа в выпадающем списке."""
    return THEME_CHOICES


def themes_dir(path: str | Path | None = None) -> Path:
    """Папка PNG-ресурсов тем (`assets\themes` по умолчанию)."""
    return Path(path) if path is not None else config.THEMES_DIR


def resource_path(name: str, path: str | Path | None = None) -> Path:
    """Полный путь к ресурсу темы (файл может и не существовать)."""
    return themes_dir(path) / name


def load_resource(name: str, path: str | Path | None = None) -> Image.Image | None:
    """Читает PNG темы (RGBA) или None, если файла нет/он битый."""
    file_path = resource_path(name, path)
    if not file_path.is_file():
        return None
    try:
        with Image.open(file_path) as raw:
            return raw.convert("RGBA")
    except (OSError, ValueError) as exc:
        log.warning("ресурс темы %s не открылся (%s) — беру заглушку", name, exc)
        return None


def missing_resources(theme: str, path: str | Path | None = None) -> tuple[str, ...]:
    """Каких PNG не хватает теме (для лога и проверки в тестах)."""
    key = normalize_theme(theme)
    return tuple(
        name for name in RESOURCE_FILES.get(key, ())
        if not resource_path(name, path).is_file()
    )


# --- заглушки: если PNG нет, тема всё равно видна ---------------------------
def _web_angle(index: int, strands: int) -> float:
    """Угол луча паутины в радианах (0…90°, как в левом верхнем углу)."""
    return math.radians(90.0 * index / max(1, strands - 1))


def placeholder_web(side: int = PLACEHOLDER_WEB_SIDE) -> Image.Image:
    """Простая паутина для левого верхнего угла: лучи из угла и три дуги."""
    side = max(24, int(side))
    image = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    strands = 6
    for index in range(strands):
        angle = _web_angle(index, strands)
        draw.line(
            (0, 0, side * 0.96 * math.cos(angle), side * 0.96 * math.sin(angle)),
            fill=WEB_COLOR + (165,), width=2,
        )
    for ring in (0.40, 0.68, 0.94):
        points = [(side * ring * math.cos(_web_angle(index, strands)),
                   side * ring * math.sin(_web_angle(index, strands)))
                  for index in range(strands)]
        draw.line(points, fill=WEB_COLOR + (135,), width=2)
    return image


def placeholder_garland(size: tuple[int, int] = PLACEHOLDER_GARLAND_SIZE) -> Image.Image:
    """Простая гирлянда: провод и цветные лампочки (верхний или нижний край)."""
    width, height = max(64, int(size[0])), max(32, int(size[1]))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    base_y = height * 0.35
    points = [(float(x), base_y + (6.0 if x % 26 < 13 else -6.0))
              for x in range(0, width + 1, 13)]
    if len(points) > 1:
        draw.line(points, fill=(150, 160, 190, 150), width=2)
    for index, (x, y) in enumerate(points):
        if index % 2:
            continue
        color = GARLAND_COLORS[(index // 2) % len(GARLAND_COLORS)]
        draw.ellipse((x - 10, y - 2, x + 10, y + 18), fill=color + (55,))
        draw.ellipse((x - 5, y + 3, x + 5, y + 13), fill=color + (235,))
    return image


def placeholder_spruce(size: tuple[int, int] = PLACEHOLDER_SPRUCE_SIZE) -> Image.Image:
    """Еловая ветвь для низа экрана: коричневая ветка и густые зелёные иголки."""
    width, height = max(64, int(size[0])), max(48, int(size[1]))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    branch_y = height * 0.18
    # сама ветка — с лёгкой дугой, как провод гирлянды
    points = [(float(x), branch_y + height * 0.05 * math.sin(math.tau * x / width))
              for x in range(0, width + 1, 8)]
    if len(points) > 1:
        draw.line(points, fill=SPRUCE_TRUNK + (235,), width=3)
    # иголки: короткие и длинные вперемешку, поэтому ветвь выглядит густой
    for index, x in enumerate(range(2, width, 6)):
        base_x = float(x)
        base_y = branch_y + height * 0.05 * math.sin(math.tau * x / width)
        length = height * (0.30 + 0.22 * (index % 3))
        for direction in (-1, 1):
            tip_x = base_x + direction * length * 0.45
            tip_y = base_y + length
            color = SPRUCE_LIGHT if (index + (1 if direction > 0 else 0)) % 3 else SPRUCE_DARK
            draw.line((base_x, base_y, tip_x, tip_y), fill=color + (225,), width=3)
            draw.ellipse((tip_x - 1.5, tip_y - 1.5, tip_x + 1.5, tip_y + 1.5),
                         fill=color + (225,))
    return image


# --- цветы: серия кадров, оттенок и «сад» (задача 24) ----------------------
def flowers_dir(path: str | Path | None = None) -> Path:
    """Папка серии цветов (`assets\\themes\\flowers` по умолчанию)."""
    return themes_dir(path) / FLOWER_DIR_NAME


def hue_shift(image: Image.Image, shift: float) -> Image.Image:
    """Сдвигает оттенок картинки на `shift` (доля круга 0…1), альфу не трогает.

    Переводим в HSV, крутим канал H и возвращаемся в RGB. Прозрачность
    переносится отдельно, поэтому контур цветка не «серебрится».
    `shift = 0` возвращает копию как есть (цветок без перекраски).
    """
    amount = int(round((float(shift) % 1.0) * 255)) % 256
    rgba = image.convert("RGBA")
    if amount == 0:
        return rgba.copy()
    hue, saturation, value = rgba.convert("RGB").convert("HSV").split()
    hue = hue.point(lambda level: (level + amount) % 256)
    tinted = Image.merge("HSV", (hue, saturation, value)).convert("RGB").convert("RGBA")
    tinted.putalpha(rgba.getchannel("A"))
    return tinted


def tint_frames(frames: list[Image.Image], shift: float) -> list[Image.Image]:
    """Красит ВСЮ серию в один оттенок — один и тот же `shift` для всех кадров.

    Именно поэтому цветок не меняет цвет во время распускания: оттенок
    выбирается один раз при появлении и применяется к кадрам 00…03 сразу.
    """
    return [hue_shift(image, shift) for image in frames]


def fit_flower_series(images: list[Image.Image], size: int = FLOWER_SIZE,
                      margin: int = FLOWER_CANVAS_MARGIN) -> list[Image.Image]:
    """Обрезает кадры по содержимому и вписывает их в `size` **одним** масштабом.

    Один масштаб на всю серию — чтобы бутон остался меньше раскрытого цветка, как
    и нарисовано, а не растянулся до одного с ним размера. Масштабирование идёт
    через премультиплицированную альфу (`RGBa`): по краям нет светлой каймы.
    """
    side = max(8, int(size))
    trimmed = [trim_alpha(image) for image in images]
    widest = max((image.width for image in trimmed), default=1)
    tallest = max((image.height for image in trimmed), default=1)
    room = max(1, side - 2 * max(0, int(margin)))
    scale = min(room / max(1, widest), room / max(1, tallest))
    fitted: list[Image.Image] = []
    for image in trimmed:
        width = max(1, int(round(image.width * scale)))
        height = max(1, int(round(image.height * scale)))
        try:
            piece = image.convert("RGBa").resize(
                (width, height), Image.Resampling.LANCZOS
            ).convert("RGBA")
        except (ValueError, OSError):        # запасной путь без RGBa-трюка
            piece = image.resize((width, height), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.alpha_composite(piece, ((side - width) // 2, (side - height) // 2))
        fitted.append(canvas)
    return fitted


def load_flower_frames(path: str | Path | None = None,
                       size: int = FLOWER_SIZE) -> list[Image.Image]:
    """Читает серию цветка (`flower_00..03.png`) и вписывает её в `size`.

    Пустой список — картинок нет: тема «8 Марта» тогда ничего не показывает,
    виджет не падает, а в лог идёт строка, какого файла не хватает.
    """
    images: list[Image.Image] = []
    for name in FLOWER_FILES:
        rgba = load_resource(name, path)
        if rgba is None:
            log.info("нет assets\\themes\\%s — цветы «8 Марта» не показываются", name)
            return []
        images.append(rgba)
    frames = fit_flower_series(images, size)
    log.info("цветы «8 Марта»: %d кадров, полотно %dx%d",
             len(frames), size, size)
    return frames


@dataclass
class Flower:
    """Один распускающийся цветок: место, оттенок и кадры (уже покрашенные)."""

    x: float
    y: float
    hue: float                      # 0…1 — сдвиг оттенка, один на все кадры
    frames: tuple = ()              # готовые кадры (`sprites.Frame`)
    hold: float = FLOWER_HOLD_MIN   # сколько стоит раскрытым, с
    elapsed: float = 0.0

    @property
    def bloom_time(self) -> float:
        """Сколько длится распускание, с."""
        return FLOWER_FRAME_TIME * max(1, len(self.frames))

    @property
    def close_time(self) -> float:
        """Сколько длится закрывание, с (чуть медленнее распускания)."""
        return FLOWER_FRAME_TIME * FLOWER_CLOSE_RATE * max(1, len(self.frames))

    @property
    def life(self) -> float:
        """Полная жизнь цветка: распустился, постоял, закрылся, с."""
        return self.bloom_time + self.hold + self.close_time

    @property
    def faded(self) -> bool:
        """Пора убирать цветок с экрана."""
        return self.elapsed >= self.life

    def frame_index(self) -> int:
        """Какой кадр серии показывать сейчас: 0 → 3 → снова 0."""
        count = max(1, len(self.frames))
        if count == 1:
            return 0
        bloom = self.bloom_time
        if self.elapsed < bloom:
            return min(count - 1, int(self.elapsed / FLOWER_FRAME_TIME))
        hold_end = bloom + self.hold
        if self.elapsed < hold_end:
            return count - 1
        closing = (self.elapsed - hold_end) / (FLOWER_FRAME_TIME * FLOWER_CLOSE_RATE)
        return max(0, min(count - 1, count - 1 - int(closing)))

    def current_frame(self):
        """Готовый кадр для окна (или None, если кадров нет)."""
        if not self.frames:
            return None
        return self.frames[self.frame_index()]


@dataclass
class FlowerGarden:
    """Цветы темы «8 Марта»: сами появляются в случайных местах и распускаются.

    Заказчик просил «спавн цветов раз в 5–10 секунд в случайном месте»: сад
    держит таймер, добавляет цветок и ведёт его возраст. Оттенок выбирается
    один раз при появлении (`tint_frames`), поэтому цветок появляется уже
    красным (синим, жёлтым) и в этом цвете распускается.
    """

    bounds: tuple = (0, 0, 1920, 1080)
    rng: random.Random = field(default_factory=random.Random)
    frames: list = field(default_factory=list)    # базовые RGBA-кадры серии
    size: int = FLOWER_SIZE
    flowers: list = field(default_factory=list)
    timer: float = FLOWER_FIRST_DELAY

    def __post_init__(self) -> None:
        self.bounds = tuple(int(value) for value in self.bounds)

    @property
    def available(self) -> bool:
        """Есть ли картинки цветов (без них сад молчит)."""
        return bool(self.frames)

    @property
    def count(self) -> int:
        """Сколько цветов сейчас на экране."""
        return len(self.flowers)

    def tick(self, dt: float) -> None:
        """Один кадр сада: состарить цветы, убрать отцветшие, посадить новый."""
        if dt > 0.0:
            for flower in self.flowers:
                flower.elapsed += dt
        self.flowers = [flower for flower in self.flowers if not flower.faded]
        if not self.frames:
            return
        self.timer -= dt
        if self.timer > 0.0:
            return
        self.timer = self.rng.uniform(FLOWER_SPAWN_MIN, FLOWER_SPAWN_MAX)
        self.spawn()

    def spawn(self) -> "Flower | None":
        """Сажает цветок в случайном месте; `None` — некуда или нечего сажать."""
        if not self.frames or len(self.flowers) >= FLOWER_MAX:
            return None
        left, top, right, bottom = self.bounds
        half = self.size / 2.0
        margin = FLOWER_MARGIN + half
        low_x, high_x = left + margin, right - margin
        low_y, high_y = top + margin, bottom - margin
        if high_x < low_x:
            low_x = high_x = (left + right) / 2.0
        if high_y < low_y:
            low_y = high_y = (top + bottom) / 2.0
        x = self.rng.uniform(low_x, high_x)
        y = self.rng.uniform(low_y, high_y)
        hue = self.rng.uniform(0.0, 1.0)
        # ГЛАВНОЕ задачи 24: оттенок один и тот же для всех четырёх кадров
        from bat.sprites import frame_from_image   # локально: без цикла импортов

        tinted = tuple(frame_from_image(image)
                       for image in tint_frames(self.frames, hue))
        flower = Flower(
            x=x, y=y, hue=hue, frames=tinted,
            hold=self.rng.uniform(FLOWER_HOLD_MIN, FLOWER_HOLD_MAX),
        )
        self.flowers.append(flower)
        log.info("цветок появился: (%.0f, %.0f), оттенок %.0f°",
                 x, y, (hue % 1.0) * 360.0)
        return flower

    def placements(self) -> list:
        """Что рисовать: [(кадр, x, y)] — центры цветов на экране."""
        items: list = []
        for flower in self.flowers:
            frame = flower.current_frame()
            if frame is not None:
                items.append((frame, flower.x, flower.y))
        return items

    def clear(self) -> None:
        """Убирает все цветы с экрана (смена темы, «Показать/Скрыть»)."""
        self.flowers.clear()
        self.timer = FLOWER_FIRST_DELAY


def make_garden(bounds: tuple, path: str | Path | None = None,
                rng: random.Random | None = None,
                size: int = FLOWER_SIZE) -> FlowerGarden:
    """Сад цветов с уже прочитанной серией кадров (для приложения и тестов).

    `size` — сторона полотна цветка: приложение передаёт сюда
    `flower_size(settings.decor_scale)`, поэтому **единственный** ползунок
    «Масштаб декораций» меняет размер спавнящихся цветов (задача 27).
    """
    return FlowerGarden(
        bounds=tuple(bounds),
        rng=rng or random.Random(),
        frames=load_flower_frames(path, size),
        size=size,
    )


# --- сборка картинки --------------------------------------------------------
def _fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Вписывает картинку в `size` без искажений (LANCZOS), поля прозрачные."""
    width, height = max(1, int(size[0])), max(1, int(size[1]))
    tile = image.convert("RGBA")
    if tile.size == (width, height):
        return tile
    tile = tile.copy()
    tile.thumbnail((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.alpha_composite(
        tile, ((width - tile.width) // 2, (height - tile.height) // 2)
    )
    return canvas


def _corner_side(width: int, height: int) -> int:
    """Сторона квадрата под паутину в углу, px."""
    return max(CORNER_MIN, int(round(min(width, height) * CORNER_FRACTION)))


# как отражать картинку под каждый угол: (по горизонтали, по вертикали)
# Задача 21: паутина ставится только в ВЕРХНИЕ углы — правый отражается зеркально.
CORNERS: dict[str, tuple[bool, bool]] = {
    "tl": (False, False),
    "tr": (True, False),
}


def _paste_web(canvas: Image.Image, web: Image.Image,
               scale: float = 1.0) -> None:
    """Кладёт паутину в верхние углы, отражая её как зеркало (задача 21).

    `scale` — «Масштаб декораций» (0.1…2.0, задача 27): в теме «Хэллоуин» этот
    ползунок меняет размер паутины, поэтому паутина бывает и мельче, и вдвое
    крупнее нарисованной.
    """
    width, height = canvas.size
    side = int(round(_corner_side(width, height) * max(0.1, float(scale))))
    tile = _fit(web, (max(24, side), max(24, side)))
    for corner, (flip_x, flip_y) in CORNERS.items():
        part = tile
        if flip_x:
            part = part.transpose(Image.FLIP_LEFT_RIGHT)
        if flip_y:
            part = part.transpose(Image.FLIP_TOP_BOTTOM)
        x = 0 if corner in ("tl", "bl") else width - part.width
        y = 0 if corner in ("tl", "tr") else height - part.height
        canvas.alpha_composite(part, (max(0, x), max(0, y)))


def band_side(screen: int, fraction: float, scale: float = 1.0) -> int:
    """Сторона полосы декора: доля экрана, но в разумных пределах, px.

    `scale` — ползунок «Масштаб декораций» из окна настроек (0.1…2.0, задача 27):
    гирлянда и еловая ветвь становятся крупнее или мельче, не растягиваясь.
    """
    screen = max(1, int(screen))
    wanted = int(round(screen * fraction * max(0.1, float(scale))))
    limit = int(round(screen * BAND_MAX_FRACTION * max(1.0, float(scale))))
    return max(BAND_MIN, min(limit, wanted))


ALPHA_VISIBLE = 8             # альфа больше этого = пиксель видимый


def trim_alpha(image: Image.Image) -> Image.Image:
    """Обрезает прозрачные поля картинки декора (задача 22).

    У PNG Заказчика вокруг ветви и гирлянды лежат прозрачные поля (у `spruce.png`
    из 672 px по высоте видно только 409). Если их не убрать, ветвь «висит» над
    панелью задач с зазором, а гирлянда не прилегает к верху экрана.
    Задача 23: поля считаются по **видимой** альфе — у картинок бывает еле
    заметная заливка (альфа 4), из-за которой `getbbox()` видел весь холст.
    """
    rgba = image.convert("RGBA")
    mask = rgba.getchannel("A").point(lambda value: 255 if value > ALPHA_VISIBLE else 0)
    box = mask.getbbox()
    return rgba.crop(box) if box else rgba


def spruce_base_y(canvas_height: int, tile_height: int,
                  taskbar: int | None = None) -> float:
    """Верхняя точка еловой ветви: её низ — ровно на границе панели задач.

    Задача 23: позиция ветви зависит **только** от высоты панели задач
    (`win_overlay.taskbar_height()` в приложении) и размера полотна, поэтому на
    любом разрешении экрана ветвь стоит впритык к панели: ни зазора, ни нахлёста.
    """
    reserve = TASKBAR_RESERVE if taskbar is None else max(0, int(taskbar))
    return max(0.0, float(canvas_height) - float(reserve) - float(tile_height))


def band_tile(source: Image.Image, band: int) -> Image.Image:
    """Тайл полосы высотой `band`, ширина — по пропорции источника.

    Масштаб один и тот же по обеим осям, поэтому картинка не растягивается:
    гирлянда 907×210 при полосе 192 px станет 829×192.
    """
    height = max(1, int(band))
    rgba = source.convert("RGBA")
    scale = height / max(1, rgba.height)
    width = max(1, int(round(rgba.width * scale)))
    return rgba.resize((width, height), Image.Resampling.LANCZOS)


def band_tile_width(source: Image.Image, band: int) -> Image.Image:
    """Тайл полосы шириной `band`, высота — по пропорции источника."""
    width = max(1, int(band))
    rgba = source.convert("RGBA")
    scale = width / max(1, rgba.width)
    height = max(1, int(round(rgba.height * scale)))
    return rgba.resize((width, height), Image.Resampling.LANCZOS)


def _composite_at(canvas: Image.Image, tile: Image.Image, x: int, y: int) -> None:
    """Кладёт тайл в точку, обрезая то, что не влезло (отрицательных координат нет)."""
    left, top = max(0, int(x)), max(0, int(y))
    right = min(canvas.width, int(x) + tile.width)
    bottom = min(canvas.height, int(y) + tile.height)
    if right <= left or bottom <= top:
        return
    part = tile.crop((left - int(x), top - int(y),
                      right - int(x), bottom - int(y)))
    canvas.alpha_composite(part, (left, top))


def tile_band(canvas: Image.Image, tile: Image.Image, base_y: float) -> int:
    """Повторяет тайл по горизонтали **стык в стык** (задача 21).

    Никакого растягивания: тайл уже приведён к полосе одним коэффициентом по
    обеим осям (`band_tile`/`band_tile_width`), здесь он только копируется
    вправо — копии стыкуются край в край. Длинная полоса Заказчика закрывает
    всю ширину экрана, а то, что не влезло справа или снизу, обрезается.

    Возвращает количество нарисованных копий (для лога и тестов).
    """
    step = max(1, int(tile.width))
    count = canvas.width // step + (1 if canvas.width % step else 0)
    count = max(1, count)
    for index in range(count):
        _composite_at(canvas, tile, index * step, int(round(base_y)))
    return count


def _paste_garland(canvas: Image.Image, path: str | Path | None,
                   scale: float = 1.0) -> None:
    """Гирлянда по ВЕРХУ экрана: полоса повторяется стык в стык, не тянется."""
    source = load_resource(GARLAND_FILE, path)
    if source is None:
        log.info("нет assets\\themes\\%s — рисую простую заглушку гирлянды",
                 GARLAND_FILE)
        source = placeholder_garland()
    else:
        source = trim_alpha(source)      # прозрачные поля убрать — полоса к самому верху
    tile = band_tile(source, band_side(canvas.height, GARLAND_BAND_FRACTION, scale))
    copies = tile_band(canvas, tile, base_y=0.0)
    log.info("гирлянда: тайл %dx%d, копий по ширине %d", tile.width, tile.height,
             copies)


def _paste_spruce(canvas: Image.Image, path: str | Path | None,
                  scale: float = 1.0, taskbar: int | None = None) -> None:
    """Еловая ветвь по НИЗУ экрана: **впритык** к панели задач (задача 22).

    Низ ветви ставится ровно на границу панели задач: не накрывает её и не
    оставляет зазора. Высоту панели даёт `taskbar` (в приложении —
    `win_overlay.taskbar_height()`), по умолчанию — `TASKBAR_RESERVE`.
    """
    source = load_resource(SPRUCE_FILE, path)
    if source is None:
        log.info("нет assets\\themes\\%s — рисую простую заглушку еловой ветви",
                 SPRUCE_FILE)
        source = placeholder_spruce()
    else:
        source = trim_alpha(source)      # иначе ветвь «висит» с зазором
    reserve = TASKBAR_RESERVE if taskbar is None else max(0, int(taskbar))
    tile = band_tile(source, band_side(canvas.height, SPRUCE_BAND_FRACTION, scale))
    base_y = spruce_base_y(canvas.height, tile.height, taskbar)
    copies = tile_band(canvas, tile, base_y=base_y)
    log.info("еловая ветвь: тайл %dx%d, копий по ширине %d, низ на %d px от низа "
             "(панель задач %d px)", tile.width, tile.height, copies,
             int(base_y + tile.height), reserve)


def _paste_snow(canvas: Image.Image, seed: int, path: str | Path | None) -> None:
    """Рассыпает `snow.png` по столу (нет файла — нет снега)."""
    snow = load_resource(SNOW_FILE, path)
    if snow is None:
        log.info("нет assets\\themes\\%s — снежинки не рисуются", SNOW_FILE)
        return
    width, height = canvas.size
    side = max(SNOW_MIN, min(SNOW_MAX, int(min(width, height) * 0.03)))
    tile = _fit(snow, (side, side))
    count = max(12, int(width * height / 1_000_000 * SNOW_PER_MEGAPIXEL))
    generator = random.Random(seed)
    for _ in range(count):
        x = generator.randint(0, max(0, width - tile.width))
        y = generator.randint(0, max(0, height - tile.height))
        canvas.alpha_composite(tile, (x, y))


def _blank(width: int, height: int) -> Image.Image:
    """Прозрачное полотно размером с виртуальный экран."""
    return Image.new("RGBA", (width, height), (0, 0, 0, 0))


def draw_halloween(width: int, height: int, seed: int = THEME_SEED,
                   path: str | Path | None = None,
                   scale: float = 1.0, taskbar: int | None = None) -> Image.Image:
    """Паутина в двух верхних углах: `web.png` либо простая заглушка (задача 21)."""
    canvas = _blank(width, height)
    web = load_resource(WEB_FILE, path)
    if web is None:
        log.info("нет assets\\themes\\%s — рисую простую заглушку паутины",
                 WEB_FILE)
        web = placeholder_web(_corner_side(width, height))
    _paste_web(canvas, web, scale)
    return canvas


def draw_newyear(width: int, height: int, seed: int = THEME_SEED,
                 path: str | Path | None = None,
                 scale: float = 1.0, taskbar: int | None = None) -> Image.Image:
    """Новый год: гирлянда сверху, еловая ветвь снизу впритык, снег — всё стык в стык."""
    canvas = _blank(width, height)
    _paste_garland(canvas, path, scale)
    _paste_spruce(canvas, path, scale, taskbar)
    _paste_snow(canvas, seed, path)
    return canvas


def draw_march8(width: int, height: int, seed: int = THEME_SEED,
                path: str | Path | None = None,
                scale: float = 1.0, taskbar: int | None = None):
    """«8 Марта»: статичного декора нет — цветы распускаются сами (задача 24).

    Старые цветочки по краям и нарисованную заглушку убрали. Цветы теперь живые
    (`FlowerGarden`): они появляются в случайных местах и раскрываются, поэтому
    рисуются отдельными маленькими окнами, а не вклеиваются в полноэкранное
    полотно. Пересобирать полотно 3840×1200 каждые 0.35 с — это ~80 мс на кадр,
    то есть половина бюджета 60 fps, поэтому полотна у темы просто нет.
    """
    log.info("тема «8 Марта»: статичного декора нет — цветы распускаются сами")
    return None


DRAWERS = {
    THEME_HALLOWEEN: draw_halloween,
    THEME_NEWYEAR: draw_newyear,
    THEME_MARCH8: draw_march8,
}


def draw_theme(theme: str, width: int, height: int, seed: int = THEME_SEED,
               path: str | Path | None = None, scale: float = 1.0,
               taskbar: int | None = None) -> Image.Image | None:
    """Картинка темы (RGBA) или None для «Нет»/неизвестной темы.

    `scale` — ползунок «Масштаб декораций» (0.1…2.0, задача 27), `taskbar` —
    высота панели задач внизу (для ветви); оба параметра добавлены в задаче 22.
    """
    key = normalize_theme(theme)
    drawer = DRAWERS.get(key)
    if drawer is None or width <= 0 or height <= 0:
        return None
    return drawer(width, height, seed, path, scale, taskbar)


def build_frame(theme: str, width: int, height: int, seed: int = THEME_SEED,
                path: str | Path | None = None, scale: float = 1.0,
                taskbar: int | None = None):
    """Готовый кадр для окна-оверлея (premultiplied BGRA) или None."""
    image = draw_theme(theme, width, height, seed, path, scale, taskbar)
    if image is None:
        return None
    from bat.sprites import frame_from_image   # локально: без цикла импортов

    return frame_from_image(image)


