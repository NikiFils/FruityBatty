# -*- coding: utf-8 -*-
r"""Умный импорт картинок: папка-«входящие» → проверка → нужная папка проекта.

Куда класть картинки: `_exchange\wrk` (в собранном `.exe` — рядом с ним).
Виджет заглядывает туда раз в `config.IMPORT_POLL_INTERVAL` секунд и по **имени
файла** понимает, что это такое (`role_for_name`):

Новые картинки попадают в папку **включённых** скинов `assets\custom\active\`
(задача 19). В `assets\custom\storage\` программа не пишет никогда: это склад
Заказчика, откуда скины возвращают в `active` руками.

| Имя файла (любой регистр) | Роль | Куда попадает |
|---|---|---|
| `Мышь.png`, `mouse.png`, `bat.png` | скин | `assets\custom\active\bat_fly.png` (один файл) |
| `bat_fly_00.png`, `bat_fly_01.png` | серия кадров | `assets\custom\active\bat_fly_NN.png` (анимация: приоритет у серии) |
| `гирлянда*.png`, `garland.png` | тема | `assets\themes\garland.png` |
| `ёлка*.png`, `ветвь*.png`, `spruce.png` | тема | `assets\themes\spruce.png` |
| `цветы*.png`, `flowers.png`, `8marta.png` | тема «8 Марта» | `assets\themes\flowers\flower_03.png` |
| `паутина*.png`, `снег*.png` | тема | `assets\themes\web.png` / `snow.png` |
| `шляпа*.png`, `hat.png`, `шарф`, `очки`, `бант` | аксессуар | `assets\custom\accessories\hat.png` |
| `apple.png`, `яблоко.png` | яблоко | `assets\custom\active\apple_NN.png` (56×56) |
| `bat_glide.png`, `bat_sleep.png`, `bat_scared.png` | серия кадров | `assets\custom\active\bat_<серия>_NN.png` (96×96) |
| что-то непонятное | — | никуда: подсказка в лог, файл не трогаем |

**Скин и серия — разные роли** (задача 17). Скином считается только файл **без
номера** (`Мышь.png`, `bat.png`): он ложится одним файлом `bat_fly.png` и служит
запасной картинкой для всех состояний. Файл **с номером** (`bat_fly_00.png`,
`bat_fly_01.png`, `Мышь_02.png`) — это кадр серии, он получает следующий свободный
номер и проигрывается как анимация: `bat\sprites.py` отдаёт серию состояния,
если она есть, и только при её отсутствии берёт скин.

Что проверяется перед импортом: расширение, размер 24…4096 px, настоящая
прозрачность (или однотонный фон — тогда он вырезается), плотность 5–98 %
непрозрачных пикселей. Отклонённый файл из `inbox` уезжает в `inbox\rejected`,
файл с непонятным именем — в `inbox\ignored`.

Файлы из корня `wrk` **не переносятся**: Заказчик их не теряет, программа только
читает. Чтобы при каждом запуске не разбирать одно и то же, `(mtime, размер)`
запоминается в `%LOCALAPPDATA%\BatWidget\images.json` (а не только в памяти, как
раньше).

Проверки вынесены в чистые функции (`role_for_name`, `series_for_name`,
`has_alpha`, `opaque_ratio`, `chroma_key`), поэтому импорт тестируется на
временных папках без окон и без виджета.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from bat import config
from bat.log import default_log_path, get_logger
from bat.sprites import fit_to_canvas, target_size

log = get_logger()

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
PROCESSED_DIR = "processed"
REJECTED_DIR = "rejected"
IGNORED_DIR = "ignored"

STATUS_IMPORTED = "imported"
STATUS_REJECTED = "rejected"
STATUS_IGNORED = "ignored"

# по имени файла решаем, какую серию он заменяет
SERIES_KEYWORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("apple", "яблок"), "apple"),
    (("sleep", "спит", "сон"), "sleep"),
    (("scared", "flee", "испуг"), "scared"),
    (("glide", "парит", "полёт", "polet"), "glide"),
)
DEFAULT_SERIES = "fly"
SKIN_SERIES = "fly"

# роли картинок: что именно принёс Заказчик
ROLE_SKIN = "skin"
ROLE_SERIES = "series"
ROLE_THEME = "theme"
ROLE_ACCESSORY = "accessory"
ROLE_UNKNOWN = "unknown"

# аксессуар: ключ — имя файла в `assets\custom\accessories\`
ACCESSORY_KEYWORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("шляп", "шапк", "колпак", "hat", "cap"), "hat"),
    (("шарф", "scarf"), "scarf"),
    (("очк", "glasses", "glases"), "glasses"),
    (("бант", "bow"), "bow"),
    (("корон", "crown"), "crown"),
    (("аксессуар", "accessory"), "hat"),
)
# тема: имя целевого PNG в `assets\themes\`
# Задача 24: «8 Марта» — это серия распускания в `assets\themes\flowers\`;
# одиночная картинка цветка становится кадром «раскрытый» (flower_03.png).
FLOWER_OPEN_KEY = "flowers/flower_03.png"
THEME_KEYWORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("гирлянд", "garland"), "garland.png"),
    (("елк", "ёлк", "ель", "ветв", "spruce", "fir"), "spruce.png"),
    (("цвет", "flower", "8 marta", "8marta", "8 марта", "март", "march"),
     FLOWER_OPEN_KEY),
    (("паутин", "web"), "web.png"),
    (("снеж", "snow"), "snow.png"),
)
# скин: «Мышь.png» и всё, что явно про летучую мышь
SKIN_KEYWORDS: tuple[str, ...] = (
    "мышь", "мышк", "мыш", "mouse", "bat", "летуч", "скин", "skin",
)
# номер в имени делает файл кадром анимации только для «мышиных» имён:
# `bat_fly_00` / `Мышь_1` — кадры, `photo_2026` — непонятное имя (не импортируем)
BAT_NAME_KEYWORDS: tuple[str, ...] = ("bat", "mouse", "мышь", "мышк", "летуч")

ALPHA_VISIBLE = 250       # альфа меньше этого значения = «пиксель прозрачный»
OPAQUE_CUTOFF = 8         # альфа больше этого значения = «пиксель непрозрачный»


@dataclass(frozen=True)
class ImageRole:
    """Что это за картинка и куда её положить (`key` — серия, аксессуар, тема)."""

    kind: str
    key: str = ""


@dataclass
class ImportResult:
    """Итог по одному файлу: что с ним стало и что об этом сказать человеку."""

    source: Path
    status: str
    message: str
    target: Path | None = None
    role: str = ""

    @property
    def imported(self) -> bool:
        return self.status == STATUS_IMPORTED

    @property
    def rejected(self) -> bool:
        return self.status == STATUS_REJECTED

    @property
    def ignored(self) -> bool:
        return self.status == STATUS_IGNORED


# --- чистые проверки -------------------------------------------------------
def series_for_name(name: str) -> str:
    """`my_bat_sleep.png` → «sleep», `apple_big.jpg` → «apple», иначе «fly»."""
    lowered = name.lower()
    for keywords, series in SERIES_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return series
    return DEFAULT_SERIES


def _matches(lowered: str, keywords: tuple[str, ...]) -> bool:
    """Есть ли в имени файла хоть одно из слов (имя уже приведено к нижнему)."""
    return any(keyword in lowered for keyword in keywords)


def _plain_name(name: str) -> str:
    """`8_Марта.png` → `8 марта`: подчёркивания и дефисы не мешают узнать слово."""
    return name.strip().lower().replace("_", " ").replace("-", " ")


def frame_index(name: str) -> int | None:
    """Номер кадра из имени файла: `bat_fly_00` → 0, `bat_fly` → None (скин).

    Номер — это цифры после **последнего** подчёркивания. Именно по нему
    отличаем серию кадров (анимацию) от скина: `bat_fly_00.png` — кадр,
    `bat_fly.png` — одна картинка на все состояния (задача 17).
    """
    head, _, tail = name.strip().rpartition("_")
    if head and tail.isdigit():
        return int(tail)
    return None


def _name_without_index(name: str) -> str:
    """`bat_fly_02` → `bat_fly` (по этой части узнаём серию)."""
    head, _, tail = name.strip().rpartition("_")
    if head and tail.isdigit():
        return head
    return name


def _frame_series(name: str) -> str | None:
    """Серия, если файл с номером — кадр анимации: `bat_fly_00` → «fly».

    Номер делает кадром только «мышиные» имена и известные серии
    (`bat_glide_01`, `apple_02`, `Мышь_1`). Фотографии с номером в имени
    (`photo_2026.png`, `IMG_1234.png`) остаются непонятными: такие файлы не
    должны попасть в анимацию мыши.
    """
    if frame_index(name) is None:
        return None
    base = _plain_name(_name_without_index(name))
    for keywords, series in SERIES_KEYWORDS:
        if _matches(base, keywords):
            return series
    if _matches(base, BAT_NAME_KEYWORDS):
        return DEFAULT_SERIES
    return None


def role_for_name(name: str) -> ImageRole:
    """Что это за картинка — по имени файла (порядок проверок важен).

    1. аксессуар (`hat`, `шляпа`, `шарф`, `очки`, `бант`);
    2. тема (`гирлянда`, `ёлка`, `цветы`, `8marta`, `паутина`, `снег`);
    3. кадр серии с номером (`bat_fly_00`, `bat_glide_01`, `apple_02`) —
       это анимация, а **не** скин, хотя в имени есть «bat» (задача 17);
    4. серия кадров (`bat_glide`, `bat_sleep`, `apple`) — раньше скина, иначе
       `bat_sleep.png` считался бы скином из-за слова «bat»;
    5. скин (`Мышь`, `mouse`, `bat`, `скин`) — только имя **без номера**;
    6. иначе — непонятное имя.
    """
    lowered = _plain_name(name)
    for keywords, key in ACCESSORY_KEYWORDS:
        if _matches(lowered, keywords):
            return ImageRole(ROLE_ACCESSORY, key)
    for keywords, target in THEME_KEYWORDS:
        if _matches(lowered, keywords):
            return ImageRole(ROLE_THEME, target)
    series = _frame_series(name)
    if series is not None:
        # `bat_fly_00.png` — кадр серии «fly», а не скин `bat_fly.png`
        return ImageRole(ROLE_SERIES, series)
    for keywords, series in SERIES_KEYWORDS:
        if _matches(lowered, keywords):
            return ImageRole(ROLE_SERIES, series)
    if _matches(lowered, SKIN_KEYWORDS):
        return ImageRole(ROLE_SKIN, SKIN_SERIES)
    return ImageRole(ROLE_UNKNOWN)


def import_state_path() -> Path:
    """Память импорта: `%LOCALAPPDATA%\\BatWidget\\images.json`."""
    return default_log_path().parent / config.IMPORT_STATE_NAME


def has_alpha(image: Image.Image) -> bool:
    """Есть ли в картинке настоящая прозрачность (а не «альфа целиком 255»)."""
    if image.mode not in ("RGBA", "LA", "PA"):
        has_transparency = "transparency" in image.info
        if not has_transparency:
            return False
        image = image.convert("RGBA")
    alpha = image.convert("RGBA").getchannel("A")
    return alpha.getextrema()[0] < ALPHA_VISIBLE


def opaque_ratio(image: Image.Image) -> float:
    """Доля непрозрачных пикселей (0..1) — по ней ловим «пустые» и «залитые» PNG."""
    alpha = image.convert("RGBA").getchannel("A")
    histogram = alpha.histogram()
    total = sum(histogram) or 1
    opaque = sum(histogram[OPAQUE_CUTOFF + 1:])
    return opaque / total


# --- вырезание однотонного фона -------------------------------------------
MAGIC = (255, 0, 255)          # «волшебный» цвет заливки (в спрайтах не встречается)


def corner_colors(image: Image.Image) -> list[tuple[int, int, int]]:
    """Цвета четырёх углов — по ним решаем, однотонный ли фон."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    points = ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))
    return [rgb.getpixel(point) for point in points]


