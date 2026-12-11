# -*- coding: utf-8 -*-
"""Снимок экрана → папка `screenshots/`.

Запасной вариант, когда в Cline не подключён MCP-сервер `remote-pc-mcp`
(см. README, раздел «Скриншоты для GitHub»). Работает на Pillow (ImageGrab)
и не требует ничего, кроме самого Pillow.

Примеры::

    py -3 _github-kit\\screenshot.py
    py -3 _github-kit\\screenshot.py --delay 3 --all-monitors
    py -3 _github-kit\\screenshot.py --region 0 0 1280 720 --out ui_before
    py -3 _github-kit\\screenshot.py --monitor 2 --dir screenshots

Путь к папке: `--dir` → переменная `SCREENSHOT_DIR` → `<корень проекта>/screenshots`.
Корень проекта — папка, внутри которой лежит `_github-kit`.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path


def project_root(script_path: Path) -> Path:
    """Корень проекта: родитель папки `_github-kit`, иначе папка скрипта."""
    kit_dir = script_path.resolve().parent
    if kit_dir.parent.name and kit_dir.name.startswith("_"):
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


def monitor_rects() -> list[tuple[int, int, int, int]]:
    """Прямоугольники мониторов (left, top, right, bottom) в координатах экрана.

    Первым идёт основной монитор. Только Windows: считается через WinAPI,
    потому что Pillow не умеет перечислять мониторы.
    """
    if sys.platform != "win32":
        raise RuntimeError("выбор монитора реализован только для Windows")

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[tuple[tuple[int, int, int, int], bool]] = []
    primary = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)  # MONITOR_DEFAULTTOPRIMARY

    enum_proc = ctypes.WINFUNCTYPE(
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.RECT),
        ctypes.c_void_p,
    )

    def callback(hmonitor, hdc, lprect, lparam):  # noqa: ANN001 - сигнатура WinAPI
        rect = lprect.contents
        box = (rect.left, rect.top, rect.right, rect.bottom)
        found.append((box, hmonitor == primary))
        return 1

    user32.EnumDisplayMonitors(None, None, enum_proc(callback), 0)
    found.sort(key=lambda item: (not item[1], item[0][0], item[0][1]))
    return [box for box, _is_primary in found]


def virtual_origin() -> tuple[int, int]:
    """Левый верхний угол объединённого рабочего стола (может быть отрицательным)."""
    import ctypes

    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)  # SM_X/YVIRTUALSCREEN


def build_target(args: argparse.Namespace, root: Path) -> Path:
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
    suffix = "_all" if args.all_monitors else ""
    return unique_path(out_dir / f"shot_{stamp}{suffix}.png")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Снимок экрана в папку screenshots/ (Pillow, ImageGrab).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--dir", help="папка для снимков (по умолчанию <корень проекта>/screenshots)")
    parser.add_argument("--out", help="имя файла без пути; расширения нет — добавится .png")
    parser.add_argument("--delay", type=float, default=0.0, metavar="СЕК",
                        help="подождать перед снимком (успеть открыть окно)")
    parser.add_argument("--all-monitors", action="store_true",
                        help="снять все мониторы одним изображением")
    parser.add_argument("--monitor", type=int, default=None, metavar="N",
                        help="снять только монитор номер N (1 — основной)")
    parser.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "Ш", "В"),
                        help="прямоугольник области: левый верхний угол и размеры")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        from PIL import ImageGrab
    except ImportError:
        print("[ОШИБКА] Не найден Pillow. Установить: py -3 -m pip install pillow", file=sys.stderr)
        return 2

    root = project_root(Path(__file__))
    target = build_target(args, root)

    if args.delay > 0:
        print(f"Пауза {args.delay:g} с — переключитесь на нужное окно…")
        time.sleep(args.delay)

    bbox = tuple(args.region) if args.region else None
    try:
        if args.monitor is not None:
            screens = monitor_rects()
            index = args.monitor - 1
            if not 0 <= index < len(screens):
                raise RuntimeError(f"монитора {args.monitor} нет, доступно: {len(screens)}")
            image = ImageGrab.grab(all_screens=True)
            vx, vy = virtual_origin()
            left, top, right, bottom = screens[index]
            image = image.crop((left - vx, top - vy, right - vx, bottom - vy))
        else:
            image = ImageGrab.grab(bbox=bbox, all_screens=args.all_monitors)
    except Exception as exc:  # noqa: BLE001 - причина важнее типа
        print(f"[ОШИБКА] Снимок не удался: {exc}", file=sys.stderr)
        print(
            "Подсказка: нужен активный рабочий стол Windows (не сессия службы). "
            "Если мониторов несколько — проверьте номера: --monitor 1, 2, …",
            file=sys.stderr,
        )
        return 1

    image.save(target, "PNG")
    size = target.stat().st_size
    print(f"OK: {image.width}x{image.height}, {size:,} байт".replace(",", " "))
    print(f"Файл: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
