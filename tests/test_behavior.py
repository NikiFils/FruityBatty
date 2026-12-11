# -*- coding: utf-8 -*-
"""Тесты поведения: яблоки и состояния мыши — без Win32, окон и реального курсора.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat import config                            # noqa: E402
from bat.cursor import CursorState                # noqa: E402
from bat.entity_apple import Apple, AppleManager  # noqa: E402
from bat.entity_bat import CLIPS, Bat, BatState    # noqa: E402

BOUNDS = (0, 0, 1920, 1080)
DT = 1.0 / 60.0
FAR_CURSOR = CursorState(1900, 1070, 0.0, 0.0, False)


def tick(bat: Bat, apples: AppleManager, cursor: CursorState,
         seconds: float) -> list[Apple]:
    """Гоняет поведение `seconds` секунд; возвращает съеденные яблоки."""
    eaten: list[Apple] = []
    for _ in range(int(seconds / DT)):
        result = bat.update(DT, cursor, apples)
        if result is not None:
            apples.remove(result)
            eaten.append(result)
    return eaten


class AppleTests(unittest.TestCase):
    def test_manager_spawns_initial_apples(self) -> None:
        manager = AppleManager(BOUNDS, random.Random(1))
        self.assertEqual(manager.count, config.APPLE_INITIAL)

    def test_apples_stay_inside_bounds(self) -> None:
        manager = AppleManager(BOUNDS, random.Random(2))
        for _ in range(10):
            manager.spawn()
        for apple in manager.apples:
            self.assertGreaterEqual(apple.x, 0)
            self.assertLessEqual(apple.x, BOUNDS[2])
            self.assertGreaterEqual(apple.y, 0)
            self.assertLessEqual(apple.y, BOUNDS[3])

    def test_apple_count_respects_max(self) -> None:
        manager = AppleManager(BOUNDS, random.Random(3))
        for _ in range(20):
            manager.spawn()
        self.assertLessEqual(manager.count, config.APPLE_MAX)

    def test_frame_index_grows_with_bites(self) -> None:
        apple = Apple(10, 10)
        frames = []
        for bites in range(config.APPLE_BITES + 1):
            apple.bites = bites
            frames.append(apple.frame_index)
        self.assertEqual(frames[0], 0)
        self.assertEqual(frames[-1], config.APPLE_FRAMES - 1)
        self.assertEqual(frames, sorted(frames))

    def test_eaten_flag_after_all_bites(self) -> None:
        self.assertTrue(Apple(5, 5, bites=config.APPLE_BITES).eaten)


class BatStateTests(unittest.TestCase):
    def test_idle_cursor_sends_the_bat_to_the_roost(self) -> None:
        """Задача 26: в воздухе мышь не засыпает — сначала летит на насест."""
        bat = Bat(BOUNDS, rng=random.Random(4))
        apples = AppleManager(BOUNDS, random.Random(4))
        idle = CursorState(200, 200, 0.0, config.SLEEP_AFTER_IDLE + 1.0, False)
        tick(bat, apples, idle, 0.5)
        self.assertIs(bat.state, BatState.ROOST,
                      "пока не долетела до верха — состояние «летит спать»")
        self.assertIsNone(bat.held_frame, "поза сна в воздухе не включается")

    def test_fast_close_cursor_scares_bat(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(5))
        apples = AppleManager(BOUNDS, random.Random(5))
        scared = CursorState(1000, 500, 3000.0, 0.0, True)
        tick(bat, apples, scared, 0.1)
        self.assertIs(bat.state, BatState.FLEE)

    def test_bat_runs_away_from_cursor(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(6))
        apples = AppleManager(BOUNDS, random.Random(6))
        scared = CursorState(1000, 500, 3000.0, 0.0, True)
        before = scared.distance_to(bat.body.x, bat.body.y)
        tick(bat, apples, scared, 0.5)
        after = scared.distance_to(bat.body.x, bat.body.y)
        self.assertGreater(after, before)

    def test_still_cursor_makes_bat_curious(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(7))
        apples = AppleManager(BOUNDS, random.Random(7))
        curious = CursorState(960, 520, 0.0, config.CURIOUS_IDLE + 0.5, False)
        tick(bat, apples, curious, 0.2)
        self.assertIs(bat.state, BatState.CURIOUS)

    def test_hungry_bat_eats_apple(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(8), satiety=0)
        apples = AppleManager(BOUNDS, random.Random(8))
        apples.apples = [Apple(1000, 540)]
        eaten = tick(bat, apples, FAR_CURSOR, 12.0)
        self.assertEqual(len(eaten), 1, "мышь должна съесть яблоко")
        self.assertEqual(apples.count, 0)
        self.assertGreater(bat.satiety, 0)

    def test_sated_bat_ignores_apples(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(9),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(9))
        apples.apples = [Apple(1000, 540)]
        eaten = tick(bat, apples, FAR_CURSOR, 5.0)
        self.assertEqual(eaten, [])
        self.assertEqual(apples.count, 1)

    def test_bat_stays_inside_screen(self) -> None:
        bat = Bat(BOUNDS, start=(1900, 1070), rng=random.Random(10))
        apples = AppleManager(BOUNDS, random.Random(10))
        tick(bat, apples, FAR_CURSOR, 3.0)
        margin = config.BOUNDS_MARGIN - 1.0
        self.assertGreaterEqual(bat.body.x, margin)
        self.assertLessEqual(bat.body.x, BOUNDS[2] - margin)
        self.assertGreaterEqual(bat.body.y, margin)
        self.assertLessEqual(bat.body.y, BOUNDS[3] - margin)

    def test_clip_matches_state(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(11))
        for state in BatState:
            bat.state = state
            clip_name, fps = bat.clip
            self.assertIn(clip_name, {"sleep", "glide", "fly", "scared"})
            self.assertGreater(fps, 0.0)


class ClipSpeedTests(unittest.TestCase):
    """Скорость серий (задача 20): рисованные кадры, а не процедурные."""

    def test_fly_speed_fits_four_drawn_poses(self) -> None:
        """4 позы на взмах: 8–10 fps → цикл 0.4–0.5 с, крылья не «дрожат»."""
        fps = config.ANIM_FPS["fly"]
        self.assertGreaterEqual(fps, 8.0)
        self.assertLessEqual(fps, 10.0)
        cycle = 4 / fps
        self.assertGreater(cycle, 0.35)
        self.assertLess(cycle, 0.60)

    def test_clips_take_speed_from_config(self) -> None:
        self.assertEqual(CLIPS[BatState.HUNT], ("fly", config.ANIM_FPS["fly"]))
        # Задача 22: база патруля — мах крыльями, а не парение
        self.assertEqual(CLIPS[BatState.PATROL], ("fly", config.ANIM_FPS["fly"]))
        self.assertEqual(CLIPS[BatState.FLEE],
                         ("scared", config.ANIM_FPS["scared"]))

    def test_calm_states_play_the_same_series_slower(self) -> None:
        for state in (BatState.EAT, BatState.CARRY, BatState.SATED):
            series, fps = CLIPS[state]
            self.assertLess(fps, config.ANIM_FPS[series])

    def test_every_state_series_has_a_speed(self) -> None:
        for state, (series, fps) in CLIPS.items():
            self.assertIn(series, config.ANIM_FPS, state)
            self.assertGreater(fps, 0.0, state)


class FlightAnimationTests(unittest.TestCase):
    """«Живой» мах в патруле: то быстро, то медленно, изредка парение (задача 22)."""

    def test_patrol_flaps_its_wings(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(101))
        bat.state = BatState.PATROL
        series, fps = bat.clip
        self.assertIn(series, ("fly", "glide"))
        self.assertGreater(fps, 0.0)

    def test_flap_tempo_changes_over_time(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(102))
        bat.state = BatState.PATROL
        seen: set[str] = set()
        for _ in range(int(40.0 / DT)):
            bat._tick_flight(DT)
            series, fps = bat.clip
            seen.add(f"{series}:{fps:.2f}")
        self.assertGreater(len(seen), 2, "темп маха должен меняться")
        self.assertTrue(bat._flight_rate in
                        (config.FLIGHT_SLOW, 1.0, config.FLIGHT_FAST))

    def test_flight_sometimes_turns_into_gliding(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(103))
        bat.state = BatState.PATROL
        glided = False
        for _ in range(int(120.0 / DT)):
            bat._tick_flight(DT)
            if bat.clip[0] == "glide":
                glided = True
                break
        self.assertTrue(glided, "изредка мышь должна переходить в парение")

    def test_other_states_keep_their_clip(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(104))
        for state in (BatState.EAT, BatState.FLEE, BatState.SLEEP,
                      BatState.CARRY, BatState.SATED, BatState.HUNT):
            bat.state = state
            self.assertEqual(bat.clip, CLIPS[state], state)


class SleepVariantTests(unittest.TestCase):
    """Две позы сна выбираются случайно (задача 22)."""

    def test_variant_is_chosen_on_falling_asleep(self) -> None:
        variants = set()
        for seed in range(12):
            bat = Bat(BOUNDS, rng=random.Random(seed))
            bat._enter(BatState.SLEEP)
            variants.add(bat.held_frame)
        self.assertEqual(variants, {0, 1})

    def test_held_frame_only_while_sleeping(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(5))
        bat._enter(BatState.SLEEP)
        self.assertIsNotNone(bat.held_frame)
        bat._enter(BatState.PATROL)
        self.assertIsNone(bat.held_frame)

    def test_variant_fits_the_sleep_series(self) -> None:
        bat = Bat(BOUNDS, rng=random.Random(6))
        bat._enter(BatState.SLEEP)
        self.assertLess(bat.held_frame, config.SLEEP_VARIANTS)


class ScaredDurationTests(unittest.TestCase):
    """Испуг длится, пока курсор в радиусе паники (задача 22)."""

    def test_fright_lasts_while_the_cursor_is_close(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(201),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(201))
        apples.apples = []
        cursor = CursorState(910, 500, 0.0, 0.0, False)
        bat._enter(BatState.FLEE)
        for _ in range(int((config.FLEE_TIME + 2.5) / DT)):
            bat.update(DT, cursor, apples)
            bat.body.x, bat.body.y = 900.0, 500.0     # держим мышь у курсора
        self.assertIs(bat.state, BatState.FLEE,
                      "пока курсор в радиусе паники, испуг не заканчивается")
        self.assertEqual(bat._flee_timer, 0.0,
                         "таймер истёк, а состояние всё равно «испуг»")

    def test_fright_ends_when_the_cursor_leaves(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(202),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(202))
        apples.apples = []
        far = CursorState(1900, 1070, 0.0, 0.0, False)
        bat._enter(BatState.FLEE)
        for _ in range(int(3.0 / DT)):
            bat.update(DT, far, apples)
        self.assertIsNot(bat.state, BatState.FLEE)


class AppleEatingTests(unittest.TestCase):
    """Укус раз в секунду, яблоко меняет картинку (задача 22)."""

    def test_eating_interval_is_one_second(self) -> None:
        self.assertAlmostEqual(config.APPLE_EAT_INTERVAL, 1.0)

    def test_apple_changes_four_pictures(self) -> None:
        self.assertEqual(config.APPLE_BITES, 4)
        apple = Apple(10, 10)
        frames = []
        for bites in range(config.APPLE_BITES + 1):
            apple.bites = bites
            frames.append(apple.frame_index)
        self.assertEqual(frames, [0, 1, 2, 3, 3])

    def test_bites_happen_about_once_a_second(self) -> None:
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(203), satiety=0)
        apples = AppleManager(BOUNDS, random.Random(203))
        apple = Apple(900, 530)
        apples.apples = [apple]
        bat.target = apple
        bat._enter(BatState.EAT)
        moments: list[float] = []
        elapsed = 0.0
        seen = 0
        for _ in range(int((config.APPLE_EAT_INTERVAL * 5) / DT)):
            bat.update(DT, FAR_CURSOR, apples)
            elapsed += DT
            if apple.bites != seen:
                seen = apple.bites
                moments.append(round(elapsed, 2))
            if apple.eaten:
                break
        self.assertGreaterEqual(len(moments), 3)
        gaps = [b - a for a, b in zip(moments, moments[1:])]
        for gap in gaps:
            self.assertAlmostEqual(gap, config.APPLE_EAT_INTERVAL, delta=0.2)


class SleepPlaceTests(unittest.TestCase):
    """Задачи 23 и 25: сон — на верхнем краю, X случайный по всей ширине."""

    def test_roost_is_chosen_from_the_top_of_the_screen(self) -> None:
        """Задача 25: X случайный по ширине экрана, Y — всегда верхний край."""
        spots = set()
        for seed in range(15):
            bat = Bat(BOUNDS, rng=random.Random(seed))
            bat._enter(BatState.SLEEP)
            spots.add((round(bat._roost[0]), round(bat._roost[1])))
        self.assertEqual(len(spots), 15,
                         "каждый раз новое место, а не три готовые точки")
        for x, y in spots:
            self.assertAlmostEqual(y, config.ROOST_TOP_OFFSET)
            self.assertGreaterEqual(x, config.ROOST_SIDE_OFFSET)
            self.assertLessEqual(x, BOUNDS[2] - config.ROOST_SIDE_OFFSET)

    def test_roost_spreads_over_the_whole_width(self) -> None:
        """Место сна встречается и слева, и справа."""
        xs = [Bat(BOUNDS, rng=random.Random(seed))._pick_roost()[0]
              for seed in range(40)]
        self.assertLess(min(xs), BOUNDS[2] * 0.25)
        self.assertGreater(max(xs), BOUNDS[2] * 0.75)

    def test_long_patrol_ends_with_sleep(self) -> None:
        """Долго летала — «монетка» выпала спать (раньше сон был только по курсору)."""
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(31),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(31))
        apples.apples = []
        with mock.patch.object(config, "SLEEP_PATROL_CHANCE", 1.0):
            tick(bat, apples, FAR_CURSOR, config.SLEEP_AFTER_PATROL + 1.0)
        self.assertIn(bat.state, (BatState.ROOST, BatState.SLEEP),
                      "уснула сама — летит на насест или уже спит")

    def test_nap_lasts_more_than_one_frame(self) -> None:
        """Уснула сама — спит свой таймер, а не просыпается на следующем кадре."""
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(32),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(32))
        apples.apples = []
        bat._enter(BatState.SLEEP)
        bat._sleep_timer = config.SLEEP_TIME_MAX
        tick(bat, apples, FAR_CURSOR, 2.0)
        self.assertIs(bat.state, BatState.SLEEP)

    def test_bat_wakes_up_when_the_nap_ends(self) -> None:
        """Просыпается, когда таймер сна истёк (уже висит на верхнем крае).

        Задача 24: пока мышь летит к насесту, таймер не тикает — иначе она
        просыпалась бы, не добравшись до верхнего края.
        """
        bat = Bat(BOUNDS, start=(900, 500), rng=random.Random(33),
                  satiety=config.SATIETY_MAX)
        apples = AppleManager(BOUNDS, random.Random(33))
        apples.apples = []
        bat._enter(BatState.SLEEP)
        bat._roosted = True               # уже приросла к верхнему краю
        bat._sleep_timer = 0.3
        tick(bat, apples, FAR_CURSOR, 1.0)
        self.assertIsNot(bat.state, BatState.SLEEP)


class IdleSleepTests(unittest.TestCase):
    """Задача 25: 60 секунд без мыши — мышь висит на верхнем краю вниз головой."""

    def _idle(self, seconds: float | None = None) -> CursorState:
        value = config.SLEEP_AFTER_IDLE + 1.0 if seconds is None else seconds
        return CursorState(1900, 1070, 0.0, value, False)

    def _bat(self, satiety: int = config.SATIETY_MAX) -> Bat:
        return Bat(BOUNDS, start=(900.0, 500.0), rng=random.Random(41),
                   satiety=satiety)

    def test_idle_puts_the_bat_on_the_way_to_the_roost(self) -> None:
        """Задача 26: простой отправляет мышь НА НАСЕСТ, а не в сон на месте."""
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(41))
        apples.apples = []
        tick(bat, apples, self._idle(), 0.5)
        self.assertIs(bat.state, BatState.ROOST)
        self.assertTrue(bat._sleep_by_idle, "сон именно по таймеру простоя")
        self.assertFalse(bat.is_sleeping_hanging,
                         "в воздухе мышь ещё не висит на насесте")

    def test_idle_sleep_is_forced_even_while_carrying(self) -> None:
        """Простой сильнее любой деятельности: яблоко падает, мышь летит спать."""
        bat = self._bat(satiety=0)
        apples = AppleManager(BOUNDS, random.Random(42))
        apples.apples = [Apple(910.0, 520.0)]
        bat._try_pickup(apples)
        self.assertIsNotNone(bat.carried, "сначала яблоко под крылом")
        bat.update(DT, self._idle(), apples)
        self.assertIs(bat.state, BatState.ROOST)
        self.assertIsNone(bat.carried, "уснула — добыча осталась на столе")

    def test_idle_sleep_hangs_on_the_top_edge_with_a_random_x(self) -> None:
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(43))
        apples.apples = []
        for _ in range(int(20.0 / DT)):
            bat.update(DT, self._idle(), apples)
            if bat.is_sleeping_hanging:
                break
        self.assertTrue(bat.is_sleeping_hanging, "должна прирасти к верхнему краю")
        self.assertAlmostEqual(bat.body.y, config.BOUNDS_MARGIN, delta=0.5,
                               msg="верх спрайта на Y = 0")
        self.assertGreaterEqual(bat.body.x, config.ROOST_SIDE_OFFSET)
        self.assertLessEqual(bat.body.x, BOUNDS[2] - config.ROOST_SIDE_OFFSET)
        self.assertEqual((bat.body.vx, bat.body.vy), (0.0, 0.0),
                         "физика полёта остановлена")

    def test_moving_the_cursor_wakes_the_bat(self) -> None:
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(44))
        apples.apples = []
        tick(bat, apples, self._idle(), 0.5)
        self.assertIs(bat.state, BatState.ROOST)
        tick(bat, apples, FAR_CURSOR, 1.0)      # пользователь тронул мышку
        self.assertNotIn(bat.state, (BatState.SLEEP, BatState.ROOST),
                         "должна проснуться и не лететь больше спать")
        self.assertFalse(bat.is_sleeping_hanging)
        self.assertGreater(bat.body.speed, 0.0, "и снова летает")

    def test_idle_sleep_is_not_ended_by_the_sleep_timer(self) -> None:
        """Сон по простою держится, пока курсор не двинется: таймер не будит."""
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(45))
        apples.apples = []
        tick(bat, apples, self._idle(), 0.5)
        bat._sleep_timer = 0.0
        tick(bat, apples, self._idle(), 5.0)
        self.assertIs(bat.state, BatState.SLEEP,
                      "долетела до насеста и висит, несмотря на нулевой таймер")
        self.assertTrue(bat.is_sleeping_hanging)


class RoostFlightTests(unittest.TestCase):
    """Задача 26: сначала долететь до верхнего края, и только там заснуть.

    Раньше мышь включала состояние сна прямо в воздухе: на экране была поза сна,
    а тело медленно «ехало» наверх со скоростью `SLEEP_SPEED`.
    """

    def _idle(self) -> CursorState:
        return CursorState(1900, 1070, 0.0, config.SLEEP_AFTER_IDLE + 1.0, False)

    def _bat(self, start=(900.0, 500.0)) -> Bat:
        return Bat(BOUNDS, start=start, rng=random.Random(61),
                   satiety=config.SATIETY_MAX)

    def test_bat_flies_to_the_roost_before_sleeping(self) -> None:
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(61))
        apples.apples = []
        bat.update(DT, self._idle(), apples)
        self.assertIs(bat.state, BatState.ROOST,
                      "первый кадр простоя — «летит спать», а не сон")
        self.assertEqual(bat.clip[0], "fly", "крылья машут как в полёте")

    def test_sleep_turns_on_exactly_at_the_top_edge(self) -> None:
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(62))
        apples.apples = []
        for _ in range(int(20.0 / DT)):
            bat.update(DT, self._idle(), apples)
            if bat.is_sleeping_hanging:
                break
            self.assertIs(bat.state, BatState.ROOST,
                          "пока не на насесте, сна нет")
            self.assertGreater(bat.body.speed, 0.0, "мышь именно летит")
        self.assertIs(bat.state, BatState.SLEEP)
        self.assertAlmostEqual(bat.body.y, BOUNDS[1] + config.BOUNDS_MARGIN,
                               delta=0.5, msg="верх спрайта на Y = 0")
        self.assertEqual((bat.body.vx, bat.body.vy), (0.0, 0.0),
                         "на насесте скорость обнуляется")

    def test_flight_to_the_roost_is_faster_than_sleep_speed(self) -> None:
        """Раньше наверх «ехали» со скоростью сна — теперь летят нормально."""
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(63))
        apples.apples = []
        for _ in range(int(1.0 / DT)):
            bat.update(DT, self._idle(), apples)
            if bat.state is BatState.SLEEP:
                break
        self.assertGreater(bat.body.speed, config.SLEEP_SPEED,
                           "к насесту мышь летит, а не ползёт")

    def test_cursor_movement_cancels_the_trip_to_the_roost(self) -> None:
        bat = self._bat()
        apples = AppleManager(BOUNDS, random.Random(64))
        apples.apples = []
        tick(bat, apples, self._idle(), 0.4)
        self.assertIs(bat.state, BatState.ROOST)
        tick(bat, apples, FAR_CURSOR, 0.5)
        self.assertIsNot(bat.state, BatState.ROOST,
                         "пользователь вернулся — сон отменяется")


class CursorIdleTests(unittest.TestCase):
    """Задача 25: таймер простоя считает активность по точке последнего движения.

    Раньше любой сдвиг на 1 px (джиттер мыши) обнулял счётчик — «60 секунд
    бездействия» не наступали никогда.
    """

    def _tracker(self, positions: list[tuple[int, int]]):
        from bat import cursor as cursor_module

        tracker = cursor_module.CursorTracker()
        with mock.patch.object(cursor_module.win_overlay, "cursor_position",
                               side_effect=positions):
            states = [tracker.update(1.0) for _ in positions]
        return tracker, states

    def test_small_jitter_does_not_reset_the_idle_timer(self) -> None:
        positions = [(100, 100), (101, 100), (100, 101), (101, 101), (100, 100)]
        _tracker, states = self._tracker(positions)
        self.assertGreater(states[-1].idle_seconds, 0.0,
                           "джиттер в 1 px — это не активность")

    def test_real_movement_resets_the_idle_timer(self) -> None:
        positions = [(100, 100), (100, 100), (140, 100)]
        _tracker, states = self._tracker(positions)
        self.assertGreater(states[1].idle_seconds, 0.0)
        self.assertEqual(states[2].idle_seconds, 0.0)

    def test_click_counts_as_activity(self) -> None:
        from bat import cursor as cursor_module

        tracker = cursor_module.CursorTracker()
        with mock.patch.object(cursor_module.win_overlay, "cursor_position",
                               side_effect=[(10, 10), (10, 10), (10, 10)]):
            tracker.update(1.0)
            tracker.update(1.0)
            self.assertGreater(tracker.state.idle_seconds, 0.0)
            tracker.note_activity()
            state = tracker.update(1.0)
        self.assertEqual(state.idle_seconds, 0.0, "клик обнуляет простой")


if __name__ == "__main__":
    unittest.main(verbosity=2)
