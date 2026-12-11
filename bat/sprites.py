# -*- coding: utf-8 -*-
"""Загрузка PNG-кадров и подготовка их к `UpdateLayeredWindow`.

Windows ждёт «premultiplied BGRA»: каждый канал уже умножен на альфу, а порядок
байт — B, G, R, A. Поэтому PNG нельзя отдать в окно напрямую.

Источники картинок, по убыванию приоритета:

1. `assets\\custom\\active\\` — **свои** картинки, которые включены прямо сейчас
   (задача 21: у этой папки **абсолютный приоритет**). Файл `bat_fly.png`
   заменяет всю серию `fly`, `apple.png` — серию `apple`. Нумерованные файлы
   (`bat_fly_00.png`, `bat_fly_01.png`) дают серию из нескольких кадров. Кадры из
   `active` масштабируются до размера из `config.py` фильтром
   `Image.Resampling.LANCZOS`, поэтому можно класть PNG высокого разрешения
   (например, 512×512) — окно останется 96×96, но картинка будет резкой.
   Свои кадры не смешиваются со сгенерированными: если в `active` есть хотя бы
   одна серия мыши, остальные её состояния рисуются **ею** (или скином), а не
   «старыми» сгенерированными кадрами.
2. `assets\\apple\\apple_00.png` … — сгенерированные кадры яблока: работают,
   когда своих яблок в `active` нет;
3. **заглушка** (`placeholder_sheet`): если картинок мыши нет нигде, кадры
   рисуются кодом (простая мышь с машущими крыльями), и виджет продолжает
   работать вместо падения на старте. Папка `assets\\bat` из проекта удалена
   (задача 21), поэтому заглушка — это последний рубеж.

Скины включаются и выключаются **папками** (задача 19), без кнопок в интерфейсе:

* `assets\\custom\\active\\` — читается всегда, это «включённые» картинки;
* `assets\\custom\\storage\\` — склад: сохранённые, но временно отключённые скины.
  Эту папку программа **не читает вовсе** (она внутри `custom`, а `custom`
  исключён из общего обхода PNG), поэтому скин на складе ничего не ломает.

Пусто в `active` (или лежит там только `README.txt`) — `SpriteLibrary.skin`
остаётся `None`, и `sheet_for_state()` берёт сгенерированную серию (теперь это
только `assets\\apple\\`: папка `assets\\bat` удалена в задаче 21), а если нет и
её — **рисованную кодом заглушку** (`placeholder_sheet`). Виджет не падает.

Скин и серия — разные вещи (задача 17):

* **серия** — номерные файлы `bat_glide_00.png`, `bat_fly_01.png`… (анимация,
  у неё приоритет: `sheet_for_state()` берёт серию состояния, если она есть в
  `assets\\custom\\active\\`);
* **скин** — файл **без номера** `bat_fly.png` (одна картинка). Он рисуется во
  всех состояниях **только как запасной вариант**, когда своей серии для этого
  состояния нет. Так новая анимация видна сразу, а старый однофайловый скин
  продолжает работать.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

from bat import config
from bat.log import get_logger

log = get_logger()

CUSTOM_DIR_NAME = "custom"
ACTIVE_DIR_NAME = "active"       # `assets\custom\active` — включённые скины
STORAGE_DIR_NAME = "storage"     # `assets\custom\storage` — склад, не читается
README_NAME = "README.txt"       # пояснение в папке: не картинка, не мешает
THEMES_DIR_NAME = "themes"      # `assets\themes\` — PNG тем, это не спрайты
CUSTOM_APPLE = "apple"          # `apple.png` → серия «apple»
CUSTOM_BAT_PREFIX = "bat_"      # `bat_fly.png` → серия «fly»
SKIN_SERIES = "fly"             # `bat_fly.png` — скин Заказчика, он важнее всех

# размер полотна для своих картинок (как у сгенерированных спрайтов)
SERIES_SIZES: dict[str, tuple[int, int]] = {
    CUSTOM_APPLE: (config.APPLE_SIZE, config.APPLE_SIZE),
}
DEFAULT_SERIES_SIZE = (config.BAT_SIZE, config.BAT_SIZE)

# --- заглушка мыши (задача 21) ----------------------------------------------
# Папка `assets\bat` удалена, поэтому если в `assets\custom\active` нет ни одной
# картинки мыши, кадры рисуются кодом. Виджет обязан запуститься в любом случае:
# пустая папка — это не ошибка, а «Заказчик ещё не положил скин».
PLACEHOLDER_SERIES: dict[str, int] = {"fly": 4, "glide": 2, "scared": 2, "sleep": 1}
PLACEHOLDER_BODY = (38, 32, 58)         # тело и голова
PLACEHOLDER_WING = (62, 52, 96)         # крылья
PLACEHOLDER_EDGE = (150, 130, 210)      # обводка крыла
PLACEHOLDER_EYE = (240, 238, 250)       # глаза и клыки
PLACEHOLDER_WING_SPREAD = 0.46          # размах крыла, доля ширины полотна
PLACEHOLDER_WING_LIFT = 0.26            # насколько крыло поднимается, доля высоты
PLACEHOLDER_BOB = 0.05                  # «дыхание» тела: доля высоты полотна



@dataclass(frozen=True)
class Frame:
    """Готовый кадр: размеры и байты для DIB-секции."""

    width: int
    height: int
    pixels: bytes

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height


def _frame_from_image(image: Image.Image) -> Frame:
    rgba = image.convert("RGBA")
    red, green, blue, alpha = rgba.split()
    # ImageChops.multiply(x, a) == x * a / 255 — ровно премультипликация
    red = ImageChops.multiply(red, alpha)
    green = ImageChops.multiply(green, alpha)
    blue = ImageChops.multiply(blue, alpha)
    # в DIB пиксель лежит как B, G, R, A
    bgra = Image.merge("RGBA", (blue, green, red, alpha))
    return Frame(rgba.width, rgba.height, bgra.tobytes())


def frame_from_image(image: Image.Image) -> Frame:
    """Публичное имя `_frame_from_image`: так кадр собирают темы и генератор."""
    return _frame_from_image(image)


# --- заглушка вместо отсутствующих картинок (задача 21) ----------------------
def placeholder_bat_image(wing: float, size: tuple[int, int],
                          bob: float = 0.0) -> Image.Image:
    """Рисует простую мышь: тело, ушки и два крыла под углом `wing` (-1…1).

    Нужна, когда в `assets\\custom\\active` нет ни одной картинки мыши: лучше
    видимая «нарисованная кодом» мышь, чем падение виджета на старте.
    `bob` (-1…1) чуть поднимает или опускает всю фигуру — так кадры заглушки
    отличаются друг от друга даже при одинаковом положении крыльев.
    """
    width, height = max(8, int(size[0])), max(8, int(size[1]))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    cx, cy = width / 2.0, height / 2.0
    cy -= max(-1.0, min(1.0, bob)) * height * PLACEHOLDER_BOB
    body_h = height * 0.44
    spread = width * PLACEHOLDER_WING_SPREAD
    lift = height * PLACEHOLDER_WING_LIFT * max(-1.0, min(1.0, wing))

    for direction in (-1, 1):
        tip_x = cx + direction * spread
        tip_y = cy - lift
        draw.polygon(
            [(cx, cy - body_h * 0.30),
             (tip_x, tip_y - height * 0.05),
             (tip_x - direction * spread * 0.22, cy + height * 0.16),
             (cx + direction * width * 0.10, cy + height * 0.10)],
            fill=PLACEHOLDER_WING + (235,),
            outline=PLACEHOLDER_EDGE + (255,),
        )

    for direction in (-1, 1):                     # ушки
        draw.polygon(
            [(cx + direction * width * 0.06, cy - body_h * 0.42),
             (cx + direction * width * 0.16, cy - body_h * 0.72),
             (cx + direction * width * 0.20, cy - body_h * 0.36)],
            fill=PLACEHOLDER_BODY + (255,),
        )
    draw.ellipse((cx - width * 0.13, cy - body_h * 0.45,
                  cx + width * 0.13, cy + body_h * 0.55),
                 fill=PLACEHOLDER_BODY + (255,))
    for direction in (-1, 1):                     # глаза
        eye_x = cx + direction * width * 0.055
        draw.ellipse((eye_x - width * 0.030, cy - body_h * 0.12,
                      eye_x + width * 0.030, cy + body_h * 0.02),
                     fill=PLACEHOLDER_EYE + (255,))
    return image


def placeholder_sheet(series: str, size: tuple[int, int] | None = None,
                      frames: int | None = None) -> "SpriteSheet":
    """Серия-заглушка: `frames` кадров машущих крыльев на полотне `size`.

    Количество кадров по умолчанию берётся из `PLACEHOLDER_SERIES` (мах — 4,
    парение и испуг — 2, сон — 1). Кадры разные, поэтому аниматор их
    перелистывает, а не стоит на месте.
    """
    canvas = tuple(size or target_size(series))
    total = max(1, int(frames if frames is not None
                       else PLACEHOLDER_SERIES.get(series, 1)))
    pictures: list[Frame] = []
    mirrored: list[Frame] = []
    for index in range(total):
        angle = math.tau * index / total
        # крылья машут (sin), тело «дышит» (cos) — поэтому кадры не повторяются
        image = placeholder_bat_image(math.sin(angle), canvas, math.cos(angle))
        pictures.append(_frame_from_image(image))
        mirrored.append(_frame_from_image(image.transpose(Image.FLIP_LEFT_RIGHT)))
    log.info("серия «%s»: рисую заглушку (%d кадр(ов), %dx%d)",
             series, total, canvas[0], canvas[1])
    return SpriteSheet(series, pictures, mirrored, placeholder=True)



def target_size(series: str) -> tuple[int, int]:
    """До какого размера масштабировать свой PNG этой серии."""
    return SERIES_SIZES.get(series, DEFAULT_SERIES_SIZE)


def fit_to_canvas(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Вписывает картинку в полотно `size`, сохраняя пропорции (LANCZOS)."""
    rgba = image.convert("RGBA")
    if rgba.size == size:
        return rgba
    return ImageOps.pad(
        rgba, size, method=Image.Resampling.LANCZOS, color=(0, 0, 0, 0)
    )