def chroma_key(image: Image.Image, tolerance: int | None = None
               ) -> tuple[Image.Image, bool]:
    """Убирает однотонный фон заливкой от углов. Возвращает (картинка, вырезали ли).

    Работает только если все четыре угла близки по цвету: иначе это не «фон», а
    полноценная картинка, и трогать её нельзя. Заливка (`ImageDraw.floodfill`)
    выполняется в C, поэтому даже 4000×4000 считается мгновенно.
    """
    from PIL import ImageChops, ImageDraw

    rgba = image.convert("RGBA")
    if has_alpha(rgba):
        return rgba, False                      # альфа уже есть — не трогаем

    limit = config.IMPORT_CHROMA_TOLERANCE if tolerance is None else int(tolerance)
    colors = corner_colors(rgba)
    base = colors[0]
    if any(sum(abs(a - b) for a, b in zip(base, color)) > limit * 3
           for color in colors[1:]):
        return rgba, False                      # углы разные — фон не однотонный

    rgb = rgba.convert("RGB")
    width, height = rgb.size
    for point in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
        try:
            ImageDraw.floodfill(rgb, point, MAGIC, thresh=limit)
        except ValueError:                      # точка вне картинки — пропускаем
            continue

    magic_layer = Image.new("RGB", rgb.size, MAGIC)
    difference = ImageChops.difference(rgb, magic_layer).convert("L")
    mask = difference.point(lambda value: 0 if value < 8 else 255)
    keyed = rgba.copy()
    keyed.putalpha(mask)
    keyed_rgba = keyed.convert("RGBA")
    removed = 1.0 - opaque_ratio(keyed_rgba)
    return keyed_rgba, removed > 0.05


