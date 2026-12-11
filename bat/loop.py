# -*- coding: utf-8 -*-
"""Главный цикл: окна, курсор, поведение мыши, отрисовка, трей, горячие клавиши.

Частота кадров задаётся `config.FPS`; время передаётся в физику как dt, поэтому
поведение не зависит от фактической частоты.

Интерфейс (иконка в трее и окно настроек) живёт в отдельных потоках и общается
с циклом только через этот объект: флаги `visible` / `paused` / `running` и
общие объекты `Settings` и `Mood`. Поэтому настройки применяются без
перезапуска — поведение читает их каждый кадр.
"""

from __future__ import annotations

import random
import time
from pathlib import Path

from bat import accessories, config, reactions, themes, win_overlay
from bat.animator import Animator
from bat.audio import Audio
from bat.cursor import CursorTracker
from bat.entity_apple import AppleManager
from bat.entity_bat import STATE_LABELS, Bat, BatState
from bat.foreground import FullscreenWatcher
from bat.importer import SmartImporter
from bat.log import get_logger
from bat.mood import Friendship, Mood
from bat.renderer import Renderer, apple_draw_offset
from bat.settings import (
    TEMPERAMENT_LABELS, THEME_LABELS, THEME_MARCH8, THEME_NONE, Settings,
)
from bat.sprites import SpriteLibrary

log = get_logger()


