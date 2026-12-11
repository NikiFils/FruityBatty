# -*- coding: utf-8 -*-
"""Точка входа FruityBatty — летающий питомец поверх рабочего стола.

Запуск (без окна консоли — файл `.pyw`):
    py -3.15 main.pyw
    py -3.15 main.pyw --self-test      # проверка прозрачного окна
    py -3.15 main.pyw --duration 10    # поработать 10 секунд и выйти
    py -3.15 main.pyw --settings       # сразу открыть окно настроек
    py -3.15 main.pyw --no-tray        # без иконки в трее
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat.log import get_logger, setup_log  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FruityBatty: летучая мышь летает по рабочему столу, ест яблоки и реагирует на курсор.",
    )
    parser.add_argument(
        "--duration", type=float, default=None, metavar="СЕК",
        help="выйти через N секунд (для проверки)",
    )
    parser.add_argument(
        "--self-test", action="store_true",
        help="проверить прозрачное окно, кадр и перемещение — и выйти",
    )
    parser.add_argument("--seed", type=int, default=None, help="фиксированное зерно случайности")
    parser.add_argument(
        "--satiety", type=int, default=None, metavar="0..5",
        help="стартовая сытость: 0 — сразу идёт за яблоком, 5 — сытая",
    )
    parser.add_argument("--verbose", action="store_true", help="подробный лог")
    parser.add_argument("--log", default=None, metavar="ПУТЬ", help="куда писать лог")
    parser.add_argument(
        "--no-tray", action="store_true",
        help="не ставить иконку в системный трей",
    )
    parser.add_argument(
        "--settings", action="store_true",
        help="сразу открыть окно настроек",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    log_file = setup_log(Path(args.log) if args.log else None, args.verbose)
    log = get_logger()
    log.info("вход: %s", " ".join(sys.argv[1:]) or "(без аргументов)")

    from bat.loop import App  # импорт после настройки лога

    app = App(
        duration=args.duration,
        seed=args.seed,
        satiety=args.satiety,
        tray=not args.no_tray,
        open_settings=args.settings,
    )
    if args.self_test:
        code = app.self_test()
    else:
        code = app.run()
    log.info("лог: %s", log_file)
    return code


if __name__ == "__main__":
    try:
        exit_code = main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - у .pyw нет консоли, ошибку видно только в логе
        setup_log()
        get_logger().exception("критическая ошибка")
        exit_code = 1
    sys.exit(exit_code)
