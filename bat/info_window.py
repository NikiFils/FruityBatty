# -*- coding: utf-8 -*-
"""Окна «О программе» и «Справка» — в том же стиле, что и окно настроек.

Тексты лежат в `bat\\info.py` (чистые данные), здесь только вёрстка:

* основной вид — `customtkinter`: тёмная «сливовая» тема, скруглённые карточки,
  прокручиваемая область с разделами, акцентные кнопки;
* если пакета нет — запасной `tkinter`/`ttk` с тем же стилем
  (`configure_ttk_style` из `bat\\settings_window.py`), без «системной серости».

Важное отличие от окна настроек: **закрытие этих окон ничего не закрывает** —
питомец продолжает летать, а само окно прячется (`withdraw`) и открывается
снова (`deiconify`). Диалога «Вы уверены?» здесь нет.

Как и окно настроек, каждое окно живёт в своём потоке со своим корнем Tk
(главный поток занят циклом виджета), корень создаётся и уничтожается в нём же.
Просьбы из трея («показать», «закрыть») передаются флагами и разбираются
таймером внутри потока окна — tkinter нельзя трогать из чужого потока.
"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Callable

from bat.info import InfoBlock
from bat.log import get_logger
from bat.settings_window import (
    COLORS, FONT_FAMILY, configure_ttk_style, load_customtkinter,
)

log = get_logger()

CONTENT_WIDTH = 540          # ширина области с разделами, px
CONTENT_HEIGHT = 420         # её высота: остальное — прокрутка
WRAP = 470                   # перенос длинных строк, px
CLOSE_TEXT = "Закрыть"
REQUEST_POLL_MS = 200        # как часто окно проверяет просьбы «показать», мс


def open_url(url: str) -> bool:
    """Открывает ссылку в браузере; ошибки только логируются."""
    if not url:
        return False
    try:
        opened = bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001 - браузера может не быть
        log.warning("не удалось открыть ссылку %s", url, exc_info=True)
        return False
    log.info("ссылка открыта: %s (%s)", url, "ок" if opened else "не подтверждено")
    return opened


class InfoWindow:
    """Окно «О программе» или «Справка»; одновременно открыто не больше одного.

    Задача 23 (финальная 1.0) — багофикс «окна больше не открываются»:

    * окно **не уничтожается** по крестику и кнопке «Закрыть», а прячется
      (`withdraw`), поэтому его можно показать снова (`deiconify`);
    * если пользователь свернул окно в панель задач (`iconic`), просьба
      показать его разворачивает — раньше оно оставалось висеть свёрнутым и
      казалось, что «ничего не открывается»;
    * любые просьбы из трея (`open()` / `close()`) только ставят флаг, а сам
      tkinter трогает таймер внутри потока окна: `open()` → `root.after(...)`.
    """

    def __init__(self, block: InfoBlock,
                 on_open_link: Callable[[str], object] | None = None) -> None:
        self.block = block
        self.on_open_link = on_open_link
        self.backend = "—"
        self._lock = threading.Lock()
        self._open = False
        self._root = None
        self._show_requested = False      # просьба показать окно из другого потока
        self._close_requested = False     # просьба закрыть по-настоящему
        self._poll_id = None

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._open

    def open(self) -> bool:
        """Просит показать окно; False — если оно уже живёт (тогда его развернут)."""
        with self._lock:
            if self._open:
                self._show_requested = True
                return False
            self._open = True
            self._show_requested = False
            self._close_requested = False
        threading.Thread(
            target=self._run, name=f"BatInfoWindow:{self.block.kind}", daemon=True
        ).start()
        return True

    def close(self) -> None:
        """Просит окно закрыться по-настоящему (выход из виджета)."""
        with self._lock:
            self._close_requested = True

    # -- поток окна ---------------------------------------------------------
    def _run(self) -> None:
        root = None
        try:
            ctk = load_customtkinter()
            if ctk is not None:
                root = self._try_ctk(ctk)
            if root is None:
                root = tk.Tk()
                self._build_ttk(root)
                self.backend = "ttk"
            root.mainloop()
        except tk.TclError:
            log.warning("окно «%s» не открылось (tkinter)", self.block.heading,
                        exc_info=True)
        except Exception:  # noqa: BLE001
            log.exception("ошибка в окне «%s»", self.block.heading)
        finally:
            self._cancel_timer()
            if root is not None:
                try:
                    root.destroy()
                except tk.TclError:
                    pass
            self._root = None
            with self._lock:
                self._open = False
                self._show_requested = False
                self._close_requested = False
            log.info("окно «%s» закрыто", self.block.heading)

    def _try_ctk(self, ctk):
        """Пробует `customtkinter`; при сбое возвращает None (окно на ttk)."""
        root = None
        try:
            root = ctk.CTk()
            self._build_ctk(root, ctk)
            self.backend = "customtkinter"
            return root
        except Exception:  # noqa: BLE001 - нет ресурсов темы/шрифтов и т. п.
            log.warning("customtkinter не построил окно «%s» — беру ttk",
                        self.block.heading, exc_info=True)
            if root is not None:
                try:
                    root.destroy()
                except Exception:  # noqa: BLE001
                    pass
            return None


    # -- вид на customtkinter -----------------------------------------------
    def _build_ctk(self, root, ctk) -> None:
        self._root = root
        block = self.block
        root.title(block.window_title)
        root.configure(fg_color=COLORS["bg"])
        root.resizable(False, False)
        root.attributes("-topmost", True)

        fonts = {
            "title": ctk.CTkFont(family=FONT_FAMILY, size=22, weight="bold"),
            "h2": ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            "body": ctk.CTkFont(family=FONT_FAMILY, size=12),
            "small": ctk.CTkFont(family=FONT_FAMILY, size=11),
        }

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(body, text=block.heading, font=fonts["title"],
                     text_color=COLORS["text"], anchor="w").pack(fill="x")
        ctk.CTkLabel(body, text=block.subtitle, font=fonts["small"],
                     text_color=COLORS["accent"], anchor="w").pack(fill="x", pady=(2, 0))

        scroll = ctk.CTkScrollableFrame(
            body, fg_color="transparent", width=CONTENT_WIDTH, height=CONTENT_HEIGHT,
            corner_radius=0, scrollbar_button_color=COLORS["track"],
            scrollbar_button_hover_color=COLORS["accent"],
        )
        scroll.pack(fill="both", expand=True, pady=(10, 0))
        for section in block.sections:
            self._ctk_section(scroll, ctk, fonts, section)

        self._ctk_buttons(body, ctk, fonts, root)
        if block.footer:
            ctk.CTkLabel(body, text=block.footer, font=fonts["small"], anchor="w",
                         justify="left", wraplength=CONTENT_WIDTH,
                         text_color=COLORS["muted"]).pack(fill="x", pady=(10, 0))

        root.protocol("WM_DELETE_WINDOW", lambda: self._hide(root))
        self._center(root)
        self._schedule_requests(root)
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        log.info("окно «%s» открыто (customtkinter)", block.heading)

    def _ctk_section(self, parent, ctk, fonts, section) -> None:
        """Одна карточка раздела: акцентный заголовок и строки списком."""
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=14)
        card.pack(fill="x", pady=(0, 10), padx=(0, 6))
        ctk.CTkLabel(card, text=section.title, font=fonts["h2"], anchor="w",
                     text_color=COLORS["accent"]).pack(fill="x", padx=16, pady=(12, 4))
        for index, line in enumerate(section.bullets()):
            last = index == len(section.lines) - 1
            ctk.CTkLabel(
                card, text=line, font=fonts["body"], anchor="w", justify="left",
                wraplength=WRAP, text_color=COLORS["text"],
            ).pack(fill="x", padx=16, pady=(0, 12 if last else 4))

    def _ctk_buttons(self, parent, ctk, fonts, root) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(12, 0))
        if self.block.link_url:
            ctk.CTkButton(
                row, text=self.block.link_title or "Открыть ссылку",
                command=self._open_link, width=150, height=38, corner_radius=12,
                font=fonts["h2"], fg_color=COLORS["accent"],
                hover_color=COLORS["accent_hover"], text_color=COLORS["on_accent"],
            ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            row, text=CLOSE_TEXT, command=lambda: self._hide(root), width=110,
            height=38, corner_radius=12, font=fonts["body"],
            fg_color=COLORS["card"], hover_color=COLORS["card_hover"],
            text_color=COLORS["muted"],
        ).pack(side="right")

    # -- запасной вид: tkinter/ttk ------------------------------------------
    def _build_ttk(self, root) -> None:
        self._root = root
        block = self.block
        root.title(block.window_title)
        root.configure(bg=COLORS["bg"])
        root.resizable(False, False)
        root.attributes("-topmost", True)
        configure_ttk_style(root)

        body = tk.Frame(root, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=18, pady=14)

        tk.Label(body, text=block.heading, bg=COLORS["bg"], fg=COLORS["text"],
                 font=(FONT_FAMILY, 16, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=block.subtitle, bg=COLORS["bg"], fg=COLORS["accent"],
                 font=(FONT_FAMILY, 9), anchor="w").pack(fill="x", pady=(2, 0))

        for section in block.sections:
            card = tk.Frame(body, bg=COLORS["card"], bd=0, highlightthickness=1,
                            highlightbackground=COLORS["track"])
            card.pack(fill="x", pady=(10, 0))
            tk.Label(card, text=section.title, bg=COLORS["card"],
                     fg=COLORS["accent"], font=(FONT_FAMILY, 11, "bold"),
                     anchor="w").pack(fill="x", padx=14, pady=(10, 2))
            for line in section.bullets():
                tk.Label(card, text=line, bg=COLORS["card"], fg=COLORS["text"],
                         font=(FONT_FAMILY, 9), anchor="w", justify="left",
                         wraplength=WRAP).pack(fill="x", padx=14, pady=(0, 3))
            tk.Frame(card, bg=COLORS["card"], height=6).pack(fill="x")

        row = tk.Frame(body, bg=COLORS["bg"])
        row.pack(fill="x", pady=(12, 0))
        if block.link_url:
            ttk.Button(row, text=block.link_title or "Открыть ссылку",
                       command=self._open_link, style="Ghost.TButton").pack(
                side="left", padx=(0, 8))
        ttk.Button(row, text=CLOSE_TEXT, command=lambda: self._hide(root),
                   style="Soft.TButton").pack(side="right")

        if block.footer:
            tk.Label(body, text=block.footer, bg=COLORS["bg"], fg=COLORS["muted"],
                     font=(FONT_FAMILY, 9), anchor="w", justify="left",
                     wraplength=CONTENT_WIDTH).pack(fill="x", pady=(10, 0))

        root.protocol("WM_DELETE_WINDOW", lambda: self._hide(root))
        self._center(root)
        self._schedule_requests(root)
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        log.info("окно «%s» открыто (ttk)", block.heading)

    # -- действия -----------------------------------------------------------
    def _open_link(self) -> None:
        """Кнопка «Открыть GitHub» (или колбэк из `App`)."""
        url = self.block.link_url
        if self.on_open_link is not None:
            try:
                self.on_open_link(url)
                return
            except Exception:  # noqa: BLE001 - окно не должно падать
                log.exception("ссылка не открылась через приложение")
        open_url(url)

    def _hide(self, root) -> None:
        """Крестик и кнопка «Закрыть»: окно **прячется**, а не уничтожается.

        Задача 23: пока окно уничтожалось, после «Свернуть» его уже нельзя было
        открыть заново. Теперь `withdraw()` убирает его с экрана, а `open()`
        возвращает через `deiconify()`; питомец при этом летает дальше.
        """
        try:
            root.withdraw()
        except tk.TclError:
            pass
        log.info("окно «%s» спрятано", self.block.heading)

    def _process_requests(self) -> None:
        """Выполняет просьбы «показать/закрыть», поданные из другого потока.

        tkinter нельзя трогать из чужого потока, поэтому `open()` и `close()`
        только ставят флаг, а разбирает его таймер внутри потока окна
        (`root.after`) — в том числе после сворачивания в панель задач.
        """
        root = self._root
        if root is None:
            return
        with self._lock:
            show, close = self._show_requested, self._close_requested
            self._show_requested = self._close_requested = False
        try:
            if close:
                self._cancel_timer()
                root.destroy()
                return
            if not show:
                return
            if root.state() in ("withdrawn", "iconic"):
                root.deiconify()
            root.attributes("-topmost", True)
            root.lift()
            try:
                root.focus_force()
            except tk.TclError:
                pass
            log.info("окно «%s» снова на экране", self.block.heading)
        except tk.TclError:
            pass

    def _schedule_requests(self, root) -> None:
        """Ставит таймер, который разбирает просьбы других потоков."""
        def poll() -> None:
            try:
                self._process_requests()
                self._poll_id = root.after(REQUEST_POLL_MS, poll)
            except tk.TclError:
                self._poll_id = None

        try:
            self._poll_id = root.after(REQUEST_POLL_MS, poll)
        except tk.TclError:
            self._poll_id = None

    def _cancel_timer(self) -> None:
        """Снимает таймер окна перед `destroy()` (иначе Tk ругается после)."""
        timer, self._poll_id = self._poll_id, None
        root = self._root
        if timer is None or root is None:
            return
        try:
            root.after_cancel(timer)
        except tk.TclError:
            pass

    # -- геометрия ----------------------------------------------------------
    def _center(self, root) -> None:
        """Ставит окно по центру и не даёт ему вылезти за экран."""
        root.update_idletasks()
        width = max(root.winfo_width(), root.winfo_reqwidth())
        height = max(root.winfo_height(), root.winfo_reqheight())
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        width = min(width, max(360, screen_w - 80))
        height = min(height, max(360, screen_h - 120))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        root.geometry(f"{width}x{height}+{x}+{y}")
        log.info("окно «%s»: %dx%d в точке (%d, %d)",
                 self.block.heading, width, height, x, y)


def about_window(on_open_link: Callable[[str], object] | None = None) -> InfoWindow:
    """Готовое окно «О программе» (тексты — из `bat\\info.about_block`)."""
    from bat.info import about_block

    return InfoWindow(about_block(), on_open_link=on_open_link)


def help_window() -> InfoWindow:
    """Готовое окно «Справка» (тексты — из `bat\\info.help_block`).

    Кнопки дневника здесь больше нет: дневник удалён из программы (задача 26).
    """
    from bat.info import help_block

    return InfoWindow(help_block())

