# -*- coding: utf-8 -*-
r"""Иконка в системном трее (pystray): настройки, быстрые переключатели, выход.

`pystray` — единственная новая зависимость. Импортируется **лениво** (внутри
`start`), поэтому виджет продолжает работать, даже если пакета нет: просто без
иконки в трее, об этом будет строка в логе.

Меню (задача 23 — расширено, всё применяется мгновенно):

    Настройки                 — открыть окно с ползунками (двойной клик тоже)
    Статус мыши               — то же окно настроек: что мышь делает сейчас
    Показать/Скрыть мышь      — галочка показывает, видна ли мышь
    Звуковые эффекты          — вкл/выкл писк, хруст и колокольчик
    Музыка                    — вкл/выкл фоновую мелодию
    Гладить мышку             — реагировать на клики (сердечко и +дружба)
    Характер      ▸           — спокойный / обычный / игривый
    Декорации     ▸           — нет / Хэллоуин / Новый год / 8 Марта
    Аксессуары    ▸           — нет / шляпа / бант
    Справка                   — как кормить и гладить, горячие клавиши
    О программе               — версия, автор, лицензия
    Выход                     — с диалогом подтверждения

Состав меню — чистые данные (`menu_entries()`): их можно проверить тестами, не
трогая pystray. Сам pystray строится из них в `start()`.

Все действия выполняются в отдельных потоках: цикл pystray не должен ждать
tkinter и диалоги. Изменения настроек уходят в приложение через `on_apply`, а
окна открываются просьбой (`open()`), которую разбирает таймер окна внутри его
потока (`root.after`), — tkinter нельзя трогать из чужого потока.
"""

from __future__ import annotations

import functools
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from bat import accessories, config
from bat.info import APP_NAME, TRAY_MENU, VERSION  # noqa: F401 - TRAY_MENU для тестов
from bat.log import get_logger
from bat.settings import (
    TEMPERAMENT_CHOICES, TEMPERAMENT_LABELS, THEME_CHOICES, THEME_LABELS,
)

log = get_logger()

ICON_NAME = "batwidget"
ICON_SIZE = 64
# Тултип иконки в трее (задача 23): новое имя программы и версия.
TRAY_TITLE = f"{APP_NAME} {VERSION}"

# --- виды пунктов меню ------------------------------------------------------
KIND_ACTION = "action"        # обычный пункт: зовёт действие приложения
KIND_CHECK = "check"          # галочка: переключает булеву настройку
KIND_RADIO = "radio"          # радио: выбирает одно значение из списка
KIND_SUBMENU = "submenu"      # подменю
KIND_SEPARATOR = "separator"  # разделитель

# действия, которые понимает `Tray`
ACTION_SETTINGS = "settings"
ACTION_STATUS = "status"
ACTION_TOGGLE = "toggle"
ACTION_ABOUT = "about"
ACTION_HELP = "help"
ACTION_QUIT = "quit"


@dataclass(frozen=True)
class MenuEntry:
    """Один пункт меню трея — чистые данные, без pystray.

    `key` — имя настройки в `Settings`, `value` — что записать в неё для
    радиопункта, `checked` — что показывать галочкой сейчас.
    """

    kind: str = KIND_ACTION
    text: str = ""
    action: str = ""
    key: str = ""
    value: object = None
    checked: bool = False
    children: tuple["MenuEntry", ...] = ()


