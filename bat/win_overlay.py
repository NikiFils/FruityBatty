# -*- coding: utf-8 -*-
"""Слой Win32: прозрачное окно с истинным альфа-каналом, курсор, границы экрана.

Почему так: у окна нет рамки и нет фона — картинку задаёт DIB-секция, которую
отдаёт `UpdateLayeredWindow` (premultiplied BGRA, 32 бита на пиксель). Стили
`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE` дают
прозрачность, клик-сквозь, отсутствие окна в Alt+Tab и запрет забирать фокус.

Одно окно — один спрайт (мышь или яблоко): обновлять маленькое окно 96x96 в
разы дешевле, чем перерисовывать весь рабочий стол.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# --- стили окон ---
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000
GWL_EXSTYLE = -20

HWND_TOPMOST = wintypes.HWND(-1)

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4

# --- мышь и попадание по прозрачным пикселям (задача 22) ---
WM_NCHITTEST = 0x0084
WM_LBUTTONDOWN = 0x0201
HTCLIENT = 1
HTTRANSPARENT = -1
ALPHA_HIT = 8              # альфа больше этого = «попал по мышке», иначе клик мимо

# --- UpdateLayeredWindow ---
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
BI_RGB = 0
DIB_RGB_COLORS = 0

# --- системные метрики виртуального экрана ---
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
SM_CYSCREEN = 1

SPI_GETWORKAREA = 0x0030

# --- сообщения и горячие клавиши ---
PM_REMOVE = 0x0001
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002

VK_B = 0x42
VK_H = 0x48
VK_Q = 0x51
VK_S = 0x53


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


# --------------------------------------------------------------------------- #
#  Прототипы WinAPI: без argtypes/restype 64-битные HANDLE обрезаются до int
# --------------------------------------------------------------------------- #
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.DWORD,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL

user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL

user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL

user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL

user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
]
user32.PeekMessageW.restype = wintypes.BOOL

user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wintypes.LONG

user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
user32.SetWindowLongW.restype = wintypes.LONG

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT
]
user32.SystemParametersInfoW.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC

gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP

gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ

gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL

gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

_CLASS_NAME = "BatWidgetLayer"
_class_registered = False
_screen_dc: wintypes.HDC | None = None

# окна по HWND: нужны оконной процедуре, чтобы понять, куда пришёл клик
_windows: dict[int, "LayerWindow"] = {}
_clicks: list[str] = []          # имена окон, по которым щёлкнули
_clicks_lock = None


def _click_lock():
    """Ленивый `threading.Lock` (модуль должен импортироваться без потоков)."""
    global _clicks_lock
    if _clicks_lock is None:
        import threading

        _clicks_lock = threading.Lock()
    return _clicks_lock


def take_clicks() -> list[str]:
    """Забирает накопленные клики по окнам (имена окон) и очищает очередь.

    Задача 22: окно мыши по умолчанию клик-сквозное, поэтому клики приходят
    только когда пользователь включил «погладить кликом» в настройках.
    """
    with _click_lock():
        clicks = list(_clicks)
        _clicks.clear()
    return clicks


def _record_click(hwnd) -> None:
    """Запоминает клик по окну (имя окна, а не HWND — так удобнее читать лог)."""
    window = _windows.get(int(hwnd or 0))
    if window is None:
        return
    with _click_lock():
        _clicks.append(window.title)


def _hit_test(window: "LayerWindow", lparam: int) -> int:
    """`HTCLIENT`, если под курсором непрозрачный пиксель, иначе `HTTRANSPARENT`.

    Так кликабельная мышь не мешает нажимать то, что лежит рядом: прозрачные
    пиксели её окна пропускают клик дальше (задача 22).
    """
    screen_x = ctypes.c_short(lparam & 0xFFFF).value
    screen_y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
    return HTCLIENT if window.hits(screen_x, screen_y) else HTTRANSPARENT


def _window_proc(hwnd, msg, wparam, lparam):
    """Своё поведение есть только у кликабельных окон, остальное — DefWindowProc."""
    if msg == WM_LBUTTONDOWN:
        _record_click(hwnd)
        return 0
    if msg == WM_NCHITTEST:
        window = _windows.get(int(hwnd or 0))
        if window is not None and window.clickable:
            return _hit_test(window, int(lparam))
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


# ссылку на колбэк надо держать: иначе сборщик мусора убьёт его вместе с окном
_window_proc_ref = WNDPROC(_window_proc)


def enable_dpi_awareness() -> str:
    """Включает DPI-awareness, чтобы координаты курсора и окон совпадали с пикселями."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return "shcore:per-monitor"
    except Exception:  # noqa: BLE001 - на старых системах shcore нет
        pass
    try:
        user32.SetProcessDPIAware()
        return "user32:system"
    except Exception:  # noqa: BLE001
        return "none"