def custom_series_name(stem: str) -> str | None:
    """`bat_fly` / `bat_fly_00` → «fly»; `apple` / `apple_00` → «apple»; иначе None.

    Номер кадра (`_00`, `_01`) отбрасывается: серия собирается из всех файлов с
    одинаковым именем. `apple_00` понимается так же, как `apple`, — так умный
    импорт (`bat\\importer.py`) может класть несколько яблок подряд.
    """
    name = stem.strip().lower()
    if name == CUSTOM_APPLE:
        return CUSTOM_APPLE
    head, _, tail = name.rpartition("_")
    if head and tail.isdigit():
        if head == CUSTOM_APPLE:             # apple_00 → apple
            return CUSTOM_APPLE
        name = head                          # bat_fly_00 → bat_fly
    if not name.startswith(CUSTOM_BAT_PREFIX):
        return None
    rest = name[len(CUSTOM_BAT_PREFIX):]
    return rest or None


def _load_image(path: Path, size: tuple[int, int] | None) -> Image.Image | None:
    """Открывает PNG; при необходимости масштабирует LANCZOS до полотна."""
    try:
        with Image.open(path) as raw:
            image = raw.convert("RGBA")
    except (OSError, ValueError) as exc:
        log.warning("кадр %s не открылся (%s) — пропущен", path.name, exc)
        return None
    if size is not None and image.size != size:
        log.info(
            "свой кадр %s: %dx%d → %dx%d (LANCZOS)",
            path.name, image.width, image.height, size[0], size[1],
        )
        image = fit_to_canvas(image, size)
    return image