def menu_entries(settings, visible: bool = True,
                 accessory_pairs: list[tuple[str, str]] | None = None,
                 with_status: bool = True) -> tuple[MenuEntry, ...]:
    """Состав меню трея (задача 23).

    Возвращает список верхнего уровня: обычные пункты, разделители и три
    подменю. Всё, что относится к настройкам, помечено `key`/`value`, поэтому
    обработчик в `Tray` ничего не знает про конкретные настройки — просто
    записывает значение и просит приложение применить его.
    """
    pairs = list(accessory_pairs or accessories.choices())
    entries: list[MenuEntry] = [
        MenuEntry(KIND_ACTION, "Настройки", action=ACTION_SETTINGS),
    ]
    if with_status:
        entries.append(MenuEntry(KIND_ACTION, "Статус мыши", action=ACTION_STATUS))
    entries.append(MenuEntry(KIND_SEPARATOR))
    entries.append(MenuEntry(KIND_CHECK, "Показать/Скрыть мышь",
                             action=ACTION_TOGGLE, checked=bool(visible)))
    entries.append(MenuEntry(KIND_SEPARATOR))

    if settings is not None:
        entries.append(MenuEntry(KIND_CHECK, "Звуковые эффекты",
                                 key="sound_effects",
                                 checked=bool(settings.sound_effects)))
        entries.append(MenuEntry(KIND_CHECK, "Музыка", key="music",
                                 checked=bool(settings.music)))
        entries.append(MenuEntry(KIND_CHECK,
                                 "Гладить мышку (реагировать на клики)",
                                 key="clickable",
                                 checked=bool(settings.clickable)))
        entries.append(MenuEntry(KIND_SEPARATOR))
        entries.append(MenuEntry(
            KIND_SUBMENU, "Характер",
            children=tuple(
                MenuEntry(KIND_RADIO, TEMPERAMENT_LABELS[key], key="temperament",
                          value=key, checked=settings.temperament == key)
                for key in TEMPERAMENT_CHOICES
            ),
        ))
        entries.append(MenuEntry(
            KIND_SUBMENU, "Декорации (Темы)",
            children=tuple(
                MenuEntry(KIND_RADIO, THEME_LABELS[key], key="theme",
                          value=key, checked=settings.theme == key)
                for key in THEME_CHOICES
            ),
        ))
        entries.append(MenuEntry(
            KIND_SUBMENU, "Аксессуары",
            children=tuple(
                MenuEntry(KIND_RADIO, label, key="accessory", value=key,
                          checked=settings.accessory == key)
                for key, label in pairs
            ),
        ))
        entries.append(MenuEntry(KIND_SEPARATOR))

    entries.append(MenuEntry(KIND_ACTION, "Справка", action=ACTION_HELP))
    entries.append(MenuEntry(KIND_ACTION, "О программе", action=ACTION_ABOUT))
    entries.append(MenuEntry(KIND_ACTION, "Выход", action=ACTION_QUIT))
    return tuple(entries)


def menu_entry(entries: tuple[MenuEntry, ...], text: str) -> MenuEntry | None:
    """Пункт по началу подписи — удобно для тестов и лога."""
    for entry in entries:
        if entry.text.startswith(text):
            return entry
    return None


def icon_sprite_paths() -> tuple[Path, ...]:
    """Где искать картинку для иконки трея, по порядку (задача 21).

    Папка `assets\\bat` удалена, поэтому сначала берём картинки Заказчика из
    `assets\\custom\\active\\` (скин `bat_fly.png`, кадры `bat_fly_00.png`,
    `bat_glide_00.png`, `bat_sleep_00.png`), затем — любые кадры мыши из
    `assets\\` (например, если её вернули скриптом `tools\\make_assets.py`).
    Ничего не нашлось — рисуется силуэт кодом (см. `make_icon_image`).
    """
    active = config.CUSTOM_ACTIVE_DIR
    candidates = [active / "bat_fly.png", active / "bat_sleep_00.png",
                  active / "bat_glide_00.png"]
    candidates.extend(sorted(active.glob("bat_*.png")))
    candidates.extend(
        (config.ASSETS_DIR / "bat" / "sleep_00.png",
         config.ASSETS_DIR / "bat" / "fly_00.png")
    )
    unique: list[Path] = []
    for path in candidates:
        if path not in unique:
            unique.append(path)
    return tuple(unique)


