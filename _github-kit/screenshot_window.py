# -*- coding: utf-8 -*-
"""Снимок ОДНОГО окна программы → папка `screenshots/`.

В отличие от `screenshot.py` (снимает экран целиком) этот скрипт захватывает
ровно одно окно через Win32 `PrintWindow`: без панели задач, обоев и чужих
окон — то, что нужно для картинок в README. Окно НЕ выводится на передний план
и не получает фокус, поэтому снимать можно фоном и пачкой подряд.

Библиотека: `uppercut-windows-window-capture` (только ctypes, без зависимостей).

Установка (один раз)::

    py -3 -m pip install uppercut-windows-window-capture

Примеры::

    # какие окна вообще есть — отсюда берётся точный заголовок
    py -3 _github-kit\\screenshot_window.py --list

    # окна, в заголовке которых есть «Blender»
    py -3 _github-kit\\screenshot_window.py --list Blender

    # окно целиком, вместе с заголовком (видно, какая это программа)
    py -3 _github-kit\\screenshot_window.py "Blender"

    # разные вкладки и функции программы — своё имя файла на каждый снимок
    py -3 _github-kit\\screenshot_window.py "PixForge" --out converter_start
    py -3 _github-kit\\screenshot_window.py "PixForge" --out converter_settings --client

    # окно ещё открывается или свёрнуто
    py -3 _github-kit\\screenshot_window.py "Blender" --timeout 10 --restore

    # GPU-окно вышло чёрным — снять видимую область с экрана
    py -3 _github-kit\\screenshot_window.py "Blender" --fallback screen

    # ужать под ширину README (нужен Pillow)
    py -3 _github-kit\\screenshot_window.py "Blender" --max-width 1200

Путь к папке: `--dir` → переменная `SCREENSHOT_DIR` → `<корень проекта>/screenshots`.
Корень проекта — папка, внутри которой лежит `_github-kit`.

Коды возврата: 0 — снимок есть; 1 — окно не найдено или снимок не удался;
2 — не установлена библиотека; 3 — файл сохранён, но картинка одноцветная
(окно не отрисовалось, см. подсказки в stderr).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

PACKAGE = "uppercut-windows-window-capture"
FALLBACKS = ("bitblt", "screen", "none")
BAD_NAME_CHARS = '<>:"/\\|?*'
RESTORE_PAUSE = 1.5  # с: сколько ждать перерисовки развёрнутого окна


def project_root(script_path: Path) -> Path:
    """Корень проекта: родитель папки `_github-kit`, иначе папка скрипта."""
    kit_dir = script_path.resolve().parent
    if kit_dir.name.startswith("_") and kit_dir.parent.name:
        return kit_dir.parent
    return kit_dir


def unique_path(target: Path) -> Path:
    """Не перезаписывать существующий файл: `shot.png` → `shot_2.png` → `shot_3.png`."""
    if not target.exists():
        return target
    n = 2
    while True:
        candidate = target.with_name(f"{target.stem}_{n}{target.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def slugify(text: str, limit: int = 60) -> str:
    """Заголовок окна → безопасное имя файла (`PixForge — DeepSeek` → `PixForge_DeepSeek`)."""
    cleaned = "".join("_" if (ch in BAD_NAME_CHARS or ord(ch) < 32) else ch for ch in text)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    cleaned = re.sub(r"_{2,}", "_", cleaned).strip("._-")
    cleaned = cleaned[:limit].rstrip("._-")
    return cleaned or "window"


def describe(window: object) -> str:
    """Одна строка про окно: хэндл, pid, размер, класс и заголовок."""
    left, top, right, bottom = window.rect  # type: ignore[attr-defined]
    return (
        f"0x{window.hwnd:X}  pid={window.pid}  {right - left}x{bottom - top}  "
        f"class «{window.class_name}»  «{window.title}»"  # type: ignore[attr-defined]
    )


def filter_text(args: argparse.Namespace) -> str:
    """Что именно искали — для сообщения об ошибке."""
    parts = []
    if args.title:
        parts.append(f"заголовок={args.title!r}")
    if args.class_name:
        parts.append(f"класс={args.class_name!r}")
    if args.pid:
        parts.append(f"pid={args.pid}")
    if args.hwnd:
        parts.append(f"hwnd={args.hwnd}")
    return ", ".join(parts) or "(фильтр не задан)"


def build_target(args: argparse.Namespace, root: Path, window: object) -> Path:
    """Итоговый путь файла внутри папки для снимков."""
    if args.dir:
        out_dir = Path(args.dir).expanduser()
    elif os.environ.get("SCREENSHOT_DIR"):
        out_dir = Path(os.environ["SCREENSHOT_DIR"]).expanduser()
    else:
        out_dir = root / "screenshots"
    if not out_dir.is_absolute():
        out_dir = Path.cwd() / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.out:
        name = Path(args.out).name
        if not Path(name).suffix:
            name += ".png"
        return unique_path(out_dir / name)

    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    title = getattr(window, "title", "") or "window"
    return unique_path(out_dir / f"{slugify(title)}_{stamp}.png")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Снимок одного окна программы в папку screenshots/ (Win32 PrintWindow).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("title", nargs="?",
                        help="часть заголовка окна (регистр не важен)")
    parser.add_argument("--class-name",
                        help="класс окна Win32 вместо заголовка, напр. Chrome_WidgetWin_1")
    parser.add_argument("--pid", type=int, help="снять окно процесса с этим PID")
    parser.add_argument("--hwnd", help="снять окно по хэндлу: 0x1A2B или 6699")
    parser.add_argument("--match", choices=("substring", "exact", "glob", "regex"),
                        default="substring", help="как сравнивать заголовок с названием")
    parser.add_argument("--first", action="store_true",
                        help="взять первое подходящее окно, а не самое большое из подходящих")
    parser.add_argument("--timeout", type=float, default=3.0, metavar="СЕК",
                        help="сколько ждать появления окна")
    parser.add_argument("--delay", type=float, default=0.0, metavar="СЕК",
                        help="подождать перед снимком (окно успеет перерисоваться)")
    parser.add_argument("--client", action="store_true",
                        help="только клиентская область: без заголовка окна и рамки")
    parser.add_argument("--no-crop-to-frame", dest="crop_to_frame", action="store_false",
                        help="не срезать невидимую рамку изменения размера (Win10/11)")
    parser.add_argument("--no-full-content", dest="full_content", action="store_false",
                        help="не передавать PW_RENDERFULLCONTENT (для окон, которые с ним чёрные)")
    parser.add_argument("--fallback", choices=FALLBACKS, default="bitblt",
                        help="что делать, если PrintWindow не сработал")
    parser.add_argument("--restore", action="store_true",
                        help="развернуть свёрнутое окно перед снимком (без активации); "
                             "пауза на перерисовку добавляется сама")
    parser.add_argument("--max-width", type=int, metavar="ПИКС",
                        help="уменьшить снимок до этой ширины (нужен Pillow)")
    parser.add_argument("--dir", help="папка для снимков (по умолчанию <корень проекта>/screenshots)")
    parser.add_argument("--out", help="имя файла без пути; расширения нет — добавится .png")
    parser.add_argument("--list", action="store_true",
                        help="только показать подходящие окна и выйти (узнать точный заголовок)")
    parser.add_argument("--include-hidden", action="store_true",
                        help="с --list показывать и невидимые окна")
    return parser.parse_args(argv)


def show_windows(lib: object, args: argparse.Namespace) -> int:
    """Режим --list: перечислить окна, подходящие под фильтры."""
    visible_only = not args.include_hidden
    if args.title or args.class_name or args.pid:
        windows = lib.find_windows(  # type: ignore[attr-defined]
            title=args.title,
            class_name=args.class_name,
            pid=args.pid,
            match=args.match,
            visible_only=visible_only,
        )
    else:
        # find_windows() без фильтров бросает ValueError — берём весь список
        # и выбрасываем служебные окна без заголовка (трей, тени, невидимые рамки).
        windows = [w for w in lib.list_windows(visible_only=visible_only)  # type: ignore[attr-defined]
                   if w.title.strip()]

    if args.hwnd:
        hwnd = int(str(args.hwnd), 0)
        windows = [w for w in windows if w.hwnd == hwnd]

    if not windows:
        print("[ОШИБКА] Подходящих окон нет.", file=sys.stderr)
        print("Подсказка: запустите просто `--list` и посмотрите точные заголовки.",
              file=sys.stderr)
        return 1
    print(f"Найдено окон: {len(windows)}")
    for window in windows:
        print("  " + describe(window))
    return 0


def resolve_window(lib: object, args: argparse.Namespace) -> object:
    """Найти окно по фильтрам. Возвращает WindowInfo (или числовой хэндл для --hwnd)."""
    if args.hwnd:
        hwnd = int(str(args.hwnd), 0)
        for window in lib.list_windows(visible_only=False):  # type: ignore[attr-defined]
            if window.hwnd == hwnd:
                return window
        return hwnd  # окно без WindowInfo: заголовка для имени файла не будет

    return lib.find_window(  # type: ignore[attr-defined]
        title=args.title,
        class_name=args.class_name,
        pid=args.pid,
        match=args.match,
        prefer_largest=not args.first,
        timeout=args.timeout,
    )


def save_capture(capture: object, target: Path, max_width: int | None) -> tuple[int, int]:
    """Сохранить снимок; при `--max-width` уменьшить через Pillow. Вернуть (ширина, высота)."""
    width = capture.width  # type: ignore[attr-defined]
    height = capture.height  # type: ignore[attr-defined]

    if not max_width or width <= max_width:
        capture.save(target)  # type: ignore[attr-defined]
        return width, height

    try:
        from PIL import Image
    except ImportError:
        print(
            f"[ВНИМАНИЕ] Pillow не установлен — --max-width {max_width} пропущен, "
            "снимок сохранён в исходном размере. "
            "Установить: py -3 -m pip install pillow",
            file=sys.stderr,
        )
        capture.save(target)  # type: ignore[attr-defined]
        return width, height

    new_height = max(1, round(height * max_width / width))
    image = capture.to_pil()  # type: ignore[attr-defined]
    image.resize((max_width, new_height), Image.LANCZOS).save(target, "PNG")
    return max_width, new_height


def blank_hints(args: argparse.Namespace) -> str:
    """Подсказки для случая «снимок одноцветный»."""
    hints: list[str] = []
    if args.full_content:
        hints.append("добавьте --no-full-content")
    if args.fallback != "screen":
        hints.append("добавьте --fallback screen")
    if not args.restore:
        hints.append("добавьте --restore (если окно свёрнуто)")
    hints.append("проверьте, что окно не перекрыто другим окном")
    return "; ".join(hints)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        import uppercut_windows_window_capture as lib
    except ImportError:
        print(f"[ОШИБКА] Не найден пакет {PACKAGE}.", file=sys.stderr)
        print(f"Установить: py -3 -m pip install {PACKAGE}", file=sys.stderr)
        return 2

    if not (args.title or args.class_name or args.pid or args.hwnd) and not args.list:
        print("[ОШИБКА] Не указано окно: нужен заголовок или --class-name / --pid / --hwnd.",
              file=sys.stderr)
        print("Подсказка: `--list` покажет все окна — из него видно точный заголовок.",
              file=sys.stderr)
        return 1

    try:
        lib.enable_dpi_awareness()
    except lib.WindowCaptureError:  # не Windows или уже включено — работе не мешает
        pass

    if args.list:
        return show_windows(lib, args)

    try:
        window = resolve_window(lib, args)
    except lib.WindowNotFoundError:
        print(f"[ОШИБКА] Окно не найдено за {args.timeout:g} с: {filter_text(args)}",
              file=sys.stderr)
        print("Подсказка: `--list` покажет все окна; проверьте заголовок; "
              "увеличьте --timeout, если программа ещё запускается.", file=sys.stderr)
        return 1
    except lib.WindowCaptureError as exc:
        print(f"[ОШИБКА] {exc}", file=sys.stderr)
        return 1

    if isinstance(window, int):
        print(f"Окно: hwnd 0x{window:X}")
    else:
        print(f"Окно: {describe(window)}")

    root = project_root(Path(__file__))
    target = build_target(args, root, window)

    capture_kwargs = {
        "client_only": args.client,
        "fallback": args.fallback,
        "full_content": args.full_content,
        "crop_to_frame": args.crop_to_frame,
    }

    try:
        if args.restore:
            # Первый вызов только разворачивает окно; снимок с него чёрный,
            # поэтому ждём перерисовку и снимаем отдельно.
            try:
                lib.capture_window(window, restore=True, **capture_kwargs)
            except lib.WindowCaptureError:
                pass  # ниже обычный снимок и его диагностика
            pause = args.delay if args.delay > 0 else RESTORE_PAUSE
            print(f"Окно развёрнуто — пауза {pause:g} с, пока перерисуется…")
            time.sleep(pause)
        elif args.delay > 0:
            print(f"Пауза {args.delay:g} с — окно успеет перерисоваться…")
            time.sleep(args.delay)

        capture = lib.capture_window(window, **capture_kwargs)
    except lib.CaptureFailedError as exc:
        print(f"[ОШИБКА] Снимок не удался: {exc}", file=sys.stderr)
        print(f"Подсказка: {blank_hints(args)}.", file=sys.stderr)
        return 1
    except lib.UnsupportedPlatformError as exc:
        print(f"[ОШИБКА] {exc} — скрипт работает только на Windows.", file=sys.stderr)
        return 1
    except lib.WindowCaptureError as exc:
        print(f"[ОШИБКА] {exc}", file=sys.stderr)
        return 1

    blank = capture.is_blank()
    if blank:
        print("[ВНИМАНИЕ] Снимок одноцветный: окно, похоже, не отрисовалось.",
              file=sys.stderr)
        print(f"Подсказка: {blank_hints(args)}.", file=sys.stderr)

    width, height = save_capture(capture, target, args.max_width)
    size = target.stat().st_size
    print(f"OK: {width}x{height}, {size:,} байт".replace(",", " "))
    print(f"Файл: {target}")
    return 3 if blank else 0


if __name__ == "__main__":
    sys.exit(main())