def _drop_duplicate_frames(series: str, frames: list[Frame],
                           mirrored: list[Frame]) -> tuple[list[Frame], list[Frame]]:
    """Убирает одинаковые кадры серии (первый остаётся).

    Скин из трёх копий одного PNG (`bat_fly_00..02.png`) — это одна картинка:
    если гонять её по кругу, окно перерисовывается без видимых изменений и
    картинка мерцает. После склейки серия становится однокадровой, и
    `bat\\animator.py` останавливает цикл.
    """
    unique_frames: list[Frame] = []
    unique_mirrored: list[Frame] = []
    seen: set[bytes] = set()
    for frame, mirror in zip(frames, mirrored):
        if frame.pixels in seen:
            continue
        seen.add(frame.pixels)
        unique_frames.append(frame)
        unique_mirrored.append(mirror)
    if len(unique_frames) != len(frames):
        log.info(
            "серия «%s»: одинаковых кадров %d из %d — оставлен один",
            series, len(frames) - len(unique_frames), len(frames),
        )
    return unique_frames, unique_mirrored


def _build_sheet(series: str, paths: list[Path], size: tuple[int, int] | None,
                 custom: bool = False) -> "SpriteSheet | None":
    """Собирает серию из файлов; кадры другого размера пропускаются."""
    frames: list[Frame] = []
    mirrored: list[Frame] = []
    canvas: tuple[int, int] | None = None
    for path in sorted(paths):
        image = _load_image(path, size)
        if image is None:
            continue
        if canvas is None:
            canvas = image.size
        elif image.size != canvas:
            log.warning(
                "кадр %s размером %s не совпал с серией %s, пропущен",
                path.name, image.size, canvas,
            )
            continue
        frames.append(_frame_from_image(image))
        mirrored.append(_frame_from_image(image.transpose(Image.FLIP_LEFT_RIGHT)))
    if not frames or canvas is None:
        return None
    frames, mirrored = _drop_duplicate_frames(series, frames, mirrored)
    log.info(
        "серия «%s»%s: %d кадр(ов), %dx%d",
        series, " из assets\\custom\\active" if custom else "",
        len(frames), canvas[0], canvas[1],
    )
    return SpriteSheet(series, frames, mirrored)


