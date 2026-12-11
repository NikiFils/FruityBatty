# -*- coding: utf-8 -*-
r"""Раскладка готовых кадров Заказчика (Kandinsky) по папкам виджета.

Заказчик сгенерировал пять кадров мыши в Kandinsky. Имена у них длинные — с
названием сервиса, моделью и хэшем в конце
(`Kandinsky_6.5_Кадр_1_(Крылья_вверх)_2D_мультяшная_26-12-10_8a94536b.png`),
поэтому вручную их не переименовать без ошибок. Скрипт ищет файлы **по части
названия** (в конце имени может быть что угодно) и раскладывает по системе:
соответствие задано жёстко в `FRAMES`.

| кадр Kandinsky | файл в `assets\custom\active\` |
|---|---|
| `Кадр_1_(Крылья_вверх)` | `bat_fly_00.png` |
| `Кадр_2_(Промежуточный_—_опускаются)` | `bat_fly_01.png` |
| `Кадр_2_(Крылья_вниз)` | `bat_fly_02.png` |
| `Кадр_4_(Промежуточный_—_поднимаются)` | `bat_fly_03.png` |
| `Кадр_3_(Парение)` | `bat_glide_00.png` |

Кроме копирования скрипт делает две важные вещи.

1. **Выравнивает кадры.** Kandinsky отдаёт 1024×1024 с разными полями и в разном
   масштабе: у кадра «крылья вниз» рисунок занимает 572×643 px, у «крылья вверх»
   — 941×721. Если вписывать каждый кадр в полотно 96×96 по отдельности, мышь на
   экране будет «пульсировать» — то крупнее, то мельче. Поэтому каждый кадр
   обрезается по своей рамке содержимого (по альфе), его высота подгоняется под
   самую крупную позу, и только потом всё ставится на общее полотно 96×96:
   тело мыши остаётся одного размера, двигаются только крылья. Подгонка идёт
   **внутри серии** (`fly` отдельно, `glide` отдельно): у «парения» крылья
   расставлены шире, и общий масштаб уменьшил бы всю серию махов.
2. **Уменьшает заранее** до 96×96 — ровно столько ждёт `bat\sprites.py`
   (`config.BAT_SIZE`), поэтому загрузчик не масштабирует кадры повторно.
   Масштаб считается по премультиплицированной альфе (`RGBa`), иначе по краям
   крыльев остаётся светлая кайма от прозрачных пикселей.

Исходники в `_exchange\wrk` **не удаляются и не переименовываются**: скрипт
только читает их и пишет новые файлы в `assets\custom\active\`.

Запуск:

    py -3.15 tools\setup_custom_frames.py               # разложить кадры
    py -3.15 tools\setup_custom_frames.py --dry-run     # только показать план
    py -3.15 tools\setup_custom_frames.py --no-fit      # скопировать как есть

После раскладки в `assets\custom\active\` появляется серия `bat_fly_00..03.png`
(4 кадра, мах крыльями) и `bat_glide_00.png` (парение). Скорость серий — в
`bat\config.py` (`ANIM_FPS`), включение и выключение скина — папками `active` и
`storage` (задача 19).
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:      # запуск как `py -3.15 tools\setup_custom_frames.py`
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                          # noqa: E402

WRK_DIR = PROJECT_ROOT / "_exchange" / "wrk"
DEFAULT_SOURCE = WRK_DIR                        # ищем и в подпапках (кадры лежат в wrk\Мышь)
DEFAULT_OUT = config.CUSTOM_ACTIVE_DIR           # assets\custom\active
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
ALPHA_THRESHOLD = 8        # пиксель считается «своим», если альфа больше
CANVAS_MARGIN = 2          # пустой край полотна, чтобы LANCZOS не срезал кончики крыльев
# Разные тире, которыми Kandinsky разделяет слова: все приводятся к «-».
DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"


@dataclass(frozen=True)
class FrameRule:
    """Правило раскладки: часть имени файла → имя кадра в `active`."""

    contains: str        # кусок названия от Kandinsky (как есть, с подчёркиваниями)
    file_name: str       # под каким именем кадр попадёт в `assets\custom\active`
    series: str          # серия кадров: «fly» (мах) или «glide» (парение)
    note: str = ""       # что это за поза — для отчёта

    @property
    def stem(self) -> str:
        return Path(self.file_name).stem


FRAMES: tuple[FrameRule, ...] = (
    FrameRule("Кадр_1_(Крылья_вверх)", "bat_fly_00.png", "fly",
              "крылья вверх"),
    FrameRule("Кадр_2_(Промежуточный_—_опускаются)", "bat_fly_01.png", "fly",
              "промежуточный: крылья опускаются"),
    FrameRule("Кадр_2_(Крылья_вниз)", "bat_fly_02.png", "fly",
              "крылья вниз"),
    FrameRule("Кадр_4_(Промежуточный_—_поднимаются)", "bat_fly_03.png", "fly",
              "промежуточный: крылья поднимаются"),
    FrameRule("Кадр_3_(Парение)", "bat_glide_00.png", "glide",
              "парение"),
)


# --- поиск файлов -----------------------------------------------------------
def normalize_name(text: str) -> str:
    """Имя «как сравнивать»: нижний регистр, `_` = пробел, любые тире = `-`.

    Kandinsky пишет `Кадр_2_(Промежуточный_—_опускаются)`: подчёркивания вместо
    пробелов и длинное тире. Человек может переименовать файл в
    `Кадр 2 (Промежуточный - опускаются).png` — сравнение всё равно сработает.
    """
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = text.replace("_", " ")
    for dash in DASH_CHARS:
        text = text.replace(dash, "-")
    text = re.sub(r"\s*-\s*", "-", text)       # «а - б» и «а-б» — одно и то же
    return " ".join(text.split())


def match_rule(name: str, rules: tuple[FrameRule, ...] = FRAMES) -> FrameRule | None:
    """Какое правило подходит файлу с таким именем (`None` — никакое).

    Проверяются все правила, побеждает **самый длинный** совпавший кусок: у
    `Кадр_2_(Крылья_вниз)` и `Кадр_2_(Промежуточный_—_опускаются)` общее начало
    `Кадр_2`, и без этого «крылья вниз» могло бы достаться промежуточному кадру.
    """
    normalized = normalize_name(name)
    best: FrameRule | None = None
    best_length = 0
    for rule in rules:
        needle = normalize_name(rule.contains)
        if needle and needle in normalized and len(needle) > best_length:
            best, best_length = rule, len(needle)
    return best


def find_sources(source: Path, rules: tuple[FrameRule, ...] = FRAMES,
                 skip: Path | None = None) -> dict[FrameRule, list[Path]]:
    """Раскладывает найденные картинки по правилам (ищет и в подпапках).

    `skip` — папка, которую не смотрим (приёмник, если он оказался внутри
    источника): иначе готовые `bat_fly_00.png` считались бы исходниками.
    """
    source = Path(source)
    found: dict[FrameRule, list[Path]] = {rule: [] for rule in rules}
    if not source.is_dir():
        return found
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if skip is not None and _is_inside(path, Path(skip)):
            continue
        rule = match_rule(path.name, rules)
        if rule is not None:
            found[rule].append(path)
    return found


def _is_inside(path: Path, folder: Path) -> bool:
    """Лежит ли файл внутри папки."""
    try:
        path.relative_to(folder)
    except ValueError:
        return False
    return True


def pick_source(paths: list[Path]) -> Path:
    """Из нескольких файлов с одним названием берём самый свежий."""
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

    Обычный `resize` смешивает и цвет прозрачных пикселей (у Kandinsky это
    светлая заливка фона), поэтому по краям крыльев появляется белёсая полоса.
    Режим Pillow `RGBa` хранит цвет уже умноженным на альфу, и такой полосы нет.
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


def fit_aligned(images: list[Image.Image],
                canvas: tuple[int, int] = (config.BAT_SIZE, config.BAT_SIZE),
                margin: int = CANVAS_MARGIN,
                normalize_size: bool = True) -> list[Image.Image]:
    """Готовит кадры одной серии: обрезка по содержимому, один размер, центр полотна.

    Kandinsky рисует позы в разном масштабе: у «крылья вверх» мышь занимает 721 px
    по высоте, у «крылья вниз» — 643. Если просто вписать каждый кадр в 96×96,
    мышь на экране «пульсирует» — то крупнее, то мельче. Поэтому высота каждой
    позы подгоняется под самую крупную (`normalize_size`), а полотно 96×96 у всех
    кадров одно и то же: тело мыши остаётся одного размера, двигаются только
    крылья. Вызывать нужно на кадрах **одной** серии (см. `install`).

    `normalize_size=False` оставляет исходные пропорции между кадрами (полезно,
    если позы нарисованы в одном масштабе и трогать их не нужно).
    """
    boxes = [opaque_bbox(image) for image in images]
    if all(box is None for box in boxes):
        raise ValueError("в кадрах нет видимых пикселей (вся картинка прозрачная)")
    heights = [box[3] - box[1] if box is not None else 1 for box in boxes]
    widest = max(box[2] - box[0] if box is not None else 1 for box in boxes)
    tallest = max(max(heights), 1)
    sizes: list[tuple[float, float]] = []
    for box, height in zip(boxes, heights):
        factor = (tallest / height) if normalize_size else 1.0
        widths = (box[2] - box[0]) if box is not None else widest
        sizes.append((widths * factor, height * factor))
    room_x = max(1, canvas[0] - 2 * margin)
    room_y = max(1, canvas[1] - 2 * margin)
    scale = min(room_x / max(width for width, _ in sizes),
                room_y / max(height for _, height in sizes))
    aligned: list[Image.Image] = []
    for image, box, (width, height) in zip(images, boxes, sizes):
        sheet = Image.new("RGBA", canvas, (0, 0, 0, 0))
        if box is None:                     # пустой кадр — пустое полотно
            aligned.append(sheet)
            continue
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        piece = resize_premultiplied(image.crop(box), size)
        sheet.paste(piece, ((canvas[0] - piece.width) // 2,
                            (canvas[1] - piece.height) // 2))
        aligned.append(sheet)
    return aligned


# --- раскладка ---------------------------------------------------------------
@dataclass
class PlannedFrame:
    """Кадр, который уже найден и подготовлен к записи."""

    rule: FrameRule
    source: Path
    image: Image.Image
    source_size: tuple[int, int]


@dataclass
class InstalledFrame:
    r"""Что в итоге легло в `assets\custom\active`."""

    rule: FrameRule
    source: Path
    target: Path
    size: tuple[int, int]
    source_size: tuple[int, int]


@dataclass
class InstallReport:
    """Итог раскладки: что легло, чего не нашли, что сломалось."""

    source: Path
    out: Path
    dry_run: bool = False
    installed: list[InstalledFrame] = field(default_factory=list)
    missing: list[FrameRule] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Все пять кадров на месте и ошибок нет."""
        return not self.missing and not self.errors


