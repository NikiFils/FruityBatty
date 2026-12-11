# -*- coding: utf-8 -*-
"""Логирование в файл (у `.pyw`/собранного `.exe` нет консоли).

Файл: `%LOCALAPPDATA%\\BatWidget\\bat.log`. Если `LOCALAPPDATA` нет — папка
`logs\\` рядом с проектом.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from bat import config

_LOGGER_NAME = "bat"
_configured = False


def default_log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    folder = Path(base) / config.LOG_DIR_NAME if base else config.PROJECT_ROOT / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "bat.log"


def setup_log(log_path: Path | None = None, verbose: bool = False) -> Path:
    """Создаёт (один раз) файловый логгер и возвращает путь к файлу лога."""
    global _configured
    path = Path(log_path) if log_path else default_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(_LOGGER_NAME)
    if not _configured:
        logger.setLevel(logging.DEBUG)
        handler = logging.FileHandler(path, mode="w", encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        logger.propagate = False
        _configured = True

    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.info("log file: %s", path)
    return path


def get_logger() -> logging.Logger:
    return logging.getLogger(_LOGGER_NAME)
