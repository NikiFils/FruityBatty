# -*- coding: utf-8 -*-
"""Тесты окна настроек без окон: единственный ползунок масштаба и колесо мыши.

Задача 27:

* ползунок масштаба остался **ОДИН** — «Масштаб декораций» (0.1…2.0), ползунка
  «Размер цветов» нет ни в окне, ни в подсказках;
* колесо мыши обходит **ВСЕ** дочерние виджеты окна (`winfo_children()`) и
  снимает `<MouseWheel>` с ползунков и выпадающих списков, а прокрутка висит
  только на главном прокручиваемом холсте (`_detach_wheel_tree`,
  `_detach_wheel_classes`, `_bind_wheel_to_canvas`, `_on_wheel`).

tkinter здесь только импортируется: настоящие виджеты не создаются, поэтому тест
не требует рабочего стола.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import settings_window as window                      # noqa: E402
from bat.settings import DECOR_SCALE_MAX, DECOR_SCALE_MIN, Settings  # noqa: E402
from bat.settings_window import SettingsWindow                 # noqa: E402


class FakeWidget:
    """Мини-виджет: помнит, привязано ли к нему колесо, и знает своих детей."""

    def __init__(self, master=None, wheel_bound: bool = False,
                 unbind_raises: bool = False) -> None:
        self.master = master
        self.wheel_bound = wheel_bound
        self.unbind_raises = unbind_raises
        self.unbound: list[str] = []
        self.children: list = []

    def unbind(self, sequence: str) -> None:
        if self.unbind_raises:
            raise AttributeError("виджет не умеет unbind")
        self.unbound.append(sequence)
        self.wheel_bound = False

    def winfo_children(self):
        return list(self.children)

    def add_child(self, child):
        child.master = self
        self.children.append(child)
        return child


class CTkSlider(FakeWidget):
    """Ползунок `customtkinter`: колесо висит на его внутреннем холсте.

    Главное: `CTkSlider.unbind()` сначала снимает привязку, а потом **заново**
    вешает свою `_mouse_scroll_event` на `_canvas` (`_create_bindings`) — именно
    из-за этого колесо продолжало крутить ползунки. Фейк повторяет это.
    """

    def __init__(self, master=None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self._canvas = self.add_child(FakeWidget(wheel_bound=True))

    def unbind(self, sequence: str) -> None:
        super().unbind(sequence)
        self._canvas.wheel_bound = True      # вернули привязку, как customtkinter


class CTkOptionMenu(FakeWidget):
    """Выпадающий список `customtkinter` — тоже со своим холстом."""

    def __init__(self, master=None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self._canvas = self.add_child(FakeWidget(wheel_bound=True))


class Scale(FakeWidget):
    """`tk.Scale` / `ttk.Scale`: колесо привязано к самому виджету."""

    def __init__(self, master=None, **kwargs) -> None:
        kwargs.setdefault("wheel_bound", True)
        super().__init__(master, **kwargs)


class Combobox(FakeWidget):
    """`ttk.Combobox` из запасного вида окна."""

    def __init__(self, master=None, **kwargs) -> None:
        kwargs.setdefault("wheel_bound", True)
        super().__init__(master, **kwargs)



class DetachWheelTests(unittest.TestCase):
    """Колесо снимается с ползунка и с его внутреннего холста."""

    def test_ctk_slider_is_unbound(self) -> None:
        slider = CTkSlider()
        SettingsWindow._detach_wheel(slider)
        self.assertFalse(slider.wheel_bound)
        self.assertEqual(slider.unbound, [window.WHEEL_SEQUENCE])

    def test_ctk_slider_canvas_is_unbound_last(self) -> None:
        """Порядок важен: `CTkSlider.unbind()` снова вешает колесо на холст."""
        slider = CTkSlider()
        SettingsWindow._detach_wheel(slider)
        self.assertFalse(slider._canvas.wheel_bound,      # noqa: SLF001
                         "внутренний холст отвязывается ПОСЛЕ самого виджета")

    def test_plain_widget_without_canvas_is_fine(self) -> None:
        scale = Scale(master=FakeWidget())
        SettingsWindow._detach_wheel(scale)       # tk.Scale: своя привязка
        self.assertFalse(scale.wheel_bound)

    def test_widget_without_unbind_does_not_crash(self) -> None:
        stubborn = FakeWidget(unbind_raises=True)
        SettingsWindow._detach_wheel(stubborn)    # ошибка только проглатывается


class DetachWheelTreeTests(unittest.TestCase):
    """Задача 27: функция проходит по ВСЕМ дочерним виджетам (`winfo_children`)."""

    def test_wheel_widgets_are_found_at_any_depth(self) -> None:
        root = FakeWidget()
        card = root.add_child(FakeWidget())
        inner = card.add_child(FakeWidget())
        effects = inner.add_child(CTkSlider())        # громкость эффектов
        music = inner.add_child(CTkSlider())          # громкость музыки
        theme = card.add_child(CTkOptionMenu())       # тема
        combo = card.add_child(Combobox())            # список аксессуаров
        scale = root.add_child(Scale())               # ползунок масштаба
        found = SettingsWindow._detach_wheel_tree(root)
        self.assertEqual(found, 5, "все «крутилки» на всех уровнях")
        for widget in (effects, music, theme, combo, scale):
            self.assertFalse(widget.wheel_bound)
        for widget in (effects, music, theme):
            self.assertFalse(widget._canvas.wheel_bound)   # noqa: SLF001

    def test_plain_labels_are_not_touched(self) -> None:
        root = FakeWidget()
        label = root.add_child(FakeWidget(wheel_bound=True))
        self.assertEqual(SettingsWindow._detach_wheel_tree(root), 0)
        self.assertTrue(label.wheel_bound)

    def test_widget_without_unbind_does_not_crash(self) -> None:
        root = FakeWidget()
        root.add_child(Scale(unbind_raises=True))
        SettingsWindow._detach_wheel_tree(root)       # ошибка проглатывается

    def test_empty_tree_and_none_are_fine(self) -> None:
        self.assertEqual(SettingsWindow._detach_wheel_tree(FakeWidget()), 0)
        self.assertEqual(SettingsWindow._detach_wheel_tree(None), 0)


class WheelWidgetTypesTests(unittest.TestCase):
    """Типы из задачи: CTkSlider, ttk.Scale, CTkOptionMenu, ttk.Combobox."""

    def test_all_kinds_from_the_task_are_covered(self) -> None:
        for name in ("CTkSlider", "Scale", "CTkOptionMenu", "Combobox"):
            self.assertIn(name, window.WHEEL_WIDGET_TYPES)

    def test_subclasses_are_recognised(self) -> None:
        class MySlider(CTkSlider):
            pass
        self.assertTrue(SettingsWindow._is_wheel_widget(MySlider()))
        self.assertFalse(SettingsWindow._is_wheel_widget(FakeWidget()))


class FakeRoot:
    """Корень окна: помнит, с каких классов сняли колесо."""

    def __init__(self, has_unbind_class: bool = True) -> None:
        self.has_unbind_class = has_unbind_class
        self.unbound_classes: list[str] = []

    def unbind_class(self, name: str, sequence: str) -> None:
        if not self.has_unbind_class:
            raise AttributeError("нет такого метода")
        self.unbound_classes.append(name)


class DetachWheelClassesTests(unittest.TestCase):
    """Классовые привязки Tk (`Scale`, `Combobox`) тоже снимаются."""

    def test_every_wheel_class_is_unbound(self) -> None:
        root = FakeRoot()
        processed = SettingsWindow._detach_wheel_classes(root)
        self.assertEqual(processed, len(window.WHEEL_BIND_CLASSES))
        self.assertEqual(sorted(root.unbound_classes),
                         sorted(window.WHEEL_BIND_CLASSES))
        self.assertIn("Scale", root.unbound_classes)
        self.assertIn("TCombobox", root.unbound_classes)

    def test_root_without_unbind_class_does_not_crash(self) -> None:
        self.assertEqual(
            SettingsWindow._detach_wheel_classes(FakeRoot(has_unbind_class=False)), 0
        )


class InsideWidgetTests(unittest.TestCase):
    """Прокрутка срабатывает только когда курсор над прокручиваемой областью."""

    def test_child_of_the_canvas_is_inside(self) -> None:
        canvas = FakeWidget()
        inner = FakeWidget(master=canvas)
        child = FakeWidget(master=inner)
        self.assertTrue(SettingsWindow._inside_widget(child, canvas))

    def test_canvas_itself_is_inside(self) -> None:
        canvas = FakeWidget()
        self.assertTrue(SettingsWindow._inside_widget(canvas, canvas))

    def test_other_branch_is_outside(self) -> None:
        canvas = FakeWidget()
        footer = FakeWidget()
        button = FakeWidget(master=footer)
        self.assertFalse(SettingsWindow._inside_widget(button, canvas))

    def test_broken_master_chain_is_outside(self) -> None:
        self.assertFalse(SettingsWindow._inside_widget(None, FakeWidget()))
        self.assertFalse(SettingsWindow._inside_widget(FakeWidget(), FakeWidget()))


class FakeEvent:
    """Событие колеса: виджет под курсором, дельта и/или номер кнопки."""

    def __init__(self, widget=None, delta: int = 0, num: int = 0) -> None:
        self.widget = widget
        self.delta = delta
        self.num = num


class FakeScrollCanvas(FakeWidget):
    """Холст: помнит, на сколько прокрутили, и умеет отдавать шаг прокрутки."""

    def __init__(self, increment: int = 1) -> None:
        super().__init__()
        self.increment = increment
        self.scrolled: list[int] = []

    def cget(self, name: str):
        if name == "yscrollincrement":
            return self.increment
        raise KeyError(name)

    def yview_scroll(self, amount: int, what: str = "units") -> None:
        assert what == "units"
        self.scrolled.append(amount)


class FakeBindable(FakeWidget):
    """Виджет, который запоминает привязки (и `bind_all` — его быть не должно)."""

    def __init__(self) -> None:
        super().__init__()
        self.bound: list[tuple] = []
        self.all_bound: list[tuple] = []

    def bind(self, sequence, func=None, add=None):
        self.bound.append((sequence, add))
        return "binding"

    def bind_all(self, sequence, func=None, add=None):
        self.all_bound.append((sequence, add))
        return "binding"


class WheelBindingTests(unittest.TestCase):
    """Задача 27: прокрутка висит ТОЛЬКО на главном прокручиваемом холсте."""

    def setUp(self) -> None:
        self.view = SettingsWindow(Settings())

    def test_canvas_and_toplevel_get_the_wheel(self) -> None:
        canvas = FakeBindable()
        root = FakeBindable()
        self.view._bind_wheel_to_canvas(root, canvas)
        self.assertEqual(canvas.bound, [(window.WHEEL_SEQUENCE, None)])
        self.assertEqual(root.bound, [(window.WHEEL_SEQUENCE, "+")])
        self.assertEqual(canvas.all_bound, [], "никакого bind_all — только холст")
        self.assertEqual(root.all_bound, [])

    def test_no_canvas_does_not_crash(self) -> None:
        self.view._bind_wheel_to_canvas(FakeBindable(), None)


class WheelScrollTests(unittest.TestCase):
    """Колесо над холстом листает окно, вне холста — не делает ничего."""

    def setUp(self) -> None:
        self.view = SettingsWindow(Settings())

    def test_wheel_over_the_canvas_scrolls_up(self) -> None:
        canvas = FakeScrollCanvas()
        child = canvas.add_child(FakeWidget())
        result = self.view._on_wheel(FakeEvent(widget=child, delta=120), canvas)
        self.assertEqual(result, "break", "событие дальше не идёт")
        self.assertEqual(canvas.scrolled, [-window.WHEEL_PIXELS])

    def test_wheel_down_scrolls_the_other_way(self) -> None:
        canvas = FakeScrollCanvas()
        child = canvas.add_child(FakeWidget())
        self.view._on_wheel(FakeEvent(widget=child, delta=-120), canvas)
        self.assertEqual(canvas.scrolled, [window.WHEEL_PIXELS])

    def test_small_delta_from_a_touchpad_still_scrolls(self) -> None:
        canvas = FakeScrollCanvas()
        self.view._on_wheel(FakeEvent(widget=canvas, delta=30), canvas)
        self.assertEqual(canvas.scrolled, [-window.WHEEL_PIXELS])

    def test_wheel_outside_the_canvas_does_nothing(self) -> None:
        canvas = FakeScrollCanvas()
        footer_button = FakeWidget()               # кнопки внизу окна
        result = self.view._on_wheel(FakeEvent(widget=footer_button, delta=-120),
                                     canvas)
        self.assertIsNone(result)
        self.assertEqual(canvas.scrolled, [])

    def test_canvas_without_pixel_increment_uses_units(self) -> None:
        canvas = FakeScrollCanvas(increment=0)
        self.view._on_wheel(FakeEvent(widget=canvas, delta=-120), canvas)
        self.assertEqual(canvas.scrolled, [1])

    def test_notches_from_delta_and_linux_buttons(self) -> None:
        self.assertEqual(SettingsWindow._wheel_notches(FakeEvent(delta=120)), -1)
        self.assertEqual(SettingsWindow._wheel_notches(FakeEvent(delta=-240)), 2)
        self.assertEqual(SettingsWindow._wheel_notches(FakeEvent(num=4)), 1)
        self.assertEqual(SettingsWindow._wheel_notches(FakeEvent(num=5)), -1)
        self.assertEqual(SettingsWindow._wheel_notches(FakeEvent()), 0)


class SingleSliderTests(unittest.TestCase):
    """В окне ОДИН ползунок масштаба — «Масштаб декораций» 0.1…2.0."""

    def test_slider_title_is_strict(self) -> None:
        self.assertEqual(window.DECOR_SLIDER_TITLE, "Масштаб декораций")

    def test_flower_slider_is_gone(self) -> None:
        self.assertFalse(hasattr(window, "FLOWER_SLIDER_TITLE"))
        self.assertFalse(hasattr(window, "FLOWER_SLIDER_FMT"))
        self.assertNotIn("flower_scale", window.TOOLTIPS)

    def test_slider_range_is_a_tenth_to_two(self) -> None:
        self.assertAlmostEqual(DECOR_SCALE_MIN, 0.1)
        self.assertAlmostEqual(DECOR_SCALE_MAX, 2.0)
        self.assertAlmostEqual(window.DECOR_SLIDER_STEP, 0.05)
        self.assertEqual(window.DECOR_SLIDER_FMT.format(1.5), "x1.50")

    def test_tooltip_explains_all_three_themes(self) -> None:
        tip = window.TOOLTIPS["decor_scale"].lower()
        self.assertIn("гирлянд", tip)             # Новый год
        self.assertIn("паутин", tip)              # Хэллоуин
        self.assertIn("цвет", tip)                # 8 Марта


if __name__ == "__main__":
    unittest.main(verbosity=2)
