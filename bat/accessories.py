# -*- coding: utf-8 -*-
r"""Аксессуары: шляпа (или шарф, очки, бантик) поверх мыши.

Картинки лежат в `assets\custom\accessories\` — по одной PNG на аксессуар:
`hat.png`, `scarf.png`, `glasses.png`, `bow.png`. Имя файла без расширения и есть
ключ аксессуара, он же пишется в `settings.json` (`"accessory": "hat"`).

Аксессуар рисуется **своим прозрачным окном** поверх окна мыши
(`bat\renderer.py`), а не «вклеивается» в спрайт. Поэтому шляпа не мешает
анимации: положение считается каждый кадр от центра мыши, низ картинки садится
на макушку (`config.ACCESSORY_HEAD_TOP`), а при полёте влево аксессуар
отражается вместе с мышью.

Умный импорт (`bat\\importer.py`) сам кладёт сюда `hat.png`, если Заказчик положит
картинку с таким именем в `_exchange\\wrk`.

**Отступы считаются по bounding box спрайта мыши** (задача 22). Раньше макушка
была жёстко задана числом (`config.ACCESSORY_HEAD_TOP` = 22 px), поэтому шляпа то
висела в воздухе, то проваливалась в голову — смотря какой скин лежит в
`assets\\custom\\active`. Теперь `bat_metrics()` находит видимую часть спрайта по
альфе, в её центральной полосе ищет макушку (поднятые крылья в неё не попадают) и
считает:

* **шляпа** (`hat`, `cap`, `crown`, `glasses`) — низ картинки садится на макушку
  с крошечным нахлёстом (`config.ACCESSORY_HAT_OVERLAP`);
* **бант и шарф** (`bow`, `scarf`) — центр картинки садится на **низ рамки
  мордочки** (`BatMetrics.muzzle_bottom`, отступ `config.ACCESSORY_NECK_DEPTH`
  от макушки; задача 26 — раньше бант лежал на самом рте).

Если спрайт мыши ещё не прочитан (кадров нет вовсе), работает запасное правило
по `config.ACCESSORY_HEAD_TOP` — виджет не падает.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from bat import config
from bat.log import get_logger
from bat.sprites import Frame, frame_from_image

log = get_logger()

ACCESSORY_NONE = "none"
IMAGE_SUFFIXES = (".png", ".webp", ".gif", ".bmp")

# куда садится аксессуар
ANCHOR_HEAD = "head"          # низ картинки — на макушку
ANCHOR_NECK = "neck"          # центр картинки — на низ мордочки
PLACEMENTS = (ANCHOR_HEAD, ANCHOR_NECK)

# Подписи известных аксессуаров; незнакомое имя показывается «как есть».
ACCESSORY_LABELS: dict[str, str] = {
    ACCESSORY_NONE: "Без аксессуара",
    "hat": "Шляпа",
    "cap": "Кепка",
    "crown": "Корона",
    "scarf": "Шарф",
    "glasses": "Очки",
    "bow": "Бантик",
}

# Правило посадки: головные уборы — на макушку, «мордочные» — под мордочку.
ACCESSORY_PLACEMENT_RULES: dict[str, str] = {
    "hat": ANCHOR_HEAD,
    "cap": ANCHOR_HEAD,
    "crown": ANCHOR_HEAD,
    "glasses": ANCHOR_HEAD,
    "bow": ANCHOR_NECK,
    "scarf": ANCHOR_NECK,
}
DEFAULT_PLACEMENT = ANCHOR_HEAD

ALPHA_VISIBLE = 8             # альфа больше этого = пиксель видимый


@dataclass(frozen=True)
class BatMetrics:
    """Геометрия спрайта мыши, нужная аксессуарам.

    Всё в координатах картинки спрайта (начало — левый верхний угол).
    """

    size: tuple[int, int]
    bbox: tuple[int, int, int, int]   # видимая часть спрайта по альфе
    head_top: float                   # y макушки (верх головы, без крыльев)
    # y НИЗА рамки мордочки — туда садится бант (задача 26). Раньше это была
    # «шея» на 30 % ниже макушки, и бант ложился на самую мордочку.
    neck: float
    # x середины головы: у спрайта она не всегда совпадает с центром картинки
    # (задача 24 — шляпа садится на макушку по bounding box, а не по центру)
    head_center_x: float = 0.0

    @property
    def center_x(self) -> float:
        return self.size[0] / 2.0

    @property
    def center_y(self) -> float:
        return self.size[1] / 2.0

    @property
    def muzzle_bottom(self) -> float:
        """Нижняя граница рамки мордочки (задача 26) — туда садится бант."""
        return self.neck

    @property
    def head_box(self) -> tuple[float, float, float, float]:
        """Рамка мордочки: (сверху макушка, снизу — `muzzle_bottom`)."""
        return (self.head_top, self.muzzle_bottom)

    @property
    def head_above(self) -> float:
        """Насколько макушка выше центра спрайта, px."""
        return self.center_y - self.head_top

    @property
    def neck_above(self) -> float:
        """Насколько низ мордочки выше центра спрайта, px (может быть и ниже)."""
        return self.center_y - self.neck

    @property
    def head_shift_x(self) -> float:
        """Насколько голова сдвинута от центра картинки, px."""
        return self.head_center_x - self.center_x


@dataclass(frozen=True)
class AccessorySkin:
    """Готовый аксессуар: кадры и правило, куда его цеплять."""

    name: str
    frame: Frame                 # мышь летит вправо
    mirrored: Frame              # мышь летит влево
    placement: str = DEFAULT_PLACEMENT
    # смещение центра аксессуара от центра мыши по вертикали (минус — выше)
    offset_y: float = -config.ACCESSORY_HEAD_TOP
    # …и по горизонтали: голова не всегда по центру спрайта (задача 24)
    offset_x: float = 0.0

    @property
    def size(self) -> tuple[int, int]:
        return self.frame.width, self.frame.height

    def frame_for(self, mirror: bool = False) -> Frame:
        """Кадр под направление полёта мыши."""
        return self.mirrored if mirror else self.frame

    def anchor(self, center_x: float, center_y: float,
               facing_left: bool = False) -> tuple[float, float]:
        """Центр аксессуара: отступ уже посчитан по спрайту мыши.

        Задача 24: смещение по горизонтали тоже учитывается, и при зеркальном
        спрайте оно меняет знак — иначе шляпа уезжала бы с головы в сторону.
        Направление считается по тому же правилу, что `renderer.sprite_mirror`:
        исходник нарисован смотрящим влево, поэтому вправо — зеркалим.
        """
        mirror = not bool(facing_left)
        offset_x = -self.offset_x if mirror else self.offset_x
        return (float(center_x) + offset_x, float(center_y) + self.offset_y)


def accessories_dir(path: str | Path | None = None) -> Path:
    r"""Папка аксессуаров (`assets\custom\accessories` по умолчанию)."""
    return Path(path) if path is not None else config.ACCESSORIES_DIR


# --- где именно голова (задача 22) -----------------------------------------
def _metrics_from_alpha(width: int, height: int,
                        alpha: bytes) -> BatMetrics | None:
    """Считает bounding box и макушку по байтам альфы (по одному на пиксель)."""
    if width <= 0 or height <= 0 or len(alpha) < width * height:
        return None
    visible_rows: list[int] = []
    left, right = width, -1
    for y in range(height):
        row = alpha[y * width:(y + 1) * width]
        columns = [x for x, value in enumerate(row) if value > ALPHA_VISIBLE]
        if not columns:
            continue
        visible_rows.append(y)
        left = min(left, columns[0])
        right = max(right, columns[-1])
    if not visible_rows:
        return None

    top, bottom = visible_rows[0], visible_rows[-1]
    # bbox как у Pillow: правый и нижний край не включаются в прямоугольник
    bbox = (left, top, right + 1, bottom + 1)
    center_x = (left + right) / 2.0
    half = max(1.0, (right - left) * config.ACCESSORY_HEAD_BAND / 2.0)
    band_left = max(0, int(round(center_x - half)))
    band_right = min(width, int(round(center_x + half)) + 1)

    # макушка — первая видимая строка в центральной полосе bbox, а не крылья
    head_top = float(top)
    for y in visible_rows:
        row = alpha[y * width:(y + 1) * width]
        if any(row[x] > ALPHA_VISIBLE for x in range(band_left, band_right)):
            head_top = float(y)
            break

    # Задача 26: низ рамки мордочки. Отсчитываем от МАКУШКИ, а не от верха bbox:
    # над макушкой могут торчать кончики крыльев (у нашего спрайта — 10 px), из-за
    # них прежняя доля уводила бант на саму мордочку.
    body_height = max(1.0, float(bbox[3]) - head_top)
    muzzle_bottom = head_top + config.ACCESSORY_NECK_DEPTH * body_height
    neck = min(float(bbox[3]), max(head_top + 1.0, muzzle_bottom))
    # Середина головы по bounding box этой головы: шляпа садится на макушку, а
    # не на центр картинки (у Заказчика голова бывает сдвинута в сторону).
    head_center_x = center_x
    head_left, head_right = width, -1
    for y in visible_rows:
        if not (head_top <= y <= neck):
            continue
        row = alpha[y * width:(y + 1) * width]
        columns = [x for x, value in enumerate(row) if value > ALPHA_VISIBLE]
        if not columns:
            continue
        head_left = min(head_left, columns[0])
        head_right = max(head_right, columns[-1])
    if head_right >= head_left:
        head_center_x = (head_left + head_right) / 2.0

    return BatMetrics(
        size=(width, height),
        bbox=bbox,
        head_top=head_top,
        neck=neck,
        head_center_x=head_center_x,
    )


def metrics_from_image(image: Image.Image) -> BatMetrics | None:
    """`BatMetrics` по RGBA-картинке спрайта (для тестов и инструментов)."""
    rgba = image.convert("RGBA")
    return _metrics_from_alpha(rgba.width, rgba.height,
                               rgba.getchannel("A").tobytes())


def bat_metrics(frame: Frame | None) -> BatMetrics | None:
    """`BatMetrics` по готовому кадру мыши (premultiplied BGRA).

    Нужен, чтобы шляпа садилась на макушку, а бант — на низ мордочки **этого**
    спрайта: у разных скинов голова выше или ниже, а крылья бывают подняты.
    """
    if frame is None:
        return None
    return _metrics_from_alpha(frame.width, frame.height, frame.pixels[3::4])


def placement_for(name: str) -> str:
    """Правило посадки по имени аксессуара (`bow` → низ мордочки, `hat` → макушка)."""
    return ACCESSORY_PLACEMENT_RULES.get((name or "").strip().lower(),
                                         DEFAULT_PLACEMENT)


def placement_offset(size: tuple[int, int], placement: str = DEFAULT_PLACEMENT,
                     metrics: BatMetrics | None = None) -> float:
    """Смещение центра аксессуара от центра мыши по вертикали, px.

    Без `metrics` работает старое жёсткое правило (`config.ACCESSORY_HEAD_TOP`) —
    так аксессуар показывается, даже если спрайт мыши ещё не прочитан.
    """
    height = max(1, int(size[1]))
    if metrics is None:
        return -config.ACCESSORY_HEAD_TOP - height / 2.0
    if placement == ANCHOR_NECK:
        return -metrics.neck_above
    # шляпа: низ картинки на макушке, чуть внахлёст
    return -(metrics.head_above - config.ACCESSORY_HAT_OVERLAP) - height / 2.0


def placement_offset_x(placement: str = DEFAULT_PLACEMENT,
                      metrics: BatMetrics | None = None) -> float:
    """Смещение центра аксессуара от центра мыши по горизонтали, px.

    Задача 24: шляпа садится на **bounding box макушки**, а бант — на **низ
    мордочки** (`muzzle_bottom`, задача 26). У спрайта голова бывает сдвинута от
    центра картинки, поэтому горизонталь тоже берётся по видимой части, а не
    «по центру».
    """
    if metrics is None:
        return 0.0
    return metrics.head_shift_x


def size_limit(metrics: BatMetrics | None = None,
               max_size: tuple[int, int] | None = None,
               name: str = "") -> tuple[int, int]:
    """Предел размера аксессуара: не больше 35 % ширины мыши (задача 24).

    Предел считается от видимой ширины спрайта (`metrics.bbox`), поэтому для
    спрайта 96×96 шляпа получается ~33×25 вместо прежних 52×40 — она сидит на
    макушке, а не накрывает всю мышь. Явный `max_size` главнее (тесты и
    инструменты), без метрик работает старый предел `config.ACCESSORY_MAX_SIZE`.

    Задача 25: для отдельных аксессуаров предел задан ЖЁСТКО
    (`config.ACCESSORY_MAX_SIZES`) — бант не больше 20×20 px, без процентов.
    """
    if max_size is not None:
        return tuple(max_size)
    key = (name or "").strip().lower()
    hard = config.ACCESSORY_MAX_SIZES.get(key)
    if hard is not None:
        return tuple(hard)
    base_width, base_height = config.ACCESSORY_MAX_SIZE
    if metrics is None:
        return (base_width, base_height)
    bbox_width = max(1, int(metrics.bbox[2]) - int(metrics.bbox[0]))
    allowed = bbox_width * config.ACCESSORY_MAX_WIDTH_FRACTION
    scale = min(1.0, allowed / max(1, base_width))
    return (max(1, int(round(base_width * scale))),
            max(1, int(round(base_height * scale))))


def limit_hint(name: str = "") -> str:
    """Как посчитан предел размера — для строки лога («жёстко 20×20» и т. п.)."""
    hard = config.ACCESSORY_MAX_SIZES.get((name or "").strip().lower())
    if hard is not None:
        return f"жёстко {hard[0]}x{hard[1]} по имени"
    return f"{config.ACCESSORY_MAX_WIDTH_FRACTION * 100:.0f} % ширины мыши"


def anchor_position(center_x: float, center_y: float,
                    size: tuple[int, int], facing_left: bool = False,
                    head_top: float | None = None) -> tuple[float, float]:
    """Куда ставить центр аксессуара, если мышь в точке (`center_x`, `center_y`).

    Простое правило без спрайта мыши: низ аксессуара касается макушки
    (`center_y - head_top`). Точную посадку по геометрии спрайта даёт
    `placement_offset()` и `accessories.load(..., metrics=...)` (задача 22).
    """
    width, height = size
    offset = config.ACCESSORY_HEAD_TOP if head_top is None else float(head_top)
    return (float(center_x), float(center_y) - offset - height / 2.0)


def label_for(name: str) -> str:
    """Подпись аксессуара для окна настроек («hat» → «Шляпа»)."""
    key = (name or "").strip().lower()
    if key in ACCESSORY_LABELS:
        return ACCESSORY_LABELS[key]
    if not key:
        return ACCESSORY_LABELS[ACCESSORY_NONE]
    return key.replace("_", " ").capitalize()


def available(path: str | Path | None = None) -> list[str]:
    """Ключи аксессуаров, для которых есть картинка (без «none»)."""
    folder = accessories_dir(path)
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    return [item.stem.lower() for item in entries
            if item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES]


def choices(path: str | Path | None = None) -> list[tuple[str, str]]:
    """Список для выпадающего окна: [(ключ, подпись)] — «Без аксессуара» первым."""
    pairs: list[tuple[str, str]] = [(ACCESSORY_NONE, ACCESSORY_LABELS[ACCESSORY_NONE])]
    for key in available(path):
        pairs.append((key, label_for(key)))
    return pairs


def _image_path(name: str, folder: Path) -> Path | None:
    """Файл аксессуара по ключу; перебирает поддерживаемые расширения."""
    key = (name or "").strip().lower()
    if not key or key == ACCESSORY_NONE:
        return None
    for candidate_name in (key, name):
        for suffix in IMAGE_SUFFIXES:
            candidate = folder / f"{candidate_name}{suffix}"
            if candidate.is_file():
                return candidate
    return None


def _trim(image: Image.Image) -> Image.Image:
    """Обрезает прозрачные поля: шляпа должна стоять на голове, а не в центре.

    Задача 23: режем по **видимой** альфе (> `ALPHA_VISIBLE`). У картинок
    Заказчика весь холст 1024×1024 залит альфой 4, поэтому прежний `getbbox()`
    считал прозрачные поля содержимым: шляпа вставала на 14 px выше макушки, а
    бант — на голову вместо шеи.
    """
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    mask = alpha.point(lambda value: 255 if value > ALPHA_VISIBLE else 0)
    box = mask.getbbox()
    return rgba.crop(box) if box else rgba


def load(name: str, path: str | Path | None = None,
         max_size: tuple[int, int] | None = None,
         metrics: BatMetrics | None = None) -> AccessorySkin | None:
    """Читает аксессуар; `None` — если выбран «никакой» или файла нет.

    Картинка обрезается по содержимому и вписывается в `max_size`
    (`config.ACCESSORY_MAX_SIZE`) с сохранением пропорций — никакого
    растягивания. `metrics` — геометрия спрайта мыши (`bat_metrics`): по ней
    считается, на сколько поднять аксессуар, чтобы шляпа села на макушку, а бант
    лёг под мордочку (задачи 22 и 26). Без `metrics` работает запасное правило. В
    лог пишется, почему аксессуар не надет.
    """
    folder = accessories_dir(path)
    key = (name or "").strip().lower()
    if not key or key == ACCESSORY_NONE:
        return None
    file_path = _image_path(key, folder)
    if file_path is None:
        log.warning("аксессуар «%s» не найден в %s", key, folder)
        return None
    try:
        with Image.open(file_path) as raw:
            image = _trim(raw)
    except (OSError, ValueError) as exc:
        log.warning("аксессуар %s не открылся (%s)", file_path.name, exc)
        return None

    limit = size_limit(metrics, max_size, key)
    if image.width > limit[0] or image.height > limit[1]:
        image = image.copy()
        image.thumbnail(limit, Image.Resampling.LANCZOS)   # пропорции сохраняются
    if image.width < 1 or image.height < 1:
        return None

    placement = placement_for(key)
    offset = placement_offset(image.size, placement, metrics)
    offset_x = placement_offset_x(placement, metrics)
    log.info(
        "аксессуар «%s»: %dx%d из %s (предел %dx%d — %s), "
        "посадка «%s», отступ %.1f/%.1f px%s",
        file_path.stem.lower(), image.width, image.height, file_path.name,
        limit[0], limit[1], limit_hint(key),
        placement, offset, offset_x,
        "" if metrics is None else " (по спрайту мыши)",
    )
    return AccessorySkin(
        name=file_path.stem.lower(),
        frame=frame_from_image(image),
        mirrored=frame_from_image(image.transpose(Image.FLIP_LEFT_RIGHT)),
        placement=placement,
        offset_y=offset,
        offset_x=offset_x,
    )


