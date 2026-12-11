# -*- coding: utf-8 -*-
"""Отрисовка: одна сущность — одно прозрачное окно со спрайтом.

Окна создаются один раз, дальше меняется только содержимое (`blit`) или позиция
(`move`). Яблоки статичны, поэтому перерисовываются лишь при изменении кадра.
"""

from __future__ import annotations

from bat import config, win_overlay
from bat.entity_apple import Apple
from bat.log import get_logger
from bat.sprites import Frame, SpriteLibrary, SpriteSheet
from bat.win_overlay import LayerWindow

log = get_logger()

APPLE_SERIES = "apple"


def sprite_mirror(facing_left: bool) -> bool:
    """Отражать ли спрайт мыши по горизонтали (задача 23).

    Исходные кадры Заказчика нарисованы **смотрящими влево**: летит влево —
    показываем как есть, летит вправо — отражаем зеркально. Раньше условие было
    перевёрнуто, поэтому мышь летала «спиной вперёд».
    """
    return not bool(facing_left)


def apple_draw_offset(facing_left: bool) -> tuple[float, float]:
    """Смещение яблока, которое мышь ест: чуть ниже и в сторону от мордочки.

    Так видно укусы: яблоко не прячется за головой (`EAT_APPLE_OFFSET_*`).
    Сторона смещения зависит от направления полёта.
    """
    side = -1.0 if facing_left else 1.0
    return (config.EAT_APPLE_OFFSET_X * side, config.EAT_APPLE_OFFSET_Y)


# --- композитный кадр «мышь + яблоко» (задача 25) ---------------------------
def _blend_premultiplied(canvas: bytearray, width: int, height: int,
                         frame: Frame, left: int, top: int) -> None:
    """Накладывает premultiplied BGRA кадр на холст (обычный source-over).

    Обе картинки уже премультиплицированы (`sprites.frame_from_image`), поэтому
    наложение — это просто `dst = src + dst * (1 - alpha_src)`: без умножения
    цветов на альфу и без светлой каймы по краям.
    """
    pixels = frame.pixels
    for y in range(frame.height):
        canvas_y = top + y
        if not (0 <= canvas_y < height):
            continue
        source_row = y * frame.width * 4
        canvas_row = canvas_y * width * 4
        for x in range(frame.width):
            canvas_x = left + x
            if not (0 <= canvas_x < width):
                continue
            source = source_row + x * 4
            alpha = pixels[source + 3]
            if alpha == 0:
                continue
            target = canvas_row + canvas_x * 4
            if alpha == 255:
                canvas[target:target + 4] = pixels[source:source + 4]
                continue
            keep = 255 - alpha
            for channel in range(4):
                value = pixels[source + channel] + canvas[target + channel] * keep // 255
                canvas[target + channel] = 255 if value > 255 else value


def compose_frames(width: int, height: int,
                   pieces) -> Frame:
    """Собирает один кадр из нескольких картинок со смещениями.

    `pieces` — список `(кадр, left, top)`: левый верхний угол каждой картинки на
    холсте. Порядок в списке — порядок рисования: первый кадр самый нижний,
    последний — самый верхний (мышь, потом яблоко).
    """
    canvas = bytearray(max(1, int(width)) * max(1, int(height)) * 4)
    for frame, left, top in pieces:
        _blend_premultiplied(canvas, width, height, frame,
                             int(round(left)), int(round(top)))
    return Frame(int(width), int(height), bytes(canvas))


def compose_with_apple(bat_frame: Frame, apple_frame: Frame,
                       offset: tuple[float, float] = (0.0, 0.0)
                       ) -> tuple[Frame, float, float]:
    """Мышь и яблоко ОДНИМ кадром: яблоко поверх мыши (задача 25).

    Возвращает `(кадр, dx, dy)`: кадр-композит и смещение его центра от центра
    мыши. Холст — объединение картинки мыши и яблока, поэтому яблоко не
    обрезается, даже если его окно больше спрайта.
    """
    bat_width, bat_height = bat_frame.width, bat_frame.height
    apple_width, apple_height = apple_frame.width, apple_frame.height
    apple_x = bat_width / 2.0 + offset[0]
    apple_y = bat_height / 2.0 + offset[1]
    left = min(0.0, apple_x - apple_width / 2.0)
    top = min(0.0, apple_y - apple_height / 2.0)
    right = max(float(bat_width), apple_x + apple_width / 2.0)
    bottom = max(float(bat_height), apple_y + apple_height / 2.0)
    width = max(1, int(round(right - left)))
    height = max(1, int(round(bottom - top)))
    frame = compose_frames(width, height, (
        (bat_frame, -left, -top),
        (apple_frame, apple_x - apple_width / 2.0 - left,
         apple_y - apple_height / 2.0 - top),
    ))
    return (frame, left + width / 2.0 - bat_width / 2.0,
            top + height / 2.0 - bat_height / 2.0)


