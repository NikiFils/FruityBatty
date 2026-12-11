# -*- coding: utf-8 -*-
r"""Раскладка готовых картинок Заказчика по папкам виджета (задача 21).

Заказчик сгенерировал картинки в Kandinsky и разложил их по папкам
`_exchange\wrk`: аксессуары, темы и яблоки. Имена у файлов длинные — с названием
сервиса, моделью, промптом и хэшем в конце, например
`Kandinsky_6.5_2D_мультяшная_маленькая_черная_26-12-10_28eb1a33.png`. Руками
такое не переименовать без ошибок, поэтому соответствие задано в `RULES`.

| файл источника | что это | куда попадает |
|---|---|---|
| `accessories\…_28eb1a33.png` | маленькая чёрная шляпа | `assets\custom\accessories\hat.png` |
| `accessories\…_becaa3e4.png` | ярко-красный бант | `assets\custom\accessories\bow.png` |
| `themes\…_30a253fc.png` | белая паутина из угла | `assets\themes\web.png` |
| `themes\…_0e35dbe9.png` | еловая ветвь | `assets\themes\spruce.png` |
| `themes\…_e489e5df.png` | полоса с гирляндой | `assets\themes\garland.png` |
| `themes\…_a4c21f59.png` | цветок: закрытый бутон | `assets\themes\flowers\flower_00.png` (56×56) |
| `themes\…_33551a5a.png` | цветок: чуть открытый | `assets\themes\flowers\flower_01.png` (56×56) |
| `themes\…_4c52f39e.png` | цветок: открытый наполовину | `assets\themes\flowers\flower_02.png` (56×56) |
| `themes\…_004d07c3.png` | цветок: раскрытый | `assets\themes\flowers\flower_03.png` (56×56) |
| `…_2f00cf76.png` (корень `wrk`) | мышь спит, крылья открыты | `assets\custom\active\bat_sleep_00.png` |
| `…_15903066.png` (корень `wrk`) | мышь спит, завернулась в крылья | `assets\custom\active\bat_sleep_01.png` |
| `reactions\…_a3780859.png` | красное сердечко | `assets\custom\reactions\heart.png` |
| `reactions\…_cb170347.png` | полупрозрачная звуковая волна | `assets\custom\reactions\echo.png` |
| `apple\…_b1ea9879.png` | целое яблоко | `assets\custom\active\apple_00.png` |
| `apple\…_dbdeb06a.png` | чуть откушенное | `assets\custom\active\apple_01.png` |
| `apple\…_319545ab.png` | откушено наполовину | `assets\custom\active\apple_02.png` |
| `apple\…_84256676.png` | огрызок | `assets\custom\active\apple_03.png` |

Файл узнаётся по **хвосту-хэшу** (`28eb1a33`), а если хэш изменился — по словам
из названия (регистр, подчёркивания, тире и «ё» не важны).

**Мастер-архив `pic` — только для чтения.** В `pic\<роль>\` лежат те же картинки
в полном разрешении. Скрипт сначала ищет файл в `_exchange\wrk`, а если там его
нет — берёт из `pic`. Ни один исходник не переименовывается, не изменяется и не
удаляется: `pic` — мастер-архив проекта.

Что делается с картинками:

* **темы, аксессуары и реакции** копируются байт в байт: их размеры знает
  `bat\themes.py` (тайлинг без растягивания), `bat\accessories.py` (обрезка и
  вписывание в 52×40) и `bat\reactions.py` (вписывание и затухание);
* **яблоки, кадры сна и цветы** обрезаются по прозрачности и вписываются в своё
  полотно (`config.APPLE_SIZE` 56×56, `config.FLOWER_SIZE` 56×56 и
  `config.BAT_SIZE` 96×96), причём **одним масштабом на всю серию** — иначе
  огрызок стал бы таким же крупным, как целое яблоко, поза «завернулась в
  крылья» — крупнее позы «крылья открыты», а закрытый бутон — с раскрытым
  цветком. Серии группируются по паре «серия + полотно», потому что у яблок и
  цветов полотно одно и то же (56×56), а масштаб должен быть свой.
  Масштабирование идёт через премультиплицированную альфу (`RGBa`), поэтому по
  краям нет светлой каймы.

**Исходники в корне `wrk`** (кадры сна) после успешной раскладки уезжают в
`_exchange\wrk\processed\`: умный импорт виджета следит за корнем `wrk` и иначе
разобрал бы те же файлы второй раз. Отключить — `--keep-sources`. Подпапки
(`themes`, `reactions`, `inbox`) и мастер-архив `pic` не трогаются никогда.

Запуск:

    py -3.15 tools\import_wrk_assets.py --dry-run    # только показать план
    py -3.15 tools\import_wrk_assets.py              # разложить файлы
    py -3.15 tools\import_wrk_assets.py --no-fit     # яблоки и сон как есть, 1024x1024

Код возврата 1 — какого-то файла не нашлось или он не открылся.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:      # запуск как `py -3.15 tools\import_wrk_assets.py`
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                          # noqa: E402

WRK_DIR = PROJECT_ROOT / "_exchange" / "wrk"    # откуда берём картинки
PIC_DIR = PROJECT_ROOT / "pic"                 # мастер-архив, ТОЛЬКО чтение
IMAGE_SUFFIXES = (".png",)
ALPHA_THRESHOLD = 8        # пиксель считается «своим», если альфа больше
CANVAS_MARGIN = 2          # пустой край полотна, чтобы LANCZOS не срезал контур
DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"

KIND_COPY = "copy"         # положить как есть (темы, аксессуары, реакции)
KIND_FIT = "fit"           # обрезать по содержимому и вписать в полотно (яблоки, сон)
PLACE_ACCESSORIES = "accessories"
PLACE_THEMES = "themes"
PLACE_ACTIVE = "active"
PLACE_REACTIONS = "reactions"
PLACE_FLOWERS = "flowers"     # `assets\themes\flowers` — серия распускания (задача 24)
ROOT_FOLDER = ""           # правило смотрит в корень `_exchange\wrk`
PROCESSED_DIR = "processed"   # куда уезжают разобранные файлы из корня `wrk`


@dataclass(frozen=True)
class AssetRule:
    """Правило раскладки: как узнать файл и под каким именем он нужен игре."""

    code: str                    # «hat», «web», «apple_02» — для отчёта
    folder: str                  # подпапка источника: accessories / themes / apple
    marker: str                  # хвост-хэш из имени файла Kandinsky
    words: tuple[str, ...]       # запасные слова из названия (если хэш изменился)
    place: str                   # куда кладём: accessories / themes / active
    file_name: str               # системное имя файла в папке игры
    kind: str = KIND_COPY        # copy или fit
    canvas: tuple[int, int] | None = None   # полотно для fit
    label: str = ""              # что это по-русски — для отчёта
    series: str = ""             # серия для общего масштаба (по умолчанию — папка+полотно)


APPLE_CANVAS = (config.APPLE_SIZE, config.APPLE_SIZE)
BAT_CANVAS = (config.BAT_SIZE, config.BAT_SIZE)
FLOWER_CANVAS = (config.FLOWER_SIZE, config.FLOWER_SIZE)

RULES: tuple[AssetRule, ...] = (
    AssetRule("hat", "accessories", "28eb1a33", ("маленькая", "черная"),
              PLACE_ACCESSORIES, "hat.png", label="шляпа"),
    AssetRule("bow", "accessories", "becaa3e4", ("бант",),
              PLACE_ACCESSORIES, "bow.png", label="бантик"),
    AssetRule("web", "themes", "30a253fc", ("паутина",),
              PLACE_THEMES, "web.png", label="паутина (верхние углы)"),
    AssetRule("spruce", "themes", "0e35dbe9", ("еловая", "ветвь"),
              PLACE_THEMES, "spruce.png", label="еловая ветвь (низ экрана)"),
    AssetRule("garland", "themes", "e489e5df", ("полоса",),
              PLACE_THEMES, "garland.png", label="гирлянда (верх экрана)"),
    # Задача 24: серия распускания цветка для темы «8 Марта». Порядок правил
    # важен: «немного открытый» проверяется раньше «открытого», иначе кадры
    # перепутаются. Один масштаб на всю серию — бутон остаётся меньше цветка.
    AssetRule("flower_00", "themes", "a4c21f59", ("иллюстрация", "закрытый"),
              PLACE_FLOWERS, "flower_00.png", KIND_FIT, FLOWER_CANVAS,
              label="цветок: закрытый бутон", series="flowers"),
    AssetRule("flower_01", "themes", "33551a5a", ("немного", "открытый"),
              PLACE_FLOWERS, "flower_01.png", KIND_FIT, FLOWER_CANVAS,
              label="цветок: чуть открытый", series="flowers"),
    AssetRule("flower_02", "themes", "4c52f39e", ("цветок", "наполовину"),
              PLACE_FLOWERS, "flower_02.png", KIND_FIT, FLOWER_CANVAS,
              label="цветок: открытый наполовину", series="flowers"),
    AssetRule("flower_03", "themes", "004d07c3", ("цветок", "открытый"),
              PLACE_FLOWERS, "flower_03.png", KIND_FIT, FLOWER_CANVAS,
              label="цветок: раскрытый", series="flowers"),
    # Задача 22: две позы сна из корня `wrk` — мышь выберет одну случайно
    AssetRule("sleep_00", ROOT_FOLDER, "2f00cf76", ("крылья", "открыты"),
              PLACE_ACTIVE, "bat_sleep_00.png", KIND_FIT, BAT_CANVAS,
              label="сон: крылья открыты"),
    AssetRule("sleep_01", ROOT_FOLDER, "15903066", ("завернута",),
              PLACE_ACTIVE, "bat_sleep_01.png", KIND_FIT, BAT_CANVAS,
              label="сон: завернулась в крылья"),
    # Задача 22: реакции — сердечко по клику и эхолокация в полёте
    AssetRule("heart", "reactions", "a3780859", ("сердечко",),
              PLACE_REACTIONS, "heart.png", label="сердечко (клик по мыши)"),
    AssetRule("echo", "reactions", "cb170347", ("звуковая", "волна"),
              PLACE_REACTIONS, "echo.png", label="эхо (эхолокация)"),
    AssetRule("apple_00", "apple", "b1ea9879", ("спелое", "яблоко"),
              PLACE_ACTIVE, "apple_00.png", KIND_FIT, APPLE_CANVAS,
              label="яблоко целое"),
    AssetRule("apple_01", "apple", "dbdeb06a", ("чуть", "откушенное"),
              PLACE_ACTIVE, "apple_01.png", KIND_FIT, APPLE_CANVAS,
              label="яблоко: один укус"),
    AssetRule("apple_02", "apple", "319545ab", ("наполовину",),
              PLACE_ACTIVE, "apple_02.png", KIND_FIT, APPLE_CANVAS,
              label="яблоко: два укуса"),
    AssetRule("apple_03", "apple", "84256676", ("огрызок",),
              PLACE_ACTIVE, "apple_03.png", KIND_FIT, APPLE_CANVAS,
              label="огрызок"),
)


# --- поиск файлов -----------------------------------------------------------
def normalize_name(text: str) -> str:
    """Имя «как сравнивать»: нижний регистр, `ё`→`е`, `_`=пробел, любые тире = `-`."""
    text = unicodedata.normalize("NFKC", str(text)).lower().replace("ё", "е")
    text = text.replace("_", " ")
    for dash in DASH_CHARS:
        text = text.replace(dash, "-")
    text = re.sub(r"\s*-\s*", "-", text)
    return " ".join(text.split())


def match_rule(name: str, rules: tuple[AssetRule, ...] = RULES) -> AssetRule | None:
    """Какое правило подходит файлу с таким именем (`None` — никакое).

    Сначала ищем **хэш** в конце имени (он уникален), потом — все слова из
    названия правила. Второй путь нужен, если Заказчик перегенерирует картинку
    и хэш поменяется.
    """
    lower = str(name).lower()
    for rule in rules:
        if rule.marker and rule.marker.lower() in lower:
            return rule
    normalized = normalize_name(name)
    for rule in rules:
        if rule.words and all(normalize_name(word) in normalized
                              for word in rule.words):
            return rule
    return None


def _is_inside(path: Path, folder: Path) -> bool:
    """Лежит ли файл внутри папки."""
    try:
        path.relative_to(folder)
    except ValueError:
        return False
    return True


def find_files(rule: AssetRule, folder: Path,
               rules: tuple[AssetRule, ...] = RULES) -> list[Path]:
    """Все файлы в подпапке `folder`, подходящие правилу (ищет и в подпапках).

    Папки игры (`assets\\`) пропускаются: если источником случайно укажут корень
    проекта, уже разложенные файлы не должны считаться исходниками.
    """
    base = Path(folder) / rule.folder
    if not base.is_dir():
        return []
    skip = config.ASSETS_DIR
    found: list[Path] = []
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if _is_inside(path, skip):
            continue
        if match_rule(path.name, rules) is rule:
            found.append(path)
    return found


def pick_source(paths: list[Path]) -> Path:
    """Из нескольких подходящих файлов берём самый свежий."""
    return max(paths, key=lambda path: (path.stat().st_mtime, path.name))


# --- картинки ---------------------------------------------------------------
def open_image(path: Path) -> Image.Image | None:
    """Читает картинку как RGBA; `None` — файл битый или не картинка."""
    try:
        with Image.open(path) as raw:
            return raw.convert("RGBA")
    except (OSError, ValueError):
        return None


def opaque_bbox(image: Image.Image, threshold: int = ALPHA_THRESHOLD):
    """Рамка видимого содержимого по альфе (пустая картинка → `None`)."""
    alpha = image.convert("RGBA").getchannel("A")
    return alpha.point(lambda value: 255 if value > threshold else 0).getbbox()


def resize_premultiplied(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Масштабирует RGBA через премультиплицированную альфу — без светлой каймы.

    Обычный `resize` смешивает и цвет прозрачных пикселей (у Kandinsky там
    светлая заливка), поэтому по контуру яблока появляется белёсая полоса.
    Режим Pillow `RGBa` хранит цвет уже умноженным на альфу, и полосы нет.
    """
    rgba = image.convert("RGBA")
    if rgba.size == size:
        return rgba
    try:
        return rgba.convert("RGBa").resize(
            size, Image.Resampling.LANCZOS
        ).convert("RGBA")
    except (ValueError, OSError):
        return rgba.resize(size, Image.Resampling.LANCZOS)