def _unique_path(folder: Path, name: str) -> Path:
    """Свободное имя в папке: `bat.png` → `bat_2.png` → `bat_3.png`."""
    target = folder / name
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    index = 2
    while True:
        candidate = folder / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def _stale_copies(paths: list[Path], reference: bytes | None = None) -> list[Path]:
    """Кадры-копии одной картинки (след старого импорта) — их можно убрать.

    Прежний импорт клал по копии скина на каждый разбор (`bat_fly_00..02.png`
    с одинаковой картинкой). Настоящая анимация состоит из **разных** кадров,
    поэтому удаляем файлы, только если это заведомо не анимация:

    * два и больше кадров, и все попиксельно одинаковые;
    * единственный кадр, совпадающий с только что записанным скином.
    """
    files = [path for path in paths if path.is_file()]
    if not files:
        return []
    fingerprints: list[bytes] = []
    for path in files:
        try:
            with Image.open(path) as raw:
                fingerprints.append(raw.convert("RGBA").tobytes())
        except (OSError, ValueError):
            return []                    # не смогли прочитать — не трогаем чужое
    if len(files) > 1 and len(set(fingerprints)) == 1:
        return files
    if reference is not None and fingerprints == [reference]:
        return files
    return []


class SmartImporter:
    """Следит за `inbox` (и корнем `wrk`) и раскладывает картинки по ролям.

    Из `inbox` файл **переносится** в `processed`/`rejected`/`ignored` (это
    рабочая папка импорта). Из соседних папок (по умолчанию — корень
    `_exchange\\wrk`, куда Заказчик кладёт свои картинки) файл **остаётся на
    месте**: мы только читаем его и копируем результат, а чтобы не разбирать
    одно и то же каждые 2 секунды, запоминаем `(mtime, размер)` — в памяти и в
    файле `images.json`, поэтому и после перезапуска повторного импорта нет.
    """

    def __init__(self, inbox: Path | None = None, custom_dir: Path | None = None,
                 interval: float | None = None, enabled: bool = True,
                 clock=None, extra_folders=None, themes_dir: Path | None = None,
                 accessories_dir: Path | None = None,
                 state_path: Path | None = None) -> None:
        self.inbox = Path(inbox) if inbox else config.import_dir()
        # `custom_dir` — куда кладём свои картинки: папка включённых скинов
        # `assets\custom\active` (задача 19). Склад `assets\custom\storage`
        # импорт не трогает никогда.
        self.custom_dir = (Path(custom_dir) if custom_dir
                           else config.CUSTOM_ACTIVE_DIR)
        self.themes_dir = Path(themes_dir) if themes_dir else config.THEMES_DIR
        self.accessories_dir = (Path(accessories_dir) if accessories_dir
                                else config.ACCESSORIES_DIR)
        self.interval = (config.IMPORT_POLL_INTERVAL if interval is None
                         else float(interval))
        self.enabled = bool(enabled)
        self._clock = clock or time.monotonic
        self._last_poll = float("-inf")
        # «свои» папки: оттуда только читаем, исходники не переносим
        if extra_folders is None:
            extra_folders = (self.inbox.parent,)
        self.extra_folders = tuple(Path(folder) for folder in extra_folders)
        # память импорта: файл (по умолчанию images.json) или None (только память)
        self.state_path: Path | None = (
            Path(state_path) if state_path is not None else import_state_path()
        )
        self._seen: dict[Path, tuple[float, int]] = self._load_state()

    # -- память импорта ------------------------------------------------------
    def _load_state(self) -> dict[Path, tuple[float, int]]:
        """Читает `images.json`: какие файлы уже разобраны (mtime, размер)."""
        if self.state_path is None:
            return {}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        seen: dict[Path, tuple[float, int]] = {}
        for key, value in data.items():
            try:
                seen[Path(key)] = (float(value[0]), int(value[1]))
            except (TypeError, ValueError, IndexError, KeyError):
                continue
        return seen

    def _save_state(self) -> None:
        """Сохраняет память импорта, чтобы после перезапуска не разбирать заново."""
        if self.state_path is None:
            return
        payload = {str(path): [stamp[0], stamp[1]]
                   for path, stamp in self._seen.items()}
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=0) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            log.warning("память импорта не записана (%s): %s",
                        self.state_path, exc)

    # -- папки ---------------------------------------------------------------
    def ensure_dirs(self) -> None:
        """Создаёт `inbox`, `inbox\\processed`, `inbox\\rejected`, `inbox\\ignored`."""
        for folder in (self.inbox,
                       self.inbox / PROCESSED_DIR,
                       self.inbox / REJECTED_DIR,
                       self.inbox / IGNORED_DIR):
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                log.warning("папка импорта %s не создалась: %s", folder, exc)

    # -- слежение ------------------------------------------------------------
    def _files_in(self, folder: Path) -> list[Path]:
        """Картинки в папке (без подпапок и без чужих расширений)."""
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            return []
        return [path for path in entries
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES]

    def poll(self, force: bool = False) -> list[ImportResult]:
        """Разбирает новые файлы; не чаще `interval` секунд (или принудительно)."""
        if not self.enabled:
            return []
        now = self._clock()
        if not force and now - self._last_poll < self.interval:
            return []
        self._last_poll = now
        self.ensure_dirs()
        results: list[ImportResult] = []

        # 1) «входящие»: файл уезжает в processed/rejected
        for path in self._files_in(self.inbox):
            results.append(self.process(path))

        # 2) соседние папки (корень wrk): только читаем, источник остаётся
        seen: dict[Path, tuple[float, int]] = {}
        for folder in self.extra_folders:
            if not folder.is_dir() or folder == self.inbox:
                continue
            for path in self._files_in(folder):
                try:
                    stat = path.stat()
                except OSError:
                    continue
                stamp = (stat.st_mtime, float(stat.st_size))
                seen[path] = stamp
                if self._seen.get(path) == stamp:
                    continue                    # уже разбирали — не трогаем
                results.append(self.process(path, keep_source=True))
        if seen != self._seen:
            self._seen = seen
            self._save_state()
        return results

    # -- один файл -----------------------------------------------------------
    def process(self, path: Path, keep_source: bool = False) -> ImportResult:
        """Проверяет картинку и раскладывает её по роли (или отклоняет)."""
        path = Path(path)
        try:
            with Image.open(path) as raw:
                image = raw.convert("RGBA")
        except (OSError, ValueError) as exc:
            return self._reject(path, f"не открывается как картинка ({exc})",
                                keep_source)

        width, height = image.size
        if max(width, height) > config.IMPORT_MAX_SIDE:
            return self._reject(
                path,
                f"слишком большая: {width}×{height}, максимум "
                f"{config.IMPORT_MAX_SIDE} px",
                keep_source,
            )
        if min(width, height) < config.IMPORT_MIN_SIDE:
            return self._reject(
                path,
                f"слишком маленькая: {width}×{height}, нужно хотя бы "
                f"{config.IMPORT_MIN_SIDE} px",
                keep_source,
            )

        note = ""
        if not has_alpha(image):
            image, keyed = chroma_key(image)
            if not keyed:
                return self._reject(path, "нет прозрачного фона", keep_source)
            note = "фон вырезан по однотонному краю"

        ratio = opaque_ratio(image)
        if ratio < config.IMPORT_MIN_OPAQUE:
            return self._reject(
                path,
                f"почти пустая картинка: непрозрачных пикселей {ratio * 100:.1f} %",
                keep_source,
            )
        if ratio > config.IMPORT_MAX_OPAQUE:
            return self._reject(
                path,
                f"нет прозрачности: залито {ratio * 100:.1f} % картинки",
                keep_source,
            )

        role = role_for_name(path.stem)
        if role.kind == ROLE_UNKNOWN:
            return self._ignore(path, keep_source)

        try:
            target, kind_note = self._write(image, role, source=path)
        except (OSError, ValueError) as exc:
            return self._reject(
                path, f"не сохранилась в {role.kind} ({exc})", keep_source
            )

        source = path if keep_source else self._move(
            path, self.inbox / PROCESSED_DIR
        )
        detail = f"{path.name} → {target.name} ({kind_note})"
        if note:
            detail += f" ({note})"
        if keep_source:
            detail += " (исходник оставлен)"
        log.info("импорт: %s; источник: %s", detail, source.name)
        return ImportResult(path, STATUS_IMPORTED, detail, target, role.kind)

    # -- куда положить -------------------------------------------------------
    def _write(self, image: Image.Image, role: ImageRole,
               source: Path | None = None) -> tuple[Path, str]:
        """Сохраняет картинку на своё место и возвращает (путь, что это было).

        Если у файла в имени уже есть номер кадра (`bat_fly_02.png`), он
        сохраняется **под тем же номером**: исправленный кадр заменяет прежний,
        а не добавляет пятый в серию. Файл без номера получает следующий
        свободный номер (`bat_glide.png` → `bat_glide_00.png`).
        """
        if role.kind == ROLE_THEME:
            target = self.themes_dir / role.key
            # серия цветов лежит в подпапке `themes\flowers` — создаём её
            target.parent.mkdir(parents=True, exist_ok=True)
            # тема — картинка в своих пропорциях: под полотно её не подгоняем
            image.save(target, "PNG")
            folder = Path(role.key).parent.name or Path(role.key).stem
            return target, f"тема «{folder}»"
        if role.kind == ROLE_ACCESSORY:
            target = self.accessories_dir / f"{role.key}.png"
            self.accessories_dir.mkdir(parents=True, exist_ok=True)
            image.save(target, "PNG")
            return target, f"аксессуар «{role.key}»"
        if role.kind == ROLE_SKIN:
            return self._write_skin(image, role.key), "скин"
        series = role.key or series_for_name("")
        self.custom_dir.mkdir(parents=True, exist_ok=True)
        index = frame_index(source.stem) if source is not None else None
        target = (self._frame_path(series, index) if index is not None
                  else self._target_path(series))
        fit_to_canvas(image, target_size(series)).save(target, "PNG")
        return target, f"серия «{series}»"

    def _write_skin(self, image: Image.Image, series: str) -> Path:
        """Скин — один файл `bat_fly.png`; кадры анимации при этом не трогаем.

        Скин и серия теперь разные роли (задача 17): номерные `bat_fly_00.png…`
        остаются анимацией и **важнее** скина, иначе Заказчик потерял бы
        присланные кадры. Убираем только мусор прежних импортов — несколько
        одинаковых копий одной картинки или единственный кадр-копию скина
        (`_stale_copies`).
        """
        self.custom_dir.mkdir(parents=True, exist_ok=True)
        target = self.custom_dir / f"bat_{series}.png"
        fitted = fit_to_canvas(image, target_size(series))
        fitted.save(target, "PNG")
        frames = sorted(self.custom_dir.glob(f"bat_{series}_[0-9]*.png"))
        for stale in _stale_copies(frames, reference=fitted.tobytes()):
            try:
                stale.unlink()
                log.info("кадр %s удалён: это копия скина, а не анимация",
                         stale.name)
            except OSError as exc:
                log.warning("кадр %s не удалён: %s", stale.name, exc)
        kept = [path for path in frames if path.exists()]
        if kept:
            log.info("скин %s записан, кадров анимации оставлено: %d",
                     target.name, len(kept))
        return target

    # -- вспомогательное -----------------------------------------------------
    def _frame_path(self, series: str, index: int) -> Path:
        """Кадр под своим номером: `bat_fly_02.png` → `bat_fly_02.png`.

        Имя с номером — это уже готовый кадр: он заменяет прежний файл с тем же
        номером, поэтому исправленный кадр не размножает серию.
        """
        prefix = "apple" if series == "apple" else f"bat_{series}"
        return self.custom_dir / f"{prefix}_{index:02d}.png"

    def _target_path(self, series: str) -> Path:
        """Следующее свободное имя: `bat_fly_00.png`, `apple_00.png`."""
        prefix = "apple" if series == "apple" else f"bat_{series}"
        used: set[str] = set()
        try:
            used = {item.name.lower() for item in self.custom_dir.iterdir()
                    if item.is_file()}
        except OSError:
            used = set()
        for index in range(100):
            name = f"{prefix}_{index:02d}.png"
            if name not in used:
                return self.custom_dir / name
        return self.custom_dir / f"{prefix}_{len(used):02d}.png"

    def _move(self, source: Path, folder: Path) -> Path:
        """Переносит исходник в `processed`/`rejected`, не затирая старые файлы."""
        try:
            folder.mkdir(parents=True, exist_ok=True)
            destination = _unique_path(folder, source.name)
            shutil.move(str(source), str(destination))
            return destination
        except OSError as exc:
            log.warning("файл %s не перенесён в %s: %s",
                        source.name, folder.name, exc)
            return source

    def _ignore(self, path: Path, keep_source: bool = False) -> ImportResult:
        """Не понял имя: файл не трогаем (только в inbox убираем с глаз).

        Подсказка в лог: как назвать картинку, чтобы она подхватилась.
        """
        moved = path if keep_source else self._move(path, self.inbox / IGNORED_DIR)
        detail = (
            f"{path.name}: имя не понято — назовите файл «мышь», «гирлянда», "
            f"«ёлка», «цветы», «8marta» или «шляпа»"
        )
        log.warning("картинка пропущена: %s", detail)
        return ImportResult(path, STATUS_IGNORED, detail, moved, ROLE_UNKNOWN)

    def _reject(self, path: Path, reason: str,
                keep_source: bool = False) -> ImportResult:
        """Отклоняет картинку: переносит в `rejected` и пишет причину в лог.

        Файлы из «своих» папок (`keep_source`) остаются на месте — мы не двигаем
        чужое, но причину всё равно пишем в лог.
        """
        moved = path if keep_source else self._move(path, self.inbox / REJECTED_DIR)
        detail = f"{path.name}: {reason}"
        log.warning("картинка отклонена: %s", detail)
        return ImportResult(path, STATUS_REJECTED, reason, moved)