def screen_dc() -> wintypes.HDC:
    """DC всего экрана (кэшируется на всё время работы)."""
    global _screen_dc
    if _screen_dc is None:
        _screen_dc = user32.GetDC(None)
    return _screen_dc


def virtual_screen_rect() -> tuple[int, int, int, int]:
    """Границы объединённого рабочего стола: (left, top, right, bottom).

    `left`/`top` бывают отрицательными, если монитор стоит слева или сверху от
    основного.
    """
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if width <= 0 or height <= 0:  # страховка
        width = user32.GetSystemMetrics(0)
        height = user32.GetSystemMetrics(1)
        left, top = 0, 0
    return left, top, left + width, top + height


def cursor_position() -> tuple[int, int]:
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return (0, 0)
    return (point.x, point.y)


def taskbar_height(fallback: int = 52) -> int:
    """Высота панели задач внизу основного экрана, px (задача 22).

    Нужна, чтобы еловая ветвь в теме «Новый год» встала **впритык** к панели
    задач: не накрывала её и не оставляла зазор. Считаем по рабочей области
    (`SPI_GETWORKAREA`): высота экрана минус низ рабочей области. Если Windows
    не ответила, пробуем окно панели `Shell_TrayWnd`, а в крайнем случае —
    `fallback` (прежняя константа `TASKBAR_RESERVE`).
    """
    try:
        area = RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0):
            screen_bottom = user32.GetSystemMetrics(SM_CYSCREEN)
            gap = int(screen_bottom) - int(area.bottom)
            if 0 < gap < screen_bottom // 2:
                return gap
    except OSError:
        pass
    try:
        hwnd = user32.FindWindowW("Shell_TrayWnd", None)
        if hwnd:
            box = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(box)):
                height = int(box.bottom) - int(box.top)
                if 0 < height < user32.GetSystemMetrics(SM_CYSCREEN) // 2:
                    return height
    except OSError:
        pass
    return int(fallback)


def _register_class() -> None:
    global _class_registered
    if _class_registered:
        return
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = 0
    wc.lpfnWndProc = _window_proc_ref
    wc.hInstance = kernel32.GetModuleHandleW(None)
    wc.lpszClassName = _CLASS_NAME
    if not user32.RegisterClassExW(ctypes.byref(wc)):
        err = ctypes.get_last_error()
        if err not in (0, 1410):  # 1410 = класс уже зарегистрирован
            raise OSError(f"RegisterClassExW failed: {err}")
    _class_registered = True


