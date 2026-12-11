# -*- coding: utf-8 -*-
"""Окно настроек: современный вид на `customtkinter` с запасным вариантом на `ttk`.

Основной вид — тёмная «сливовая» тема `customtkinter`: скруглённые карточки,
акцентные ползунки, шкала дружбы, сегментированный переключатель характера.
Если пакет `customtkinter` недоступен (или не смог создать окно, например в
сборке без его ресурсов), окно собирается на обычном `tkinter`/`ttk`, но с
настроенным `ttk.Style` — тёмный фон, акцентные кнопки, цветные ползунки, то
есть без «стандартной серости».

Что в окне:

* шкала **Дружбы** с прогресс-баром и подписью («незнакомцы»… «лучшие друзья»);
* сразу под ней — быстрые галочки: «Прятаться в полном экране», «Гладить мышку
  кликом» и «Показывать подсказки» (задача 23: переехали наверх, под шкалу);
* три ползунка: скорость, частота яблок, сила реакции на курсор;
* **характер** — переключатель «Спокойный / Обычный / Игривый»;
* звук (эффекты и музыка со своими громкостями), тема рабочего стола с
  **единственным ползунком «Масштаб декораций»** (0.1…2.0, задача 27: гирлянда и
  ветвь на Новый год, паутина на Хэллоуин, размер цветка на 8 Марта), аксессуар
  на мыши;
* кнопки «Сохранить» и «Закрыть», а **в самом низу** — «Справка» и «О программе»
  (задача 23). «Открыть дневник» убрана ещё в задаче 25, а в задаче 26 дневник
  удалён из программы совсем — кнопки нет ни здесь, ни в «Справке». **Закрытие
  окна (кнопка или крестик)
  только прячет его** (`withdraw`): виджет продолжает летать и работать в трее
  (задача 21). Полностью программу закрывает пункт «Выход» в трее и `Ctrl+Alt+Q`.

**Колесо мыши в окне — только прокрутка** (задачи 26 и 27). После сборки окна
`_disarm_wheels()` рекурсивно обходит ВСЕ дочерние виджеты (`winfo_children()`),
снимает `<MouseWheel>` с ползунков, выпадающих списков и их внутренних холстов
(`_detach_wheel_tree`) и с классов `Scale`/`TScale`/`Combobox`/`TCombobox`
(`_detach_wheel_classes`). Прокрутка вешается на главный прокручиваемый холст
(`_bind_wheel_to_canvas`) и срабатывает только когда курсор над ним
(`_inside_widget`) — колесо больше нигде не меняет значения.

Сохранение пишет `settings.json` и сразу меняет объект `Settings`, из которого
поведение читает числа каждый кадр, — перезапуск не нужен.

tkinter живёт в своём потоке (главный поток занят циклом виджета), поэтому
корень создаётся и уничтожается строго внутри одного и того же потока.
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from bat import accessories
from bat.log import get_logger
from bat.settings import (
    DECOR_SCALE_MAX, DECOR_SCALE_MIN, RADIUS_MAX, RADIUS_MIN, SPAWN_MAX,
    SPAWN_MIN, SPEED_MAX, SPEED_MIN, TEMPERAMENT_CHOICES, TEMPERAMENT_LABELS,
    TEMPERAMENTS, THEME_CHOICES, THEME_LABELS, VOLUME_MAX, VOLUME_MIN, Settings,
    normalize_accessory, normalize_temperament, normalize_theme,
)

log = get_logger()

TITLE = "FruityBatty — настройки"
EXIT_TITLE = "Закрыть виджет?"
EXIT_QUESTION = "Вы уверены, что хотите закрыть виджет?"
SAVED_TEXT = "Сохранено: изменения уже действуют"
HINT_TEXT = ("Закрытие окна его только прячет: виджет продолжает работать в трее "
             "(выход — «Выход» в меню иконки).")
ABOUT_TEXT = "О программе"
HELP_TEXT = "Справка"
FRIEND_TITLE = "Дружба"
APP_TITLE = "FruityBatty"
APP_SUBTITLE = "настройки питомца"
FONT_FAMILY = "Segoe UI"
REQUEST_POLL_MS = 200      # как часто окно проверяет просьбы «показать/закрыть», мс

# Палитра: тёмная «сливовая» тема — тёплая, не системно-серая.
COLORS = {
    "bg": "#1d1a26",
    "card": "#282338",
    "card_hover": "#332c45",
    "text": "#efeaf7",
    "muted": "#9a92ad",
    "accent": "#b39dff",
    "accent_hover": "#9a7dff",
    "segment": "#7c5cf0",
    "segment_hover": "#8f70ff",
    "on_accent": "#1d1a26",
    "track": "#3a3350",
    "ok": "#7ee2b8",
}

TEMPERAMENT_TITLES: list[str] = [TEMPERAMENT_LABELS[key] for key in TEMPERAMENT_CHOICES]
TEMPERAMENT_BY_TITLE: dict[str, str] = {
    TEMPERAMENT_LABELS[key]: key for key in TEMPERAMENT_CHOICES
}
# выпадающий список тем: подпись ↔ ключ (в файл пишется ключ)
THEME_TITLES: list[str] = [THEME_LABELS[key] for key in THEME_CHOICES]
THEME_BY_TITLE: dict[str, str] = {THEME_LABELS[key]: key for key in THEME_CHOICES}
VOLUME_MIN_PERCENT = int(round(VOLUME_MIN * 100))
VOLUME_MAX_PERCENT = int(round(VOLUME_MAX * 100))
SOUND_CARD_TITLE = "Звук"
CONTENT_WIDTH = 400            # ширина прокручиваемой области в customtkinter-окне
CONTENT_HEIGHT = 620           # её максимальная высота (окно не вылезает за экран)
EFFECTS_SWITCH_TEXT = "Звуковые эффекты (писк, хруст, колокольчик)"
EFFECTS_SLIDER_TITLE = "Громкость эффектов"
MUSIC_SWITCH_TEXT = "Фоновая музыка"
MUSIC_SLIDER_TITLE = "Громкость музыки"
THEME_CARD_TITLE = "Тема рабочего стола"
ACCESSORY_CARD_TITLE = "Аксессуар"
ACCESSORY_HINT = ("Надеть можно шляпу, бант или другой аксессуар: шляпа садится "
                  "на макушку, бант — под мордочку. Новые картинки подхватываются "
                  "сами — положите PNG с понятным именем («шляпа», «бант») в папку "
                  "обмена, и он появится в этом списке.")
DECOR_SLIDER_TITLE = "Масштаб декораций"
DECOR_SLIDER_FMT = "x{:.2f}"
DECOR_SLIDER_STEP = 0.05
CLICK_SWITCH_TEXT = "Гладить мышку кликом (сердечко и +дружба)"
FULLSCREEN_SWITCH_TEXT = "Прятаться, когда открыт полный экран (игра, видео)"
TOOLTIPS_SWITCH_TEXT = "Показывать подсказки при наведении"

# --- колесо мыши: только прокрутка окна (задачи 26 и 27) --------------------
# Колесо в окне настроек ДОЛЖНО только прокручивать окно: крутить ползунки и
# менять значение в выпадающем списке оно не должно нигде и никогда.
WHEEL_SEQUENCE = "<MouseWheel>"
WHEEL_DELTA = 120              # дельта одного щелчка колеса в Windows
WHEEL_PIXELS = 20              # столько прокручивать за щелчок (шаг холста 1 px)
WHEEL_MAX_DEPTH = 40           # страховка от зацикливания обхода дерева виджетов
# Виджеты, которые «крутятся» колесом: у них снимается привязка `<MouseWheel>`.
# `tk.Scale` и `ttk.Scale` в Tk называются одинаково (`Scale`), выпадающие
# списки — `Combobox`; у `customtkinter` свои имена. Сравнение идёт по имени
# типа в MRO, поэтому подклассы тоже ловятся.
WHEEL_WIDGET_TYPES = frozenset({
    "CTkSlider", "CTkOptionMenu", "CTkComboBox",
    "Scale", "TScale", "Combobox", "TCombobox",
})
# Классовые привязки Tk/ttk: они крутят значение даже без виджетных привязок.
WHEEL_BIND_CLASSES: tuple[str, ...] = (
    "Scale", "TScale", "Combobox", "TCombobox", "Spinbox", "TSpinbox",
)

# --- всплывающие подсказки (задача 22) --------------------------------------
# Понятные объяснения для КАЖДОГО элемента настроек: что это и на что влияет.
# Задача 23: подсказки можно выключить галочкой `TOOLTIPS_SWITCH_TEXT` —
# состояние хранится в `Settings.show_tooltips` и действует сразу.
TOOLTIP_DELAY_MS = 400
TOOLTIP_WRAP = 260
_TOOLTIPS_ENABLED = True
_OPEN_TOOLTIPS: list["Tooltip"] = []


def tooltips_enabled() -> bool:
    """Включены ли подсказки (читается `Tooltip._show`)."""
    return _TOOLTIPS_ENABLED


def set_tooltips_enabled(enabled: bool) -> None:
    """Включает/выключает подсказки; выключение сразу убирает открытую."""
    global _TOOLTIPS_ENABLED
    _TOOLTIPS_ENABLED = bool(enabled)
    if _TOOLTIPS_ENABLED:
        return
    for tooltip in list(_OPEN_TOOLTIPS):
        tooltip._hide()          # noqa: SLF001 - это метод того же класса
    _OPEN_TOOLTIPS.clear()


TOOLTIPS: dict[str, str] = {
    "speed": "Как быстро мышка летает по рабочему столу. "
             "1.0 — обычный темп, больше — резвее.",
    "spawn": "Как часто на столе появляется новое яблоко. "
             "Чем меньше секунд, тем чаще мышка находит еду.",
    "radius": "С какого расстояния мышка замечает курсор. "
              "Больше — реагирует издалека, меньше — подпускает ближе.",
    "friendship": "Дружба растёт, когда мышка сыта, а вы рядом и не делаете "
                  "резких движений. Она тает, если мышка голодает.",
    "temperament": "Характер мышки: спокойный пугается позже и летает неспешно, "
                   "игривый — шарахается издалека и носится.",
    "effects": "Короткие звуки: писк, хруст яблока, колокольчик при подхвате.",
    "effects_volume": "Насколько громко звучат эти звуки.",
    "music": "Тихая мелодия, которая играет, пока мышка на рабочем столе.",
    "music_volume": "Насколько громко звучит мелодия.",
    "theme": "Праздничное оформление рабочего стола: паутина на Хэллоуин, "
             "гирлянда и ёлочная ветвь на Новый год, цветы на 8 Марта.",
    "decor_scale": "Один ползунок на все темы. На Новый год меняет размер "
                   "гирлянды и еловой ветви, на Хэллоуин — размер паутины, "
                   "на 8 Марта — размер цветка (1.0 — обычный цветок 56×56). "
                   "Действует сразу, перезапускать программу не нужно.",
    "accessory": "Что надеть на мышку. Шляпа садится на макушку, бант — под мордочку.",
    "clickable": "Если включить, мышку можно погладить кликом: над ней появится "
                 "сердечко, а дружба подрастёт. Пока выключено, клики проходят "
                 "сквозь мышку, и она не мешает работать.",
    "fullscreen": "Мышка прячется, когда вы смотрите видео или играете "
                  "во весь экран, и возвращается, когда вы выходите.",
    "mood": "Настроение показывает, насколько мышка ручная прямо сейчас.",
    "status": "Что мышка делает в эту секунду: летает, ест, спит или несёт "
              "яблоко под крылом.",
    "tooltips": "Подсказки при наведении курсора на настройки. Если они мешают, "
                "снимите галочку — объяснения больше не будут появляться.",
}


def load_customtkinter():
    """`customtkinter` или None, если пакета нет (тогда окно соберётся на ttk)."""
    try:
        import customtkinter  # мягкий импорт: без пакета виджет работает
    except Exception:  # noqa: BLE001 - любой сбой пакета = запасной вариант
        log.info("customtkinter недоступен — окно настроек на стилизованном ttk")
        return None
    return customtkinter


class Tooltip:
    """Всплывающая подсказка при наведении на элемент настроек (задача 22).

    Отдельное безрамочное окошко в цветах окна настроек: появляется через
    `delay` мс, само убирается, когда курсор ушёл. Работает и для
    `customtkinter`, и для `ttk` — оба виджета обычные `tk`.
    """

    def __init__(self, widget, text: str, delay: int = TOOLTIP_DELAY_MS) -> None:
        self.widget = widget
        self.text = (text or "").strip()
        self.delay = max(0, int(delay))
        self._timer = None
        self._window = None
        if not self.text:
            return
        # некоторые виджеты `customtkinter` (например, `CTkSegmentedButton`)
        # не разрешают `bind` — тогда вешаем подсказку на родителя
        target = widget
        for _ in range(3):
            if target is None:
                break
            if self._bind(target):
                self.widget = target
                return
            target = getattr(target, "master", None)

    def _bind(self, widget) -> bool:
        """Пробует подписаться на события мыши; False — этот виджет не умеет."""
        try:
            widget.bind("<Enter>", self._schedule, add="+")
            widget.bind("<Leave>", self._hide, add="+")
            widget.bind("<ButtonPress>", self._hide, add="+")
            return True
        except Exception:  # noqa: BLE001 - CTkSegmentedButton бросает NotImplementedError
            return False

    def _schedule(self, _event=None) -> None:
        self._cancel()
        try:
            self._timer = self.widget.after(self.delay, self._show)
        except tk.TclError:
            self._timer = None

    def _cancel(self) -> None:
        if self._timer is not None:
            try:
                self.widget.after_cancel(self._timer)
            except tk.TclError:
                pass
            self._timer = None

    def _show(self) -> None:
        self._timer = None
        if self._window is not None or not self.text or not _TOOLTIPS_ENABLED:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            window = tk.Toplevel(self.widget)
            window.wm_overrideredirect(True)
            window.attributes("-topmost", True)
            tk.Label(
                window, text=self.text, justify="left", wraplength=TOOLTIP_WRAP,
                bg=COLORS["card"], fg=COLORS["text"],
                font=(FONT_FAMILY, 9), padx=10, pady=7,
                highlightthickness=1, highlightbackground=COLORS["accent"],
            ).pack()
            window.update_idletasks()
            # не вылезаем за правый/нижний край экрана
            width = window.winfo_width()
            height = window.winfo_height()
            x = min(x, max(0, self.widget.winfo_screenwidth() - width - 8))
            y = min(y, max(0, self.widget.winfo_screenheight() - height - 8))
            window.wm_geometry(f"+{x}+{y}")
            self._window = window
            if self not in _OPEN_TOOLTIPS:
                _OPEN_TOOLTIPS.append(self)     # чтобы выключение спрятало её
        except tk.TclError:
            self._window = None

    def _hide(self, _event=None) -> None:
        self._cancel()
        window, self._window = self._window, None
        if self in _OPEN_TOOLTIPS:
            _OPEN_TOOLTIPS.remove(self)
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass


def confirm_exit(parent=None, question: str = EXIT_QUESTION) -> bool:
    """`askyesno`: «Вы уверены, что хотите закрыть виджет?».

    Без `parent` диалог создаётся в отдельном потоке со своим скрытым корнем —
    так его можно звать из трея, не блокируя цикл pystray надолго.
    """
    if parent is not None:
        try:
            return bool(messagebox.askyesno(EXIT_TITLE, question, parent=parent))
        except tk.TclError:
            log.warning("не удалось показать диалог подтверждения", exc_info=True)
            return False

    result: dict[str, bool] = {"ok": False}

    def show() -> None:
        root = None
        try:
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            result["ok"] = bool(messagebox.askyesno(EXIT_TITLE, question, parent=root))
        except tk.TclError:
            log.warning("не удалось показать диалог подтверждения", exc_info=True)
        finally:
            if root is not None:
                try:
                    root.destroy()
                except tk.TclError:
                    pass

    worker = threading.Thread(target=show, name="BatConfirmExit", daemon=True)
    worker.start()
    worker.join()
    return result["ok"]


def configure_ttk_style(root) -> None:
    """Убирает «стандартную серость» в запасном варианте: тёмные фоны, акцентные кнопки.

    Отдельная функция, а не метод: ttk-стили принадлежат интерпретатору Tk
    конкретного корня, поэтому «О программе» и «Справка», у которых свой корень
    в своём потоке, красятся тем же кодом без дублирования.
    """
    style = ttk.Style(root)
    try:
        style.theme_use("clam")     # лучше всех слушается цветов
    except tk.TclError:
        pass
    style.configure(".", background=COLORS["bg"], foreground=COLORS["text"],
                    font=(FONT_FAMILY, 10))
    style.configure("Card.TLabel", background=COLORS["card"],
                    foreground=COLORS["text"], font=(FONT_FAMILY, 10))
    style.configure("CardTitle.TLabel", background=COLORS["card"],
                    foreground=COLORS["text"], font=(FONT_FAMILY, 11, "bold"))
    style.configure("CardMuted.TLabel", background=COLORS["card"],
                    foreground=COLORS["muted"], font=(FONT_FAMILY, 9))
    style.configure("Accent.TLabel", background=COLORS["card"],
                    foreground=COLORS["accent"], font=(FONT_FAMILY, 10))
    style.configure("Muted.TLabel", background=COLORS["bg"],
                    foreground=COLORS["muted"], font=(FONT_FAMILY, 9))
    style.configure("Ok.TLabel", background=COLORS["bg"],
                    foreground=COLORS["ok"], font=(FONT_FAMILY, 9))
    style.configure(
        "Friend.Horizontal.TProgressbar",
        troughcolor=COLORS["track"], background=COLORS["accent"],
        bordercolor=COLORS["card"], lightcolor=COLORS["accent"],
        darkcolor=COLORS["accent"], thickness=12,
    )
    style.configure("Card.TCheckbutton", background=COLORS["card"],
                    foreground=COLORS["text"], focuscolor=COLORS["card"],
                    indicatorbackground=COLORS["track"],
                    indicatorforeground=COLORS["accent"])
    style.map("Card.TCheckbutton",
              background=[("active", COLORS["card"])],
              foreground=[("disabled", COLORS["muted"])])
    style.configure("Card.TRadiobutton", background=COLORS["card"],
                    foreground=COLORS["text"], focuscolor=COLORS["card"],
                    indicatorbackground=COLORS["track"],
                    indicatorforeground=COLORS["accent"])
    style.map("Card.TRadiobutton",
              background=[("active", COLORS["card"])],
              foreground=[("selected", COLORS["accent"])])
    style.configure("Save.TButton", background=COLORS["accent"],
                    foreground=COLORS["on_accent"], borderwidth=0,
                    focusthickness=0, padding=(16, 9),
                    font=(FONT_FAMILY, 11, "bold"))
    style.map("Save.TButton",
              background=[("active", COLORS["accent_hover"])],
              foreground=[("disabled", COLORS["muted"])])
    style.configure("Ghost.TButton", background=COLORS["card"],
                    foreground=COLORS["accent"], borderwidth=0,
                    focusthickness=0, padding=(12, 9),
                    font=(FONT_FAMILY, 10))
    style.map("Ghost.TButton",
              background=[("active", COLORS["card_hover"])])
    style.configure("Soft.TButton", background=COLORS["card"],
                    foreground=COLORS["muted"], borderwidth=0,
                    focusthickness=0, padding=(12, 9),
                    font=(FONT_FAMILY, 10))
    style.map("Soft.TButton",
              background=[("active", COLORS["card_hover"])])
    # выпадающий список тем (запасной вариант без customtkinter)
    style.configure("Theme.TCombobox", fieldbackground=COLORS["track"],
                    background=COLORS["card"], foreground=COLORS["text"],
                    arrowcolor=COLORS["accent"], bordercolor=COLORS["track"],
                    lightcolor=COLORS["track"], darkcolor=COLORS["track"],
                    padding=(8, 6), font=(FONT_FAMILY, 10))
    style.map("Theme.TCombobox",
              fieldbackground=[("readonly", COLORS["track"])],
              foreground=[("readonly", COLORS["text"])])
    try:
        root.option_add("*TCombobox*Listbox.background", COLORS["card"])
        root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])
        root.option_add("*TCombobox*Listbox.selectBackground", COLORS["segment"])
        root.option_add("*TCombobox*Listbox.selectForeground", COLORS["text"])
    except tk.TclError:
        pass


class SettingsWindow:
    """Окно настроек; одновременно открыто не больше одного."""

    def __init__(self, settings: Settings, mood=None, friendship=None,
                 on_save=None, status=None,
                 on_about=None, on_help=None) -> None:
        self.settings = settings
        self.mood = mood
        self.friendship = friendship
        self.on_save = on_save
        self.status_provider = status
        self.on_about = on_about
        self.on_help = on_help
        self.backend = "—"
        self._lock = threading.Lock()
        self._open = False
        self._show_requested = False      # просьба показать окно из другого потока
        self._close_requested = False     # просьба закрыть окно (выход из виджета)
        self._tick_id = None
        self._poll_id = None
        self._reset_id = None

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._open

    def open(self) -> bool:
        """Открывает окно в отдельном потоке; False — если оно уже открыто/спрятано."""
        with self._lock:
            if self._open:
                # Окно живёт в своём потоке: из трея его просят просто показать
                # (задача 21 — закрытие прячет окно, а не убивает виджет).
                self._show_requested = True
                return False
            self._open = True
            self._show_requested = False
            self._close_requested = False
        threading.Thread(
            target=self._run, name="BatSettingsWindow", daemon=True
        ).start()
        return True

    def close(self) -> None:
        """Просит окно закрыться по-настоящему (выход из виджета).

        Сам `destroy()` делает поток окна: tkinter нельзя трогать из чужого
        потока, поэтому здесь только флаг (задача 21).
        """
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
            log.warning("окно настроек не открылось (tkinter)", exc_info=True)
        except Exception:  # noqa: BLE001
            log.exception("ошибка в окне настроек")
        finally:
            if root is not None:
                self._cancel_timer()
                try:
                    root.destroy()
                except tk.TclError:
                    pass
            self._root = None
            with self._lock:
                self._open = False
                self._show_requested = False
                self._close_requested = False
            log.info("окно настроек закрыто (поток окна завершён)")

    def _try_ctk(self, ctk):
        """Пробует `customtkinter`; при сбое возвращает None (окно на ttk)."""
        root = None
        try:
            root = ctk.CTk()
            self._build_ctk(root, ctk)
            self.backend = "customtkinter"
            return root
        except Exception:  # noqa: BLE001 - нет ресурсов темы/шрифтов и т. п.
            log.warning(
                "customtkinter не построил окно — беру стилизованный ttk",
                exc_info=True,
            )
            if root is not None:
                try:
                    root.destroy()
                except Exception:  # noqa: BLE001
                    pass
            return None

    # -- переменные и подписи ----------------------------------------------
    def _create_vars(self) -> None:
        self.speed_var = tk.DoubleVar(value=round(self.settings.speed_multiplier, 2))
        self.spawn_var = tk.DoubleVar(
            value=round(self.settings.apple_spawn_interval, 1)
        )
        self.radius_var = tk.DoubleVar(value=round(self.settings.reaction_radius, 1))
        self.fullscreen_var = tk.BooleanVar(value=self.settings.hide_in_fullscreen)
        self.temperament_var = tk.StringVar(
            value=TEMPERAMENT_LABELS[normalize_temperament(self.settings.temperament)]
        )
        self.effects_var = tk.BooleanVar(value=self.settings.sound_effects)
        self.effects_volume_var = tk.DoubleVar(
            value=round(self.settings.sound_effects_volume * 100)
        )
        self.music_var = tk.BooleanVar(value=self.settings.music)
        self.music_volume_var = tk.DoubleVar(
            value=round(self.settings.music_volume * 100)
        )
        self.theme_var = tk.StringVar(
            value=THEME_LABELS[normalize_theme(self.settings.theme)]
        )
        self.decor_var = tk.DoubleVar(value=round(self.settings.decor_scale, 2))
        self.clickable_var = tk.BooleanVar(value=self.settings.clickable)
        self.tooltips_var = tk.BooleanVar(value=self.settings.show_tooltips)
        # подсказки применяются сразу: состояние живёт в модуле (`Tooltip`)
        set_tooltips_enabled(self.settings.show_tooltips)
        self.accessory_pairs_cache: list[tuple[str, str]] = self._accessory_pairs()
        self.accessory_var = tk.StringVar(value=self._accessory_label())
        self.status_var = tk.StringVar(value=self._status_text())
        self.mood_var = tk.StringVar(value=self._mood_text())
        self.friend_var = tk.StringVar(value=self._friend_text())
        self.hint_var = tk.StringVar(value=self._temperament_hint())
        self.saved_var = tk.StringVar(value="")

    def _friend_value(self) -> float:
        """Дружба в долях 0..1 (для прогресс-бара)."""
        return self.friendship.progress if self.friendship is not None else 0.0

    def _friend_text(self) -> str:
        if self.friendship is None:
            return "—"
        return f"{self.friendship.level}% · {self.friendship.label}"

    def _mood_text(self) -> str:
        if self.mood is None:
            return ""
        return f"настроение: {self.mood.label} · {self.mood.level}%"

    def _temperament_key(self) -> str:
        return TEMPERAMENT_BY_TITLE.get(self.temperament_var.get(), "normal")

    def _theme_key(self) -> str:
        """Подпись из выпадающего списка → ключ темы для `settings.json`."""
        title = self.theme_var.get()
        return THEME_BY_TITLE.get(title, normalize_theme(title))

    # -- аксессуар: список файлов из assets\custom\accessories ----------------
    @staticmethod
    def _accessory_pairs() -> list[tuple[str, str]]:
        """[(ключ, подпись)] — «Без аксессуара» и всё, что лежит в папке."""
        return accessories.choices()

    def _accessory_label(self) -> str:
        """Подпись текущего аксессуара (даже если файла уже нет)."""
        key = normalize_accessory(self.settings.accessory)
        for choice, label in self._accessory_pairs():
            if choice == key:
                return label
        return accessories.label_for(key)

    def _accessory_key(self) -> str:
        """Подпись из выпадающего списка → ключ аксессуара для настроек."""
        title = self.accessory_var.get()
        for key, label in self._accessory_pairs():
            if label == title:
                return key
        return accessories.ACCESSORY_NONE

    def _refresh_accessory_choices(self) -> None:
        """Список аксессуаров мог пополниться (умный импорт) — обновляем меню."""
        pairs = self._accessory_pairs()
        if pairs == getattr(self, "accessory_pairs_cache", None):
            return
        self.accessory_pairs_cache = pairs
        labels = [label for _key, label in pairs]
        for widget_name in ("accessory_menu", "accessory_combo"):
            widget = getattr(self, widget_name, None)
            if widget is None:
                continue
            try:
                widget.configure(values=labels)
            except (tk.TclError, AttributeError, TypeError):
                pass
        try:
            if self.accessory_var.get() not in labels:
                self.accessory_var.set(self._accessory_label())
        except tk.TclError:
            pass

    def _volume(self, variable) -> float:
        """Ползунок 0..100 % → доля 0.0..1.0 для `Settings`."""
        return round(self._read(variable) / 100.0, 2)

    @staticmethod
    def _content_height(root) -> int:
        """Высота прокручиваемой области: на маленьком экране окно не вылезает."""
        try:
            screen = root.winfo_screenheight()
        except tk.TclError:
            screen = 900
        return max(340, min(CONTENT_HEIGHT, screen - 400))

    def _temperament_hint(self) -> str:
        return TEMPERAMENTS[self._temperament_key()].hint

    def _status_text(self) -> str:
        if self.status_provider is None:
            return ""
        try:
            return str(self.status_provider())
        except Exception:  # noqa: BLE001
            return ""

    # -- вид на customtkinter ------------------------------------------------
    def _build_ctk(self, root, ctk) -> None:
        self._root = root
        root.title(TITLE)
        root.configure(fg_color=COLORS["bg"])
        root.resizable(False, False)
        root.attributes("-topmost", True)
        self._create_vars()

        fonts = {
            "title": ctk.CTkFont(family=FONT_FAMILY, size=24, weight="bold"),
            "h2": ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            "body": ctk.CTkFont(family=FONT_FAMILY, size=12),
            "small": ctk.CTkFont(family=FONT_FAMILY, size=11),
        }

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=16)

        ctk.CTkLabel(body, text=APP_TITLE, font=fonts["title"],
                     text_color=COLORS["text"], anchor="w").pack(fill="x")
        ctk.CTkLabel(body, text=APP_SUBTITLE, font=fonts["small"],
                     text_color=COLORS["muted"], anchor="w").pack(fill="x")

        # содержимое прокручивается: с задачей 7 карточек стало больше, и окно
        # иначе вылезало бы за нижний край экрана
        content = ctk.CTkScrollableFrame(
            body, fg_color="transparent", width=CONTENT_WIDTH,
            height=self._content_height(root), corner_radius=0,
            scrollbar_button_color=COLORS["track"],
            scrollbar_button_hover_color=COLORS["accent"],
        )
        content.pack(fill="both", expand=True, pady=(10, 0))
        # главный прокручиваемый холст — единственное место, где работает колесо
        self.scroll_canvas = getattr(content, "_parent_canvas", None)

        self._ctk_friendship(content, ctk, fonts)
        # Задача 23: быстрые галочки переехали наверх — сразу под шкалу дружбы
        self._ctk_switch(content, ctk, fonts)

        card = ctk.CTkFrame(content, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(10, 0))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=(12, 14))
        self._ctk_slider(inner, ctk, "Скорость мыши", self.speed_var,
                         SPEED_MIN, SPEED_MAX, 0.05, "x{:.2f}", fonts,
                         tip=TOOLTIPS["speed"])
        self._ctk_slider(inner, ctk, "Яблоко появляется каждые", self.spawn_var,
                         SPAWN_MIN, SPAWN_MAX, 5.0, "{:.0f} с", fonts,
                         tip=TOOLTIPS["spawn"])
        self._ctk_slider(inner, ctk, "Сила реакции на курсор", self.radius_var,
                         RADIUS_MIN, RADIUS_MAX, 10.0, "{:.0f} px", fonts,
                         tip=TOOLTIPS["radius"])

        self._ctk_temperament(content, ctk, fonts)
        self._ctk_sound(content, ctk, fonts)
        self._ctk_theme(content, ctk, fonts)
        self._ctk_accessory(content, ctk, fonts)
        self._ctk_buttons(body, ctk, fonts, root)
        self._ctk_footer(body, ctk, fonts)
        # Задача 23: «Справка» и «О программе» — в самом низу окна
        self._ctk_meta(body, ctk, fonts)
        # Задача 27: колесо только прокручивает — снимаем его со всех виджетов
        self._disarm_wheels(root, getattr(self, "scroll_canvas", None))

        root.protocol("WM_DELETE_WINDOW", lambda: self._hide(root))
        self._schedule_status(root)
        self._center(root)
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        log.info("окно настроек открыто (customtkinter)")

    def _ctk_friendship(self, parent, ctk, fonts) -> None:
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(14, 0))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 0))
        title = ctk.CTkLabel(head, text=FRIEND_TITLE, font=fonts["h2"],
                             text_color=COLORS["text"])
        title.pack(side="left")
        ctk.CTkLabel(head, textvariable=self.friend_var, font=fonts["body"],
                     text_color=COLORS["accent"]).pack(side="right")
        self.friendship_bar = ctk.CTkProgressBar(
            card, height=12, corner_radius=6,
            progress_color=COLORS["accent"], fg_color=COLORS["track"],
        )
        self.friendship_bar.pack(fill="x", padx=16, pady=(8, 4))
        self.friendship_bar.set(self._friend_value())
        mood_label = ctk.CTkLabel(card, textvariable=self.mood_var,
                                  font=fonts["small"], text_color=COLORS["muted"])
        mood_label.pack(anchor="w", padx=16, pady=(0, 12))
        Tooltip(title, TOOLTIPS["friendship"])
        Tooltip(self.friendship_bar, TOOLTIPS["friendship"])
        Tooltip(mood_label, TOOLTIPS["mood"])

    def _ctk_slider(self, parent, ctk, title: str, variable, low: float,
                    high: float, step: float, fmt: str, fonts,
                    tip: str | None = None):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(fill="x", pady=(6, 0))
        head = ctk.CTkFrame(wrap, fg_color="transparent")
        head.pack(fill="x")
        title_label = ctk.CTkLabel(head, text=title, font=fonts["body"],
                                   text_color=COLORS["text"])
        title_label.pack(side="left")
        value_label = ctk.CTkLabel(
            head, text=fmt.format(float(variable.get())), font=fonts["body"],
            text_color=COLORS["accent"],
        )
        value_label.pack(side="right")
        steps = max(1, int(round((high - low) / step)))
        slider = ctk.CTkSlider(
            wrap, from_=low, to=high, number_of_steps=steps, variable=variable,
            height=16, progress_color=COLORS["accent"],
            button_color=COLORS["accent"], button_hover_color=COLORS["accent_hover"],
            fg_color=COLORS["track"],
        )
        slider.pack(fill="x", pady=(2, 0))

        def on_move(value) -> None:
            try:
                value_label.configure(text=fmt.format(float(value)))
            except (tk.TclError, ValueError, TypeError):
                pass

        slider.configure(command=on_move)
        self._detach_wheel(slider)
        if tip:
            Tooltip(title_label, tip)
            Tooltip(slider, tip)
        return slider

    # -- колесо мыши: только прокрутка окна (задачи 26 и 27) -----------------
    @staticmethod
    def _children_of(widget) -> list:
        """Дочерние виджеты (`winfo_children`); на «чужих» объектах — пусто."""
        try:
            return list(widget.winfo_children())
        except (tk.TclError, AttributeError, TypeError):
            return []

    @staticmethod
    def _is_wheel_widget(widget) -> bool:
        """Крутится ли виджет колесом мыши (по типу; подклассы тоже считаются)."""
        for klass in type(widget).__mro__:
            if klass.__name__ in WHEEL_WIDGET_TYPES:
                return True
        return False

    @staticmethod
    def _unbind_wheel(target) -> bool:
        """Снимает `<MouseWheel>` с одного объекта; True — получилось."""
        if target is None:
            return False
        try:
            target.unbind(WHEEL_SEQUENCE)
        except (tk.TclError, AttributeError, TypeError):
            return False
        return True

    @classmethod
    def _detach_wheel(cls, widget) -> None:
        """Снимает колесо с «крутилки» и её внутренних холстов (задача 27).

        Порядок важен! `CTkSlider.unbind()` из `customtkinter` сначала снимает
        привязку, а потом **заново** вешает свою `_mouse_scroll_event` на
        внутренний `_canvas` (`_create_bindings`) — именно из-за этого колесо и
        продолжало крутить ползунки. Поэтому сам виджет отвязывается ПЕРВЫМ, а
        внутренние объекты (`_canvas` и дочерние холсты) — ПОСЛЕДНИМИ.
        """
        cls._unbind_wheel(widget)
        for child in cls._children_of(widget):
            cls._unbind_wheel(child)
        cls._unbind_wheel(getattr(widget, "_canvas", None))

    @classmethod
    def _detach_wheel_tree(cls, widget, depth: int = 0) -> int:
        """Обходит **ВСЕ** дочерние виджеты окна (`winfo_children`) и снимает колесо.

        Рекурсивно: ползунки лежат в карточках, карточки — в прокручиваемой
        области, поэтому одного уровня `winfo_children()` от корня мало.
        Возвращает число отвязанных «крутилок» (для лога и тестов).
        """
        if widget is None or depth > WHEEL_MAX_DEPTH:
            return 0
        count = 0
        for child in cls._children_of(widget):
            if cls._is_wheel_widget(child):
                cls._detach_wheel(child)
                count += 1
            count += cls._detach_wheel_tree(child, depth + 1)
        return count

    @staticmethod
    def _detach_wheel_classes(root) -> int:
        """Снимает КЛАССОВЫЕ привязки колеса (`Scale`, `Combobox`…), задача 27.

        Даже без единой виджетной привязки `tk.Scale` и `ttk.Scale` крутят
        значение классовой привязкой Tk, а `ttk.Combobox` — своей. Пока они
        висят, колесо над ползунком всё равно меняет значение.
        """
        processed = 0
        for name in WHEEL_BIND_CLASSES:
            try:
                root.unbind_class(name, WHEEL_SEQUENCE)
                processed += 1
            except (tk.TclError, AttributeError):
                continue
        return processed

    def _disarm_wheels(self, root, canvas) -> None:
        """Колесо только прокручивает окно и нигде не меняет значения (задача 27).

        Вызывается в самом конце сборки окна, когда созданы ВСЕ виджеты
        (ползунки звука, темы, выпадающие списки). Порядок: сперва снимаем
        привязки с виджетов и их холстов, потом с классов Tk, и только потом
        вешаем прокрутку на главный прокручиваемый холст.
        """
        detached = self._detach_wheel_tree(root)
        classes = self._detach_wheel_classes(root)
        self._bind_wheel_to_canvas(root, canvas)
        log.info("колесо мыши: прокрутка только у холста, снято с %d «крутилок» "
                 "(и с %d классов Tk)", detached, classes)

    def _bind_wheel_to_canvas(self, root, canvas) -> None:
        """Вешает `<MouseWheel>` ТОЛЬКО на главный прокручиваемый холст.

        Событие колеса приходит виджету под курсором, поэтому одной привязки на
        холст мало: над карточкой или подписью его получит дочерний виджет. Тот
        же обработчик висит на окне (`root.bind` — это bindtag toplevel, через
        него проходят события всех детей), а внутри он проверяет, что курсор
        над прокручиваемой областью (`_inside_widget`). Возвращаем `"break"` —
        событие дальше не идёт, и `CTkScrollableFrame` не прокручивает окно
        второй раз.
        """
        if canvas is None:
            return

        def on_wheel(event):
            return self._on_wheel(event, canvas)

        try:
            canvas.bind(WHEEL_SEQUENCE, on_wheel)
        except tk.TclError:
            pass
        try:
            root.bind(WHEEL_SEQUENCE, on_wheel, add="+")
        except tk.TclError:
            pass

    def _on_wheel(self, event, canvas):
        """Колесо над областью прокрутки → прокрутка окна; иначе — ничего."""
        if not self._inside_widget(getattr(event, "widget", None), canvas):
            return None
        notches = self._wheel_notches(event)
        if not notches:
            return None
        try:
            canvas.yview_scroll(self._scroll_units(canvas, notches), "units")
        except tk.TclError:
            return None
        return "break"

    @staticmethod
    def _wheel_notches(event) -> int:
        """Сколько «щелчков» колеса в событии: вверх — плюс, вниз — минус."""
        delta = getattr(event, "delta", 0) or 0
        if delta:
            steps = int(delta / WHEEL_DELTA)
            if steps == 0:                      # тачпад: дельта меньше 120
                steps = 1 if delta > 0 else -1
            return -steps                       # вверх колесо = вверх содержимого
        num = getattr(event, "num", 0)
        if num == 4:                            # Linux: колесо вверх
            return 1
        if num == 5:
            return -1
        return 0

    @staticmethod
    def _scroll_units(canvas, notches: int) -> int:
        """Сколько «units» прокрутить: на Windows шаг холста 1 px → 20 px на щелчок."""
        try:
            increment = int(canvas.cget("yscrollincrement") or 0)
        except (tk.TclError, ValueError, TypeError, AttributeError):
            increment = 0
        if increment <= 0:
            return notches                      # шаг неизвестен — листаем по «делению»
        return notches * WHEEL_PIXELS

    def _ctk_temperament(self, parent, ctk, fonts) -> None:
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(10, 0))
        temperament_title = ctk.CTkLabel(card, text="Характер", font=fonts["h2"],
                                         anchor="w", text_color=COLORS["text"])
        temperament_title.pack(fill="x", padx=16, pady=(12, 6))
        self.temperament_button = ctk.CTkSegmentedButton(
            card, values=TEMPERAMENT_TITLES, variable=self.temperament_var,
            command=self._on_temperament, font=fonts["body"], height=34,
            corner_radius=10, border_width=0,
            selected_color=COLORS["segment"],
            selected_hover_color=COLORS["segment_hover"],
            unselected_color=COLORS["track"],
            unselected_hover_color=COLORS["card_hover"],
            text_color=COLORS["text"],
        )
        self.temperament_button.pack(fill="x", padx=16)
        ctk.CTkLabel(card, textvariable=self.hint_var, font=fonts["small"],
                     anchor="w", justify="left", wraplength=400,
                     text_color=COLORS["muted"]).pack(fill="x", padx=16, pady=(6, 12))
        Tooltip(temperament_title, TOOLTIPS["temperament"])

    def _ctk_switch(self, parent, ctk, fonts) -> None:
        """Три выключателя без карточки: автоскрытие, «погладить кликом», подсказки."""
        self.fullscreen_switch = ctk.CTkSwitch(
            parent, text=FULLSCREEN_SWITCH_TEXT,
            variable=self.fullscreen_var, font=fonts["body"],
            text_color=COLORS["text"], progress_color=COLORS["accent"],
            fg_color=COLORS["track"], button_color=COLORS["text"],
            button_hover_color=COLORS["text"],
        )
        self.fullscreen_switch.pack(anchor="w", padx=4, pady=(12, 0))
        Tooltip(self.fullscreen_switch, TOOLTIPS["fullscreen"])

        self.clickable_switch = ctk.CTkSwitch(
            parent, text=CLICK_SWITCH_TEXT,
            variable=self.clickable_var, font=fonts["body"],
            text_color=COLORS["text"], progress_color=COLORS["accent"],
            fg_color=COLORS["track"], button_color=COLORS["text"],
            button_hover_color=COLORS["text"],
        )
        self.clickable_switch.pack(anchor="w", padx=4, pady=(8, 0))
        Tooltip(self.clickable_switch, TOOLTIPS["clickable"])

        # Задача 23: подсказки можно выключить — действует сразу
        self.tooltips_switch = ctk.CTkSwitch(
            parent, text=TOOLTIPS_SWITCH_TEXT,
            variable=self.tooltips_var, font=fonts["body"],
            text_color=COLORS["text"], progress_color=COLORS["accent"],
            fg_color=COLORS["track"], button_color=COLORS["text"],
            button_hover_color=COLORS["text"],
            command=self._on_tooltips_toggle,
        )
        self.tooltips_switch.pack(anchor="w", padx=4, pady=(8, 0))
        Tooltip(self.tooltips_switch, TOOLTIPS["tooltips"])

    def _ctk_sound(self, parent, ctk, fonts) -> None:
        """Карточка «Звук»: эффекты и музыка со своими выключателями и громкостью."""
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(10, 0))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=(10, 12))
        ctk.CTkLabel(inner, text=SOUND_CARD_TITLE, font=fonts["h2"], anchor="w",
                     text_color=COLORS["text"]).pack(fill="x")

        switch_kwargs = dict(
            font=fonts["body"], text_color=COLORS["text"],
            progress_color=COLORS["accent"], fg_color=COLORS["track"],
            button_color=COLORS["text"], button_hover_color=COLORS["text"],
        )
        self.effects_switch = ctk.CTkSwitch(
            inner, text=EFFECTS_SWITCH_TEXT, variable=self.effects_var, **switch_kwargs
        )
        self.effects_switch.pack(anchor="w", pady=(8, 0))
        Tooltip(self.effects_switch, TOOLTIPS["effects"])
        self._ctk_slider(inner, ctk, EFFECTS_SLIDER_TITLE, self.effects_volume_var,
                         VOLUME_MIN_PERCENT, VOLUME_MAX_PERCENT, 5.0, "{:.0f} %",
                         fonts, tip=TOOLTIPS["effects_volume"])

        self.music_switch = ctk.CTkSwitch(
            inner, text=MUSIC_SWITCH_TEXT, variable=self.music_var, **switch_kwargs
        )
        self.music_switch.pack(anchor="w", pady=(10, 0))
        Tooltip(self.music_switch, TOOLTIPS["music"])
        self._ctk_slider(inner, ctk, MUSIC_SLIDER_TITLE, self.music_volume_var,
                         VOLUME_MIN_PERCENT, VOLUME_MAX_PERCENT, 5.0, "{:.0f} %",
                         fonts, tip=TOOLTIPS["music_volume"])

    def _ctk_theme(self, parent, ctk, fonts) -> None:
        """Карточка «Тема рабочего стола»: список тем и масштаб декораций."""
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(card, text=THEME_CARD_TITLE, font=fonts["h2"], anchor="w",
                     text_color=COLORS["text"]).pack(fill="x", padx=16, pady=(10, 6))
        self.theme_menu = ctk.CTkOptionMenu(
            card, values=THEME_TITLES, variable=self.theme_var,
            font=fonts["body"], height=34, corner_radius=10,
            fg_color=COLORS["track"], button_color=COLORS["segment"],
            button_hover_color=COLORS["segment_hover"],
            text_color=COLORS["text"], dropdown_fg_color=COLORS["card"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
        )
        self.theme_menu.pack(fill="x", padx=16)
        Tooltip(self.theme_menu, TOOLTIPS["theme"])
        # «Масштаб декораций» — ЕДИНСТВЕННЫЙ ползунок масштаба (задача 27):
        # на Новый год это гирлянда и ветвь, на Хэллоуин — паутина, на
        # 8 Марта — размер цветка. Ползунка «Размер цветов» больше нет.
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=(4, 12))
        self._ctk_slider(inner, ctk, DECOR_SLIDER_TITLE, self.decor_var,
                         DECOR_SCALE_MIN, DECOR_SCALE_MAX, DECOR_SLIDER_STEP,
                         DECOR_SLIDER_FMT, fonts, tip=TOOLTIPS["decor_scale"])

    def _ctk_accessory(self, parent, ctk, fonts) -> None:
        """Карточка «Аксессуар»: список шляп из `assets\\custom\\accessories\\`."""
        card = ctk.CTkFrame(parent, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(card, text=ACCESSORY_CARD_TITLE, font=fonts["h2"], anchor="w",
                     text_color=COLORS["text"]).pack(fill="x", padx=16, pady=(10, 6))
        labels = [label for _key, label in self.accessory_pairs_cache]
        self.accessory_menu = ctk.CTkOptionMenu(
            card, values=labels, variable=self.accessory_var,
            font=fonts["body"], height=34, corner_radius=10,
            fg_color=COLORS["track"], button_color=COLORS["segment"],
            button_hover_color=COLORS["segment_hover"],
            text_color=COLORS["text"], dropdown_fg_color=COLORS["card"],
            dropdown_hover_color=COLORS["card_hover"],
            dropdown_text_color=COLORS["text"],
        )
        self.accessory_menu.pack(fill="x", padx=16)
        ctk.CTkLabel(card, text=ACCESSORY_HINT, font=fonts["small"], anchor="w",
                     justify="left", wraplength=400,
                     text_color=COLORS["muted"]).pack(fill="x", padx=16, pady=(6, 12))
        Tooltip(self.accessory_menu, TOOLTIPS["accessory"])

    def _ctk_buttons(self, parent, ctk, fonts, root) -> None:
        """Кнопки внизу окна: «Сохранить» и «Закрыть».

        Задача 26: дневник удалён из программы, поэтому кнопки «Открыть дневник»
        нет ни здесь, ни в «Справке».
        """
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(14, 0))
        ctk.CTkButton(
            row, text="Сохранить", command=self._save, height=38, corner_radius=12,
            font=fonts["h2"], fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"], text_color=COLORS["on_accent"],
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            row, text="Закрыть", command=lambda: self._hide(root), width=110,
            height=38, corner_radius=12, font=fonts["body"],
            fg_color=COLORS["card"], hover_color=COLORS["card_hover"],
            text_color=COLORS["muted"],
        ).pack(side="left")

    def _ctk_meta(self, parent, ctk, fonts) -> None:
        """«Справка» и «О программе» — самый низ окна (задача 23)."""
        meta = self._meta_buttons()
        if not meta:
            return
        links = ctk.CTkFrame(parent, fg_color="transparent")
        links.pack(fill="x", pady=(10, 0))
        for text, command in meta:
            ctk.CTkButton(
                links, text=text, command=command, height=34, corner_radius=10,
                font=fonts["small"], fg_color="transparent",
                border_width=1, border_color=COLORS["track"],
                hover_color=COLORS["card_hover"], text_color=COLORS["accent"],
            ).pack(side="left", padx=(0, 8), fill="x", expand=True)

    def _ctk_footer(self, parent, ctk, fonts) -> None:
        status_label = ctk.CTkLabel(parent, textvariable=self.status_var,
                                    font=fonts["small"], anchor="w",
                                    justify="left", wraplength=480,
                                    text_color=COLORS["muted"])
        status_label.pack(fill="x", pady=(12, 0))
        Tooltip(status_label, TOOLTIPS["status"])
        ctk.CTkLabel(parent, textvariable=self.saved_var, font=fonts["small"],
                     anchor="w", text_color=COLORS["ok"]).pack(fill="x", pady=(2, 0))
        ctk.CTkLabel(parent, text=HINT_TEXT, font=fonts["small"], anchor="w",
                     text_color=COLORS["muted"]).pack(fill="x", pady=(4, 0))

    def _on_temperament(self, _value=None) -> None:
        """Переключили характер — обновляем подсказку."""
        try:
            self.hint_var.set(self._temperament_hint())
        except tk.TclError:
            pass

    def _on_tooltips_toggle(self) -> None:
        """Галочка «Показывать подсказки»: действует сразу (задача 23).

        Состояние живёт в `Settings.show_tooltips`, поэтому запоминается и
        применяется без кнопки «Сохранить» — как и остальные быстрые галочки.
        """
        enabled = bool(self.tooltips_var.get())
        set_tooltips_enabled(enabled)
        self.settings.update(show_tooltips=enabled)
        self.settings.save()
        log.info("подсказки в настройках: %s", "вкл" if enabled else "выкл")
        self._set_status("Подсказки включены" if enabled else "Подсказки выключены")

    # -- «О программе» и «Справка» (мета-UI) --------------------------------
    def _meta_buttons(self) -> list[tuple[str, object]]:
        """Кнопки «О программе» / «Справка» — если приложение их предоставило."""
        buttons: list[tuple[str, object]] = []
        if self.on_about is not None:
            buttons.append((ABOUT_TEXT, self.open_about))
        if self.on_help is not None:
            buttons.append((HELP_TEXT, self.open_help))
        return buttons

    def open_about(self) -> None:
        """Кнопка «О программе»: версия, автор, лицензия, фишки."""
        self._call_callback(self.on_about, "окно «О программе»")

    def open_help(self) -> None:
        """Кнопка «Справка»: как кормить и гладить, клавиши, меню трея."""
        self._call_callback(self.on_help, "окно «Справка»")

    @staticmethod
    def _call_callback(callback, what: str) -> None:
        """Зовёт колбэк приложения, не давая окну упасть из-за него."""
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 - окно должно жить дальше
            log.exception("%s не открылось", what)


    # -- запасной вид: tkinter/ttk с настроенным стилем ----------------------
    def _configure_ttk_style(self, root) -> None:
        """Тёмный стиль для запасного окна (общая функция — ею же красится «Справка»)."""
        configure_ttk_style(root)


    def _ttk_scroll(self, root):
        """Прокручиваемая область для запасного окна (без `customtkinter`).

        Возвращает внутренний фрейм, куда складываются карточки; кнопки и
        подписи остаются снаружи (`footer`), поэтому всегда видны.

        Задача 27: колесо мыши ПРОКРУЧИВАЕТ окно, а не меняет значения
        ползунков. Здесь только создаётся холст (он запоминается в
        `self.scroll_canvas`) и задаётся пиксельный шаг прокрутки; привязку
        колеса делает `_disarm_wheels()` в конце сборки окна — одна привязка на
        главный холст и никаких `bind_all`.
        """
        holder = tk.Frame(root, bg=COLORS["bg"])
        holder.pack(fill="both", expand=True, padx=(18, 4), pady=(14, 0))
        canvas = tk.Canvas(holder, bg=COLORS["bg"], highlightthickness=0, bd=0,
                           height=self._content_height(root),
                           yscrollincrement=1)
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.scroll_canvas = canvas

        inner = tk.Frame(canvas, bg=COLORS["bg"])
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda event: canvas.itemconfigure(window, width=event.width))
        return inner

    @staticmethod
    def _inside_widget(widget, parent) -> bool:
        """Лежит ли виджет внутри `parent` (идём по цепочке `master`)."""
        current = widget
        for _ in range(40):
            if current is None:
                return False
            if current is parent:
                return True
            current = getattr(current, "master", None)
        return False

    def _ttk_card(self, parent, pady=(12, 0)):
        """Скруглённых углов в ttk нет, но тёмная карточка есть."""
        card = tk.Frame(parent, bg=COLORS["card"], bd=0,
                        highlightthickness=1, highlightbackground=COLORS["track"])
        card.pack(fill="x", pady=pady)
        return card

    def _build_ttk(self, root) -> None:
        self._root = root
        root.title(TITLE)
        root.configure(bg=COLORS["bg"])
        root.resizable(False, False)
        root.attributes("-topmost", True)
        self._create_vars()
        self._configure_ttk_style(root)

        footer = tk.Frame(root, bg=COLORS["bg"])
        footer.pack(side="bottom", fill="x", padx=18, pady=(0, 12))
        body = self._ttk_scroll(root)

        tk.Label(body, text=APP_TITLE, bg=COLORS["bg"], fg=COLORS["text"],
                 font=(FONT_FAMILY, 18, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text=APP_SUBTITLE, bg=COLORS["bg"],
                 fg=COLORS["muted"], font=(FONT_FAMILY, 9),
                 anchor="w").pack(fill="x")

        card = self._ttk_card(body, pady=(12, 0))
        head = tk.Frame(card, bg=COLORS["card"])
        head.pack(fill="x", padx=14, pady=(10, 0))
        friend_title = tk.Label(head, text=FRIEND_TITLE, bg=COLORS["card"],
                                fg=COLORS["text"], font=(FONT_FAMILY, 11, "bold"))
        friend_title.pack(side="left")
        tk.Label(head, textvariable=self.friend_var, bg=COLORS["card"],
                 fg=COLORS["accent"], font=(FONT_FAMILY, 10)).pack(side="right")
        self.friendship_bar = ttk.Progressbar(
            card, style="Friend.Horizontal.TProgressbar", maximum=100,
            value=self._friend_value() * 100,
        )
        self.friendship_bar.pack(fill="x", padx=14, pady=(6, 4))
        mood_label = tk.Label(card, textvariable=self.mood_var, bg=COLORS["card"],
                              fg=COLORS["muted"], font=(FONT_FAMILY, 9),
                              anchor="w")
        mood_label.pack(fill="x", padx=14, pady=(0, 10))
        Tooltip(friend_title, TOOLTIPS["friendship"])
        Tooltip(self.friendship_bar, TOOLTIPS["friendship"])
        Tooltip(mood_label, TOOLTIPS["mood"])

        # Задача 23: быстрые галочки — сразу под шкалу дружбы
        fullscreen_check = ttk.Checkbutton(
            body, text=FULLSCREEN_SWITCH_TEXT,
            variable=self.fullscreen_var, style="Card.TCheckbutton",
        )
        fullscreen_check.pack(anchor="w", pady=(12, 0))
        Tooltip(fullscreen_check, TOOLTIPS["fullscreen"])
        clickable_check = ttk.Checkbutton(
            body, text=CLICK_SWITCH_TEXT,
            variable=self.clickable_var, style="Card.TCheckbutton",
        )
        clickable_check.pack(anchor="w", pady=(6, 0))
        Tooltip(clickable_check, TOOLTIPS["clickable"])
        tooltips_check = ttk.Checkbutton(
            body, text=TOOLTIPS_SWITCH_TEXT,
            variable=self.tooltips_var, style="Card.TCheckbutton",
            command=self._on_tooltips_toggle,
        )
        tooltips_check.pack(anchor="w", pady=(6, 0))
        Tooltip(tooltips_check, TOOLTIPS["tooltips"])

        card = self._ttk_card(body, pady=(10, 0))
        inner = tk.Frame(card, bg=COLORS["card"])
        inner.pack(fill="x", padx=14, pady=(10, 12))
        self._ttk_slider(inner, "Скорость мыши", self.speed_var,
                         SPEED_MIN, SPEED_MAX, 0.05, "x{:.2f}",
                         tip=TOOLTIPS["speed"])
        self._ttk_slider(inner, "Яблоко появляется каждые", self.spawn_var,
                         SPAWN_MIN, SPAWN_MAX, 5.0, "{:.0f} с",
                         tip=TOOLTIPS["spawn"])
        self._ttk_slider(inner, "Сила реакции на курсор", self.radius_var,
                         RADIUS_MIN, RADIUS_MAX, 10.0, "{:.0f} px",
                         tip=TOOLTIPS["radius"])

        card = self._ttk_card(body, pady=(10, 0))
        tk.Label(card, text="Характер", bg=COLORS["card"], fg=COLORS["text"],
                 font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(10, 4))
        row = tk.Frame(card, bg=COLORS["card"])
        row.pack(fill="x", padx=10)
        for title in TEMPERAMENT_TITLES:
            ttk.Radiobutton(
                row, text=title, value=title, variable=self.temperament_var,
                style="Card.TRadiobutton", command=self._on_temperament,
            ).pack(side="left", padx=4)
        tk.Label(card, textvariable=self.hint_var, bg=COLORS["card"],
                 fg=COLORS["muted"], font=(FONT_FAMILY, 9), anchor="w",
                 justify="left", wraplength=380).pack(fill="x", padx=14, pady=(4, 10))
        Tooltip(row, TOOLTIPS["temperament"])

        card = self._ttk_card(body, pady=(10, 0))
        tk.Label(card, text=SOUND_CARD_TITLE, bg=COLORS["card"], fg=COLORS["text"],
                 font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(10, 2))
        inner = tk.Frame(card, bg=COLORS["card"])
        inner.pack(fill="x", padx=14, pady=(0, 8))
        effects_check = ttk.Checkbutton(
            inner, text=EFFECTS_SWITCH_TEXT, variable=self.effects_var,
            style="Card.TCheckbutton",
        )
        effects_check.pack(anchor="w")
        Tooltip(effects_check, TOOLTIPS["effects"])
        self._ttk_slider(inner, EFFECTS_SLIDER_TITLE, self.effects_volume_var,
                         VOLUME_MIN_PERCENT, VOLUME_MAX_PERCENT, 5.0, "{:.0f} %",
                         tip=TOOLTIPS["effects_volume"])
        music_check = ttk.Checkbutton(
            inner, text=MUSIC_SWITCH_TEXT, variable=self.music_var,
            style="Card.TCheckbutton",
        )
        music_check.pack(anchor="w", pady=(6, 0))
        Tooltip(music_check, TOOLTIPS["music"])
        self._ttk_slider(inner, MUSIC_SLIDER_TITLE, self.music_volume_var,
                         VOLUME_MIN_PERCENT, VOLUME_MAX_PERCENT, 5.0, "{:.0f} %",
                         tip=TOOLTIPS["music_volume"])

        card = self._ttk_card(body, pady=(10, 0))
        tk.Label(card, text=THEME_CARD_TITLE, bg=COLORS["card"], fg=COLORS["text"],
                 font=(FONT_FAMILY, 11, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(10, 4))
        self.theme_combo = ttk.Combobox(
            card, values=THEME_TITLES, textvariable=self.theme_var,
            state="readonly", style="Theme.TCombobox",
        )
        self.theme_combo.pack(fill="x", padx=14, pady=(0, 6))
        Tooltip(self.theme_combo, TOOLTIPS["theme"])
        inner = tk.Frame(card, bg=COLORS["card"])
        inner.pack(fill="x", padx=14, pady=(0, 10))
        # Задача 27: единственный ползунок масштаба — на все темы
        self._ttk_slider(inner, DECOR_SLIDER_TITLE, self.decor_var,
                         DECOR_SCALE_MIN, DECOR_SCALE_MAX, DECOR_SLIDER_STEP,
                         DECOR_SLIDER_FMT, tip=TOOLTIPS["decor_scale"])

        card = self._ttk_card(body, pady=(10, 0))
        tk.Label(card, text=ACCESSORY_CARD_TITLE, bg=COLORS["card"],
                 fg=COLORS["text"], font=(FONT_FAMILY, 11, "bold"),
                 anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.accessory_combo = ttk.Combobox(
            card, values=[label for _key, label in self.accessory_pairs_cache],
            textvariable=self.accessory_var, state="readonly",
            style="Theme.TCombobox",
        )
        self.accessory_combo.pack(fill="x", padx=14, pady=(0, 6))
        Tooltip(self.accessory_combo, TOOLTIPS["accessory"])
        tk.Label(card, text=ACCESSORY_HINT, bg=COLORS["card"],
                 fg=COLORS["muted"], font=(FONT_FAMILY, 9), anchor="w",
                 justify="left", wraplength=380).pack(fill="x", padx=14, pady=(0, 10))

        row = tk.Frame(footer, bg=COLORS["bg"])
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="Сохранить", command=self._save,
                   style="Save.TButton").pack(side="left", fill="x", expand=True,
                                              padx=(0, 8))
        # Задача 25: «Открыть дневник» из настроек убрана — она есть в «Справке»
        ttk.Button(row, text="Закрыть", command=lambda: self._hide(root),
                   style="Soft.TButton").pack(side="left")

        status_label = tk.Label(footer, textvariable=self.status_var,
                                bg=COLORS["bg"], fg=COLORS["muted"],
                                font=(FONT_FAMILY, 9), anchor="w",
                                justify="left", wraplength=440)
        status_label.pack(fill="x", pady=(12, 0))
        Tooltip(status_label, TOOLTIPS["status"])
        tk.Label(footer, textvariable=self.saved_var, bg=COLORS["bg"],
                 fg=COLORS["ok"], font=(FONT_FAMILY, 9),
                 anchor="w").pack(fill="x", pady=(2, 0))
        tk.Label(footer, text=HINT_TEXT, bg=COLORS["bg"], fg=COLORS["muted"],
                 font=(FONT_FAMILY, 9), anchor="w").pack(fill="x", pady=(4, 0))

        # Задача 23: «Справка» и «О программе» — в самом низу окна
        meta = self._meta_buttons()
        if meta:
            links = tk.Frame(footer, bg=COLORS["bg"])
            links.pack(fill="x", pady=(8, 0))
            for text, command in meta:
                ttk.Button(links, text=text, command=command,
                           style="Ghost.TButton").pack(side="left", padx=(0, 8))

        # Задача 27: колесо только прокручивает — снимаем его со всех виджетов
        self._disarm_wheels(root, getattr(self, "scroll_canvas", None))

        root.protocol("WM_DELETE_WINDOW", lambda: self._hide(root))
        self._schedule_status(root)
        self._center(root)
        root.lift()
        try:
            root.focus_force()
        except tk.TclError:
            pass
        log.info("окно настроек открыто (ttk)")

    def _ttk_slider(self, parent, title: str, variable, low: float, high: float,
                    step: float, fmt: str, tip: str | None = None) -> None:
        wrap = tk.Frame(parent, bg=COLORS["card"])
        wrap.pack(fill="x", pady=(6, 0))
        head = tk.Frame(wrap, bg=COLORS["card"])
        head.pack(fill="x")
        title_label = tk.Label(head, text=title, bg=COLORS["card"],
                               fg=COLORS["text"], font=(FONT_FAMILY, 10))
        title_label.pack(side="left")
        value_label = tk.Label(head, text=fmt.format(float(variable.get())),
                               bg=COLORS["card"], fg=COLORS["accent"],
                               font=(FONT_FAMILY, 10))
        value_label.pack(side="right")

        def on_move(value) -> None:
            try:
                value_label.configure(text=fmt.format(float(value)))
            except (tk.TclError, ValueError, TypeError):
                pass

        scale = tk.Scale(
            wrap, from_=low, to=high, resolution=step, orient="horizontal",
            variable=variable, showvalue=False, command=on_move,
            bg=COLORS["card"], fg=COLORS["text"], troughcolor=COLORS["track"],
            activebackground=COLORS["accent_hover"],
            highlightthickness=0, bd=0, sliderrelief="flat", sliderlength=18,
        )
        scale.pack(fill="x")
        self._detach_wheel(scale)
        if tip:
            Tooltip(title_label, tip)
            Tooltip(scale, tip)

    # -- действия -----------------------------------------------------------
    @staticmethod
    def _read(variable) -> float:
        try:
            return float(variable.get())
        except (tk.TclError, TypeError, ValueError):
            return 0.0

    def _save(self) -> None:
        self.settings.update(
            speed_multiplier=self._read(self.speed_var),
            apple_spawn_interval=self._read(self.spawn_var),
            reaction_radius=self._read(self.radius_var),
            hide_in_fullscreen=bool(self.fullscreen_var.get()),
            temperament=self._temperament_key(),
            sound_effects=bool(self.effects_var.get()),
            sound_effects_volume=self._volume(self.effects_volume_var),
            music=bool(self.music_var.get()),
            music_volume=self._volume(self.music_volume_var),
            theme=self._theme_key(),
            decor_scale=self._read(self.decor_var),
            accessory=self._accessory_key(),
            clickable=bool(self.clickable_var.get()),
            show_tooltips=bool(self.tooltips_var.get()),
        )
        self.settings.save()
        set_tooltips_enabled(self.settings.show_tooltips)
        log.info(
            "настройки применены: скорость x%.2f, яблоко %.0f с, реакция %.0f px, "
            "автоскрытие %s, характер %s, звук: эффекты %s %.0f %%, музыка %s "
            "%.0f %%, тема %s (масштаб декораций x%.2f), "
            "аксессуар %s, клики %s, подсказки %s",
            self.settings.speed_multiplier, self.settings.apple_spawn_interval,
            self.settings.reaction_radius,
            "вкл" if self.settings.hide_in_fullscreen else "выкл",
            TEMPERAMENT_LABELS[self.settings.temperament],
            "вкл" if self.settings.sound_effects else "выкл",
            self.settings.sound_effects_volume * 100,
            "вкл" if self.settings.music else "выкл",
            self.settings.music_volume * 100,
            THEME_LABELS.get(self.settings.theme, self.settings.theme),
            self.settings.decor_scale,
            accessories.label_for(self.settings.accessory),
            "вкл" if self.settings.clickable else "выкл",
            "вкл" if self.settings.show_tooltips else "выкл",
        )
        self._set_status(SAVED_TEXT)
        if self.on_save is not None:
            try:
                self.on_save()
            except Exception:  # noqa: BLE001 - окно не должно падать из-за виджета
                log.exception("ошибка при применении настроек")

    def _hide(self, root) -> None:
        """Кнопка «Закрыть» и крестик: окно **прячется**, виджет работает дальше.

        Задача 21 — багофикс: раньше здесь спрашивалось подтверждение и
        вызывался `on_exit`, из-за чего закрытие окна настроек выключало всю
        программу. Теперь окно просто уходит с экрана (`withdraw`), а поток
        остаётся жить: следующая просьба показать (`open()`) вернёт его на
        экран. Программу закрывает только «Выход» в трее / `Ctrl+Alt+Q`.
        """
        log.info("окно настроек спрятано — виджет продолжает работать")
        try:
            root.withdraw()
        except tk.TclError:
            pass

    def _process_requests(self) -> None:
        """Выполняет просьбы «показать/закрыть», поданные из другого потока.

        tkinter нельзя трогать из чужого потока, поэтому `open()` и `close()`
        только ставят флаг, а разбирает его таймер внутри потока окна.
        """
        root = getattr(self, "_root", None)
        if root is None:
            return
        with self._lock:
            show, close = self._show_requested, self._close_requested
            self._show_requested = self._close_requested = False
        try:
            if close:
                log.info("выход из виджета: закрываю окно настроек")
                self._cancel_timer()
                root.destroy()
                return
            if not show:
                return
            # Задача 23: свернутое окно (`iconic`) тоже надо развернуть, иначе
            # «Настройки» из трея выглядят как «ничего не открылось».
            if root.state() in ("withdrawn", "iconic"):
                root.deiconify()
            root.attributes("-topmost", True)
            root.lift()
            try:
                root.focus_force()
            except tk.TclError:
                pass
            log.info("окно настроек снова на экране")
        except tk.TclError:
            pass

    # -- живое обновление ---------------------------------------------------
    def _set_status(self, text: str) -> None:
        """Показывает сообщение (например, «Сохранено») и убирает его через 4 с."""
        try:
            self.saved_var.set(text)
        except tk.TclError:
            return
        root = getattr(self, "_root", None)
        if root is None:
            return

        def reset() -> None:
            self._reset_id = None
            try:
                self.saved_var.set("")
            except tk.TclError:
                pass

        self._cancel_reset()
        try:
            self._reset_id = root.after(4000, reset)
        except tk.TclError:
            self._reset_id = None

    def _refresh_gauges(self) -> None:
        """Обновляет шкалу дружбы (CTkProgressBar или ttk.Progressbar)."""
        bar = getattr(self, "friendship_bar", None)
        if bar is None:
            return
        value = self._friend_value()
        try:
            bar.set(value)                  # customtkinter: 0..1
        except AttributeError:
            try:
                bar.configure(value=value * 100)   # ttk: максимум 100
            except tk.TclError:
                pass

    def _tick(self) -> None:
        """Раз в секунду: дружба, настроение, строка состояния, список аксессуаров."""
        try:
            self.friend_var.set(self._friend_text())
            self.mood_var.set(self._mood_text())
            self._refresh_gauges()
            self.status_var.set(self._status_text())
            self._refresh_accessory_choices()
        except tk.TclError:
            return

    def _schedule_status(self, root) -> None:
        """Два таймера окна: обновление подписей (1 с) и просьбы потоков (200 мс)."""
        def tick() -> None:
            try:
                self._tick()
                self._tick_id = root.after(1000, tick)
            except tk.TclError:
                self._tick_id = None

        def poll() -> None:
            try:
                self._process_requests()
                self._poll_id = root.after(REQUEST_POLL_MS, poll)
            except tk.TclError:
                self._poll_id = None

        try:
            self._tick_id = root.after(1000, tick)
        except tk.TclError:
            self._tick_id = None
        try:
            self._poll_id = root.after(REQUEST_POLL_MS, poll)
        except tk.TclError:
            self._poll_id = None

    def _cancel_reset(self) -> None:
        """Снимает отложенное «убрать сообщение» (иначе Tk ругается после закрытия)."""
        timer = getattr(self, "_reset_id", None)
        root = getattr(self, "_root", None)
        self._reset_id = None
        if timer is None or root is None:
            return
        try:
            root.after_cancel(timer)
        except tk.TclError:
            pass

    def _cancel_timer(self) -> None:
        """Снимает таймеры окна — вызывается перед `destroy()`."""
        root = getattr(self, "_root", None)
        for name in ("_tick_id", "_poll_id"):
            timer = getattr(self, name, None)
            setattr(self, name, None)
            if timer is None or root is None:
                continue
            try:
                root.after_cancel(timer)
            except tk.TclError:
                pass
        self._cancel_reset()

    def _center(self, root) -> None:
        """Ставит окно по центру, подобрав размер под содержимое.

        `winfo_width()` у `customtkinter` возвращает его стартовые 200×200 (окно
        уже получило `geometry`), поэтому берём максимум из фактического и
        запрошенного размера — иначе окно обрезает содержимое.
        """
        root.update_idletasks()
        width = max(root.winfo_width(), root.winfo_reqwidth())
        height = max(root.winfo_height(), root.winfo_reqheight())
        # даже если что-то пойдёт не так с раскладкой — окно не вылезет за экран
        width = min(width, max(360, root.winfo_screenwidth() - 80))
        height = min(height, max(360, root.winfo_screenheight() - 80))
        x = max(0, (root.winfo_screenwidth() - width) // 2)
        y = max(0, (root.winfo_screenheight() - height) // 3)
        root.geometry(f"{width}x{height}+{x}+{y}")
        log.info("окно настроек: %dx%d в точке (%d, %d)", width, height, x, y)

        # `customtkinter` пересчитывает размеры уже после показа окна и может
        # «раздуть» его за пределы экрана — ставим геометрию ещё раз через миг
        self._size = (width, height, x, y)

        def reapply() -> None:
            width_, height_, x_, y_ = self._size
            try:
                root.geometry(f"{width_}x{height_}+{x_}+{y_}")
            except tk.TclError:
                pass

        try:
            root.after(150, reapply)
        except tk.TclError:
            pass