def fit_series(images: list[Image.Image], canvas: tuple[int, int],
               margin: int = CANVAS_MARGIN) -> list[Image.Image]:
    """Обрезает кадры по содержимому и вписывает их в полотно **одним** масштабом.

    Один масштаб на всю серию — чтобы соотношение размеров сохранилось: огрызок
    меньше целого яблока, как и нарисовано, а не такой же крупный.
    """
    boxes = [opaque_bbox(image) for image in images]
    if all(box is None for box in boxes):
        raise ValueError("в кадрах нет видимых пикселей (вся картинка прозрачная)")
    widest = max((box[2] - box[0]) if box else 1 for box in boxes)
    tallest = max((box[3] - box[1]) if box else 1 for box in boxes)
    room_x = max(1, canvas[0] - 2 * margin)
    room_y = max(1, canvas[1] - 2 * margin)
    scale = min(room_x / max(1, widest), room_y / max(1, tallest))
    fitted: list[Image.Image] = []
    for image, box in zip(images, boxes):
        sheet = Image.new("RGBA", canvas, (0, 0, 0, 0))
        if box is None:                     # пустой кадр — пустое полотно
            fitted.append(sheet)
            continue
        size = (max(1, round((box[2] - box[0]) * scale)),
                max(1, round((box[3] - box[1]) * scale)))
        piece = resize_premultiplied(image.crop(box), size)
        sheet.paste(piece, ((canvas[0] - piece.width) // 2,
                            (canvas[1] - piece.height) // 2))
        fitted.append(sheet)
    return fitted


# --- раскладка ---------------------------------------------------------------
@dataclass
class PlannedAsset:
    """Файл, который уже найден (и при необходимости подготовлен) к записи."""

    rule: AssetRule
    source: Path
    source_size: tuple[int, int]
    image: Image.Image | None = None      # None — копируем файл как есть


@dataclass
class InstalledAsset:
    """Что в итоге легло в папку игры."""

    rule: AssetRule
    source: Path
    target: Path
    source_size: tuple[int, int]
    size: tuple[int, int]


@dataclass
class ImportReport:
    """Итог раскладки: что легло, чего не нашли, что сломалось."""

    source: Path
    archive: Path | None = None
    dry_run: bool = False
    installed: list[InstalledAsset] = field(default_factory=list)
    missing: list[AssetRule] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Все файлы на месте и ошибок нет."""
        return not self.missing and not self.errors


def default_places(accessories_dir=None, themes_dir=None,
                   active_dir=None, reactions_dir=None,
                   flowers_dir=None) -> dict[str, Path]:
    """Куда класть файлы: папки виджета (или подставленные в тестах)."""
    themes = Path(themes_dir or config.THEMES_DIR)
    return {
        PLACE_ACCESSORIES: Path(accessories_dir or config.ACCESSORIES_DIR),
        PLACE_THEMES: themes,
        PLACE_ACTIVE: Path(active_dir or config.CUSTOM_ACTIVE_DIR),
        PLACE_REACTIONS: Path(reactions_dir or config.REACTIONS_DIR),
        # серия цветов живёт подпапкой темы: `assets\themes\flowers`
        PLACE_FLOWERS: Path(flowers_dir) if flowers_dir else themes / "flowers",
    }


def plan(source: Path, archive: Path | None) -> tuple[list[PlannedAsset], ImportReport]:
    """Ищет файлы по правилам и читает их (ничего не пишет на диск).

    Сначала смотрит в `_exchange\\wrk`, а если файла там нет — в мастер-архиве
    `pic`. Оба места только читаются.
    """
    report = ImportReport(Path(source), Path(archive) if archive else None)
    planned: list[PlannedAsset] = []
    for rule in RULES:
        paths = find_files(rule, source)
        origin = Path(source)
        if not paths and archive is not None:
            paths = find_files(rule, archive)
            origin = Path(archive)
        if not paths:
            report.missing.append(rule)
            continue
        if len(paths) > 1:
            report.warnings.append(
                "файлов с «%s» несколько (%d) — беру самый свежий: %s"
                % (rule.code, len(paths), pick_source(paths).name)
            )
        path = pick_source(paths)
        image = open_image(path)
        if image is None:
            report.errors.append("%s: файл не открылся как картинка" % path.name)
            continue
        if rule.kind == KIND_FIT:
            planned.append(PlannedAsset(rule, path, image.size, image))
        else:
            planned.append(PlannedAsset(rule, path, image.size, None))
        if origin != Path(source):
            report.warnings.append(
                "%s взят из мастер-архива %s" % (path.name, origin)
            )
    return planned, report


def install(source: Path = WRK_DIR, archive: Path | None = PIC_DIR,
            accessories_dir=None, themes_dir=None, active_dir=None,
            reactions_dir=None, flowers_dir=None, fit: bool = True,
            dry_run: bool = False, archive_sources: bool = False) -> ImportReport:
    r"""Находит картинки Заказчика и раскладывает их по папкам виджета.

    Мастер-архив `pic` **только читается**: файл либо копируется байт в байт,
    либо из него делается уменьшенная копия для яблока или кадра сна. Возвращает
    отчёт: что записано, чего не нашли, где ошиблись.

    `archive_sources` — перенести разобранные файлы из **корня** `wrk` в
    `wrk\processed` (иначе умный импорт виджета разберёт их второй раз). Подпапки
    и архив `pic` не трогаются никогда.
    """
    source = Path(source)
    archive = Path(archive) if archive else None
    if archive is not None and not archive.is_dir():
        archive = None
    planned, report = plan(source, archive)
    report.dry_run = dry_run
    places = default_places(accessories_dir, themes_dir, active_dir,
                            reactions_dir, flowers_dir)

    # Яблоки, кадры сна и цветы вписываем в полотно ОДНИМ масштабом на всю
    # серию, но у каждой серии своё полотно (56×56 у яблок и цветов, 96×96 у
    # поз сна). Цветы и яблоки — разные серии с одинаковым полотном, поэтому
    # группировка идёт по паре (серия, полотно): иначе яблоко и цветок делили бы
    # один масштаб и размеры поехали бы.
    if fit:
        groups: dict[tuple[str, tuple[int, int]], list[PlannedAsset]] = {}
        for asset in planned:
            if asset.rule.kind == KIND_FIT and asset.image is not None:
                canvas = tuple(asset.rule.canvas or APPLE_CANVAS)
                series = asset.rule.series or f"{asset.rule.code}@{canvas}"
                groups.setdefault((series, canvas), []).append(asset)
        fitted: dict[int, Image.Image] = {}
        for (series, canvas), group in groups.items():
            try:
                images = fit_series([asset.image for asset in group], canvas)
            except ValueError as exc:
                report.errors.append("серия «%s», полотно %dx%d: %s"
                                     % (series, canvas[0], canvas[1], exc))
                continue
            for asset, image in zip(group, images):
                fitted[id(asset)] = image
        planned = [
            PlannedAsset(asset.rule, asset.source, asset.source_size,
                         fitted.get(id(asset), asset.image))
            for asset in planned
        ]

    for asset in planned:
        folder = places.get(asset.rule.place)
        if folder is None:
            report.errors.append("%s: неизвестная папка «%s»"
                                 % (asset.rule.code, asset.rule.place))
            continue
        target = folder / asset.rule.file_name
        size = asset.source_size
        if not dry_run:
            try:
                folder.mkdir(parents=True, exist_ok=True)
                if asset.image is not None:
                    asset.image.save(target, "PNG")
                    size = asset.image.size
                else:
                    shutil.copy2(asset.source, target)
            except (OSError, ValueError) as exc:
                report.errors.append("%s: не удалось записать (%s)"
                                     % (asset.rule.file_name, exc))
                continue
        report.installed.append(
            InstalledAsset(asset.rule, asset.source, target,
                           asset.source_size, size)
        )

    if archive_sources:
        archive_root_sources(report, source, dry_run=dry_run)
    return report


def archive_root_sources(report: ImportReport, source: Path,
                         dry_run: bool = False) -> None:
    r"""Переносит разобранные файлы из корня `wrk` в `wrk\processed`.

    Зачем: умный импорт виджета (`bat\importer.py`) следит за **корнем** `wrk` и
    разобрал бы те же кадры сна второй раз, добавив в `active` лишние файлы.
    Файлы из подпапок (`themes`, `reactions`, `inbox`) не переносятся — импорт
    туда не смотрит. Мастер-архив `pic` не трогается никогда.
    """
    source = Path(source)
    folder = source / PROCESSED_DIR
    moved = 0
    for asset in report.installed:
        path = Path(asset.source)
        if path.parent != source or not path.is_file():
            continue                       # подпапки и архив `pic` не трогаем
        if dry_run:
            report.warnings.append("перенёс бы в %s: %s" % (folder, path.name))
            continue
        try:
            folder.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(folder / path.name))
            moved += 1
        except OSError as exc:
            report.warnings.append("не удалось перенести %s (%s)" % (path.name, exc))
    if moved:
        report.warnings.append(
            "разобранные файлы из корня wrk перенесены в %s (--keep-sources "
            "отключает это)" % folder
        )


# --- вывод -------------------------------------------------------------------
def print_report(report: ImportReport) -> None:
    """Печатает отчёт: откуда, куда, что легло и чего не хватает."""
    print("источник: %s" % report.source)
    print("мастер-архив (только чтение): %s"
          % (report.archive if report.archive else "не используется"))
    if report.dry_run:
        print("режим проверки: файлы не пишутся (--dry-run)")
    print("")
    for asset in report.installed:
        print("  %-24s ← %s" % (asset.target.name, asset.source.name))
        print("  %-24s   %s, %dx%d → %dx%d"
              % ("", asset.rule.label or asset.rule.code,
                 asset.source_size[0], asset.source_size[1],
                 asset.size[0], asset.size[1]))
        print("  %-24s   %s" % ("", asset.target))
    for rule in report.missing:
        print("  не найден: %s (%s, ждём файл с «%s» или словами %s)"
              % (rule.file_name, rule.label or rule.code, rule.marker,
                 "/".join(rule.words)))
    for message in report.warnings:
        print("  внимание: %s" % message)
    for message in report.errors:
        print("  ошибка: %s" % message)
    print("")
    print("готово: %d из %d файлов%s"
          % (len(report.installed), len(RULES),
             " (проверка, ничего не записано)" if report.dry_run else ""))
    if not report.ok:
        print("подсказка: положите недостающие картинки в %s (или в мастер-архив %s) "
              "и запустите скрипт снова" % (report.source, PIC_DIR))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Разложить картинки Заказчика из _exchange\\wrk по папкам assets.",
    )
    parser.add_argument("--source", default=str(WRK_DIR),
                        help="где искать картинки (по умолчанию _exchange\\wrk)")
    parser.add_argument("--archive", default=str(PIC_DIR),
                        help="мастер-архив на случай, если в источнике файла нет "
                             "(по умолчанию pic; только чтение)")
    parser.add_argument("--no-archive", action="store_true",
                        help="не брать картинки из мастер-архива pic")
    parser.add_argument("--no-fit", action="store_true",
                        help="яблоки и кадры сна скопировать как есть (1024x1024)")
    parser.add_argument("--keep-sources", action="store_true",
                        help="не переносить разобранные файлы из корня wrk "
                             "в wrk\\processed")
    parser.add_argument("--dry-run", action="store_true",
                        help="только показать план, файлы не записывать")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = install(
        Path(args.source),
        None if args.no_archive else Path(args.archive),
        fit=not args.no_fit,
        dry_run=args.dry_run,
        archive_sources=not args.keep_sources,
    )
    print_report(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())



