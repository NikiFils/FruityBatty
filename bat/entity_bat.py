# -*- coding: utf-8 -*-
"""Поведение летучей мыши: состояния, реакция на курсор, охота за яблоками.

Приоритет состояний: Испуг → Еда → Яблоко под крылом (CARRY) → Сытый →
Любопытство → Сон → Охота → Патруль. Переходы держат таймеры, чтобы мышь не
«дёргалась» между состояниями каждый кадр.

Столкновение с яблоком (задача 10): дотронулась — подхватила под крыло
(состояние `CARRY`), яблоко летит вместе с ней. Голодная грызёт его на лету,
сытая держит пару секунд и роняет. Испуг заставляет бросить добычу и бежать.
"""

from __future__ import annotations

import math
import random
from enum import Enum

from bat import config
from bat.audio import EFFECT_CHIME, EFFECT_CRUNCH, EFFECT_FLAP, EFFECT_SCARED
from bat.cursor import CursorState
from bat.entity_apple import Apple, AppleManager
from bat.log import get_logger
from bat.mood import Friendship, Mood
from bat.physics import Body, Bounds, normalize, wander_direction
from bat.settings import Settings

log = get_logger()


class BatState(str, Enum):
    SLEEP = "sleep"
    ROOST = "roost"           # задача 26: летит спать — до верхнего края
    PATROL = "patrol"
    HUNT = "hunt"
    EAT = "eat"
    FLEE = "flee"
    CURIOUS = "curious"
    SATED = "sated"
    CARRY = "carry"


# человеческие подписи состояний: их видит пользователь в окне настроек
STATE_LABELS: dict[str, str] = {
    BatState.SLEEP.value: "спит",
    BatState.ROOST.value: "летит спать",
    BatState.PATROL.value: "летает",
    BatState.HUNT.value: "ищет яблоко",
    BatState.EAT.value: "ест яблоко",
    BatState.FLEE.value: "испугалась",
    BatState.CURIOUS.value: "разглядывает курсор",
    BatState.SATED.value: "отдыхает",
    BatState.CARRY.value: "несёт яблоко",
}


# состояние → (серия кадров, кадров в секунду)
# Скорость серий живёт в `config.ANIM_FPS` (задача 20): она подобрана под
# рисованные кадры Заказчика (4 позы на взмах), а не под процедурные 6 кадров.
# Спокойные состояния (грызёт, несёт добычу) играют ту же серию медленнее —
# `config.ANIM_FPS_CALM`.
#
# Задача 22: база патруля — мах крыльями («fly»), а не парение. Темп маха
# случайный (`Bat.clip` → `_flight_rate`), изредка мышь переходит в «glide».
CLIPS: dict[BatState, tuple[str, float]] = {
    BatState.SLEEP: ("sleep", config.ANIM_FPS["sleep"]),
    # Задача 26: «летит спать» — обычный мах крыльями: в воздухе не спим
    BatState.ROOST: ("fly", config.ANIM_FPS["fly"]),
    BatState.PATROL: ("fly", config.ANIM_FPS["fly"]),
    BatState.HUNT: ("fly", config.ANIM_FPS["fly"]),
    BatState.EAT: ("fly", config.ANIM_FPS["fly"] * config.ANIM_FPS_CALM),
    BatState.FLEE: ("scared", config.ANIM_FPS["scared"]),
    BatState.CURIOUS: ("glide", config.ANIM_FPS["glide"]),
    BatState.SATED: ("glide", config.ANIM_FPS["glide"] * config.ANIM_FPS_CALM),
    BatState.CARRY: ("fly", config.ANIM_FPS["fly"] * config.ANIM_FPS_CALM),
}

# как часто менять темп маха в патруле: медленно / обычно / быстро
FLIGHT_RATES: tuple[float, ...] = (config.FLIGHT_SLOW, 1.0, config.FLIGHT_FAST)


FACING_THRESHOLD = config.FACING_MIN_SPEED   # px/с: ниже — сторону не меняем
CURIOUS_OFFSET = 60.0         # висит столько пикселей над курсором
APPLE_HOVER = 80.0            # на сколько поднимается над «охраняемым» яблоком
REACHED_ROOST = 24.0
VOICE_INTERVAL = 7.0          # раз в столько секунд мышь тихо пищит в полёте