def plan(source: Path, out: Path) -> tuple[list[PlannedFrame], InstallReport]:
    """Ищет кадры по правилам и читает их (ничего не пишет на диск)."""
    report = InstallReport(Path(source), Path(out))
    found = find_sources(source, skip=out if _is_inside(out, source) else None)
    planned: list[PlannedFrame] = []
    for rule in FRAMES:
        paths = found.get(rule) or []
        if not paths:
            report.missing.append(rule)
            continue
        if len(paths) > 1:
            report.warnings.append(
                "файлов с «%s» несколько (%d) — беру самый свежий: %s"
                % (rule.contains, len(paths), pick_source(paths).name)
            )
        path = pick_source(paths)
        image = open_image(path)
        if image is None:
            report.errors.append("%s: файл не открылся как картинка" % path.name)
            continue
        planned.append(PlannedFrame(rule, path, image,
                                    (image.width, image.height)))
    return planned, report


def install(source: Path = DEFAULT_SOURCE, out: Path = DEFAULT_OUT,
            fit: bool = True, dry_run: bool = False) -> InstallReport:
    r"""Находит кадры Kandinsky и раскладывает их в `assets\custom\active`.

    Возвращает отчёт: что записано, чего не нашли, где ошиблись. Исходные файлы
    остаются на месте — скрипт только читает их.
    """
    source = Path(source)
    out = Path(out)
    planned, report = plan(source, out)
    report.dry_run = dry_run

    if fit and planned:
        # Масштаб считается внутри серии: у «парения» крылья расставлены шире,
        # и общая подгонка уменьшила бы всю серию махов зря.
        indexes_by_series: dict[str, list[int]] = {}
        for index, frame in enumerate(planned):
            indexes_by_series.setdefault(frame.rule.series, []).append(index)
        images = [frame.image for frame in planned]
        for series, indexes in indexes_by_series.items():
            try:
                aligned = fit_aligned([planned[index].image for index in indexes])
            except ValueError as exc:
                report.errors.append("серия «%s»: %s" % (series, exc))
                continue
            for index, image in zip(indexes, aligned):
                images[index] = image
        planned = [
            PlannedFrame(frame.rule, frame.source, image, frame.source_size)
            for frame, image in zip(planned, images)
        ]

    if not planned:
        return report
    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
    for frame in planned:
        target = out / frame.rule.file_name
        if not dry_run:
            frame.image.save(target, "PNG")
        report.installed.append(
            InstalledFrame(frame.rule, frame.source, target,
                           frame.image.size, frame.source_size)
        )
    return report