class LayerWindow:
    """Окно-спрайт: прозрачное, поверх всех, клик-сквозь, без рамки и заголовка."""

    def __init__(self, title: str, width: int, height: int) -> None:
        self.title = title
        self.width = int(width)
        self.height = int(height)
        self.hwnd: wintypes.HWND | None = None
        self.visible = False
        self.position: tuple[int, int] | None = None
        self._mem_dc: wintypes.HDC | None = None
        self._bitmap: wintypes.HBITMAP | None = None
        self._bits = ctypes.c_void_p()
        self._blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        # клики: по умолчанию окно клик-сквозное, маска альфы нужна для
        # проверки «попал по картинке или мимо» (задача 22)
        self.clickable = False
        self._mask: bytes | None = None

    # -- создание и удаление ------------------------------------------------
    def create(self) -> None:
        _register_class()
        ex_style = (
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
            | WS_EX_TOPMOST | WS_EX_NOACTIVATE
        )
        self.hwnd = user32.CreateWindowExW(
            ex_style, _CLASS_NAME, self.title, WS_POPUP,
            0, 0, self.width, self.height,
            None, None, kernel32.GetModuleHandleW(None), None,
        )
        if not self.hwnd:
            raise OSError(f"CreateWindowExW failed: {ctypes.get_last_error()}")

        self._mem_dc = gdi32.CreateCompatibleDC(screen_dc())
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.width
        bmi.bmiHeader.biHeight = -self.height  # минус = строки сверху вниз
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self._bitmap = gdi32.CreateDIBSection(
            screen_dc(), ctypes.byref(bmi), DIB_RGB_COLORS,
            ctypes.byref(self._bits), None, 0,
        )
        if not self._bitmap or not self._bits:
            raise OSError(f"CreateDIBSection failed: {ctypes.get_last_error()}")
        gdi32.SelectObject(self._mem_dc, self._bitmap)
        _windows[int(self.hwnd)] = self

    def destroy(self) -> None:
        if self.hwnd:
            _windows.pop(int(self.hwnd), None)
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        if self._mem_dc:
            gdi32.DeleteDC(self._mem_dc)
            self._mem_dc = None
        if self._bitmap:
            gdi32.DeleteObject(self._bitmap)
            self._bitmap = None
        self.visible = False

    # -- отрисовка ----------------------------------------------------------
    def blit(self, pixels: bytes, x: int, y: int) -> None:
        """Заливает кадр (premultiplied BGRA) и ставит окно в точку (x, y)."""
        expected = self.width * self.height * 4
        if len(pixels) != expected:
            raise ValueError(
                f"кадр {len(pixels)} байт, окно ждёт {expected} "
                f"({self.width}x{self.height})"
            )
        ctypes.memmove(self._bits, pixels, expected)
        # маска альфы: без неё кликабельное окно перехватывало бы клики мимо мыши
        self._mask = bytes(pixels[3::4])

        dst = wintypes.POINT(int(x), int(y))
        src = wintypes.POINT(0, 0)
        size = SIZE(self.width, self.height)
        ok = user32.UpdateLayeredWindow(
            self.hwnd, screen_dc(), ctypes.byref(dst), ctypes.byref(size),
            self._mem_dc, ctypes.byref(src), 0, ctypes.byref(self._blend), ULW_ALPHA,
        )
        if not ok:
            raise OSError(f"UpdateLayeredWindow failed: {ctypes.get_last_error()}")
        self.position = (int(x), int(y))

    def move(self, x: int, y: int) -> None:
        """Сдвиг окна без перерисовки содержимого."""
        if self.position == (int(x), int(y)):
            return
        user32.SetWindowPos(
            self.hwnd, None, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOACTIVATE
        )
        self.position = (int(x), int(y))

    def show(self) -> None:
        if not self.visible:
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            self.visible = True

    def hide(self) -> None:
        if self.visible:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            self.visible = False

    def keep_on_top(self) -> None:
        user32.SetWindowPos(
            self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        )

    def place_below(self, other: "LayerWindow") -> None:
        """Ставит это окно под `other`: в Z-порядке оно идёт после него."""
        if self.hwnd and other.hwnd:
            user32.SetWindowPos(
                self.hwnd, other.hwnd, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )

    def rect(self) -> tuple[int, int, int, int]:
        box = RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(box))
        return box.left, box.top, box.right, box.bottom

    # -- клики (задача 22) ---------------------------------------------------
    def hits(self, screen_x: int, screen_y: int) -> bool:
        """Попал ли клик в видимый пиксель окна (по маске последнего кадра)."""
        mask = self._mask
        if mask is None or self.position is None:
            return True                       # нечего проверять — считаем попаданием
        local_x = int(screen_x) - self.position[0]
        local_y = int(screen_y) - self.position[1]
        if not (0 <= local_x < self.width and 0 <= local_y < self.height):
            return False
        return mask[local_y * self.width + local_x] > ALPHA_HIT

    def set_clickable(self, enabled: bool) -> None:
        """Снимает/возвращает `WS_EX_TRANSPARENT` — окно начинает ловить клики.

        Прозрачные пиксели при этом всё равно пропускают клик дальше: оконная
        процедура отвечает `HTTRANSPARENT` (см. `hits`).
        """
        self.clickable = bool(enabled)
        if not self.hwnd:
            return
        style = int(user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE))
        if self.clickable:
            style &= ~WS_EX_TRANSPARENT
        else:
            style |= WS_EX_TRANSPARENT
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style)


class MessagePump:
    """Неблокирующая обработка сообщений окон + глобальные горячие клавиши."""

    def __init__(self) -> None:
        self._msg = wintypes.MSG()
        self._hotkeys: dict[int, tuple[int, int]] = {}

    def register_hotkey(self, hotkey_id: int, mods: int, vk: int) -> bool:
        ok = bool(user32.RegisterHotKey(None, hotkey_id, mods, vk))
        if ok:
            self._hotkeys[hotkey_id] = (mods, vk)
        return ok

    def unregister_hotkeys(self) -> None:
        for hotkey_id in list(self._hotkeys):
            user32.UnregisterHotKey(None, hotkey_id)
        self._hotkeys.clear()

    def pump(self) -> list[int]:
        """Разбирает очередь сообщений; возвращает сработавшие hotkey-id."""
        fired: list[int] = []
        while user32.PeekMessageW(ctypes.byref(self._msg), None, 0, 0, PM_REMOVE):
            if self._msg.message == WM_HOTKEY:
                fired.append(int(self._msg.wParam))
            user32.TranslateMessage(ctypes.byref(self._msg))
            user32.DispatchMessageW(ctypes.byref(self._msg))
        return fired