def make_icon_image(size: int = ICON_SIZE):
    """Иконка трея: картинка мыши на «ночной» подложке (Pillow).

    Спрайт полупрозрачный, поэтому под него кладётся тёмный круг — иначе на
    тёмной панели задач иконку не видно. Если картинок мыши нет вовсе —
    рисуется простой силуэт, иконка есть всегда.
    """
    from PIL import Image, ImageDraw

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.ellipse((1, 1, size - 2, size - 2), fill=(26, 32, 64, 235))

    inner = int(size * 0.86)
    for sprite_path in icon_sprite_paths():
        try:
            with Image.open(sprite_path) as raw:
                sprite = raw.convert("RGBA").resize(
                    (inner, inner), Image.Resampling.LANCZOS
                )
        except (OSError, ValueError):
            continue
        canvas.paste(sprite, ((size - inner) // 2, (size - inner) // 2), sprite)
        return canvas

    log.warning("нет картинки мыши для иконки трея — рисую силуэт вручную")
    mid = size / 2.0
    draw.polygon(
        [(mid, mid + size * 0.16), (mid - size * 0.42, mid - size * 0.24),
         (mid - size * 0.16, mid + size * 0.30)],
        fill=(240, 240, 250, 255),
    )
    draw.polygon(
        [(mid, mid + size * 0.16), (mid + size * 0.42, mid - size * 0.24),
         (mid + size * 0.16, mid + size * 0.30)],
        fill=(240, 240, 250, 255),
    )
    draw.ellipse(
        (mid - size * 0.10, mid - size * 0.02, mid + size * 0.10, mid + size * 0.22),
        fill=(240, 240, 250, 255),
    )
    return canvas


class Tray:
    """Иконка в трее и её меню; все колбэки — в отдельных потоках."""

    def __init__(self, on_settings: Callable[[], None],
                 on_toggle: Callable[[], None],
                 on_quit: Callable[[], None],
                 is_visible: Callable[[], bool] | None = None,
                 title: str = TRAY_TITLE,
                 on_about: Callable[[], None] | None = None,
                 on_help: Callable[[], None] | None = None,
                 on_status: Callable[[], None] | None = None,
                 settings=None,
                 on_apply: Callable[[str, object], object] | None = None,
                 accessory_pairs: list[tuple[str, str]] | None = None) -> None:
        self.on_settings = on_settings
        self.on_toggle = on_toggle
        self.on_quit = on_quit
        self.is_visible = is_visible or (lambda: True)
        self.title = title            # тултип иконки: «FruityBatty v1.0»
        self.on_about = on_about
        self.on_help = on_help
        # «Статус мыши» открывает то же окно настроек (задача 23)
        self.on_status = on_status or on_settings
        # быстрые переключатели: объект настроек + «применить это значение»
        self.settings = settings
        self.on_apply = on_apply
        self.accessory_pairs = list(accessory_pairs or [])
        self._icon = None
        self._menu = None
        self._pystray = None       # модуль pystray, если иконка поднялась

    # -- состав меню ---------------------------------------------------------
    def entries(self) -> tuple[MenuEntry, ...]:
        """Актуальный состав меню (пересчитывается по текущим настройкам)."""
        return menu_entries(
            self.settings, visible=bool(self.is_visible()),
            accessory_pairs=self.accessory_pairs or None,
        )

    # -- запуск и остановка -------------------------------------------------
    def start(self) -> bool:
        """Создаёт иконку и запускает её цикл; False — если pystray недоступен."""
        try:
            import pystray
        except Exception as exc:  # noqa: BLE001 - без трея виджет всё равно жив
            log.warning("pystray недоступен, работаю без трея: %s", exc)
            return False

        try:
            items = self._build_items(pystray, self.entries())
            self._menu = pystray.Menu(*items)
            self._icon = pystray.Icon(
                ICON_NAME, make_icon_image(), self.title, self._menu
            )
            self._pystray = pystray       # нужен, чтобы пересобрать меню на ходу
            self._icon.run_detached()
        except Exception:  # noqa: BLE001
            log.exception("не удалось поставить иконку в трей")
            self._icon = None
            return False

        log.info("иконка в трее «%s»: меню «Настройки / Статус мыши / Показать-Скрыть / "
                 "звук / клики / характер / темы / аксессуары / справка / "
                 "о программе / выход»", self.title)
        return True

    def _build_items(self, pystray, entries: tuple[MenuEntry, ...]) -> list:
        """Превращает описание (`MenuEntry`) в пункты pystray."""
        items: list = []
        for entry in entries:
            if entry.kind == KIND_SEPARATOR:
                items.append(pystray.Menu.SEPARATOR)
                continue
            if entry.kind == KIND_SUBMENU:
                items.append(pystray.MenuItem(
                    entry.text, pystray.Menu(*self._build_items(pystray, entry.children))
                ))
                continue
            kwargs = {}
            if entry.kind == KIND_CHECK:
                kwargs["checked"] = (
                    lambda item, key=entry.key:
                    bool(self._current(key, entry.checked))
                )
            elif entry.kind == KIND_RADIO:
                kwargs["radio"] = True
                kwargs["checked"] = (
                    lambda item, key=entry.key, value=entry.value:
                    self._current(key, None) == value
                )
            is_default = entry.action == ACTION_SETTINGS
            items.append(pystray.MenuItem(
                entry.text, self._handler(entry), default=is_default, **kwargs
            ))
        return items

    def _current(self, key: str, fallback):
        """Текущее значение настройки (для галочек) или `fallback`."""
        if self.settings is None or not key:
            return fallback
        return getattr(self.settings, key, fallback)

    def _handler(self, entry: MenuEntry) -> Callable:
        """Что делать при выборе пункта: настройка или действие приложения."""
        if entry.action == ACTION_SETTINGS:
            return self._action_settings
        if entry.action == ACTION_STATUS:
            return self._action_status
        if entry.action == ACTION_TOGGLE:
            return self._action_toggle
        if entry.action == ACTION_ABOUT:
            return self._action_about
        if entry.action == ACTION_HELP:
            return self._action_help
        if entry.action == ACTION_QUIT:
            return self._action_quit
        # pystray пускает только функции с 0–2 аргументами (`__code__.co_argcount`),
        # поэтому пункт меню «привязываем» к настройке через functools.partial.
        return functools.partial(self._action_setting, entry)

    def stop(self) -> None:
        """Убирает иконку и останавливает цикл pystray."""
        icon, self._icon = self._icon, None
        if icon is None:
            return
        try:
            icon.stop()
            log.info("иконка в трее убрана")
        except Exception:  # noqa: BLE001 - при выходе важнее не упасть
            log.debug("ошибка при остановке иконки", exc_info=True)

    def refresh(self) -> None:
        """Обновляет галочки меню после скрытия мыши или смены настроек.

        Если список аксессуаров изменился (умный импорт положил новую шляпу),
        меню пересобирается — иначе новый аксессуар появился бы только после
        перезапуска (задача 23).
        """
        if self._icon is None:
            return
        try:
            pairs = accessories.choices()
            if pairs != self.accessory_pairs:
                self.accessory_pairs = pairs
                self._rebuild_menu()
            self._icon.update_menu()
        except Exception:  # noqa: BLE001
            log.debug("не удалось обновить меню трея", exc_info=True)

    def _rebuild_menu(self) -> None:
        """Пересобирает меню иконки (новый аксессуар в подменю и т. п.)."""
        module, icon = self._pystray, self._icon
        if module is None or icon is None:
            return
        try:
            self._menu = module.Menu(*self._build_items(module, self.entries()))
            icon.menu = self._menu
            log.info("меню трея пересобрано: аксессуаров %d",
                     len(self.accessory_pairs))
        except Exception:  # noqa: BLE001 - трей не должен падать
            log.debug("меню трея не пересобралось", exc_info=True)

    # -- пункты меню --------------------------------------------------------
    def _run_in_thread(self, callback: Callable[[], None], name: str) -> None:
        threading.Thread(target=callback, name=name, daemon=True).start()

    def _action_settings(self, icon=None, item=None) -> None:
        self._run_in_thread(self.on_settings, "BatTraySettings")

    def _action_status(self, icon=None, item=None) -> None:
        """«Статус мыши»: открывает окно настроек со строкой состояния."""
        self._run_in_thread(self.on_status, "BatTrayStatus")

    def _action_help(self, icon=None, item=None) -> None:
        if self.on_help is not None:
            self._run_in_thread(self.on_help, "BatTrayHelp")

    def _action_about(self, icon=None, item=None) -> None:
        if self.on_about is not None:
            self._run_in_thread(self.on_about, "BatTrayAbout")

    def _action_toggle(self, icon=None, item=None) -> None:
        self._run_in_thread(self.on_toggle, "BatTrayToggle")

    def _action_quit(self, icon=None, item=None) -> None:
        self._run_in_thread(self.on_quit, "BatTrayQuit")

    def _action_setting(self, entry: MenuEntry, icon=None, item=None) -> None:
        """Пункт-настройка: считает новое значение и применяет его сразу.

        Галочка переключается (`not текущее`), радиопункт записывает своё
        значение. Работа идёт в отдельном потоке: применение темы строит
        картинку на весь экран, а цикл иконки ждать не должен.
        """
        if self.settings is None or self.on_apply is None or not entry.key:
            return
        if entry.kind == KIND_CHECK:
            value = not bool(self._current(entry.key, False))
        else:
            value = entry.value
        self._run_in_thread(
            lambda: self._apply(entry.key, value), "BatTraySetting"
        )

    def _apply(self, key: str, value) -> None:
        """Записывает значение в настройки и просит приложение применить."""
        try:
            self.on_apply(key, value)
        except Exception:  # noqa: BLE001 - трей не должен падать
            log.exception("настройка «%s» из трея не применилась", key)
            return
        log.info("трей: настройка %s → %s", key, value)
        self.refresh()

    @property
    def available(self) -> bool:
        return self._icon is not None