# --- вывод -------------------------------------------------------------------
def print_report(report: InstallReport) -> None:
    """Печатает отчёт: откуда, куда, что легло и чего не хватает."""
    print("источник: %s" % report.source)
    print("приёмник: %s" % report.out)
    if report.dry_run:
        print("режим проверки: файлы не пишутся (--dry-run)")
    print("")
    for frame in report.installed:
        print("  %-16s ← %s" % (frame.rule.file_name, frame.source.name))
        print("  %-16s   %s, %dx%d → %dx%d"
              % ("", frame.rule.note, frame.source_size[0], frame.source_size[1],
                 frame.size[0], frame.size[1]))
    for rule in report.missing:
        print("  не найден кадр: %s (ждём файл с «%s»)"
              % (rule.file_name, rule.contains))
    for message in report.warnings:
        print("  внимание: %s" % message)
    for message in report.errors:
        print("  ошибка: %s" % message)
    print("")
    if report.installed:
        series = sorted({frame.rule.series for frame in report.installed})
        speeds = ", ".join("%s — %g fps" % (name, config.ANIM_FPS[name])
                           for name in series if name in config.ANIM_FPS)
        if speeds:
            print("скорость серий (bat\\config.py, ANIM_FPS): %s" % speeds)
    print("готово: %d из %d кадров%s"
          % (len(report.installed), len(FRAMES),
             " (проверка, ничего не записано)" if report.dry_run else ""))
    if not report.ok:
        print("подсказка: положите недостающие кадры в %s и запустите скрипт снова"
              % report.source)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Разложить кадры мыши от Kandinsky по assets\\custom\\active.",
    )
    parser.add_argument("--source", default=str(DEFAULT_SOURCE),
                        help="где искать кадры, включая подпапки (по умолчанию _exchange\\wrk)")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="куда положить кадры (по умолчанию assets\\custom\\active)")
    parser.add_argument("--no-fit", action="store_true",
                        help="не уменьшать кадры: скопировать как есть (1024x1024)")
    parser.add_argument("--dry-run", action="store_true",
                        help="только показать план, файлы не записывать")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = install(Path(args.source), Path(args.out),
                     fit=not args.no_fit, dry_run=args.dry_run)
    print_report(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())