class App:
    """Собирает виджет и крутит цикл, пока его не остановят."""

    def __init__(self, duration: float | None = None, seed: int | None = None,
                 satiety: int | None = None, tray: bool = True,
                 open_settings: bool = False) -> None:
        self.duration = duration
        self.satiety = satiety
        self.tray_enabled = tray
        self.open_settings_on_start = open_settings
        self.rng = random.Random(seed)
        self.running = False
        self.paused = False
        self.visible = False
        self.frames = 0
        self.started_at = 0.0

        self.settings = Settings()
        self.mood = Mood()
        self.friendship = Friendship()
        self.audio = None
        self.importer = None
        self.theme_key: str | None = None
        self.accessory_key: str | None = None
        self.tray = None
        self.settings_window = None
        self.about_window = None
        self.help_window = None
        self.fullscreen: FullscreenWatcher | None = None
        self._auto_hidden = False
        self._progress_save_timer = config.MOOD_SAVE_PERIOD
        # реакции вокруг мыши (задача 22): сердечко по клику и эхолокация
        self.reactions: dict[str, reactions.Reaction] = {}
        self._active_reactions: dict[str, float] = {}
        self._echo_timer = 0.0
        self.bat_metrics = None          # геометрия спрайта мыши для аксессуаров
        self.taskbar = themes.TASKBAR_RESERVE
        # Задача 26: настройки из чужих потоков применяем в потоке цикла
        self._settings_dirty = False

    # -- подготовка ---------------------------------------------------------
    def setup(self) -> None:
        self.dpi_mode = win_overlay.enable_dpi_awareness()
        self.bounds = win_overlay.virtual_screen_rect()
        log.info("DPI: %s; рабочий стол: %s", self.dpi_mode, self.bounds)

        self.settings = Settings.load()
        self.mood = Mood.load_from()
        self.friendship = Friendship.load_from()
        log.info("настроение: %s (%d из 100)", self.mood.label, self.mood.level)
        log.info("дружба: %s (%d из 100)", self.friendship.label, self.friendship.level)

        self.audio = Audio(settings=self.settings)
        if not self.audio.start():
            log.info("звук недоступен — работаю молча")

        self.library = SpriteLibrary.load(config.ASSETS_DIR)
        self.renderer = Renderer(self.library, bounds=self.bounds)
        # панель задач внизу: еловая ветвь встанет к ней впритык (задача 22)
        self.taskbar = win_overlay.taskbar_height(themes.TASKBAR_RESERVE)
        log.info("панель задач: %d px; тема встанет впритык к ней", self.taskbar)
        self.bat_metrics = self._compute_bat_metrics()
        self.reactions = reactions.load_all(base_size=self._bat_size())
        # цветы темы «8 Марта» (задача 24): читаются, когда тема включена
        self.flowers: themes.FlowerGarden | None = None
        # размер полотна цветка, под который собран текущий сад (задача 26)
        self.garden_scale: int | None = None
        self._echo_timer = self.rng.uniform(
            config.ECHO_INTERVAL_MIN, config.ECHO_INTERVAL_MAX
        )
        self._apply_theme(force=True)
        self._apply_accessory(force=True)
        self.renderer.set_clickable(self.settings.clickable)

        self.importer = self._start_importer()

        self.apples = AppleManager(self.bounds, self.rng, self.settings)
        left, top, right, bottom = self.bounds
        self.bat = Bat(
            self.bounds,
            start=((left + right) / 2.0, (top + bottom) / 2.0),
            rng=self.rng,
            satiety=self.satiety,
            settings=self.settings,
            mood=self.mood,
            friendship=self.friendship,
            audio=self.audio,
        )
        self.cursor = CursorTracker()
        self.fullscreen = FullscreenWatcher()
        self.visible = True

        clip_name, clip_fps = self.bat.clip
        sheet = self.library.sheet_for_state(clip_name)
        self.animator = Animator(clip_name, clip_fps, len(sheet))

        self.pump = win_overlay.MessagePump()
        self._register_hotkeys()

        if self.tray_enabled:
            self._start_tray()

        if self.open_settings_on_start:
            self.open_settings()

    def _register_hotkeys(self) -> None:
        combos = (
            (config.HOTKEY_PAUSE_ID, win_overlay.VK_B, "Ctrl+Alt+B пауза"),
            (config.HOTKEY_QUIT_ID, win_overlay.VK_Q, "Ctrl+Alt+Q выход"),
            (config.HOTKEY_TOGGLE_ID, win_overlay.VK_H, "Ctrl+Alt+H скрыть/показать"),
            (config.HOTKEY_SETTINGS_ID, win_overlay.VK_S, "Ctrl+Alt+S настройки"),
        )
        results: list[str] = []
        for hotkey_id, vk, title in combos:
            ok = self.pump.register_hotkey(
                hotkey_id, win_overlay.MOD_CONTROL | win_overlay.MOD_ALT, vk
            )
            results.append(f"{title} — {'ок' if ok else 'занято'}")
        log.info("горячие клавиши: %s", "; ".join(results))

    def _start_tray(self) -> None:
        """Ставит иконку в трей; при неудаче виджет работает без неё.

        Задача 23: в меню появились быстрые переключатели (звук, клики,
        характер, темы, аксессуары) — они зовут `App.apply_setting()` и
        действуют мгновенно, без окна настроек.
        """
        from bat.tray import Tray  # ленивый импорт: pystray нужен не всегда

        tray = Tray(
            on_settings=self.open_settings,
            on_toggle=self.toggle_visible,
            on_quit=self.request_quit,
            is_visible=lambda: self.visible,
            on_about=self.open_about,
            on_help=self.open_help,
            on_status=self.open_settings,
            settings=self.settings,
            on_apply=self.apply_setting,
            accessory_pairs=accessories.choices(),
        )
        self.tray = tray if tray.start() else None

    def apply_setting(self, key: str, value) -> bool:
        """Мгновенно применяет настройку из меню трея (задача 23).

        Меню трея не открывает окно: галочка «Звуковые эффекты», тема или
        аксессуар применяются на месте. Значение пишется в `settings.json`,
        затем вызывается тот же обработчик, что и у кнопки «Сохранить».
        """
        allowed = {
            "sound_effects", "music", "clickable", "temperament", "theme",
            "accessory", "sound_effects_volume", "music_volume",
        }
        if key not in allowed:
            log.warning("трей: настройка «%s» не поддерживается", key)
            return False
        try:
            self.settings.update(**{key: value})
        except TypeError:  # noqa: BLE001 - неизвестный ключ настроек
            log.exception("трей: настройку «%s» не удалось записать", key)
            return False
        self.settings.save()
        self._on_settings_saved()
        log.info("трей: применено %s = %s (без перезапуска)", key, value)
        self._refresh_tray()
        return True

    # -- умный импорт картинок (задача 8) ------------------------------------
    def _start_importer(self) -> SmartImporter | None:
        """Включает слежение за `_exchange\\wrk\\inbox`; None — если выключено."""
        if not config.IMPORT_ENABLED:
            return None
        importer = SmartImporter()
        importer.ensure_dirs()
        log.info(
            "умный импорт: следим за %s (проверка раз в %.0f с)",
            importer.inbox, importer.interval,
        )
        return importer

    def _poll_importer(self) -> None:
        """Разбирает новые картинки и сразу применяет их (скин, тема, аксессуар)."""
        importer = getattr(self, "importer", None)
        if importer is None:
            return
        results = importer.poll()
        imported = [result for result in results if result.imported]
        if not imported:
            return
        self._reload_sprites()
        # картинка могла быть темой (гирлянда/ёлка/цветы) — пересобираем оверлей
        self._apply_theme(force=True)
        self._wear_imported_accessory(imported)

    def _wear_imported_accessory(self, results) -> None:
        """Импортированную шляпу сразу надеваем — Заказчик видит результат.

        Это и есть «предложить надеть»: настройка меняется на новый аксессуар,
        в лог пишется строка, а снять его можно в окне настроек.
        """
        for result in results:
            target = result.target
            if target is None:
                continue
            target = Path(target)
            if target.parent != Path(self.importer.accessories_dir):
                continue
            key = target.stem.lower()
            self.settings.update(accessory=key)
            self.settings.save()
            self._apply_accessory(force=True)
            log.info("аксессуар «%s» надет автоматически (нашёлся в %s)",
                     key, target.name)
            break

    def _reload_sprites(self) -> None:
        """Перечитывает `assets\\custom\\active\\` после удачного импорта картинки."""
        try:
            self.library = SpriteLibrary.load(config.ASSETS_DIR)
        except FileNotFoundError:
            log.warning("спрайты не перечитаны: папка ассетов пропала")
            return
        renderer = getattr(self, "renderer", None)
        if renderer is not None:
            renderer.library = self.library
        log.info("спрайты перечитаны: серии %s", ", ".join(self.library.names))

    def _bat_size(self) -> int:
        """Сторона спрайта мыши (для реакций вокруг неё)."""
        try:
            sheet = self.library.sheet_for_state("fly")
            return int(sheet.size[0])
        except Exception:  # noqa: BLE001 - без спрайтов берём значение из конфига
            return int(config.BAT_SIZE)

    def _compute_bat_metrics(self):
        """Геометрия спрайта мыши: макушка и низ мордочки (задачи 22 и 26).

        Считается один раз при сборке сцены по первому кадру серии «fly»: именно
        от него зависит, на сколько поднять шляпу и где посадить бант.
        """
        try:
            sheet = self.library.sheet_for_state("fly")
            metrics = accessories.bat_metrics(sheet.frame(0))
        except Exception:  # noqa: BLE001 - без метрик работает запасное правило
            log.warning("не удалось посчитать геометрию спрайта мыши", exc_info=True)
            return None
        if metrics is not None:
            log.info(
                "спрайт мыши: %dx%d, видимая часть %s, макушка y=%.0f, "
                "низ мордочки y=%.0f (туда сядет бант)",
                metrics.size[0], metrics.size[1], metrics.bbox,
                metrics.head_top, metrics.muzzle_bottom,
            )
        return metrics

    # -- праздничная тема (задача 7) -----------------------------------------
    def _apply_theme(self, force: bool = False) -> None:
        """Ставит/убирает оверлей темы, когда настройка или масштаб изменились.

        Задача 23: высота панели задач спрашивается у Windows **каждый раз**
        (`win_overlay.taskbar_height()`), поэтому еловая ветвь встаёт впритык к
        панели и после смены её размера, и на экране другого разрешения.
        """
        renderer = getattr(self, "renderer", None)
        if renderer is None:
            return
        key = (self.settings.theme, round(self.settings.decor_scale, 2))
        if not force and key == self.theme_key:
            return
        # Задача 27: масштаб декораций — ЕДИНСТВЕННЫЙ ползунок, и в теме
        # «8 Марта» он задаёт базовый размер цветка (`themes.flower_size`).
        # Сад начинается заново только при смене темы, а при смене масштаба
        # пересобирается под новый кадр (`_ensure_garden`).
        theme_changed = self.theme_key is None or self.theme_key[0] != key[0]
        if theme_changed:
            garden = getattr(self, "flowers", None)
            if garden is not None:
                garden.clear()
                renderer.hide_flowers()
            self.flowers = None
            self.garden_scale = None
        frame = None
        if self.settings.theme != THEME_NONE:
            self.taskbar = win_overlay.taskbar_height(themes.TASKBAR_RESERVE)
            left, top, right, bottom = self.bounds
            try:
                frame = themes.build_frame(
                    self.settings.theme, right - left, bottom - top,
                    scale=self.settings.decor_scale, taskbar=self.taskbar,
                )
            except Exception:  # noqa: BLE001 - тема не должна ронять виджет
                log.exception("тема «%s» не построилась", self.settings.theme)
                frame = None
            log.info("панель задач: %d px — еловая ветвь встанет впритык",
                     self.taskbar)
            if self.settings.theme == THEME_MARCH8:
                # Задача 24: у «8 Марта» нет статичного полотна — вместо него
                # живые цветы, которые рисуются своими маленькими окнами.
                self._ensure_garden()
        self.theme_key = key
        renderer.set_theme(frame, self.bounds)
        log.info("тема рабочего стола: %s, масштаб декораций x%.2f",
                 THEME_LABELS.get(self.settings.theme, self.settings.theme),
                 self.settings.decor_scale)

    # -- цветы «8 Марта» (задачи 24, 25 и 26) --------------------------------
    def _ensure_garden(self) -> themes.FlowerGarden:
        """Достаёт сад цветов, читая `assets\\themes\\flowers` один раз.

        Задача 27: размер цветка берётся из **единственного** ползунка
        «Масштаб декораций» (`themes.flower_size(settings.decor_scale)`):
        1.0 — нормальный цветок 56×56, 0.5 — вдвое мельче, 2.0 — вдвое крупнее.
        Сменился масштаб — сад пересобирается под новый кадр.
        """
        size = themes.flower_size(self.settings.decor_scale)
        garden = getattr(self, "flowers", None)
        if (garden is not None and garden.available
                and self.garden_scale == size):
            return garden
        self.flowers = themes.make_garden(self.bounds, rng=self.rng, size=size)
        self.garden_scale = size
        if not self.flowers.available:
            log.info("цветы «8 Марта» не найдены: положите flower_00..03.png "
                     "в assets\\themes\\flowers")
        else:
            log.info("цветы «8 Марта»: масштаб декораций x%.2f — полотно %dx%d",
                     self.settings.decor_scale, size, size)
        return self.flowers

    def _tick_flowers(self, dt: float) -> None:
        """Ведёт сад цветов: появление, распускание, увядание (задача 24).

        Цветок появляется раз в 5–10 секунд в случайном месте уже окрашенным и в
        этом цвете распускается. Сад работает только в теме «8 Марта», а размер
        цветка берётся из отдельного ползунка (задача 26).
        """
        renderer = getattr(self, "renderer", None)
        if renderer is None:
            return
        garden = getattr(self, "flowers", None)
        if self.settings.theme != THEME_MARCH8:
            if garden is not None and garden.count:
                garden.clear()
                renderer.hide_flowers()
            return
        garden = self._ensure_garden()
        if not garden.available:
            return
        garden.tick(dt)
        renderer.draw_flowers(garden.placements())

    # -- аксессуар на мыши ---------------------------------------------------
    def _apply_accessory(self, force: bool = False) -> None:
        """Надевает/снимает аксессуар, когда настройка изменилась.

        Файла может не быть (Заказчик выбрал `hat`, а картинку не положил) —
        тогда аксессуар просто не рисуется, а в лог идёт предупреждение.
        Задача 25: любая ошибка (битый PNG, слишком большой файл, окно не
        создалось) ловится здесь — программа НЕ падает при смене аксессуара.
        """
        renderer = getattr(self, "renderer", None)
        if renderer is None:
            return
        key = self.settings.accessory
        if not force and key == self.accessory_key:
            return
        skin = None
        try:
            skin = accessories.load(key, metrics=self.bat_metrics)
        except Exception:  # noqa: BLE001 - аксессуар не должен ронять виджет
            log.exception("аксессуар «%s» не загрузился — оставляю без него", key)
            skin = None
        if skin is None and key not in (accessories.ACCESSORY_NONE, ""):
            log.warning("аксессуар «%s» не надет: нет файла в %s",
                        key, config.ACCESSORIES_DIR)
        self.accessory_key = key
        try:
            renderer.set_accessory(skin)
        except Exception:  # noqa: BLE001 - окно аксессуара тоже может не создаться
            log.exception("аксессуар «%s» не надет: окно не создалось", key)
            return
        log.info("аксессуар: %s", accessories.label_for(key) if skin else "без аксессуара")

    # -- цикл ---------------------------------------------------------------
    def run(self) -> int:
        self.setup()
        self.running = True
        self.started_at = time.perf_counter()
        last = self.started_at
        next_frame = self.started_at
        try:
            while self.running:
                now = time.perf_counter()
                dt = min(now - last, config.MAX_FRAME_TIME)
                last = now

                for hotkey_id in self.pump.pump():
                    self._on_hotkey(hotkey_id)
                self._watch_fullscreen()
                self._apply_pending_settings()
                if not self.paused and self.visible:
                    self._tick(dt)

                if self.duration is not None and now - self.started_at >= self.duration:
                    log.info("--duration %.1f с отработано, выходим", self.duration)
                    break

                next_frame += 1.0 / config.FPS
                sleep_for = next_frame - time.perf_counter()
                if sleep_for > 0:
                    time.sleep(sleep_for)
                else:
                    next_frame = time.perf_counter()  # не копим долг
        finally:
            self._shutdown()
        return 0

    def _tick(self, dt: float) -> None:
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.apply_settings()
        self._poll_importer()
        self._apply_theme()
        self._tick_flowers(dt)
        self._poll_clicks()
        self._tick_reactions(dt)

        cursor = self.cursor.update(dt)
        self.apples.update(dt)

        eaten = self.bat.update(dt, cursor, self.apples)
        if eaten is not None:
            self.apples.remove(eaten)

        self.mood.drift(dt)
        self._progress_save_timer -= dt
        if self._progress_save_timer <= 0.0:
            self.mood.save()
            self.friendship.save()
            self._progress_save_timer = config.MOOD_SAVE_PERIOD

        clip_name, clip_fps = self.bat.clip
        sheet = self.library.sheet_for_state(clip_name)
        self.animator.set_clip(clip_name, clip_fps, len(sheet))
        index = self.animator.advance(dt)
        held = self.bat.held_frame
        if held is not None:
            # сон: держим случайно выбранную позу, а не перелистываем кадры
            index = self.animator.hold(held)

        # Задачи 25 и 26: мышь и яблоки, попавшие в её рамку, рисуются ОДНИМ
        # окном — яблоко ПОВЕРХ мыши. Отдельные окна мыши и этих яблок прячутся.
        overlay = self._overlay_apples()
        if overlay:
            self.renderer.draw_bat_with_apples(
                self.renderer.bat_frame(sheet, index, self.bat.facing_left),
                [(self.renderer.apple_frame(apple.frame_index), dx, dy)
                 for apple, dx, dy in overlay],
                self.bat.body.x, self.bat.body.y,
            )
        else:
            self.renderer.hide_eat()
            self.renderer.draw_bat(
                sheet, index, self.bat.facing_left, self.bat.body.x, self.bat.body.y
            )
        self._draw_accessory()
        self.renderer.draw_apples(self.apples.apples,
                                  hidden={id(apple) for apple, _dx, _dy in overlay})
        self._draw_reactions()
        self.frames += 1

    def _overlay_apples(self):
        """Яблоки, которые надо нарисовать ПОВЕРХ мыши (задача 26).

        Возвращает `[(яблоко, dx, dy)]`, где `dx`/`dy` — смещение центра яблока
        от центра мыши. Берём все яблоки, чей центр попал в рамку спрайта мыши:
        отдельными окнами они были бы закрыты мышью (`SetWindowPos` порядок между
        двумя topmost-окнами не держит), а в общем кадре яблоко всегда сверху.

        Яблоко «в зубах» (`EAT`) добавляется всегда и со сдвигом от мордочки —
        так видны укусы.
        """
        bat = getattr(self, "bat", None)
        apples = getattr(self, "apples", None)
        renderer = getattr(self, "renderer", None)
        if bat is None or apples is None:
            return []
        half_w, half_h = config.BAT_SIZE / 2.0, config.BAT_SIZE / 2.0
        layer = getattr(renderer, "bat_layer", None)
        if layer is not None:
            half_w = layer.window.width / 2.0
            half_h = layer.window.height / 2.0
        eaten_apple, offset = self._eaten_apple()
        items = []
        for apple in apples.apples:
            if apple is eaten_apple:
                items.append((apple, offset[0], offset[1]))
                continue
            dx = float(apple.x) - bat.body.x
            dy = float(apple.y) - bat.body.y
            if abs(dx) <= half_w and abs(dy) <= half_h:
                items.append((apple, dx, dy))
        return items

    def _eaten_apple(self):
        """Яблоко «в зубах» и смещение его отрисовки (задача 23).

        Пока мышь ест (`EAT`), её яблоко рисуется поверх мыши и смещается чуть
        ниже и в сторону от мордочки — иначе голова закрывала бы укусы.
        """
        target = self.bat.target
        if (self.bat.state is not BatState.EAT or target is None
                or target not in self.apples.apples):
            return (None, (0.0, 0.0))
        return (target, apple_draw_offset(self.bat.facing_left))

    # -- реакции: сердечко по клику и эхолокация (задача 22) ----------------
    def _poll_clicks(self) -> None:
        """Клик по мышке (если включена кликабельность) → сердечко и дружба."""
        clicks = win_overlay.take_clicks()
        if not clicks:
            return
        # Задача 25: клик — это активность пользователя, даже если курсор не
        # сдвинулся. Такой клик обнуляет таймер простоя и будит мышь.
        cursor = getattr(self, "cursor", None)
        if cursor is not None:
            cursor.note_activity()
        if not self.settings.clickable:
            return
        for _ in clicks:
            self._pet_bat()

    def _pet_bat(self) -> None:
        """Погладили мышку: сердечко над ней на секунду и плюс к дружбе.

        Задача 23: дружная мышь (> 70 %) может принести яблоко в подарок —
        она берёт его под крыло, как обычную добычу.
        """
        log.info("мышку погладили: (%.0f, %.0f)", self.bat.body.x, self.bat.body.y)
        self.friendship.note_petted()
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play("chime")
        self._start_reaction(reactions.HEART)
        if self.bat.may_bring_gift():
            apple = self.bat.bring_gift(self.apples)
            if apple is not None:
                log.info("дружная мышь принесла яблоко в подарок: (%.0f, %.0f)",
                         apple.x, apple.y)

    def _start_reaction(self, name: str) -> None:
        """Показывает реакцию с начала (если картинка для неё есть)."""
        reaction = self.reactions.get(name)
        if reaction is None:
            return
        self._active_reactions[name] = 0.0
        log.info("реакция «%s» на %.1f с", name, reaction.duration)

    def _tick_reactions(self, dt: float) -> None:
        """Ведёт время показа реакций и запускает эхолокацию раз в 10–15 с."""
        for name in list(self._active_reactions):
            elapsed = self._active_reactions[name] + dt
            reaction = self.reactions.get(name)
            if reaction is None or elapsed >= reaction.duration:
                self._active_reactions.pop(name, None)
                renderer = getattr(self, "renderer", None)
                if renderer is not None:
                    renderer.hide_reaction(name)
                continue
            self._active_reactions[name] = elapsed

        if reactions.ECHO not in self.reactions:
            return
        self._echo_timer -= dt
        if self._echo_timer > 0.0:
            return
        self._echo_timer = self.rng.uniform(
            config.ECHO_INTERVAL_MIN, config.ECHO_INTERVAL_MAX
        )
        if reactions.ECHO in self._active_reactions:
            return
        if self._bat_flying():
            self._start_reaction(reactions.ECHO)

    def _bat_flying(self) -> bool:
        """Летит ли мышь (эхолокация бывает только в полёте)."""
        flying = ("patrol", "hunt", "curious", "flee", "sated")
        return self.bat.state.value in flying

    def _draw_reactions(self) -> None:
        """Рисует активные реакции вокруг мыши (затухание — по времени)."""
        if not self._active_reactions:
            return
        renderer = getattr(self, "renderer", None)
        if renderer is None:
            return
        for name, elapsed in self._active_reactions.items():
            reaction = self.reactions.get(name)
            if reaction is None or reaction.duration <= 0.0:
                continue
            progress = min(1.0, elapsed / reaction.duration)
            center_x, center_y = reaction.center(
                self.bat.body.x, self.bat.body.y, progress
            )
            renderer.draw_reaction(reaction, progress, center_x, center_y)

    def _draw_accessory(self) -> None:
        """Рисует шляпу на макушке мыши (если надета).

        Задача 23: направление передаётся как `facing_left`, а зеркальность
        считает рендерер (`sprite_mirror`) — шляпа отражается вместе с мышью.
        Задача 26: ошибка отрисовки (окно уже уничтожили при смене аксессуара)
        только логируется — виджет не падает.
        """
        renderer = getattr(self, "renderer", None)
        accessory = getattr(renderer, "accessory", None)
        if accessory is None:
            return
        try:
            center_x, center_y = accessory.anchor(
                self.bat.body.x, self.bat.body.y, self.bat.facing_left
            )
            renderer.draw_accessory(center_x, center_y, self.bat.facing_left)
        except Exception:  # noqa: BLE001 - аксессуар не должен ронять виджет
            log.exception("аксессуар «%s» не нарисовался", accessory.name)
            try:
                renderer.set_accessory(None)
            except Exception:  # noqa: BLE001
                pass
            self.accessory_key = None

    def _on_hotkey(self, hotkey_id: int) -> None:
        if hotkey_id == config.HOTKEY_QUIT_ID:
            log.info("Ctrl+Alt+Q — выход")
            self.running = False
        elif hotkey_id == config.HOTKEY_PAUSE_ID:
            self.paused = not self.paused
            log.info("пауза: %s", "вкл" if self.paused else "выкл")
        elif hotkey_id == config.HOTKEY_TOGGLE_ID:
            log.info("Ctrl+Alt+H — показать/скрыть")
            self.toggle_visible()
        elif hotkey_id == config.HOTKEY_SETTINGS_ID:
            log.info("Ctrl+Alt+S — настройки")
            self.open_settings()

    # -- автоскрытие в полноэкранном режиме (фишка) --------------------------
    def _watch_fullscreen(self) -> None:
        """Прячет мышь, пока на переднем плане игра/видео во весь экран."""
        if self.fullscreen is None:
            return
        if not self.settings.hide_in_fullscreen:
            if self._auto_hidden:
                self.show_widget()
            return
        if self.fullscreen.poll():
            if self.visible:
                self._auto_hidden = True
                self.hide_widget("полный экран")
        elif self._auto_hidden:
            self.show_widget()

    # -- показать/скрыть ----------------------------------------------------
    def hide_widget(self, reason: str = "") -> None:
        if not self.visible:
            return
        self.visible = False
        renderer = getattr(self, "renderer", None)
        if renderer is not None:
            renderer.hide_all()
        log.info("мышь скрыта%s", f": {reason}" if reason else "")
        self._refresh_tray()

    def show_widget(self) -> None:
        if self.visible:
            return
        self.visible = True
        self._auto_hidden = False
        renderer = getattr(self, "renderer", None)
        if renderer is not None:
            renderer.refresh_theme()      # оверлей темы возвращаем вместе с мышью
        log.info("мышь снова на экране")
        self._refresh_tray()

    def toggle_visible(self) -> None:
        if self.visible:
            self._auto_hidden = False
            self.hide_widget("скрыто вручную")
        else:
            self.show_widget()

    def _refresh_tray(self) -> None:
        tray = getattr(self, "tray", None)
        if tray is not None:
            tray.refresh()

    # -- интерфейс: настройки и выход ---------------------------------------
    def open_settings(self) -> None:
        from bat.settings_window import SettingsWindow

        if self.settings_window is None:
            self.settings_window = SettingsWindow(
                self.settings,
                mood=self.mood,
                friendship=self.friendship,
                on_save=self._on_settings_saved,
                status=self.status_text,
                on_about=self.open_about,
                on_help=self.open_help,
            )
        if not self.settings_window.open():
            log.info("окно настроек уже открыто — показываю его снова")

    def open_about(self) -> None:
        """Окно «О программе»: версия, автор, список фишек, лицензия.

        Задача 23: ссылок на GitHub здесь больше нет, задача 26 — нет и
        кнопки дневника: дневник из программы удалён полностью.
        """
        from bat.info_window import about_window

        if self.about_window is None:
            self.about_window = about_window()
        if not self.about_window.open():
            log.info("окно «О программе» уже открыто — показываю его снова")

    def open_help(self) -> None:
        """Окно «Справка»: как кормить и гладить, клавиши, меню трея."""
        from bat.info_window import help_window

        if self.help_window is None:
            self.help_window = help_window()
        if not self.help_window.open():
            log.info("окно «Справка» уже открыто — показываю его снова")

    def open_link(self, url: str) -> bool:
        """Ссылка из «О программе» открывается системным браузером."""
        from bat.info_window import open_url

        return open_url(url)

    def _on_settings_saved(self) -> None:
        """Настройки сохранены — просим ГЛАВНЫЙ поток применить их.

        Задача 26 (багофикс вылета): окно настроек и меню трея живут в своих
        потоках, а окна Win32 (`Renderer`) трогать из чужого потока нельзя.
        Раньше при переключении аксессуара «шляпа» → «бант» окно старой шляпы
        уничтожалось прямо из потока окна настроек, пока цикл рисовал в него
        кадр, — программа вылетала. Теперь здесь только лог и флаг, а сами
        применения делает `_apply_pending_settings()` в потоке цикла.
        """
        log.info(
            "настройки применены без перезапуска: скорость x%.2f, яблоко %.0f с, "
            "реакция %.0f px, автоскрытие %s, характер: %s, звук: эффекты %s "
            "%.0f %%, музыка %s %.0f %%, тема: %s, масштаб декораций x%.2f, "
            "аксессуар: %s",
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
        )
        audio = getattr(self, "audio", None)
        if audio is not None:
            # звук потокобезопасен: микшер сам решает, что и когда играть
            audio.apply_settings(force=True)
        self._settings_dirty = True

    def _apply_pending_settings(self) -> None:
        """Применяет настройки, сохранённые из чужих потоков (задача 26).

        Только здесь (в потоке цикла) можно пересобирать оверлей темы, надевать
        и снимать аксессуар и менять кликабельность окна мыши: всё это создаёт и
        уничтожает окна Win32.
        """
        if not self._settings_dirty:
            return
        self._settings_dirty = False
        self._apply_theme(force=True)
        self._apply_accessory(force=True)
        renderer = getattr(self, "renderer", None)
        if renderer is not None:
            renderer.set_clickable(self.settings.clickable)
        if not self.settings.hide_in_fullscreen and self._auto_hidden:
            self.show_widget()

    def status_text(self) -> str:
        """Строка о состоянии мыши для окна настроек (по-русски, без техножаргона)."""
        bat = getattr(self, "bat", None)
        apples = getattr(self, "apples", None)
        carrying = " (несёт яблоко)" if bat is not None and bat.is_carrying else ""
        state = STATE_LABELS.get(bat.state.value, "летает") if bat else "—"
        return (
            f"Настроение: {self.mood.label} ({self.mood.level}%) · "
            f"занятие: {state} · "
            f"сытость: {bat.satiety if bat else '—'} · "
            f"яблок: {apples.count if apples else 0}{carrying} · "
            f"тема: {THEME_LABELS.get(self.settings.theme, self.settings.theme)} · "
            f"аксессуар: {accessories.label_for(self.settings.accessory).lower()}"
        )

    def request_quit(self) -> None:
        """«Выход» в трее: сначала спрашиваем подтверждение."""
        from bat.settings_window import confirm_exit

        if confirm_exit():
            log.info("выход подтверждён в трее")
            self.quit_now()
        else:
            log.info("выход отменён")

    def quit_now(self) -> None:
        """Выход без диалога (подтверждение уже получено)."""
        log.info("виджет закрывается")
        self.running = False

    def _shutdown(self) -> None:
        self.running = False
        # Окно настроек живёт в своём потоке и с задачей 21 просто прячется —
        # при выходе просим его закрыться по-настоящему. Окна «Справка» и
        # «О программе» (задача 23) тоже закрываются, а не остаются висеть.
        window = getattr(self, "settings_window", None)
        if window is not None and window.is_open:
            window.close()
        for name in ("about_window", "help_window"):
            info = getattr(self, name, None)
            if info is not None and info.is_open:
                info.close()
        tray = getattr(self, "tray", None)
        if tray is not None:
            tray.stop()
            self.tray = None
        if getattr(self, "pump", None):
            self.pump.unregister_hotkeys()
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.stop()
        if getattr(self, "renderer", None):
            self.renderer.shutdown()
        mood = getattr(self, "mood", None)
        if mood is not None:
            mood.save(force=True)
        friendship = getattr(self, "friendship", None)
        if friendship is not None:
            friendship.save(force=True)

        elapsed = time.perf_counter() - self.started_at if self.started_at else 0.0
        fps = self.frames / elapsed if elapsed > 0 else 0.0
        state = self.bat.state.value if getattr(self, "bat", None) else "-"
        log.info(
            "итог: кадров %d за %.1f с (%.1f fps), состояние %s, яблок %d, сытость %d, "
            "настроение %s (%d), дружба %s (%d)",
            self.frames, elapsed, fps, state,
            self.apples.count if getattr(self, "apples", None) else 0,
            self.bat.satiety if getattr(self, "bat", None) else 0,
            mood.label if mood is not None else "-",
            mood.level if mood is not None else 0,
            friendship.label if friendship is not None else "-",
            friendship.level if friendship is not None else 0,
        )

    # -- проверка Win32-слоя без запуска поведения --------------------------
    def self_test(self) -> int:
        """Создаёт окно, рисует кадр, двигает его и сверяет координаты."""
        dpi_mode = win_overlay.enable_dpi_awareness()
        bounds = win_overlay.virtual_screen_rect()
        log.info("self-test: DPI=%s, рабочий стол=%s", dpi_mode, bounds)

        library = SpriteLibrary.load(config.ASSETS_DIR)
        frame = library.sheet_for_state("fly").frame(0)
        log.info(
            "self-test: кадр %dx%d, %d байт",
            frame.width, frame.height, len(frame.pixels),
        )

        window = win_overlay.LayerWindow(
            "BatWidget:self-test", frame.width, frame.height
        )
        window.create()
        try:
            left, top, right, bottom = bounds
            x = (left + right) // 2 - frame.width // 2
            y = (top + bottom) // 2 - frame.height // 2
            window.blit(frame.pixels, x, y)
            window.show()

            placed = window.rect()
            placed_ok = (
                placed[0] == x
                and placed[1] == y
                and placed[2] - placed[0] == frame.width
                and placed[3] - placed[1] == frame.height
            )
            log.info(
                "self-test: окно %s, ждали (%d, %d, %d, %d) — %s",
                placed, x, y, x + frame.width, y + frame.height,
                "ок" if placed_ok else "не совпало",
            )

            window.move(x + 40, y + 40)
            moved = window.rect()
            moved_ok = moved[0] == x + 40 and moved[1] == y + 40
            log.info(
                "self-test: перемещение %s — %s",
                moved[:2], "ок" if moved_ok else "не совпало",
            )

            time.sleep(0.3)  # дать Windows отрисовать кадр
            window.hide()
        finally:
            window.destroy()

        ok = placed_ok and moved_ok
        log.info("self-test: %s", "OK" if ok else "FAIL")
        return 0 if ok else 1