class SpriteLayer:
    """Окно под один спрайт фиксированного размера (центр задаётся координатами)."""

    def __init__(self, name: str, width: int, height: int) -> None:
        self.window = LayerWindow(name, width, height)
        self.window.create()
        self._pixels: bytes | None = None
        self._position: tuple[int, int] | None = None

    @property
    def alive(self) -> bool:
        """Живо ли окно слоя (задача 26: после `destroy()` рисовать некуда)."""
        return self.window.hwnd is not None

    def draw(self, frame: Frame, center_x: float, center_y: float) -> None:
        if not self.alive:                      # окно уже уничтожили — не падаем
            return
        if (frame.width, frame.height) != (self.window.width, self.window.height):
            raise ValueError(
                f"кадр {frame.width}x{frame.height} не влезает в окно "
                f"{self.window.width}x{self.window.height}"
            )
        x = int(round(center_x - frame.width / 2.0))
        y = int(round(center_y - frame.height / 2.0))
        self.window.show()

        if frame.pixels is self._pixels and (x, y) == self._position:
            return                      # ничего не изменилось — не трогаем окно
        if frame.pixels is self._pixels:
            self.window.move(x, y)
        else:
            self.window.blit(frame.pixels, x, y)
        self._pixels = frame.pixels
        self._position = (x, y)

    def hide(self) -> None:
        if not self.alive:
            return
        self.window.hide()
        self._pixels = None
        self._position = None

    def destroy(self) -> None:
        self.window.destroy()
        self._pixels = None
        self._position = None