def _is_inside(path: Path, folder: Path) -> bool:
    """Лежит ли файл внутри папки."""
    try:
        path.relative_to(folder)
    except ValueError:
        return False
    return True


def active_dir(assets_dir: Path) -> Path:
    """Папка включённых своих картинок: `assets\\custom\\active` (задача 19).

    Скины переключаются перемещением файлов: лежит PNG здесь — он на экране;
    убрали в `assets\\custom\\storage` — виджет снова рисует сгенерированную
    анимацию. Никаких кнопок и настроек для этого не нужно.
    """
    return Path(assets_dir) / CUSTOM_DIR_NAME / ACTIVE_DIR_NAME


def _custom_groups(custom_dir: Path) -> dict[str, list[Path]]:
    """PNG папки `active`, разложенные по именам серий.

    `README.txt` и прочие не-PNG файлы просто не попадают в выборку, поэтому
    пустая по картинкам `active` — это нормальный, рабочий случай.
    """
    if not custom_dir.is_dir():
        return {}
    groups: dict[str, list[Path]] = {}
    for path in sorted(custom_dir.glob("*.png")):
        series = custom_series_name(path.stem)
        if series is None:
            log.info(
                "файл %s пропущен: ждём bat_<серия>.png или apple.png",
                path.name,
            )
            continue
        groups.setdefault(series, []).append(path)
    return groups


