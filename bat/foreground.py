# -*- coding: utf-8 -*-
"""Полноэкранный режим: игра, видео или презентация на переднем плане.

Зачем: пока пользователь смотрит фильм или играет, летающая мышь мешает.
Виджет это замечает и тихо прячется, а когда полноэкранное окно закрывается —
возвращается сам.

Определяем без хуков и без новых зависимостей: раз в полсекунды смотрим
переднее окно (`GetForegroundWindow`), его прямоугольник и прямоугольник
монитора (`MonitorFromWindow` + `GetMonitorInfoW`). Окно считается
полноэкранным, если его прямоугольник накрывает монитор целиком — это
отсекает обычные развёрнутые окна (панель задач остаётся видна).
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from bat.log import get_logger

log = get_logger()

user32 = ctypes.WinDLL("user32", use_last_error=True)

MONITOR_DEFAULTTONEAREST = 2
TOLERANCE = 2                 # px: окна «в полный экран» иногда на 1 px недотягивают

# окна оболочки Windows, которые тоже накрывают весь монитор — их не считаем
_SHELL_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "MultitaskingViewFrame", "ForegroundStaging", "#32769",
}


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetForegroundWindow.argtypes = []

user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR

user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL


def covers_monitor(window: tuple[int, int, int, int],
                   monitor: tuple[int, int, int, int],
                   tolerance: int = TOLERANCE) -> bool:
    """Накрывает ли окно `window` монитор `monitor` целиком (чистая функция).

    Прямоугольники — `(left, top, right, bottom)`. Развёрнутое окно с видимой
    панелью задач не накрывает монитор, поэтому полноэкранным не считается.
    """
    w_left, w_top, w_right, w_bottom = window
    m_left, m_top, m_right, m_bottom = monitor
    if w_right - w_left <= 0 or w_bottom - w_top <= 0:
        return False
    return (
        w_left <= m_left + tolerance
        and w_top <= m_top + tolerance
        and w_right >= m_right - tolerance
        and w_bottom >= m_bottom - tolerance
    )


def foreground_window() -> int:
    """HWND окна на переднем плане (0 — если такого нет)."""
    hwnd = user32.GetForegroundWindow()
    return int(hwnd or 0)


def window_class(hwnd: int) -> str:
    """Имя класса окна — так отсекаем рабочий стол и панель задач."""
    buffer = ctypes.create_unicode_buffer(256)
    if user32.GetClassNameW(hwnd, buffer, len(buffer)) <= 0:
        return ""
    return buffer.value


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    box = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(box)):
        return None
    return box.left, box.top, box.right, box.bottom


def monitor_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Прямоугольник монитора, на котором стоит окно."""
    handle = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not handle:
        return None
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(handle, ctypes.byref(info)):
        return None
    box = info.rcMonitor
    return box.left, box.top, box.right, box.bottom


def is_fullscreen_window(hwnd: int) -> bool:
    """Полноэкранное ли окно `hwnd` (окна оболочки и нули — нет)."""
    if not hwnd:
        return False
    if window_class(hwnd) in _SHELL_CLASSES:
        return False
    rect = window_rect(hwnd)
    monitor = monitor_rect(hwnd)
    if rect is None or monitor is None:
        return False
    return covers_monitor(rect, monitor)


class FullscreenWatcher:
    """Опрашивает передний план раз в `interval` секунд (не каждый кадр)."""

    def __init__(self, interval: float = 0.5) -> None:
        self.interval = float(interval)
        self._next_poll = 0.0
        self._state = False
        self._hwnd = 0

    @property
    def state(self) -> bool:
        """Последний известный ответ: True — сейчас полный экран."""
        return self._state

    def poll(self, now: float | None = None) -> bool:
        """Возвращает текущее состояние; Win32 трогает не чаще `interval`."""
        moment = time.perf_counter() if now is None else float(now)
        if moment < self._next_poll:
            return self._state
        self._next_poll = moment + self.interval

        try:
            hwnd = foreground_window()
            fullscreen = is_fullscreen_window(hwnd)
        except OSError as exc:  # Win32 подвёл — считаем, что полного экрана нет
            log.warning("не удалось проверить передний план: %s", exc)
            hwnd, fullscreen = 0, False

        if fullscreen != self._state:
            self._state = fullscreen
            self._hwnd = hwnd
            log.info(
                "передний план: %s",
                f"полный экран ({window_class(hwnd) or 'окно'})"
                if fullscreen else "обычные окна",
            )
        return self._state

    def reset(self) -> None:
        """Сбросить кэш (после показа/скрытия виджета)."""
        self._next_poll = 0.0