class Renderer:
    """Держит окна мыши, яблок и аксессуара, следит за порядком окон.

    Порядок снизу вверх: оверлей темы → яблоки → мышь → аксессуар (шляпа выше
    мыши, иначе её срезало бы краем спрайта).

    Задача 23: яблоко, которое мышь **ест**, должно быть видно поверх мыши.
    Задача 25: `SetWindowPos` порядок окон между двумя разными окнами не держал
    (яблоко то пряталось, то мигало). Поэтому во время еды окно мыши и окно
    съедаемого яблока **скрываются**, а мышь с яблоком рисуется ОДНИМ кадром в
    одном временном окне (`draw_eat()` → `compose_with_apple`). После еды окна
    возвращаются на место (`hide_eat()`).
    """

    def __init__(self, library: SpriteLibrary, bounds=None) -> None:
        self.library = library
        self.bounds = bounds

        bat_width, bat_height = library.sheet_or_default("fly").size
        self.bat_layer = SpriteLayer("BatWidget:bat", bat_width, bat_height)

        self.apple_sheet = library.sheet_or_default(APPLE_SERIES)
        apple_width, apple_height = self.apple_sheet.size
        self.apple_layers = [
            SpriteLayer(f"BatWidget:apple{i}", apple_width, apple_height)
            for i in range(config.APPLE_MAX)
        ]
        for layer in self.apple_layers:
            layer.window.place_below(self.bat_layer.window)
        self.bat_layer.window.keep_on_top()
        # «мышь с яблоком» — одно временное окно на время еды (задача 25)
        self.eat_layer: SpriteLayer | None = None
        self._eat_cache: dict[tuple, tuple] = {}

        self.theme_layer: SpriteLayer | None = None   # оверлей праздничной темы
        self._theme_frame: Frame | None = None
        self.accessory_layer: SpriteLayer | None = None
        self.accessory = None               # bat.accessories.AccessorySkin
        # цветы «8 Марта» (задача 24): своё маленькое окно на каждый цветок
        self.flower_layers: list[SpriteLayer] = []
        self._flower_size: tuple[int, int] | None = None
        # реакции вокруг мыши (сердечко, эхо) — своё окно на каждую (задача 22)
        self.reaction_layers: dict[str, SpriteLayer] = {}
        log.info(
            "окна готовы: мышь %dx%d, яблок %d по %dx%d",
            bat_width, bat_height, len(self.apple_layers), apple_width, apple_height,
        )


    # -- мышь ---------------------------------------------------------------
    def bat_frame(self, sheet: SpriteSheet, index: int, facing_left: bool) -> Frame:
        """Кадр мыши с учётом направления полёта (тот же, что у `draw_bat`)."""
        return sheet.frame(index, sprite_mirror(facing_left))

    def apple_frame(self, index: int) -> Frame:
        """Кадр яблока по числу укусов (для общего кадра «мышь с яблоком»)."""
        return self.apple_sheet.frame(index)

    def draw_bat(self, sheet: SpriteSheet, index: int, facing_left: bool,
                 center_x: float, center_y: float) -> None:
        """Рисует кадр мыши; сторона спрайта считается по `sprite_mirror`."""
        self.bat_layer.draw(self.bat_frame(sheet, index, facing_left),
                            center_x, center_y)

    # -- яблоки -------------------------------------------------------------
    def draw_apples(self, apples: list[Apple], eaten: Apple | None = None,
                    hidden=()) -> None:
        """Рисует яблоки на столе, кроме ушедших в общий кадр.

        Задача 25: съедаемое яблоко отдельным окном больше не рисуется — оно
        входит в общий кадр `draw_bat_with_apples()`, где лежит поверх мыши.

        Задача 26: `hidden` — `id()` яблок, которые тоже попали в общий кадр
        (мышь села на яблоко или несёт его под крылом). Их отдельные окна
        прячутся, иначе яблоко было бы видно дважды.
        """
        hidden_ids = set(hidden) if hidden else set()
        sheet = self.apple_sheet
        for index, layer in enumerate(self.apple_layers):
            if index >= len(apples):
                layer.hide()
                continue
            apple = apples[index]
            if apple is eaten or id(apple) in hidden_ids:
                layer.hide()               # это яблоко покажет общий кадр
                continue
            layer.draw(sheet.frame(apple.frame_index), apple.x, apple.y)

    # -- «мышь с яблоками» одним окном (задачи 25 и 26) ---------------------
    def _eat_layer_for(self, size: tuple[int, int]) -> SpriteLayer:
        """Достаёт временное окно под общий кадр; размер изменился — пересоздаёт."""
        layer = self.eat_layer
        if (layer is not None and layer.alive
                and (layer.window.width, layer.window.height) == size):
            return layer
        if layer is not None:
            layer.destroy()
        layer = SpriteLayer("BatWidget:eat", size[0], size[1])
        # Порядок: яблоки → «мышь с яблоком» → аксессуар. Сначала поднимаем окно
        # в топмостовый слой, потом опускаем под шляпу: `keep_on_top()` сам по
        # себе ставит окно выше всех.
        layer.window.keep_on_top()
        self.apple_layers[0].window.place_below(layer.window)
        if self.accessory_layer is not None:
            layer.window.place_below(self.accessory_layer.window)
        self.eat_layer = layer
        log.info("окно «мышь с яблоками»: %dx%d", size[0], size[1])
        return layer

    def draw_bat_with_apples(self, bat_frame: Frame, apples,
                            center_x: float, center_y: float) -> None:
        """Мышь и яблоки ОДНИМ кадром: яблоки видны ПОВЕРХ мыши.

        `apples` — список `(кадр яблока, dx, dy)`: смещение центра яблока от
        центра мыши. Холст — объединение картинки мыши и всех яблок, поэтому
        яблоко не обрезается, даже если выходит за спрайт мыши.

        Задача 25: это единственный способ гарантировать порядок — `SetWindowPos`
        между двумя topmost-окнами порядок не держал, и яблоко то пряталось, то
        мигало. Задача 26: так же рисуются ВСЕ яблоки, попавшие в рамку мыши
        (едят, несут под крылом, сели сверху), иначе мышь их закрывала.

        Отдельное окно мыши на это время прячется, окна яблок прячет
        `draw_apples()`. Оба возвращаются, когда общий кадр не нужен
        (`hide_eat()`).
        """
        items = list(apples or ())
        if not items:
            self.hide_eat()
            self.bat_layer.draw(bat_frame, center_x, center_y)
            return

        bat_width, bat_height = bat_frame.width, bat_frame.height
        left = top = 0.0
        right, bottom = float(bat_width), float(bat_height)
        placed: list[tuple[Frame, float, float]] = []
        for apple_frame, dx, dy in items:
            apple_left = bat_width / 2.0 + dx - apple_frame.width / 2.0
            apple_top = bat_height / 2.0 + dy - apple_frame.height / 2.0
            placed.append((apple_frame, apple_left, apple_top))
            left = min(left, apple_left)
            top = min(top, apple_top)
            right = max(right, apple_left + apple_frame.width)
            bottom = max(bottom, apple_top + apple_frame.height)

        width = max(1, int(round(right - left)))
        height = max(1, int(round(bottom - top)))
        key = (id(bat_frame),
               tuple((id(frame), int(round(dx)), int(round(dy)))
                     for frame, dx, dy in items))
        apple_frames = tuple(frame for frame, _dx, _dy in items)
        cached = self._eat_cache.get(key)
        if (cached is not None and cached[0] is bat_frame
                and len(cached[1]) == len(apple_frames)
                and all(one is two for one, two in zip(cached[1], apple_frames))):
            frame, shift_x, shift_y = cached[2], cached[3], cached[4]
        else:
            pieces = [(bat_frame, -left, -top)]
            for apple_frame, apple_left, apple_top in placed:
                pieces.append((apple_frame, apple_left - left, apple_top - top))
            frame = compose_frames(width, height, pieces)
            shift_x = left + width / 2.0 - bat_width / 2.0
            shift_y = top + height / 2.0 - bat_height / 2.0
            if len(self._eat_cache) > 62:      # кадры пересобрали — чистим старьё
                self._eat_cache.clear()
            self._eat_cache[key] = (bat_frame, apple_frames, frame,
                                    shift_x, shift_y)
        layer = self._eat_layer_for((frame.width, frame.height))
        self.bat_layer.hide()                  # окно мыши на время общего кадра
        layer.draw(frame, center_x + shift_x, center_y + shift_y)

    def draw_eat(self, bat_frame: Frame, apple_frame: Frame | None,
                 center_x: float, center_y: float,
                 offset: tuple[float, float] = (0.0, 0.0)) -> None:
        """Старое имя для одного яблока: `draw_bat_with_apples` (задача 25)."""
        if apple_frame is None:
            self.hide_eat()
            self.bat_layer.draw(bat_frame, center_x, center_y)
            return
        self.draw_bat_with_apples(bat_frame, ((apple_frame, offset[0], offset[1]),),
                                  center_x, center_y)

    def hide_eat(self) -> None:
        """Возвращает обычную отрисовку: общий кадр «мышь с яблоками» прячется."""
        if self.eat_layer is not None:
            self.eat_layer.hide()

    # -- цветы темы «8 Марта» (задача 24) ------------------------------------
    def draw_flowers(self, placements) -> None:
        """Рисует цветы отдельными маленькими окнами — по одному на цветок.

        `placements` — список `(кадр, x, y)` (центры на экране). Почему не
        полотно темы: пересобирать полноэкранную картинку на каждый кадр
        распускания слишком дорого (~80 мс на 3840×1200), а окно 56×56
        обновляется мгновенно. Цветы лежат **под** яблоками и мышью — это
        декорация рабочего стола.
        """
        items = list(placements)
        width = height = 0
        if items:
            width, height = items[0][0].width, items[0][0].height
        if items and (width, height) != self._flower_size:
            # Задача 27: размер цветка задаёт единственный ползунок «Масштаб
            # декораций» — окна цветов пересоздаются под новый кадр.
            for layer in self.flower_layers:
                layer.destroy()
            self.flower_layers.clear()
            self._flower_size = (width, height)
        while items and len(self.flower_layers) < len(items):
            layer = SpriteLayer(f"BatWidget:flower{len(self.flower_layers)}",
                                width, height)
            self.apple_layers[0].window.place_below(layer.window)
            self.flower_layers.append(layer)
        for index, layer in enumerate(self.flower_layers):
            if index >= len(items):
                layer.hide()          # окон может быть больше, чем цветов
                continue
            frame, x, y = items[index]
            layer.draw(frame, x, y)

    def hide_flowers(self) -> None:
        """Прячет все цветы (смена темы, «Показать/Скрыть», полный экран)."""
        for layer in self.flower_layers:
            layer.hide()

    # -- аксессуар (шляпа поверх мыши) --------------------------------------
    def set_accessory(self, accessory) -> bool:
        """Надевает аксессуар (`bat.accessories.AccessorySkin`) или снимает (`None`).

        Окно создаётся под размер картинки; при смене аксессуара окно
        пересоздаётся. Ставим его **над** мышью: шляпа должна быть видна
        целиком, даже если спрайт мыши кончается ниже.

        Задача 26: если новое окно не создалось (система отдала ошибку),
        старый аксессуар просто снимается, а виджет продолжает работать —
        исключение наружу не выходит.
        """
        if accessory is None:
            if self.accessory_layer is not None:
                self.accessory_layer.hide()
            self.accessory = None
            return False
        size = tuple(accessory.size)
        layer = self.accessory_layer
        if (layer is None or not layer.alive
                or (layer.window.width, layer.window.height) != size):
            if layer is not None:
                layer.destroy()
                self.accessory_layer = None
                self.accessory = None
            try:
                layer = SpriteLayer("BatWidget:accessory", *size)
            except Exception:  # noqa: BLE001 - окно не создалось, виджет живёт
                log.exception("окно аксессуара %dx%d не создалось", size[0], size[1])
                return False
            self.accessory_layer = layer
            self.bat_layer.window.place_below(layer.window)
            layer.window.keep_on_top()
            if self.eat_layer is not None:
                # общее окно «мышь с яблоком» должно остаться ПОД шляпой (задача 25)
                self.eat_layer.window.place_below(layer.window)
            log.info("окно аксессуара: %dx%d", size[0], size[1])
        self.accessory = accessory
        log.info("аксессуар надет: %s", accessory.name)
        return True

    def draw_accessory(self, center_x: float, center_y: float,
                       facing_left: bool = False,
                       mirror: bool | None = None) -> None:
        """Рисует надетый аксессуар в точке (`center_x`, `center_y`) его центра.

        `mirror` по умолчанию считается из направления полёта (`sprite_mirror`),
        чтобы шляпа отражалась вместе с мышью.
        """
        accessory = self.accessory
        layer = self.accessory_layer
        if accessory is None or layer is None:
            return
        mirrored = sprite_mirror(facing_left) if mirror is None else bool(mirror)
        layer.draw(accessory.frame_for(mirrored), center_x, center_y)

    # -- реакции вокруг мыши (задача 22) -------------------------------------
    def _reaction_layer(self, reaction) -> SpriteLayer:
        """Окно под реакцию; создаётся один раз на реакцию нужного размера."""
        size = tuple(reaction.size)
        layer = self.reaction_layers.get(reaction.name)
        if layer is not None and (layer.window.width, layer.window.height) == size:
            return layer
        if layer is not None:
            layer.destroy()
        layer = SpriteLayer(f"BatWidget:reaction:{reaction.name}", *size)
        # эхо расходится ВОКРУГ мыши — кладём его под мышью, а сердечко поверх
        if getattr(reaction, "behind", False):
            layer.window.place_below(self.bat_layer.window)
        else:
            self.bat_layer.window.place_below(layer.window)
            layer.window.keep_on_top()
        self.reaction_layers[reaction.name] = layer
        log.info("окно реакции «%s»: %dx%d", reaction.name, size[0], size[1])
        return layer

    def draw_reaction(self, reaction, progress: float,
                      center_x: float, center_y: float) -> None:
        """Рисует кадр реакции с затуханием в точке (`center_x`, `center_y`)."""
        layer = self._reaction_layer(reaction)
        layer.draw(reaction.frame_for(progress), center_x, center_y)

    def hide_reaction(self, name: str) -> None:
        """Убирает реакцию с экрана (окно остаётся, чтобы не создавать заново)."""
        layer = self.reaction_layers.get(name)
        if layer is not None:
            layer.hide()

    def hide_all_reactions(self) -> None:
        for name in list(self.reaction_layers):
            self.hide_reaction(name)

    # -- уборка -------------------------------------------------------------
    def hide_all(self) -> None:
        """Прячет мышь, яблоки, аксессуар и оверлей темы (полный экран или «Показать/Скрыть»)."""
        self.bat_layer.hide()
        for layer in self.apple_layers:
            layer.hide()
        self.hide_eat()
        if self.accessory_layer is not None:
            self.accessory_layer.hide()
        if self.theme_layer is not None:
            self.theme_layer.hide()
        self.hide_flowers()
        self.hide_all_reactions()
        log.info("виджет спрятан")

    # -- праздничная тема (оверлей на весь экран) ----------------------------
    def set_theme(self, frame: Frame | None, bounds=None) -> bool:
        """Ставит кадр темы на весь экран; `None` — убрать оверлей.

        Окно создаётся один раз под размер кадра (разрешение экрана) и лежит
        **под** яблоками и мышью, чтобы питомец оставался поверх гирлянды.
        """
        if frame is None:
            if self.theme_layer is not None:
                self.theme_layer.hide()
            self._theme_frame = None
            return False

        if bounds is not None:
            self.bounds = bounds
        if self.bounds is None:
            self.bounds = win_overlay.virtual_screen_rect()

        size = (frame.width, frame.height)
        window = self.theme_layer.window if self.theme_layer is not None else None
        if window is None or (window.width, window.height) != size:
            if self.theme_layer is not None:
                self.theme_layer.destroy()
            self.theme_layer = SpriteLayer("BatWidget:theme", *size)
            self.theme_layer.window.place_below(self.apple_layers[0].window)
        self._theme_frame = frame
        self._draw_theme()
        log.info("оверлей темы: окно %dx%d на экране", frame.width, frame.height)
        return True

    def _draw_theme(self) -> None:
        """Рисует сохранённый кадр темы по центру экрана."""
        frame = self._theme_frame
        if frame is None or self.theme_layer is None or self.bounds is None:
            return
        left, top, right, bottom = self.bounds
        self.theme_layer.draw(
            frame, (left + right) / 2.0, (top + bottom) / 2.0
        )

    def refresh_theme(self) -> None:
        """Возвращает оверлей после «Показать» / выхода из полного экрана."""
        if self._theme_frame is not None:
            self._draw_theme()

    @property
    def theme_active(self) -> bool:
        """Показан ли сейчас оверлей (для лога и тестов)."""
        return self._theme_frame is not None

    # -- клики по мыши (задача 22) -------------------------------------------
    def set_clickable(self, enabled: bool) -> None:
        """Включает/выключает «погладить кликом» на окне мыши.

        По умолчанию все окна клик-сквозные (`WS_EX_TRANSPARENT`): мышка не
        мешает работать. Когда пользователь включает кликабельность, у окна
        мыши этот стиль снимается, но прозрачные пиксели всё равно пропускают
        клик дальше (`WM_NCHITTEST` → `HTTRANSPARENT`) — рядом с мышью клики
        работают как обычно.
        """
        self.bat_layer.window.set_clickable(enabled)
        log.info("клики по мыши: %s", "включены" if enabled else "выключены")

    def shutdown(self) -> None:
        for layer in self.flower_layers:
            layer.destroy()
        self.flower_layers.clear()
        for name, layer in list(self.reaction_layers.items()):
            layer.destroy()
            self.reaction_layers.pop(name, None)
        if self.accessory_layer is not None:
            self.accessory_layer.destroy()
            self.accessory_layer = None
            self.accessory = None
        if self.theme_layer is not None:
            self.theme_layer.destroy()
            self.theme_layer = None
            self._theme_frame = None
        for layer in self.apple_layers:
            layer.destroy()
        if self.eat_layer is not None:
            self.eat_layer.destroy()
            self.eat_layer = None
        self._eat_cache.clear()
        self.bat_layer.destroy()
        log.info("окна закрыты")