def canonical_name(series: str) -> str:
    """Как называется «цельный» файл серии: `bat_fly.png`, `apple.png`."""
    if series == CUSTOM_APPLE:
        return f"{CUSTOM_APPLE}.png"
    return f"{CUSTOM_BAT_PREFIX}{series}.png"


def split_series_files(series: str, paths: list[Path]) -> tuple[list[Path], list[Path]]:
    """Делит файлы серии на «кадры с номером» и «цельный файл без номера».

    * `bat_fly_00.png`, `bat_fly_01.png` — **кадры серии** (анимация);
    * `bat_fly.png` — **скин**: одна картинка на все состояния.

    Возвращает `(номерные кадры, цельные файлы)`. Если у серии есть и то, и
    другое, серия собирается из номерных кадров, а `bat_fly.png` остаётся
    запасным вариантом — так новая анимация Заказчика видна сразу (задача 17),
    и при этом старый однофайловый скин продолжает работать.
    """
    canonical = [path for path in paths
                 if path.name.lower() == canonical_name(series)]
    numbered = [path for path in paths if path not in canonical]
    return numbered, canonical



class SpriteSheet:
    """Серия кадров (например, взмах крыльев) + отражённая копия для полёта влево."""

    def __init__(self, name: str, frames: list[Frame], mirrored: list[Frame],
                 placeholder: bool = False) -> None:
        self.name = name
        self.frames = frames
        self.mirrored = mirrored
        # True — кадры нарисованы кодом (`placeholder_sheet`), картинок не нашлось
        self.placeholder = placeholder

    def __len__(self) -> int:
        return len(self.frames)

    def frame(self, index: int, mirror: bool = False) -> Frame:
        series = self.mirrored if mirror else self.frames
        return series[index % len(series)]

    @property
    def size(self) -> tuple[int, int]:
        return self.frames[0].size