class Bat:
    """Мышь: тело с физикой + конечный автомат поведения."""

    def __init__(self, bounds: Bounds, start: tuple[float, float] | None = None,
                 rng: random.Random | None = None,
                 satiety: int | None = None,
                 settings: Settings | None = None,
                 mood: Mood | None = None,
                 friendship: Friendship | None = None,
                 audio=None) -> None:
        self.bounds = bounds
        self.rng = rng or random.Random()
        self.settings = settings
        self.mood = mood
        self.friendship = friendship
        self.audio = audio                    # bat.audio.Audio или None (тихий режим)
        left, top, right, bottom = bounds
        start_x, start_y = start or ((left + right) / 2.0, (top + bottom) / 2.0)

        self.body = Body(float(start_x), float(start_y))
        self.state = BatState.PATROL
        self.satiety = config.SATIETY_START if satiety is None else int(satiety)
        self.facing_left = False
        self.target: Apple | None = None
        self.carried: Apple | None = None

        self._wander = self.rng.uniform(0.0, math.tau)
        self._flee_timer = 0.0
        self._flee_cooldown = 0.0
        self._curious_timer = 0.0
        self._sated_timer = 0.0
        self._eat_timer = 0.0
        self._bite_timer = 0.0
        self._hunger_timer = 0.0
        self._carry_timer = 0.0
        self._carry_cooldown = 0.0
        self._voice_timer = self.rng.uniform(2.0, VOICE_INTERVAL * 0.6)
        # место сна выбирается случайно при каждом засыпании (задача 23)
        self._roost = self._pick_roost()
        # сколько мышь летает без важных событий и не пора ли спать (задача 23)
        self._patrol_timer = 0.0
        self._sleep_pending = False
        self._sleep_timer = 0.0
        # куда несёт яблоко (точка посадки) — выбирается один раз на добычу
        self._landing: tuple[float, float] | None = None
        # «живой» мах крыльями в патруле (задача 22)
        self._flight_rate = 1.0
        self._flight_glide = False
        self._flight_timer = 0.0
        self._pick_flight_mode()
        # поза сна: если кадров сна несколько, выбираем случайную (задача 22)
        self._sleep_variant = 0
        # сон статичный (задача 24): приросла к верхнему краю, физика не работает
        self._roosted = False
        # Задача 25: сон по таймеру простоя — «усыпил простой» или «уснула сама».
        # От этого зависит, что её разбудит: движение курсора или таймер сна.
        self._sleep_by_idle = False
        self._idle_now = False
        # отскок от края экрана (задача 25): новая цель ближе к центру экрана
        self._bounce_target: tuple[float, float] | None = None

    # -- что рисовать -------------------------------------------------------
    @property
    def clip(self) -> tuple[str, float]:
        """Серия кадров и fps для текущего состояния.

        В патруле (задача 22) мышь машет крыльями «живо»: темп то быстрый, то
        медленный, а иногда она переходит в парение. Темп лежит в
        `_flight_rate`, поэтому `clip` для патруля считается на месте.
        """
        if self.state is BatState.PATROL:
            if self._flight_glide:
                return ("glide", config.ANIM_FPS["glide"])
            return ("fly", config.ANIM_FPS["fly"] * self._flight_rate)
        return CLIPS[self.state]

    @property
    def held_frame(self) -> int | None:
        """Кадр, который надо держать вместо перелистывания (поза сна).

        `None` — обычная анимация. Если в `assets\\custom\\active` лежат два
        кадра сна (`bat_sleep_00.png`, `bat_sleep_01.png`), при засыпании
        выбирается случайный, и он стоит до пробуждения.
        """
        return self._sleep_variant if self.state is BatState.SLEEP else None

    @property
    def flight_gliding(self) -> bool:
        """Парит ли мышь прямо сейчас (патруль, но без маха) — для лога и тестов."""
        return self.state is BatState.PATROL and self._flight_glide

    @property
    def is_sleeping_hanging(self) -> bool:
        """Висит ли мышь на насесте (сон без физики полёта, задача 24)."""
        return self._hanging

    @property
    def _hanging(self) -> bool:
        """Спит и уже приросла к верхнему краю: физика полёта не применяется."""
        return self.state is BatState.SLEEP and self._roosted

    def _hang_on_roost(self) -> None:
        """Прирастает к верхнему краю: скорость 0, тело не двигается.

        Задача 24: сон — статичное состояние, а не «полёт на месте». Центр
        спрайта ставится ровно на насест (`top + BOUNDS_MARGIN`, то есть верх
        картинки совпадает с Y=0 экрана), скорость обнуляется, отскоки
        сбрасываются.
        """
        self.body.vx = 0.0
        self.body.vy = 0.0
        self.body.x = float(self._roost[0])
        self.body.y = float(self._roost[1])
        self._bounce_target = None

    def _pick_flight_mode(self) -> None:
        """Выбирает новый темп маха: медленно / обычно / быстро или парение."""
        if self.rng.random() < config.GLIDE_CHANCE:
            self._flight_glide = True
            self._flight_rate = 1.0
            self._flight_timer = self.rng.uniform(
                config.GLIDE_TIME_MIN, config.GLIDE_TIME_MAX
            )
            return
        self._flight_glide = False
        self._flight_rate = self.rng.choice(FLIGHT_RATES)
        self._flight_timer = self.rng.uniform(
            config.FLIGHT_MODE_MIN, config.FLIGHT_MODE_MAX
        )

    def _tick_flight(self, dt: float) -> None:
        """Смена темпа маха: мышь не машет крыльями «как метроном»."""
        self._flight_timer -= dt
        if self._flight_timer <= 0.0:
            self._pick_flight_mode()

    @property
    def is_carrying(self) -> bool:
        """Несёт ли яблоко под крылом (тесты, лог, строка состояния)."""
        return self.carried is not None

    # -- настройки и настроение --------------------------------------------
    @property
    def panic_radius(self) -> float:
        """Радиус паники: ползунок «сила реакции» × характер × настроение × дружба.

        Задача 23: при дружбе выше 70 % мышь становится ручной и подпускает
        курсор близко — радиус паники уменьшается (`config.FRIENDLY_*`).
        """
        base = (self.settings.effective_panic_radius if self.settings is not None
                else config.PANIC_RADIUS)
        mood_scale = self.mood.panic_scale if self.mood is not None else 1.0
        return base * mood_scale * self.friendship_panic_scale

    @property
    def friendship_panic_scale(self) -> float:
        """Во сколько раз дружба уменьшает радиус паники (> 70 % — ручная)."""
        if self.friendship is None:
            return 1.0
        if self.friendship.progress <= config.FRIENDLY_AT:
            return 1.0
        return config.FRIENDLY_PANIC_SCALE

    @property
    def curious_radius(self) -> float:
        """Радиус любопытства: ползунок «сила реакции» × характер × настроение."""
        base = (self.settings.effective_curious_radius if self.settings is not None
                else config.CURIOUS_RADIUS)
        return base * (self.mood.curious_scale if self.mood is not None else 1.0)

    @property
    def speed_scale(self) -> float:
        """Множитель скорости: ползунок из окна настроек × характер мыши."""
        return (self.settings.effective_speed_multiplier
                if self.settings is not None else 1.0)

    @property
    def flee_scale(self) -> float:
        """Дикая мышь убегает резвее, ручная — спокойнее."""
        return self.mood.flee_scale if self.mood is not None else 1.0

    def _speed(self, base: float) -> float:
        """Скорость с учётом ползунка «скорость мыши»."""
        return base * self.speed_scale

    # -- один кадр ----------------------------------------------------------
    def update(self, dt: float, cursor: CursorState,
               apples: AppleManager) -> Apple | None:
        """Шаг поведения. Возвращает съеденное яблоко (его пора убрать)."""
        self._tick_timers(dt)

        wanted = self._decide(cursor, apples)
        if wanted is not self.state:
            self._enter(wanted)

        if self._hanging:
            # Задача 24: сон — статичное состояние. Мышь приросла к верхнему
            # краю, скорость нулевая, физика полёта (интегрирование, отскоки)
            # не применяется вовсе: она просто висит вниз головой.
            self._hang_on_roost()
            eaten = None
        else:
            eaten = self._act(dt, cursor, apples)
            self.body.integrate(dt)
            # Задача 25: коснулась стенки — скорость просто инвертируется
            # (`vx = -vx` на боках, `vy = -vy` на нижней), а `_bounce` сразу даёт
            # новую случайную цель ближе к центру экрана. Никакого таймера.
            if self.body.push_inside(self.bounds, config.BOUNDS_MARGIN):
                self._bounce()

        carried_eaten = self._carry_step(dt, apples)
        if eaten is None:
            eaten = carried_eaten
        elif self.carried is not None and self.carried is not eaten:
            self._drop_carried("пока ела другое")   # не бывает двух яблок сразу
        self._try_pickup(apples)
        self._tick_voice(dt)

        if abs(self.body.vx) > FACING_THRESHOLD:
            self.facing_left = self.body.vx < 0.0
        if self.mood is not None and self.state is BatState.CURIOUS:
            self.mood.note_calm(dt)
        if self.friendship is not None:
            self._tick_friendship(dt, cursor)
        return eaten

    def _tick_friendship(self, dt: float, cursor: CursorState) -> None:
        """Дружба: сыта и курсор спокойно рядом — растёт, голод — тает."""
        notice = (self.settings.reaction_radius if self.settings is not None
                  else config.NOTICE_RADIUS)
        self.friendship.tick(
            dt, satiety=self.satiety, cursor_speed=cursor.speed,
            distance=cursor.distance_to(self.body.x, self.body.y),
            notice_radius=notice,
        )

    # -- звук (если подключён bat.audio.Audio) -------------------------------
    def _play(self, name: str) -> None:
        """Короткий звук события; без аудио просто ничего не происходит."""
        if self.audio is not None:
            self.audio.play(name)

    def _tick_voice(self, dt: float) -> None:
        """Тихий писк в полёте: раз в VOICE_INTERVAL секунд, не во сне и не за едой."""
        self._voice_timer -= dt
        if self._voice_timer > 0.0:
            return
        self._voice_timer = VOICE_INTERVAL + self.rng.uniform(-1.5, 1.5)
        if self.state in (BatState.SLEEP, BatState.EAT):
            return
        self._play(EFFECT_FLAP)

    # -- яблоко под крылом --------------------------------------------------
    def _touch_point(self) -> tuple[float, float]:
        """Куда цепляется яблоко: чуть ниже центра мыши, «под крылом»."""
        return (self.body.x + config.APPLE_CARRY_OFFSET_X,
                self.body.y + config.APPLE_CARRY_OFFSET_Y)

    def _try_pickup(self, apples: AppleManager) -> None:
        """Коснулась яблока — подхватила. В состоянии `EAT` добычу не хватает."""
        if self.carried is not None or self._carry_cooldown > 0.0:
            return
        if self.state in (BatState.EAT, BatState.FLEE, BatState.SLEEP):
            return
        apple = apples.nearest(
            self.body.x, self.body.y, config.APPLE_CARRY_RADIUS, exclude=self.carried
        )
        if apple is None:
            return

        self.carried = apple
        self._carry_timer = 0.0
        self._bite_timer = 0.0
        self.target = None
        x, y = self._touch_point()
        apple.x, apple.y = x, y
        log.info("подхватила яблоко под крыло: (%.0f, %.0f)", self.body.x, self.body.y)
        self._play(EFFECT_CHIME)

    def _carry_step(self, dt: float, apples: AppleManager) -> Apple | None:
        """Один кадр с яблоком: держим под крылом и ищем место для посадки.

        Задача 22: в состоянии `CARRY` мышь **не ест**. Голодная ищет, куда
        сесть: выбирает точку у нижнего края стола, летит к ней, а прилетев
        кладёт яблоко и уже на месте начинает есть (`EAT`). Сытая просто
        поиграет добычей `APPLE_CARRY_HOLD` секунд и бросит её.
        """
        apple = self.carried
        if apple is None:
            return None

        if apple not in apples.apples:          # яблоко убрали из мира (тесты, спавн)
            self.carried = None
            self._landing = None
            self._carry_cooldown = config.APPLE_CARRY_COOLDOWN
            log.info("яблоко исчезло из-под крыла")
            return None

        apple.x, apple.y = self._touch_point()

        if self.satiety > config.HUNT_AT_SATIETY:      # сыта — играет и роняет
            self._carry_timer += dt
            if self._carry_timer >= config.APPLE_CARRY_HOLD:
                self._drop_carried("наигралась")
            return None

        # голодна: садится в выбранную точку и ест уже на месте
        spot = self._landing or self._pick_landing_spot()
        self._landing = spot
        if self.body.distance_to(spot[0], spot[1]) <= config.APPLE_CARRY_LAND_RADIUS:
            self._land_and_eat(apple)
        return None

    def _pick_landing_spot(self) -> tuple[float, float]:
        """Точка посадки: ближе к низу экрана, но не вплотную к краям.

        «Место для посадки» — это не случайная точка в воздухе: мышь садится
        пониже (там, где стол, а не потолок) и не прижимается к краям экрана,
        чтобы её не сдувало отскоком.
        """
        left, top, right, bottom = self.bounds
        margin_x = config.APPLE_CARRY_LAND_MARGIN + config.BOUNDS_MARGIN
        low = bottom - config.BOUNDS_MARGIN - max(60.0, (bottom - top) * 0.12)
        low = max(top + margin_x, low)
        spot = (self.rng.uniform(left + margin_x,
                                 max(left + margin_x, right - margin_x)), low)
        log.info("несёт яблоко — выбрала место для посадки: (%.0f, %.0f)", *spot)
        return spot

    def _land_and_eat(self, apple: Apple) -> None:
        """Села: кладёт яблоко на стол и начинает его есть (задача 22)."""
        self._drop_carried("села поесть")
        self.target = apple
        self._landing = None
        self._enter(BatState.EAT)
        log.info("села есть: (%.0f, %.0f)", self.body.x, self.body.y)

    def _drop_carried(self, reason: str = "") -> None:
        """Роняет яблоко там, где сейчас висит (яблоко остаётся на столе)."""
        apple = self.carried
        if apple is None:
            return
        apple.x, apple.y = self._touch_point()
        self.carried = None
        self._carry_timer = 0.0
        self._landing = None
        self._carry_cooldown = config.APPLE_CARRY_COOLDOWN
        log.info(
            "уронила яблоко%s: (%.0f, %.0f)",
            f" ({reason})" if reason else "", apple.x, apple.y,
        )

    # -- подарок дружной мыши (задача 23) -----------------------------------
    def may_bring_gift(self) -> bool:
        """Может ли мышь принести яблоко в подарок прямо сейчас.

        Подарок бывает только у дружной мыши (дружба > 70 %), у которой нет
        добычи под крылом и которая не сыта под завязку — иначе яблоко ей просто
        не нужно.
        """
        if self.friendship is None or self.carried is not None:
            return False
        if self.friendship.progress <= config.FRIENDLY_AT:
            return False
        if self.satiety >= config.SATIETY_MAX:
            return False
        return self.rng.random() < config.GIFT_CHANCE

    def bring_gift(self, apples: AppleManager) -> Apple | None:
        """Берёт яблоко под крыло в подарок: ближайшее на столе или новое.

        Подарок доступен только дружной мыши (> 70 %) — проверка дублируется
        здесь, чтобы метод можно было звать напрямую.
        """
        if self.carried is not None:
            return None
        if self.friendship is None or self.friendship.progress <= config.FRIENDLY_AT:
            return None
        apple = apples.nearest(self.body.x, self.body.y, exclude=self.carried)
        if apple is None:
            apple = apples.spawn()
        if apple is None:
            return None
        self.carried = apple
        self._carry_timer = 0.0
        self._bite_timer = 0.0
        self._landing = None
        self.target = None
        apple.x, apple.y = self._touch_point()
        self._enter(BatState.CARRY)
        self._play(EFFECT_CHIME)
        log.info("принесла яблоко в подарок: (%.0f, %.0f)",
                 self.body.x, self.body.y)
        return apple

    # -- место сна (задачи 23, 24 и 25) --------------------------------------
    def _pick_roost(self) -> tuple[float, float]:
        """Случайное место сна: X по всей ширине экрана, Y — верхний край.

        Задача 25: раньше на выбор было всего три точки (два угла и середина), и
        сон выглядел «скриптом». Теперь X выбирается случайно по всей ширине, а Y
        всегда `top + ROOST_TOP_OFFSET`: верх спрайта совпадает с Y = 0, то есть
        мышь висит вниз головой ровно на верхнем краю.
        """
        left, top, right, bottom = self.bounds
        side = max(40.0, float(config.ROOST_SIDE_OFFSET))
        low_x, high_x = left + side, right - side
        if high_x < low_x:
            low_x = high_x = (left + right) / 2.0
        return (self.rng.uniform(low_x, high_x), top + float(config.ROOST_TOP_OFFSET))

    # -- отскоки и сон (задачи 24 и 25) --------------------------------------
    def _bounce(self) -> None:
        """Коснулась стенки: скорость уже инвертирована, берём новую цель.

        Задача 25: таймера `BOUNCE_TIME` больше нет. `Body.push_inside` без
        аргументов просто меняет знак нормальной составляющей (`vx = -vx` на
        боковых стенах, `vy = -vy` на нижней), а мышь сразу получает **новую
        случайную цель ближе к центру экрана** (`_pick_bounce_target`). Она летит
        к ней, поэтому не трётся о край и не застревает в углу: руль больше не
        смотрит в стену, ему задана точка внутри экрана.
        """
        target = self._pick_bounce_target()
        self._bounce_target = target
        log.debug(
            "отскок: скорость (%.0f, %.0f), новая цель (%.0f, %.0f)",
            self.body.vx, self.body.vy, target[0], target[1],
        )

    def _pick_bounce_target(self) -> tuple[float, float]:
        """Случайная точка ближе к центру экрана: туда мышь летит после отскока.

        Отступ от краёв — `config.BOUNCE_TARGET_MARGIN` (28 % ширины и высоты),
        поэтому цель всегда «внутри»: и после удара о стену, и из угла.
        """
        left, top, right, bottom = self.bounds
        width, height = right - left, bottom - top
        margin_x = width * config.BOUNCE_TARGET_MARGIN
        margin_y = height * config.BOUNCE_TARGET_MARGIN
        low_x, high_x = left + margin_x, right - margin_x
        low_y, high_y = top + margin_y, bottom - margin_y
        if high_x < low_x:
            low_x = high_x = (left + right) / 2.0
        if high_y < low_y:
            low_y = high_y = (top + bottom) / 2.0
        return (self.rng.uniform(low_x, high_x), self.rng.uniform(low_y, high_y))

    def _tick_bounce_target(self) -> tuple[float, float] | None:
        """Цель после отскока: `None`, если долетела (или цели нет).

        Пока цель есть, мышь летит к ней; долетела ближе
        `config.BOUNCE_TARGET_REACHED` — снова блуждает по рабочим столу.
        """
        target = self._bounce_target
        if target is None:
            return None
        if self.body.distance_to(target[0], target[1]) <= config.BOUNCE_TARGET_REACHED:
            self._bounce_target = None
            return None
        return target

    # -- таймеры и голод ----------------------------------------------------
    def _tick_timers(self, dt: float) -> None:
        self._flee_timer = max(0.0, self._flee_timer - dt)
        self._flee_cooldown = max(0.0, self._flee_cooldown - dt)
        self._curious_timer = max(0.0, self._curious_timer - dt)
        self._sated_timer = max(0.0, self._sated_timer - dt)
        self._eat_timer = max(0.0, self._eat_timer - dt)
        self._bite_timer = max(0.0, self._bite_timer - dt)
        self._carry_cooldown = max(0.0, self._carry_cooldown - dt)
        self._sleep_timer = max(0.0, self._sleep_timer - dt)
        self._tick_flight(dt)
        self._tick_sleep_timer(dt)

        self._hunger_timer += dt
        while self._hunger_timer >= config.HUNGER_DECAY:
            self._hunger_timer -= config.HUNGER_DECAY
            if self.satiety > 0:
                self.satiety -= 1
                log.info("проголодалась: сытость %d", self.satiety)

    def _tick_sleep_timer(self, dt: float) -> None:
        """Долгое патрулирование: раз в `SLEEP_AFTER_PATROL` секунд — «монетка».

        Задача 23: сон больше не привязан только к неподвижному курсору, поэтому
        мышь засыпает заметно чаще. Событие (еда, испуг, добыча) сбрасывает
        таймер: после него мышь снова бодра.
        """
        flying = self.state in (BatState.PATROL, BatState.HUNT,
                                BatState.SATED, BatState.CURIOUS)
        if not flying or self.carried is not None:
            self._patrol_timer = 0.0
            self._sleep_pending = False
            return
        self._patrol_timer += dt
        if self._patrol_timer < config.SLEEP_AFTER_PATROL:
            return
        self._patrol_timer -= config.SLEEP_AFTER_PATROL
        if self._sleep_pending:
            return
        if self.rng.random() < config.SLEEP_PATROL_CHANCE:
            self._sleep_pending = True
            log.debug("долго летает — хочет спать")

    # -- выбор состояния ----------------------------------------------------
    def _decide(self, cursor: CursorState, apples: AppleManager) -> BatState:
        distance = cursor.distance_to(self.body.x, self.body.y)

        # Задача 25: простой пользователя — нет движения курсора и кликов.
        # Проверка стоит ПЕРВОЙ и принудительно усыпляет мышь: раньше «несёт
        # яблоко», «ест» и «испугалась» перебивали таймер простоя, поэтому за
        # три минуты теста мышь ни разу не уснула на верхнем краю.
        self._idle_now = cursor.idle_seconds >= config.SLEEP_AFTER_IDLE
        if self._idle_now:
            # Задача 26: в воздухе мышь НЕ засыпает. Пока она не долетела до
            # верхнего края, это отдельное состояние «летит спать» (`ROOST`):
            # крылья машут как обычно, скорость нормальная, физика работает.
            # Сон (`SLEEP`) включается уже на насесте, в `_act`.
            return BatState.SLEEP if self._roosted else BatState.ROOST

        # Задача 22: испуг длится до тех пор, пока курсор в радиусе паники —
        # раньше он обрывался по таймеру `FLEE_TIME`, даже если курсор всё ещё
        # «нависал» над мышью. Кулдаун теперь только запрещает *начинать*
        # новый испуг, но не прерывает текущий.
        if self.state is BatState.FLEE:
            if distance < self.panic_radius or self._flee_timer > 0.0:
                return BatState.FLEE
        elif (self._flee_cooldown <= 0.0
                and distance < self.panic_radius
                and cursor.speed > config.PANIC_SPEED):
            return BatState.FLEE

        # Задача 26: уже летит на насест — полёт не бросаем на середине (иначе
        # мышь «передумывала» на каждом кадре). Тронули мышку — просыпаемся и
        # летим по делам: сон по простою отменяется.
        if self.state is BatState.ROOST and not (self._sleep_by_idle
                                                 and not self._idle_now):
            return BatState.ROOST

        if self.carried is not None:
            return BatState.CARRY
        if (self.state is BatState.EAT and self._eat_timer > 0.0
                and self.target is not None and not self.target.eaten):
            return BatState.EAT
        if self.state is BatState.SATED and self._sated_timer > 0.0:
            return BatState.SATED
        if (self.state is BatState.CURIOUS and self._curious_timer > 0.0
                and distance < self.curious_radius * 1.5):
            return BatState.CURIOUS
        # Задача 23: уснула сама — спит свой таймер, а не один кадр.
        # Задача 25: сон ПО ПРОСТОЮ так не продлевается — он держится сам
        # (проверка выше), пока пользователь не тронет мышку.
        if (self.state is BatState.SLEEP and not self._sleep_by_idle
                and self._sleep_timer > 0.0):
            return BatState.SLEEP

        if distance < self.curious_radius and cursor.idle_seconds >= config.CURIOUS_IDLE:
            return BatState.CURIOUS
        # Задача 23: после долгого патрулирования мышь может уснуть сама —
        # «монетка» бросается раз в `SLEEP_AFTER_PATROL` секунд полёта.
        # Задача 26: сначала летит на насест (`ROOST`), сон — уже на верхнем краю.
        if self._sleep_pending and self.carried is None:
            return BatState.ROOST
        if self.satiety <= config.HUNT_AT_SATIETY and apples.count > 0:
            return BatState.HUNT
        return BatState.PATROL

    def _enter(self, state: BatState) -> None:
        log.debug("состояние %s → %s", self.state.value, state.value)
        previous = self.state
        self.state = state
        # Задача 24: прирастание к насесту действует только пока мышь спит
        self._roosted = False

        if state is BatState.FLEE:
            self._flee_timer = config.FLEE_TIME
            self._flee_cooldown = config.FLEE_TIME + config.FLEE_COOLDOWN
            self.target = None
            self._drop_carried("испугалась")     # добыча падает на стол
            self._sleep_pending = False
            self._patrol_timer = 0.0
            if self.mood is not None:
                self.mood.note_scared()
            self._play(EFFECT_SCARED)
        elif state is BatState.CURIOUS:
            self._curious_timer = config.CURIOUS_TIME
            self._play(EFFECT_FLAP)
        elif state is BatState.EAT:
            # хватает времени на все укусы плюс запас, чтобы не выйти раньше
            self._eat_timer = config.APPLE_EAT_INTERVAL * (config.APPLE_BITES + 2)
            self._bite_timer = 0.0
            self._patrol_timer = 0.0
            self._sleep_pending = False
        elif state is BatState.SATED:
            self._sated_timer = config.SATED_TIME
            self.target = None
        elif state is BatState.CARRY:
            self._patrol_timer = 0.0
            self._sleep_pending = False
        elif state is BatState.ROOST:
            # Задача 26: «летит спать». Сначала долететь до верхнего края и
            # только там включить сон — раньше мышь засыпала в воздухе и
            # медленно «ехала» наверх. Пока летит: обычный мах крыльями,
            # патрульная скорость, физика полёта работает.
            self._roost = self._pick_roost()
            self._sleep_pending = False
            self._patrol_timer = 0.0
            self._sleep_by_idle = bool(self._idle_now)
            if self._sleep_by_idle:
                self._drop_carried("уснула")
                self.target = None
                log.info(
                    "летит спать по таймеру простоя (%d с без мыши): "
                    "насест в (%.0f, 0)",
                    int(config.SLEEP_AFTER_IDLE), self._roost[0],
                )
            else:
                log.info("полетела спать: насест в (%.0f, 0)", self._roost[0])
        elif state is BatState.SLEEP:
            # Задача 26: в сон попадают ТОЛЬКО с насеста (`ROOST` → `SLEEP`).
            # Прямой вход (тесты, совместимость) оставляет полёт к насесту: сон
            # начнётся, когда мышь до него долетит.
            arrived = previous is BatState.ROOST
            # Задача 22: два кадра сна — поза выбирается случайно при каждом
            # засыпании и стоит до пробуждения (см. `held_frame`).
            self._sleep_variant = self.rng.randrange(max(1, config.SLEEP_VARIANTS))
            if not arrived:
                # Задача 25: место сна — случайная X по всей ширине, Y = верх.
                self._roost = self._pick_roost()
                # Задача 25: «усыпил простой» — сон сильнее любой деятельности:
                # добыча падает на стол, цель еды забывается, будильник не нужен
                # (разбудит движение курсора).
                self._sleep_by_idle = bool(self._idle_now)
                if self._sleep_by_idle:
                    self._drop_carried("уснула")
                    self.target = None
            self._roosted = arrived
            self._sleep_pending = False
            self._patrol_timer = 0.0
            self._sleep_timer = self.rng.uniform(
                config.SLEEP_TIME_MIN, config.SLEEP_TIME_MAX
            )
            if arrived:
                self._hang_on_roost()
                log.info("уснула на насесте (%.0f, %.0f), на %.0f с",
                         self._roost[0], self._roost[1], self._sleep_timer)
            else:
                log.info("уснула: место (%.0f, %.0f), на %.0f с",
                         self._roost[0], self._roost[1], self._sleep_timer)

    # -- движение -----------------------------------------------------------
    def _act(self, dt: float, cursor: CursorState,
             apples: AppleManager) -> Apple | None:
        body = self.body
        state = self.state
        eaten: Apple | None = None

        if state is BatState.FLEE:
            body.steer_away(
                cursor.x, cursor.y,
                self._speed(config.FLEE_SPEED) * self.flee_scale,
                config.FLEE_AGILITY, dt,
            )
        elif state is BatState.CURIOUS:
            body.steer_towards(
                cursor.x, cursor.y - CURIOUS_OFFSET,
                self._speed(config.CURIOUS_SPEED), config.AGILITY, dt,
            )
        elif state is BatState.ROOST:
            # Задача 26: летим на насест ОБЫЧНЫМ темпом (патрульная скорость):
            # раньше мышь «ехала» наверх медленно, как во сне. Сон включается
            # только когда до верхнего края осталось `REACHED_ROOST` пикселей.
            distance = body.steer_towards(
                self._roost[0], self._roost[1],
                self._speed(config.PATROL_SPEED), config.AGILITY, dt,
            )
            if distance < REACHED_ROOST:
                self._enter(BatState.SLEEP)
        elif state is BatState.SLEEP:
            if not self._roosted:
                # Прямой вход в сон (тесты и старое API): сначала долетаем до
                # насеста, и только потом засыпаем — в воздухе не спим.
                # Задача 24: пока мышь летит, «будильник» не тикает.
                self._sleep_timer = max(self._sleep_timer, config.SLEEP_TIME_MIN)
                distance = body.steer_towards(
                    self._roost[0], self._roost[1],
                    self._speed(config.PATROL_SPEED), config.AGILITY, dt,
                )
                if distance < REACHED_ROOST:
                    # Задача 24: долетела — прирастает к верхнему краю.
                    # Дальше физика полёта не применяется (`_hang_on_roost`).
                    self._roosted = True
                    self._sleep_timer = self.rng.uniform(
                        config.SLEEP_TIME_MIN, config.SLEEP_TIME_MAX
                    )
                    self._hang_on_roost()
        elif state in (BatState.HUNT, BatState.EAT):
            eaten = self._hunt(dt, cursor, apples)
        elif state is BatState.CARRY:
            # несёт яблоко: голодная ищет место посадки, сытая «гордится добычей»
            self._carry_fly(dt)
        elif state is BatState.SATED:
            self._wander_around(dt, self._speed(config.PATROL_SPEED) * 0.6)
        else:
            self._wander_around(dt, self._speed(config.PATROL_SPEED))

        return eaten

    def _carry_fly(self, dt: float) -> None:
        """Полёт с яблоком под крылом (задача 22).

        Голодная мышь летит к выбранной точке посадки, сытая просто гуляет:
        есть в состоянии `CARRY` она больше не должна — для еды есть `EAT`.
        """
        speed = self._speed(config.PATROL_SPEED) * config.APPLE_CARRY_SPEED
        spot = self._landing
        if spot is not None and self.satiety <= config.HUNT_AT_SATIETY:
            self.body.steer_towards(spot[0], spot[1], speed, config.AGILITY, dt)
            return
        self._wander_around(dt, speed)

    def _wander_around(self, dt: float, speed: float) -> None:
        """Блуждание по столу; после отскока — полёт к цели ближе к центру.

        Задача 25: сразу после удара о стенку `_bounce` задаёт новую случайную
        цель (`_bounce_target`). Пока цель есть, мышь летит к ней, а не
        «блуждает» — так она гарантированно уходит от края и не застревает.
        """
        target = self._tick_bounce_target()
        if target is not None:
            self.body.steer_towards(target[0], target[1], speed,
                                    config.AGILITY, dt)
            return
        dx, dy, self._wander = wander_direction(self._wander, config.WANDER_RATE, dt)
        left, top, right, bottom = self.bounds
        to_center_x, to_center_y = normalize(
            (left + right) / 2.0 - self.body.x, (top + bottom) / 2.0 - self.body.y
        )
        mix_x = dx * config.WANDER_FORCE + to_center_x * (1.0 - config.WANDER_FORCE)
        mix_y = dy * config.WANDER_FORCE + to_center_y * (1.0 - config.WANDER_FORCE)
        self.body.steer_direction(mix_x, mix_y, speed, config.AGILITY, dt)

    def _hunt(self, dt: float, cursor: CursorState,
              apples: AppleManager) -> Apple | None:
        body = self.body

        apple = self.target
        if apple is None or apple not in apples.apples or apple is self.carried:
            apple = apples.nearest(body.x, body.y, exclude=self.carried)
            self.target = apple
            if apple is None:
                return None

        # курсор «стережёт» яблоко — подлетаем и ждём (ревность)
        cursor_guards = cursor.distance_to(apple.x, apple.y) < config.APPLE_GUARD_RADIUS
        if cursor_guards and self.state is BatState.HUNT:
            body.steer_towards(
                apple.x, apple.y - APPLE_HOVER,
                self._speed(config.CURIOUS_SPEED), config.AGILITY, dt,
            )
            return None

        if body.distance_to(apple.x, apple.y) > config.EAT_RADIUS:
            body.steer_towards(
                apple.x, apple.y, self._speed(config.HUNT_SPEED), config.AGILITY, dt
            )
            return None

        if self.state is not BatState.EAT:
            self._enter(BatState.EAT)
        body.brake(config.AGILITY * 2.0, dt)

        if self._bite_timer > 0.0:
            return None
        # Задача 22: укус раз в секунду — яблоко успевает сменить картинку
        # (apple_00 → 01 → 02 → 03), и это видно на экране.
        self._bite_timer = config.APPLE_EAT_INTERVAL
        apple.bites += 1
        self._play(EFFECT_CRUNCH)
        log.debug("укус %d/%d", apple.bites, config.APPLE_BITES)
        if not apple.eaten:
            return None

        self.satiety = min(config.SATIETY_MAX, self.satiety + 1)
        if self.mood is not None:
            self.mood.note_fed()
        log.info("съела яблоко, сытость %d", self.satiety)
        self.target = None
        self._enter(BatState.SATED)
        return apple