class SpriteLibrary:
    """Все серии из папки `assets\\` (ключ — имя серии без номера кадра)."""

    def __init__(self, sheets: dict[str, SpriteSheet],
                 custom: tuple[str, ...] = (),
                 skin: SpriteSheet | None = None,
                 active: Path | None = None) -> None:
        self._sheets = sheets
        self.custom = tuple(sorted(custom))   # серии, пришедшие из active
        self._skin = skin                     # скин `bat_fly.png` без номера
        self.active = Path(active) if active is not None else None

    def __contains__(self, name: object) -> bool:
        return name in self._sheets

    def __getitem__(self, name: str) -> SpriteSheet:
        try:
            return self._sheets[name]
        except KeyError:
            raise KeyError(
                f"нет серии кадров «{name}», есть: {sorted(self._sheets)}"
            ) from None

    def sheet_or_default(self, name: str) -> SpriteSheet:
        """Серия по имени, а если её нет — своя серия из `active`, любая, заглушка.

        Нужна из-за скинов: у Заказчика в `assets\\custom\\active\\` может
        остаться одна серия, а сгенерированные кадры необязательной серии —
        удалены. Виджет в таком случае рисует запасную серию и пишет в лог,
        вместо того чтобы упасть на старте.

        Порядок (задача 21): **свои** картинки из `active` важнее всего, поэтому
        запасной становится своя серия мыши, а не сгенерированная; если нет и её
        — рисуется заглушка (`placeholder_sheet`).
        """
        if name in self._sheets:
            return self._sheets[name]
        fallback = (self.custom_bat_sheet()
                    or self._sheets.get("glide")
                    or next(iter(self._sheets.values()), None))
        if fallback is not None:
            log.warning("нет серии кадров «%s», рисую «%s»", name, fallback.name)
            return fallback
        log.warning("нет серии кадров «%s» и запасной нет — рисую заглушку", name)
        return placeholder_sheet(name)

    def custom_bat_sheet(self) -> SpriteSheet | None:
        """Своя серия мыши из `assets\\custom\\active` (первая, обычно «fly»).

        Нужна для абсолютного приоритета папки `active` (задача 21): если
        Заказчик положил туда хотя бы одну серию, состояния без своей серии
        рисуются **ею**, а не сгенерированными кадрами.
        """
        for series in self.custom:
            if series == CUSTOM_APPLE:
                continue
            sheet = self._sheets.get(series)
            if sheet is not None:
                return sheet
        return None

    @property
    def procedural(self) -> bool:
        """Играется ли сгенерированная анимация (или заглушка) вместо своего скина.

        `True` — в `assets\\custom\\active\\` нет ни одной своей картинки: на
        экране сгенерированные кадры, а если и их нет (папка `assets\\bat`
        удалена в задаче 21) — нарисованная кодом заглушка. Скин Заказчика при
        этом цел: он лежит в `assets\\custom\\storage\\`, и его достаточно вернуть
        в `active`.
        """
        return not self.custom and self._skin is None

    @property
    def placeholder(self) -> bool:
        """Есть ли в библиотеке нарисованные кодом заглушки (своих картинок нет)."""
        return any(sheet.placeholder for sheet in self._sheets.values())

    @property
    def skin(self) -> SpriteSheet | None:
        """Скин из `assets\\custom\\active\\bat_fly.png` — файл **без** номера.

        Скин — одна нарисованная мышь, а не набор поз. Он **запасной вариант**:
        рисуется только в тех состояниях, для которых нет своей серии кадров.
        Номерные файлы `bat_fly_00.png…` скином не считаются — это анимация.
        Скин, убранный в `assets\\custom\\storage\\`, не находится вовсе: так
        выключается своя картинка и включается процедурная анимация.
        """
        return self._skin

    def sheet_for_state(self, name: str) -> SpriteSheet:
        """Серия для состояния: `active` важнее всего, скин — запасной.

        Порядок (задачи 17, 19, 21):

        1. своя серия этого состояния из `assets\\custom\\active\\` —
           `bat_glide_00.png…` или номерные `bat_fly_00.png…`, то есть
           присланная анимация;
        2. скин `bat_fly.png` из `active`, если своей серии для состояния нет;
        3. **своя** серия мыши из `active` (`custom_bat_sheet`) — у папки
           `active` абсолютный приоритет (задача 21): состояния без своей серии
           рисуются своими кадрами, а не сгенерированными;
        4. сгенерированные кадры (`sheet_or_default`), если своих картинок нет
           совсем, а за ними — нарисованная кодом заглушка.

        Сгенерированные серии при наличии своих картинок не показываются:
        Заказчик просил видеть на экране свою картинку, а не «круги и овалы»
        (задача 12) и не старые кадры (задача 21).
        """
        if name in self.custom and name in self._sheets:
            return self._sheets[name]
        if self._skin is not None:
            return self._skin
        custom_bat = self.custom_bat_sheet()
        if custom_bat is not None:
            return custom_bat
        return self.sheet_or_default(name)

    @property
    def names(self) -> list[str]:
        return sorted(self._sheets)

    @classmethod
    def load(cls, assets_dir: Path, custom_dir: Path | None = None) -> "SpriteLibrary":
        """Читает `assets\\<папка>\\<серия>_<NN>.png` и накладывает `active`.

        `custom_dir` — папка **включённых** своих картинок; по умолчанию это
        `assets\\custom\\active` (задача 19). Папка `assets\\custom\\` целиком
        исключена из общего обхода PNG, поэтому лежащий в `storage` скин
        сгенерированной серией не станет и в лог не попадёт. `assets\\themes\\`
        (PNG тем) разбирается отдельно: тема — картинка на весь экран, а не
        кадр мыши.
        """
        assets_dir = Path(assets_dir)
        if not assets_dir.is_dir():
            # Раньше здесь было исключение. Задача 21: виджет не должен падать —
            # нет папки ассетов, значит будут заглушки и запись в лог.
            log.error("нет папки ассетов %s — рисую заглушки", assets_dir)
        active = (Path(custom_dir) if custom_dir
                  else assets_dir / CUSTOM_DIR_NAME / ACTIVE_DIR_NAME)
        themes = assets_dir / THEMES_DIR_NAME
        # `assets\custom\` — всегда «свои картинки» (даже если разбираем другую
        # папку custom_dir: иначе настоящие скины попали бы в общий список).
        # Вместе с `custom` исключаются и `active`, и `storage`.
        builtin_custom = assets_dir / CUSTOM_DIR_NAME

        groups: dict[str, list[Path]] = {}
        for path in sorted(assets_dir.rglob("*.png")):
            if _is_inside(path, builtin_custom) or _is_inside(path, active):
                continue                      # свои картинки разбираем отдельно
            if _is_inside(path, themes):
                continue                      # PNG тем — не спрайты
            series = path.stem.rsplit("_", 1)[0]
            groups.setdefault(series, []).append(path)

        sheets: dict[str, SpriteSheet] = {}
        for series, paths in groups.items():
            sheet = _build_sheet(series, paths, size=None)
            if sheet is not None:
                sheets[series] = sheet

        custom_names: list[str] = []
        skin: SpriteSheet | None = None
        custom_groups = _custom_groups(active)
        if custom_dir is None:
            # Старое место (`assets\custom\*.png`) больше не читается: подскажем,
            # куда перенести картинку, чтобы её увидеть (задача 19).
            for path in sorted((assets_dir / CUSTOM_DIR_NAME).glob("*.png")):
                log.warning(
                    "файл %s лежит не там и не используется: перенесите его в %s",
                    path.name, active,
                )
        for series, paths in custom_groups.items():
            numbered, canonical = split_series_files(series, paths)
            # номерные кадры — анимация, один файл без номера — скин-заглушка
            chosen = numbered or canonical
            sheet = _build_sheet(
                series, chosen, size=target_size(series), custom=True,
            )
            if sheet is None:
                continue
            sheets[series] = sheet              # заменяет сгенерированную серию
            custom_names.append(series)
            if series != SKIN_SERIES or not canonical:
                continue                        # скин — только серия «fly»
            if numbered:
                # есть и анимация, и скин: парадный — серия, скин — запасной
                skin = _build_sheet(
                    series, canonical, size=target_size(series), custom=True,
                )
                log.info(
                    "скин %s — запасной кадр: серия «%s» из %d кадр(ов) важнее",
                    canonical[0].name, series, len(numbered),
                )
            else:
                skin = sheet                    # один файл — он же серия «fly»

        if not sheets:
            # Задача 21: пустая папка ассетов — не повод падать. Рисуем мышь кодом.
            log.warning(
                "в %s не нашлось ни одного кадра *.png — рисую заглушку мыши",
                assets_dir,
            )
            for series in PLACEHOLDER_SERIES:
                sheets[series] = placeholder_sheet(series)
        elif any(name != CUSTOM_APPLE for name in custom_names):
            # Абсолютный приоритет `active` (задача 21): если Заказчик положил
            # свои кадры мыши, сгенерированные серии в дело не идут вовсе —
            # иначе на экране мелькали бы «старые» кадры в отдельных состояниях.
            for series in list(sheets):
                if series == CUSTOM_APPLE or series in custom_names:
                    continue
                log.info(
                    "серия «%s» из assets пропущена: в active есть свои картинки",
                    series,
                )
                del sheets[series]
        if not custom_groups:
            # Задача 19: пусто в `active` — обычное дело, а не ошибка.
            log.info(
                "в %s нет своих картинок — картинки беру из assets и заглушек "
                "(мышь всё равно машет крыльями)",
                active,
            )
        return cls(sheets, custom_names, skin, active)

